#!/usr/bin/python3 -I
# SPDX-License-Identifier: MIT
"""Random sequences of heat, brightness changes, folds, blanking and reboots
against the thermal guard's display cap, compared with a model that only keeps
what the user wants. Usage: display-cap-random.py [seeds] [steps] [first seed]"""
import os, random, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
MAX = {"inner": 2872, "cover": 3372}
NAME = {"inner": "3f8000.dsi.0", "cover": "3d8000.dsi.0"}
CAPS = {35000: 1.0, 76000: 0.6, 83000: 0.4, 93000: 0.0}
OTHER = {"inner": "cover", "cover": "inner"}


class Phone:
    def __init__(self, root):
        self.root = Path(root)
        for d in ("thermal/thermal_zone0", "thermal/thermal_zone1", "psy", "cpufreq", "devfreq", "proc"):
            (self.root / d).mkdir(parents=True)
        (self.root / "thermal/thermal_zone0/type").write_text("battery-thermal")
        (self.root / "thermal/thermal_zone0/temp").write_text("26000")
        (self.root / "thermal/thermal_zone1/type").write_text("big-thermal")
        for side in MAX:
            self.dir(side).mkdir(parents=True)
            (self.dir(side) / "max_brightness").write_text(str(MAX[side]))
        self.env = dict(os.environ, SYS_THERMAL_DIR=f"{root}/thermal", SYS_POWER_SUPPLY_DIR=f"{root}/psy",
                        SYS_CPUFREQ_DIR=f"{root}/cpufreq", SYS_DEVFREQ_DIR=f"{root}/devfreq",
                        SYS_BACKLIGHT_DIR=f"{root}/bl", PROC_DIR=f"{root}/proc", STATE_FILE=f"{root}/state",
                        PERSIST_FILE=f"{root}/persist", DISPLAY_LEVEL_FILE=f"{root}/level", LOG_FILE=f"{root}/log",
                        SHUTDOWN_RECORD_FILE=f"{root}/record", KILL_CMD="true", POWEROFF_CMD="true", SYNC_CMD="true")
        self.now = 1000

    def dir(self, side): return self.root / "bl" / NAME[side]
    def get(self, side): return int((self.dir(side) / "brightness").read_text())
    def set(self, side, raw): (self.dir(side) / "brightness").write_text(f"{raw}\n")
    def power(self, lit):
        for side in MAX: (self.dir(side) / "bl_power").write_text("0\n" if side == lit else "4\n")
    def guard(self, temp):
        self.now += 5
        (self.root / "thermal/thermal_zone1/temp").write_text(str(temp))
        subprocess.run(["sh", HERE / "bin/omamobile-thermal-charger-guard", "--once"], check=True,
                       env=dict(self.env, NOW_EPOCH_OVERRIDE=str(self.now)))
    def follow(self, to):  # a fold: the panel about to light gets the other one's level
        self.set(to, (self.get(OTHER[to]) * MAX[to] + MAX[OTHER[to]] // 2) // MAX[OTHER[to]])


def run(seed, steps):
    rnd = random.Random(seed)
    trace = []
    with tempfile.TemporaryDirectory() as root:
        p = Phone(root)
        lit, wanted, cap, before = "inner", 0.9, 1.0, None  # before: wanted when the cap began
        for side in MAX: p.set(side, round(wanted * MAX[side]))
        p.power(lit); p.guard(35000)
        for step in range(steps):
            event = rnd.choice(["heat"] * 4 + ["change"] * 4 + ["fold"] * 2 + ["blank", "key", "reboot"])
            temp = rnd.choice(list(CAPS)) if event == "heat" or rnd.random() < 0.4 else None
            trace.append((event, temp))
            shown = min(wanted, cap)
            if event == "change":
                value = rnd.uniform(0.06, 1.0)
                if min(abs(value - x) for x in (shown, wanted, before or 0, *CAPS.values())) < 0.005: continue
                trace[-1] += (round(value, 4),)
                p.set(lit, round(value * MAX[lit]))
                if cap == 1.0: wanted = value
                elif wanted > cap: wanted = value if value < shown else wanted
                else: wanted = min(value, max(before, cap))
            elif event == "fold":
                p.follow(OTHER[lit]); lit = OTHER[lit]; p.power(lit)
            elif event == "blank":
                p.power(None)
            elif event == "key" and shown:  # the level is 0 while the power key locks
                level = p.get(lit); p.set(lit, 0); p.guard(now_temp(cap))
                if p.get(lit) != 0: return seed, step, "the guard lit a dark moment", trace
                p.set(lit, level)
            elif event == "reboot":
                (p.root / "persist").unlink()
                early = None
                saved = {side: max(p.get(side), MAX[side] // 20) for side in MAX}
                (p.root / "proc/uptime").write_text("9.00 9.00\n")
                if (p.root / "level").exists() and rnd.random() < 0.5:  # the guard is first
                    for side in MAX: p.set(side, MAX[side] // 2)
                    p.guard(temp or 35000)
                for side in MAX: p.set(side, saved[side])
                if (p.root / "level").exists():
                    p.guard(rnd.choice(list(CAPS)))
                    now = p.get(lit) / MAX[lit]
                    if now and rnd.random() < 0.5:  # lowered early in the boot, also below 5 %
                        early = now * rnd.uniform(0.1, 0.9)
                        trace[-1] += (f"early {early:.4f}",)
                        p.set(lit, max(1, round(early * MAX[lit])))
                        heat = rnd.choice(list(CAPS))
                        p.guard(heat)
                        cap = CAPS[heat]
                (p.root / "proc/uptime").write_text("130.00 9.00\n")
                before = wanted if wanted > cap else None
                if early:
                    wanted = early
                    if cap == 1.0: before = None
                elif wanted <= cap: wanted, cap = max(wanted, MAX[lit] // 20 / MAX[lit]), 1.0  # never saved below 5 %
            new = CAPS[temp] if temp else (cap if event != "reboot" else CAPS[35000])
            if new == 1.0: before = None
            elif before is None: before = wanted
            cap = new
            p.guard(now_temp(cap))
            want = min(wanted, cap)
            got = p.get(lit) / MAX[lit]
            if abs(got - want) > 0.002: return seed, step, f"{lit} at {got:.4f}, wanted {want:.4f}", trace
            for side in MAX:
                if p.get(side) > int(cap * MAX[side] + 1e-6): return seed, step, f"{side} over the cap", trace
            if event == "blank": p.power(lit)
    return None


def now_temp(cap): return next(t for t, c in CAPS.items() if c == cap)


if __name__ == "__main__":
    seeds, steps, first = (int(a) for a in (sys.argv[1:] + ["8", "60", "1"][len(sys.argv) - 1:]))
    with ThreadPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
        bad = [r for r in pool.map(lambda s: run(s, steps), range(first, first + seeds)) if r]
    for seed, step, what, trace in bad[:5]:
        print(f"not ok - seed {seed} step {step}: {what}\n  " + " ".join(map(str, trace[-8:])), file=sys.stderr)
    if bad: sys.exit(1)
    print(f"ok - the thermal cap against a model: {seeds} random sequences of {steps} steps")
