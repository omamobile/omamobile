<!-- SPDX-License-Identifier: MIT -->
# oulu modem userspace tools (offline, no blobs)

This directory contains protocol description, offline scripts and the
modem package; no vendor binary, firmware, NV/calibration data or
decompiled code is included. The executable Python tools in `src/` are
GPL-2.0-or-later because they were written while using GPL mainline/toolkit
protocol references; the specs, README and packaging are MIT.

- `specs/ccci-uapi.md`: stock CCCI node names, ioctl table, CCB/FS/RPC
  framing, implementation notes for `oulu_ccci.py`/`oulu-modemd`, and the
  delta against the mainline `mtk-ccci` driver.
- `specs/mipc-protocol.md`: MIPC header/TLV format, slot rules, known
  sample packets, message groups, codec/transport implementation notes.
- `specs/mipc-ids.tsv`: the 14 message IDs used by the tools, with names
  and descriptions in our own words; protocol facts only.
- `specs/ril-ims-emergency.md`: stock RIL binder/AIDL coupling, minimal
  native RIL mapping, IMS/VoLTE/WFC notes, emergency-call policy.
- `src/`, `*.service`, `*.conf`, `77-omamobile-oulu-mm-ignore.rules`:
  installed runtime files and unit configuration.
  - `src/oulu_mipc.py`: MIPC codec (TLV 0x8000 preservation, arrays,
    stream decoder, txid transport, request builders).
  - `src/oulu_ccci.py`: CCCI header/params, RAM-overlay FS server, RPC
    server (block-device-free; 0x4015 refused), `md1drdi` DRDI reader.
  - `src/oulu_telephony.py`: AT read-only channel, mock modem, probe
    session, identity gate, identifier redaction, radio-write gate.
  - `src/oulu_rild.py`: minimal native RIL core + JSON-line Unix socket.
  - `src/oulu-modemd`: guarded FS/RPC daemon (offline `--self-test`).
  - `src/oulu-probe`: offline `--mock` or gated read-only SIM/net probe.
  - `src/oulu-rild`: native minimal RIL bring-up service/probe CLI.
- `RUNBOOK.md`: on-device validation runbook (U0–U8), safety notes and
  rollback (identity gate, NV read-only, no radio writes without gate,
  no emergency claims).

Run the offline self-tests from this directory:

```sh
python3 src/oulu-probe --mock all --json
python3 src/oulu-rild --self-test
python3 src/oulu-modemd --self-test
```

Scratch extraction used during RE stays outside the repository; the stock
`vendor_a` tree is never committed.
