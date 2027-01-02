# SPDX-License-Identifier: GPL-2.0-only
"""Moves the FM chip's sound from the audio DSP to PipeWire, as the user."""
import re
import subprocess
from pathlib import Path

PORT = "INTERNAL_FM_TX"


def find_pcm(listing=None):
    """(card, device, front end) of a capture front end kept free for FM."""
    if listing is None:
        try:
            listing = Path("/proc/asound/pcm").read_text()
        except OSError:
            return None
    m = re.search(r"^(\d+)-(\d+): (MultiMedia5) .*capture", listing, re.M)
    return (int(m[1]), int(m[2]), m[3]) if m else None


def commands(card, device):
    rec = ["arecord", "-q", "-D", f"hw:{card},{device}", "-t", "raw", "-f", "S16_LE", "-r", "48000",
           "-c", "2", "--period-size=960", "--buffer-size=3840"]
    play = ["pw-cat", "--playback", "--raw", "--rate=48000", "--channels=2", "--format=s16",
            "--media-role=Music", "-P", '{ media.name = "FM radio" node.name = "omafm" }', "-"]
    # Neither may outlive the app, even if it is killed.
    leash = ["setpriv", "--pdeathsig", "TERM"]
    return leash + rec, leash + play


class Player:
    def __init__(self):
        self.procs = []

    def switch(self, pcm, on):
        card, _, front = pcm
        done = subprocess.run(["amixer", "-q", f"-c{card}", "cset",
                               f"name={front} Mixer {PORT}", "1" if on else "0"],
                              capture_output=True)
        return done.returncode == 0

    def start(self):
        """Empty string, or why there is no sound."""
        if self.alive():
            return ""
        self.stop()
        pcm = find_pcm()
        if not pcm or not self.switch(pcm, True):
            return "This phone's kernel has no FM sound path yet."
        rec, play = commands(*pcm[:2])
        try:
            a = subprocess.Popen(rec, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
            self.procs = [a]
            self.procs.append(subprocess.Popen(play, stdin=a.stdout))
            a.stdout.close()
        except OSError as err:
            self.stop()
            return f"Sound could not start: {err.strerror}"
        return ""

    def alive(self):
        return len(self.procs) == 2 and all(p.poll() is None for p in self.procs)

    def stop(self):
        procs, self.procs = self.procs, []
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for p in procs:
            try:
                p.wait(2)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        if procs:
            pcm = find_pcm()
            if pcm:
                self.switch(pcm, False)
