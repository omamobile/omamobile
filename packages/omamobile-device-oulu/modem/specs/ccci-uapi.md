<!-- SPDX-License-Identifier: MIT -->
# CCCI UAPI expected by stock oulu userspace vs mainline driver

Status: offline static RE (2026-12-18); no device access. Evidence:
`vendor_a` owner extraction (`libccci_util.so`, `ccci_mdinit`, `ccci_rpcd`,
`libmtk-ril.so`, `libmtkmipc-ril.so`, `libmipc.so`, `libtrm.so`) and the
mainline worktree `omamobile-oulu-modem` (`drivers/soc/mediatek/mtk-ccci.c`).

## 1. Node names stock opens

- `libccci_util.so` (CCB): selects per-md/per-user node from
  `/sys/kernel/ccci/version`; candidates `/dev/ttyC0..3`,
  `/dev/ccci_ioctl0..4`, `/dev/ccci{2,3}_tty*`,
  `/dev/ccci{2,3}_ioctl*`, `/dev/eemcs_*`, `/dev/emd_ctl*`,
  `/dev/ccci_pcm_{tx,rx}`, `/dev/ccci{2,3,}_aud`, `/dev/null`;
  also opens `/dev/ccci_ccb_ctrl`, `/dev/ccci_ccb_{dhl,md_monitor,meta}`,
  `/dev/ccci_md_log_ctrl`; reads `/sys/kernel/ccci/kcfg_setting` and
  `/sys/kernel/ccci/version`; scans `/dev/block/by-name/{modem,md1img,md3img}`
  read-only for image lookup.
- `ccci_mdinit`: `/dev/ccci_fs`, `/dev/ccci_md1_sta`, `/dev/ccci_mdx_sta`,
  `/dev/ccci_ipc_5`, `/dev/ccci2_*`, `/dev/ccci3_*`, `/sys/kernel/ccci/boot`,
  `/sys/kernel/ccci/kcfg_setting`, `/sys/kernel/ccci/lk_md`, `/dev/otp`,
  `/proc/device-tree/chosen/atag,boot`, `/mnt/vendor/nvdata/APCFG/APRDCL/MD_SBP`.
- `ccci_rpcd`: `/dev/ccci_rpc`, `/dev/ccci2_rpc`, `/dev/ccci2_aud`,
  `/dev/ccci2_fs`, `/dev/ccci2_imsa`, `/dev/ccci2_ioctl0..4`,
  `/dev/ccci2_ipc_{0,2,4}`, `/dev/ccci2_md_log_ctrl`, `/dev/ccci2_monitor`,
  `/dev/ccci2_tty0..3`, `/dev/ccci3_at*`, `/dev/ccci3_*`, `/dev/ccci_*`,
  `/dev/block/by-name/modem`, `/dev/block/by-name/md1img`;
  dlopens `/vendor/lib/libccci_tc1_srv.so`.
- `libmipc.so`: transport path passed by caller (`/dev/ttyCMIPC1`;
  compile-time fallback `/dev/ttyCMIPC0`, `/dev/wwanD0MIPC2`); reads
  `ro.vendor.md.state.path1/path2/ready` and default
  `/sys/kernel/ccci/boot` expecting prefix `"md1:4"`.
- `libtrm.so`: `/dev/ccci_md1_sta`, `/dev/wwan_pwrctl`, props
  `ro.vendor.md.state.path1/path2/ready.key`; generic
  `/sys/devices/platform/soc/112f8000.pcie/.../fsm_state`.
- `libmtk-ril.so` / `libmtkmipc-ril.so`: `/dev/ttyC0..3/6`,
  `/dev/ccci_*` set (FS, RPC, IMS `ccci_imsa/imsc/imsdc/imsem/imsm/imsv`,
  audio `ccci_aud`/`ccci_raw_audio`/`ccci_pcm_*`, log `ccci_md_log_*`,
  monitor `ccci_mdl_monitor`/`ccci_monitor`, status `ccci_pin_sta`/
  `ccci_mdx_sta`), `ccmni0..20` netdev names, `/dev/vndbinder`,
  `/dev/wwan_pwrctl` (libmtkmipc-ril), `/dev/urandom`.
- `mtkfusionrild`: `/dev/ttyCMIPC1`, `/dev/ttyC0` only.

## 2. ioctl table (stock)

Decoded from `libccci_util.so` (capstone + Ghidra) and `ccci_mdinit` /
`ccci_rpcd` (objdump):

