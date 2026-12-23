<!-- SPDX-License-Identifier: MIT -->
# oulu modem userspace tools (offline, no blobs)

Companion to `device/oulu/modem/USERSPACE-RE.md` and the completion report
`device/oulu/modem/USERSPACE-COMPLETE.md`. Everything here is MIT-licensed
protocol description, offline scripts and a package; no vendor binary,
firmware, NV/calibration data or decompiled code is included.

- `specs/ccci-uapi.md`: stock CCCI node names, ioctl table, CCB/FS/RPC
  framing, implementation notes for `oulu_ccci.py`/`oulu-modemd`, and the
  delta against the mainline `mtk-ccci` driver.
- `specs/mipc-protocol.md`: MIPC header/TLV format, slot rules, known
  sample packets, message groups, codec/transport implementation notes.
- `specs/mipc-ids.tsv`: 989 `msg_id -> name` rows generated from the
  user's own `libmipc.so`; protocol facts only.
- `specs/ril-ims-emergency.md`: stock RIL binder/AIDL coupling, minimal
  native RIL mapping, IMS/VoLTE/WFC notes, emergency-call policy.
- `scripts/mipc_ids.py`: regenerate the ID table by emulating
  `mipcIdToString` from a user-supplied `libmipc.so` with Unicorn +
  pyelftools (offline; `python3 mipc_ids.py /path/to/libmipc.so`).
- `scripts/scan_ioctl.py`: find `ioctl@plt` request constants in AArch64
  vendor libs with `llvm-objdump` (`python3 scan_ioctl.py lib.so ...`).
- `pkg/omamobile-modem-oulu/`: package/config/systemd/udev and:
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
- `test/all`: offline unit/mock/audit tests (no device access).

Run everything offline:

```sh
sh test/all
python3 pkg/omamobile-modem-oulu/src/oulu-probe --mock all --json
```

Scratch extraction used during RE stayed outside the repository
(`/tmp/opencode/modem-user/`); the stock `vendor_a` tree is never
committed.
