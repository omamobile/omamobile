#!/bin/bash
# SPDX-License-Identifier: MIT
# What takes up the phone's storage, for the Storage page. Reads only, changes nothing.
#   storage.sh get   {"volumes":[{"home":false,"total":N,"used":N,"free":N},...],"folders":[{"name":"Videos","bytes":N},...],
#                     "hidden":N|null,"other":N|null,"packages":N|null,"logs":N|null,"flatpak":N|null,"partial":false,"unread":false}
# Bytes. volumes: / and, when it is another filesystem, the home folder's. folders: the home folder's biggest ones, at
# most 8. hidden: its dot folders together, without Flatpak's data. other: the rest of it. null: not there, or not
# measured. partial: something was cut off after 15 s (the app stops the script after 20).
# unread: this user may not read some folder in the home folder, so its size is missing in the sums.
set -euo pipefail
[[ $# -eq 1 && $1 == get ]] || { echo '{"error":"usage: get"}'; exit 2; }
export LC_ALL=C
exec /usr/bin/python3 -I - <<'PY'
import json, os, re, subprocess, sys, time

seconds = float(os.environ.get("OMAMOBILE_STORAGE_SECONDS", "15"))
root = os.environ.get("OMAMOBILE_STORAGE_ROOT", "")   # the tests use these two
end = time.monotonic() + seconds + 1
partial = unread = False

# timeout ends each one, also when this script or the app is gone by then
def start(*cmd, errors=subprocess.DEVNULL):
    try:
        return subprocess.Popen(["timeout", "-k", "0.5", str(seconds), *cmd], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors)
    except OSError:
        return None

# the output, and whether it is all of it
def finish(p):
    global partial, unread
    if p is None:
        return b"", False
    try:
        out, said = p.communicate(timeout=max(0.1, end - time.monotonic()))
        # not when a file is only gone by the time du gets there, which happens all the time
        if re.search(rb": Permission denied$", said or b"", re.M):
            unread = True
    except subprocess.TimeoutExpired:   # stuck in the kernel: go on without it
        out, p.returncode = b"", 137
    if p.returncode in (124, 137, -9):
        partial = True
        return out, False
    return out, True

# -x stays on one filesystem, -D follows the folder itself when it is a link, but no link inside it
def du(path, *opts, **more):
    return start("nice", "-n", "10", "du", "-0", "-x", "-D", "-B1", *opts, "--", path, **more) if os.path.isdir(path) else None

def total(p):
    size = re.match(rb"\d+", finish(p)[0])
    return int(size[0]) if size else None

home = os.path.realpath(os.path.expanduser("~"))
# all at once, so that a slow one doesn't take the others' time
df = start("df", "-B1", "--output=size,used,avail,source", "--", "/", home)
tree = du(home, "--max-depth=1", errors=subprocess.PIPE)
packages = du(root + "/var/cache/pacman/pkg", "-s")
own_flatpak = os.path.realpath(home + "/.local/share/flatpak")
flatpaks = [du(root + "/var/lib/flatpak", "-s"), du(own_flatpak, "-s")]
logs = start("journalctl", "--disk-usage")

volumes, sources = [], []
for line in finish(df)[0].decode("utf-8", "replace").splitlines()[1:]:
    row = re.fullmatch(r"\s*(\d+)\s+(\d+)\s+(\d+)\s+(.+)", line)
    if row and row[4] not in sources:
        volumes.append({"home": bool(sources), "total": int(row[1]), "used": int(row[2]), "free": int(row[3])})
    sources.append(row and row[4])
if not volumes:
    print('{"error":"cannot read the free space"}')
    sys.exit(0)

out, whole = finish(tree)
all_bytes, hidden, folders = None, 0, []
for entry in out.split(b"\0"):
    size, tab, path = entry.partition(b"\t")
    if not tab:
        continue
    name = os.path.relpath(path, os.fsencode(home))
    if name == b".":
        all_bytes = int(size)
    elif name.startswith(b"."):
        hidden += int(size)
    else:
        folders.append((int(size), name))
folders = sorted(folders, key=lambda f: (-f[0], f[1]))[:8]
flatpak = [total(p) for p in flatpaks]
# Flatpak's data in the home folder has its own row, if the walk above went through it
try:
    twice = flatpaks[1] and own_flatpak.startswith(home + "/.") and os.stat(own_flatpak).st_dev == os.stat(home).st_dev
except OSError:   # removed in the meantime
    twice = False
other = None
if not whole or all_bytes is None:
    hidden = None
else:
    other = all_bytes - hidden - sum(size for size, _ in folders)
    if twice:
        hidden = None if flatpak[1] is None else max(0, hidden - flatpak[1])

# "Archived and active journals take up 1.5G in the file system."
# "0B": this user may not read them
used = re.search(rb"take up ([\d.]*[1-9][\d.]*)([BKMGT]?)", finish(logs)[0])
answer = {
    "volumes": volumes,
    "folders": [{"name": re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", name.decode("utf-8", "replace")[:100]), "bytes": size} for size, name in folders],
    "hidden": hidden, "other": other, "packages": total(packages),
    "logs": int(float(used[1]) * 1024 ** b"BKMGT".index(used[2] or b"B")) if used else None,
    "flatpak": sum(size or 0 for size in flatpak) if any(flatpaks) and all(size is not None for p, size in zip(flatpaks, flatpak) if p) else None,
}
answer["partial"] = partial
answer["unread"] = unread
sys.stdout.buffer.write(json.dumps(answer, ensure_ascii=False).encode() + b"\n")
PY