| Code | Dir/size (Linux ioctl encoding) | Observed use |
| --- | --- | --- |
| `0x80044330` | read, size 4, type 0x43 nr 0x30 | SMEM_BASE: u32 phys base of channel/CCB shared region |
| `0x80044331` | read, size 4, nr 0x31 | SMEM_LEN: u32 length; mmap(fd) follows |
| `0x80044335` | read, size 4, nr 0x35 | CCB support check (u32 == 1) |
| `0x8004433f` | read, size 4, nr 0x3f | GET_CCB_CONFIG_LENGTH: u32 entry count |
| `0xc0184340` | write+read, size 24, nr 0x40 | GET_CCB_CONFIG: in u32 index; out 24-byte entry |
| `0xc0104347` | write+read, size 16, nr 0x47 | CCB_CTRL_INFO on `/dev/ccci_ccb_ctrl`; mmap ctrl |
| `0x40044332` | write, size 4, nr 0x32 | CCB write done / page status notify (u32) |
| `0x80044333` | read, size 4, nr 0x33 | CCB poll (u32 out) |
| `0x0000434c` | none, nr 0x4c | CCB cancel poll |
| `0x80044301` | read, size 4, nr 0x01 | GET_MD_STATE (u32 0..4) |
| `0x4040432f` | write, size 0x40, nr 0x2f | SET_BOOT_DATA (0x40-byte struct) |
| `0x0000430c` | none, nr 0x0c | DO_STOP_MD |
| `0x0000430d` | none, nr 0x0d | DO_START_MD |
| `0x00005201` | none, type 0x52 nr 0x01 | RPC get buffer index (returns 0..5) |
| `0x80045202` | read, size 4, type 0x52 nr 0x02 | RPC buffer/class call on `/dev/ccci_rpc` |

Additional codes observed in `ccci_mdinit` call sites (names nearby in
strings, exact number→name map not fully recovered because the vendor
UAPI header is absent locally): `0x80044304`, `0x80044307`, `0x80044308`,
`0x80044315`, `0x80044319`, `0x8004431d`, `0x8004431f`, `0x80044322`,
`0x8004432d`, `0x4004432e`, `0x8004433b`, `0x80044348`,
`0x80044b01/02/03`, `0x5004/06`, `0x80046401`, `0x40046b01`,
`0x4202/03`. These cover boot mode/data, SIM slot config, ICUSB,
protocol/image-exist queries, etc. (strings see `USERSPACE-RE.md` §2.2).

CCB page status patterns: `0xeeff0011` free, `0xddbbccaa` empty,
`0x1100ffee` ready/MD-not-ready marker, `0x11111111` allocated page,
`0x22222222` filled page. Config users 0x39, 0x3a, 0x3b.

## 3. FS/RPC framing

16-byte CCCI header (little-endian):

```
u32 data0;   // FS bit31 = fragment
u32 len;     // total packet incl. header
u16 channel; // kernel fills
u16 seq;     // kernel fills
u32 slot;    // FS/RPC buffer slot (echoed)
```

Payload: `u32 op; u32 count; count * { u32 len; bytes; pad4 }`.
Reply op = `op | 0xffff0000`. FS ops `0x1001..0x1026`; drives
Z/X/Y/V/U/T/S/R/Q (RAM-only root). RPC ops: `0x400f`
QUERY_AP_SYS_PROPERTY, `0x4010` SAR_TABLE_IDX_QUERY, `0x4014` DRDI copy
(`0xbc`-byte request), `0x4015` mdcap/AAC, others delegated to
`/vendor/lib/libccci_tc1_srv.so`.

## 4. Mainline driver delta (`L/` -> `omamobile-oulu-modem2`)

Original Plinius `L/` ports (misc char, read/write/poll/mmap only, no
ioctl/tty):

| name | rx | tx | txq | user_header |
| --- | ---: | ---: | ---: | --- |
| `ccci_fs` | 14 | 15 | 4 | yes |
| `ccci_rpc` | 32 | 33 | 1 | yes (mmap DRDI region) |
| `ccci_ipc` | 34 | 36 | 1 | yes |
| `ccci_at` | 10 | 12 | 5 | no (stream) |
| `ccci_at2` | 38 | 40 | 1 | no |
| `ccci_mipc0` | 214 | 215 | 5 | no |
| `ccci_mipc1` | 216 | 217 | 5 | no |

With `user_header=true`, write must supply the 16-byte header; kernel
overwrites channel/len. `ccmni0..7` raw-IP netdev (`ARPHRD_RAWIP`).
Sysfs: `state` (`off`, `wait_hs1`, `wait_hs2`, `ready`, `exception`),
`smem`, `pcmon` (gated). MIPC over raw misc device: write/read 16-byte
MIPC header + TLVs (no tty termios; no `md1:4` sysfs file; mainline
`state=ready`). Stock `libmipc` sends termios ioctls (ignored errors) but
its readiness reader needs `md1:4`; native daemon must not use stock
`libmipc`/`libtrm`.

The updated `omamobile-oulu-modem2` branch (see `KERNEL-DRIVER.md` §3.1)
extends `L/` with:

- `ccci_mipc0..9` (all 10 MIPC ports), `ccci_aud` (speech control 4/5),
  `/dev/ccci_ccb_ctrl` (0600, mmap CCB control region only) and
  `/dev/ccci_md1_sta` (0600, returns `md1:4` while READY);
