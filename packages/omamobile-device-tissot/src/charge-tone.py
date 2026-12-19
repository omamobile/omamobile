#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate a short two-note charge-feedback WAV (48 kHz, 16-bit mono).

Usage: charge-tone.py OUTPUT.wav FREQ1 FREQ2
The tones are synthesized at package build time so no binary audio
files are committed to the repository.
"""
import math
import struct
import sys
import wave

RATE = 48000
NOTE_SECONDS = 0.09
GAP_SECONDS = 0.02
AMPLITUDE = 12000


def frames(freq):
    count = int(NOTE_SECONDS * RATE)
    return [
        int(AMPLITUDE * math.sin(2 * math.pi * freq * i / RATE)
            * (1 - i / count))
        for i in range(count)
    ]


def main():
    if len(sys.argv) != 4:
        raise SystemExit("usage: charge-tone.py OUTPUT.wav FREQ1 FREQ2")
    out, freq1, freq2 = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
    samples = frames(freq1)
    samples += [0] * int(GAP_SECONDS * RATE)
    samples += frames(freq2)
    with wave.open(out, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(RATE)
        wav.writeframes(b"".join(struct.pack("<h", s) for s in samples))


if __name__ == "__main__":
    main()
