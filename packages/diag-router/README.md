<!-- SPDX-License-Identifier: MIT -->
# diag-router — Qualcomm DIAG protocol router over QRTR and RPMSG

Upstream [linux-msm/diag](https://github.com/linux-msm/diag), pinned to commit
`23c12c167e93215853af4e59c021551767f6fec8` (`2026-07-09`, BSD-3-Clause;
upstream does not publish release tags).

## Why this package exists

On Qualcomm SoCs where Wi-Fi (`WCN3990` / `ath10k_snoc`) runs inside the
on-SoC MPSS modem processor (`remoteproc`), the modem firmware starts an
internal `diag` task and expects a Linux-side Qualcomm DIAG router on QRTR
service `4097`. Without `diag-router` answering QRTR service `4097`, the
MPSS heartbeat watchdog (`dog_hb`) triggers `Task starvation: diag` after
~120 seconds and crashes/restarts the modem, dropping `wlan0` in a repeating
2-minute crash loop (observed on the ASUS Zenfone 5 `x00qd` / SDM636).

Each Qualcomm userspace helper in this repository implements a distinct QRTR
role; the other four packages do not cover QRTR service `4097`:

- `qrtr`: QRTR IPC library and lookup tools (name service stays in the kernel);
- `rmtfs`: QRTR service `14` (read-only RAM-shadow EFS storage);
- `pd-mapper`: QRTR service `64` (protection-domain map queries);
- `tqftpserv`: QRTR service `4096` (TFTP firmware serving).

`diag-router` supplies QRTR service `4097` (Qualcomm DIAG protocol routing).

## Security model

On Qualcomm modems, DIAG is the privileged service port: it can read and write
NV items and EFS files, issue offline/reset commands, and stream modem logs
that may contain subscriber identities and location data.

Upstream `diag-router` unconditionally binds the abstract Unix socket `\0diag`
(which has no filesystem permissions) and accepts any local peer without
authentication. Any unprivileged process — including the session user or a
sandboxed app with network access — could either talk to the modem's DIAG port
or squat on `\0diag` first to prevent `diag-router` from starting.

`0001-gate-unix-socket-and-require-root-peercred.patch` closes both paths:

1. **Disabled by default:** `diag-router` does **not** open `\0diag` unless
   explicitly started with `-U`. The shipped `diag-router.service` runs
   without `-U`, so it handles only the modem side (QRTR `4097` / RPMSG),
   exposes no local client socket, and cannot be blocked by `\0diag` squatting.
2. **Root-only when opted in (`-U`):** `unix_listen()` checks `SO_PEERCRED` on
   every accepted client and immediately closes any peer whose `uid != 0`.
   Only `root` can reach DIAG if `-U` is enabled.

## Service behavior

The `diag-router.service` unit is shipped **unenabled** by default; device
packages that require it start it explicitly when bringing up MPSS. The unit
is start-limited (`StartLimitIntervalSec=60`, `StartLimitBurst=5`), restricts
address families to `AF_UNIX AF_QIPCRTR AF_NETLINK`, enables systemd `Protect*`
/ `PrivateTmp` / `LockPersonality` / `MemoryDenyWriteExecute` /
`NoNewPrivileges` hardening, and writes nothing to persistent storage. Built
only when named (`tools/build-packages` `NAMED_ONLY`).