- read-only `/sys/kernel/ccci/{boot,version,kcfg_setting}` (`boot` is
  `md1:4` while READY, `version` `2`, `kcfg_setting` `0`);
- new native ioctls `CCCI_IOC_GET_MD_STATE` (`_IOR('C',0,__u32)`),
  `GET_BOOT_STATUS` (`_IOR('C',1,struct ccci_ioc_boot_status)`),
  `GET_MD_INFO` (`_IOR('C',2,struct ccci_ioc_md_info)`), `GET_CHANNEL`
  (`_IOR('C',3,struct ccci_ioc_channel_info)`) and compatibility ioctls
  for stock numbers `0x80044301`, `0x4040432f`, `0x430c`, `0x430d`,
  `0x80044330/31/35/3f`, `0xc0184340`, `0xc0104347`, `0x40044332`,
  `0x80044333`, `0x434c`, `0x5201`, `0x80045202`;
- still **absent**: `/dev/ttyC*`, `/dev/ttyCMIPC*`, `/dev/ccci_ioctl0..4`,
  `/dev/ccci_ccb_{dhl,md_monitor,meta}`, `/dev/ccci_md_log_*`,
  `/dev/ccci_raw_audio`, `/dev/wwan_pwrctl`, IMS/ePDG aliases, full CCB
  page protocol (write-done/poll are adapter-only). A native daemon must
  use the misc channel names and simple read/write/poll plus the new
  read-only ioctls.

## 5. Implementation notes (2026-12-19, `oulu_ccci.py` / `oulu-modemd`)

The protocol above is implemented under `pkg/omamobile-modem-oulu/src/`:

- `CcciHeader` 16-B pack/unpack (`<IIHHI`: data0,len,channel,seq,slot);
  `build_params`/`parse_params` implement `{u32 op, u32 count, {u32 len,
  data, pad4}}`.
- `FsServer(root, overlay)`: ops 0x1001..0x1026 mapped to the stock table;
  **the base snapshot is opened read-only**, while create/write/copy-up/
  mkdir/rename/delete land in the tmpfs overlay only. Base-only
  delete/rename returns `FS_READ_ONLY` (-45); OTP 0x101d..0x1020 return -12;
  Restore -18; BinRegion -2; `..` traversal and symlink escape outside a
  drive root are denied; logs never include contents/identity data.
- `FsChannel`: reassembles `data0 & (1<<31)` fragmented requests
  (continuations repeat the 4-byte op id) and fragments replies at
  `0xd80` bytes with the same header/slot echo rule (tested).
- `RpcServer`: 0x4002 GPIO, 0x4005 EINT, 0x4009 GPIO_ADC, 0x400d LHIF
  mapping, 0x400e DTSI (17×`0x0f0f0f0f`), 0x400f safe AP property map,
  0x4010 SAR table id 0, 0x4014 AMMS DRDI, 0x4016 query. **Safety
  deviation:** stock 0x4015 (mdcap/AAC) opens `/dev/block/by-name/para`
  and writes 24 B at 0x28000; this implementation logs the request and
  returns -1 without opening any block device. `DrdiSource` reads only a
  staged regular-file image copy (never a block device), finds `md1drdi`
  by walking the MTK `0x58881688` container, and copies slices into the
  0x10000-B RPC buffer; supports INIT/COPY/VERSION 3 (VERSION cmd 3
  follows the firmware spec; the Plinius reference implemented only 1/2
  [I]).
- RPC GPIO/EINT/ADC tables are provisionally the MT6878 Plinius reference
  values (`GPIO_SIM1_HOT_PLUG=46`, ...) until oulu DT overlay values are
  confirmed read-only on hardware [I]; unknown names return -5/-11.
- `oulu-modemd` runs FS/RPC against `/dev/ccci_fs` + `/dev/ccci_rpc` only
  when `/etc/omamobile/oulu-modem-enable` exists and config validation
  passes; it checks the oulu DT identity (`motorola,oulu` + `mt6878`)
  before device access. `state=start` requires `ENABLE_MODEM_START=yes`
  **and** `--start-modem`, is executed in a worker thread so FS/RPC keep
  serving during HS1/HS2, and defaults off. `--self-test` is offline.
- Kernel UAPI from the `omamobile-oulu-modem2` branch
  (`include/uapi/linux/ccci.h`, read-only reference): `CCCI_IOC_GET_MD_STATE`
  `_IOR('C',0,__u32)`, `GET_BOOT_STATUS` `_IOR('C',1,struct
  ccci_ioc_boot_status)`, `GET_MD_INFO` `_IOR('C',2,struct ccci_ioc_md_info)`,
  `GET_CHANNEL` `_IOR('C',3,struct ccci_ioc_channel_info)`, plus the legacy
  compat ioctls in §2. No ioctl writes NV/firmware; tty names and
  `ccci_ioctl*` nodes remain absent in the mainline driver.
