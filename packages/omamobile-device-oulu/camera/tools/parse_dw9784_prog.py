#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Inspect the user's own mot_tele_dw9784.prog file (never commit it).

Format and metadata offsets are from Motorola's GPL-2.0
mot_tele_dw9784_ois.c (commit e247395a..., appendices A/B):
  20,992 bytes = 10,496 big-endian 16-bit words
  words 0..10239       code image (written at MTP address 0x8000)
  words 10240..10495   PID area (written at MTP address 0x8000 after erase)
  word 10493           firmware version
  word 10495           firmware checksum
"""
import argparse
import hashlib
import json
import os
import struct
import sys

WORDS = 10496
CODE_WORDS = 10240
PID_WORDS = 256
VER_OFF = 10493
CHK_OFF = 10495


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("prog")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    data = open(args.prog, "rb").read()
    if len(data) != WORDS * 2:
        sys.exit("size %d != %d (10496 words)" % (len(data), WORDS * 2))
    words = struct.unpack(">%dH" % WORDS, data)
    info = {
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "words": WORDS,
        "code_words": CODE_WORDS,
        "pid_words": PID_WORDS,
        "version": "0x%04x" % words[VER_OFF],
        "checksum": "0x%04x" % words[CHK_OFF],
        "word_10494": "0x%04x" % words[10494],
        "sum16_code": "0x%04x" % (sum(words[:CODE_WORDS]) & 0xFFFF),
        "sum16_pid": "0x%04x" % (sum(words[CODE_WORDS:VER_OFF]) & 0xFFFF),
        "sum16_through_10492": "0x%04x" % (sum(words[:VER_OFF]) & 0xFFFF),
    }
    if args.json:
        print(json.dumps(info, indent=1, sort_keys=True))
    else:
        for k, v in info.items():
            print("%-22s %s" % (k + ":", v))
        print("note: this is the user's own firmware blob; never commit it")


if __name__ == "__main__":
    main()
