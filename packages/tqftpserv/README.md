<!-- SPDX-License-Identifier: 0BSD -->

# tqftpserv — QRTR TFTP service for the r8q's SDX55M

Upstream [linux-msm/tqftpserv](https://github.com/linux-msm/tqftpserv)
v1.3. The modem requests files over QRTR-TFTP once it is in mission
mode: reads are served from the firmware class paths (the staged
`/lib/firmware/qcom/sdx55m` set among them), and writes land only under
its state directory (`/var/lib/tqftpserv`).

v1.3 carries the security fix `0ef5b82` ("reject empty path components
to close absolute-path escape"): `sanitize_path()` now also rejects an
empty path component, so a request like `/readwrite//etc/passwd` —
which `openat(2)` would have resolved as an absolute path outside the
readwrite sandbox — is refused with EACCES before translation. Update
before serving any untrusted modem.

Run it in the foreground during the read-only test order and watch the
journal for RRQ/WRQ to learn which files the modem asks for
([MODEM-USERSPACE.md](../../device/r8q/MODEM-USERSPACE.md)).

The unit is shipped **unenabled**: the first run is manual. It is
hardened: `ProtectSystem=strict` keeps the firmware paths readable but
read-only, `ReadWritePaths=/var/lib/tqftpserv` plus
`StateDirectory=tqftpserv` confine every write to the state directory,
and `NoNewPrivileges=yes`.

`0001-qrtr-version-env.patch` adds `TQFTP_QRTR_VERSION` (default `1`) so a
device unit drop-in can publish QRTR TFTP service `4096` version `3` when a
modem (such as Samsung `r8q` SDX55M) requires `0x0003`.
