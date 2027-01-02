#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# tools/perf-compare against stand-ins: a made-up Hyprland (its event socket
# and hyprctl), a made-up adb, and written files for the report. No phone, no
# display, no real program started.
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading

TOOL = str(Path(__file__).resolve().parent.parent / "tools/perf-compare")


def check(good, what):
    if not good:
        sys.exit(f"not ok - {what}")
    print(f"ok - {what}")


def run(*args, env=None):
    return subprocess.run([sys.executable, "-B", TOOL, *map(str, args)], capture_output=True,
                          text=True, timeout=60, env=env)


def script(path, text):
    path.write_text("#!/bin/bash\n" + text)
    path.chmod(0o755)


def write(path, tries, head=None, **change):
    first = {"perf": 1, "device": "cheetah", "system": "omamobile", "build": "one",
             "refresh_hz": 120, **change}
    path.write_text("\n".join(json.dumps(r) for r in [head or first, *tries]) + "\n")
    return path


def tries(test, times, boundary="touch to frame", **more):
    return [{"test": test, "boundary": boundary, "ms": ms, **more} for ms in times]


def row(out, test):
    return next((l for l in out.splitlines() if l.startswith(f"| {test} |")), "")


with tempfile.TemporaryDirectory() as t:
    t = Path(t)

    # --- report ---
    base = write(t / "base", tries("wake", [100, 102, 104, 106, 108])
                 + tries("scroll", [50] * 5, frames=100, dropped=1)
                 + tries("unlock", [10, 10, 10, 200, 210])
                 + tries("keyboard-open", [100] * 5)
                 + tries("app-switch", [5] * 5)
                 + tries("old", [1] * 5))
    now = write(t / "now", tries("wake", [200, 202, 204, 206, 300])
                + tries("scroll", [30] * 5, frames=100, dropped=7)
                + tries("unlock", [10, 190, 200, 210, 220])
                + tries("keyboard-open", [300] * 4)
                + [{"test": "keyboard-open", "boundary": "touch to frame", "failed": "nothing came"}]
                + tries("app-switch", [9] * 5)
                + tries("quick-settings-open", [9] * 5), build="two")
    out = run("report", base, now)
    check(out.returncode == 0, "a report is not a failure by itself")
    o = out.stdout
    check("104 / 108 ms" in row(o, "wake") and "204 / 300 ms" in row(o, "wake")
          and "SLOWER (+96 %)" in row(o, "wake"), "a slowdown is flagged, with median and slow tail")
    check(o.index("| wake |") < o.index("| app-switch |"), "slowdowns come first")
    check("faster (-40 %)" in row(o, "scroll") and "35 of 500 frames dropped" in row(o, "scroll"),
          "a gain is named, and dropped frames are shown")
    check("noisy" in row(o, "unlock"), "a moved median with overlapping tries is noisy, not slower")
    check("too few good tries" in row(o, "keyboard-open") and "1 failed" in row(o, "keyboard-open"),
          "a failed try is counted and is not a time")
    check("same" in row(o, "app-switch"), "less than one frame is no difference")
    check("only in baseline" in row(o, "old") and "only in candidate" in row(o, "quick-settings-open"),
          "a test that one side lacks says so")
    check("Untested: input-to-frame, launch-cold, launch-warm\n" in o, "untested paths are listed")
    check(run("report", "--fail-on-slower", base, now).returncode == 1
          and run("report", "--fail-on-slower", base, base).returncode == 0,
          "--fail-on-slower fails on a slowdown only")

    slow = tries("wake", [400] * 5)
    for what, other in {
            "another device": write(t / "o1", slow, device="tegu"),
            "another refresh rate": write(t / "o2", slow, refresh_hz=60),
            "an unknown refresh rate": write(t / "o3", slow, refresh_hz=None),
            "other end points": write(t / "o4", tries("wake", [400] * 5, "button to light")),
    }.items():
        check("not comparable" in row(run("report", base, other).stdout, "wake"),
              f"{what} is not comparable")

    for what, bad in {
            "no description": write(t / "b1", slow, head={"test": "wake"}),
            "a try without a time": write(t / "b2", [{"test": "wake", "boundary": "x"}]),
            "a try both timed and failed": write(t / "b3", tries("wake", [1], failed="x")),
            "zero refresh rate": write(t / "b4", slow, refresh_hz=0),
            "boolean refresh rate": write(t / "b5", slow, refresh_hz=True),
            "string refresh rate": write(t / "b6", slow, refresh_hz="120"),
            "infinite ms": write(t / "b7", [{"test": "wake", "boundary": "x", "ms": float("inf")}]),
            "null frames": write(t / "b8", tries("wake", [10], frames=None)),
            "negative dropped": write(t / "b9", tries("wake", [10], dropped=-1)),
    }.items():
        check(run("report", base, bad).returncode != 0, f"refused: {what}")

    zero_base = write(t / "zbase", tries("wake", [0] * 5))
    zero_now = write(t / "znow", tries("wake", [50] * 5))
    zero_out = run("report", "--fail-on-slower", zero_base, zero_now)
    check(zero_out.returncode == 1 and "SLOWER" in row(zero_out.stdout, "wake"),
          "a slowdown from a 0 ms baseline is still flagged")

    # --- launch, against a made-up Hyprland ---
    fakes, runtime = t / "bin", t / "run"
    fakes.mkdir()
    (runtime / "hypr/sig").mkdir(parents=True)
    script(fakes / "hyprctl", 'cat "$CLIENTS"\n')
    clients = t / "clients"
    clients.write_text("[]")
    env = {**os.environ, "PATH": f"{fakes}:{os.environ['PATH']}", "XDG_RUNTIME_DIR": str(runtime),
           "HYPRLAND_INSTANCE_SIGNATURE": "sig", "CLIENTS": str(clients)}
    server = socket.socket(socket.AF_UNIX)
    sock_link = None
    try:
        sock_path = str(runtime / "hypr/sig/.socket2.sock")
        if len(os.fsencode(sock_path)) >= 108:
            # AF_UNIX paths are capped at ~108 bytes on Linux.
            sock_link = tempfile.mkdtemp(prefix="pc-", dir="/tmp")
            os.symlink(str(runtime), os.path.join(sock_link, "run"))
            env["XDG_RUNTIME_DIR"] = os.path.join(sock_link, "run")
            sock_path = os.path.join(sock_link, "run/hypr/sig/.socket2.sock")
        server.bind(sock_path)
        server.listen()
        sent = []
        def hyprland():
            while sent:
                client, _ = server.accept()
                for piece in sent.pop(0):
                    client.sendall(piece)
                client.recv(1)      # until the tool hangs up
                client.close()

        def launch(answers, *more):
            sent[:] = answers
            thread = threading.Thread(target=hyprland, daemon=True)
            thread.start()
            out = run("launch", "--app", "sleep 30.0625", "--class", "foot", "--device", "cheetah",
                      "--hz", 120, "--pause", 0.01, *more, env=env)
            return out, [json.loads(l) for l in out.stdout.splitlines()]

        other = b"openwindow>>1,1,mpv,foot\nclosewindow>>1\n"
        out, rows = launch([[other, b"openwind", b"ow>>2,1,foot,a, title\n"]] * 2, "--runs", 2)
        check(out.returncode == 0 and len(rows) == 3 and rows[0]["refresh_hz"] == 120
              and all(r["test"] == "launch-cold:foot" and 0 <= r["ms"] < 20000 for r in rows[1:]),
              "launch times each start until its own window maps")
        check(subprocess.run(["pgrep", "-f", "^sleep 30.0625$"], capture_output=True).returncode == 1,
              "nothing that it started is left running")
        out, rows = launch([[other]], "--runs", 1, "--timeout", 0.3)
        check(rows[1].get("failed") == "no window in 0.3 s" and "ms" not in rows[1],
              "no window in time is a failed try, not a time")
        # If Hyprland closes its event socket mid-launch, the child group is still stopped.
        sent[:] = [[other]]
        def hyprland_drop():
            client, _ = server.accept()
            client.sendall(b"openwindow>>1,1,mpv,foot\n")
            client.close()
        drop_thread = threading.Thread(target=hyprland_drop, daemon=True)
        drop_thread.start()
        drop_out = run("launch", "--app", "sleep 30.125", "--class", "foot", "--device", "cheetah",
                       "--hz", 120, "--pause", 0.01, "--runs", 1, env=env)
        drop_thread.join(2)
        check(drop_out.returncode != 0
              and subprocess.run(["pgrep", "-f", "^sleep 30.125$"], capture_output=True).returncode == 1,
              "closed event socket fails and still stops the started app")
        empty_out = run("launch", "--app", "", "--class", "foot", "--device", "cheetah",
                        "--hz", 120, "--runs", 1, env=env)
        check(empty_out.returncode != 0 and "--app needs a command" in empty_out.stderr,
              "empty --app is refused cleanly")
        (t / "launch").write_text("".join(json.dumps(r) + "\n" for r in rows))
        check(run("report", t / "launch", t / "launch").returncode == 0, "report reads what launch writes")
        clients.write_text('[{"class": "foot"}]')
        out, rows = launch([], "--runs", 1)
        check(out.returncode != 0 and len(rows) == 1, "an app that is already open is refused")
        del env["HYPRLAND_INSTANCE_SIGNATURE"]
        check(launch([])[0].returncode != 0, "no session is refused")
    finally:
        server.close()
        if sock_link is not None:
            os.unlink(os.path.join(sock_link, "run"))
            os.rmdir(sock_link)

    # --- launch-android, against a made-up adb ---
    script(fakes / "adb", 'echo "$*" >>"$LOG"\ncase "$*" in *getprop*) echo BUILD.1 ;;\n'
           '*"am start"*) printf "Status: ok\\nLaunchState: %s\\nTotalTime: 321\\n" "$STATE" ;; esac\n')
    env.update(LOG=str(t / "log"), STATE="COLD")

    def android(app="org.x/.Main"):
        out = run("launch-android", "--app", app, "--device", "cheetah", "--runs", 1,
                  "--pause", 0.01, env=env)
        return out, [json.loads(l) for l in out.stdout.splitlines()]

    out, rows = android()
    check(rows[0]["build"] == "BUILD.1" and rows[1]["ms"] == 321
          and "am force-stop org.x\n" in (t / "log").read_text(), "launch-android takes a cold start's TotalTime")
    env["STATE"] = "WARM"
    check("failed" in android()[1][1], "a start that wasn't cold is a failed try")
    check(android("org.x/.Main; reboot")[0].returncode != 0, "--app is one activity")
