# OnePlus 6 (enchilada): installing to slot B and marking it

The gated runbook for this phone's first persistent install: `tools/install-phone`
writes `boot_b` and `userdata`, the phone boots slot B, and `tools/mark-slot-b`
marks B successful in `sde`'s GPT. It runs under this phone's entry in
[CONTRIBUTING](../../CONTRIBUTING.md) §3.1; the facts it rests on are in
[NOTES](NOTES.md) ("Slots and what is on them", "2026-11-11: `sde`'s GPT").

The owner runs or approves every step. Read-only steps come first, and each
write step waits for the one before it to pass. Record each result in
[NOTES](NOTES.md) with the date and `uname -r`, and the slot flags before
and after on [#432](https://github.com/derekross/omamobile/issues/432).

## Before anything touches the phone

- The §3.1 entry for enchilada is merged, and the owner's acceptance in
  "The way back" below still holds.
- The read-only radio backup is current (NOTES "2026-11-05: complete backup";
  take a fresh one after any boot of another system), and the copy of
  `sde`'s two GPT copies from 2026-11-09 is on the laptop with its SHA-256.
- Images and root image built from this tree: `bin/omamobile images`, then
  `tools/build-rootfs`. `tools/mark-slot-b --device enchilada` with no phone
  attached stops at the SSH connection, not at the descriptor.

## Steps

### 1. Read the phone (read-only)

`fastboot devices`, then `fastboot -s SERIAL getvar all 2>&1 | grep -E 'product|unlocked|current-slot|version-bootloader|slot-'`.

- **Expect:** `product: sdm845`, `unlocked: yes`, `current-slot: a`,
  `version-bootloader:` empty, and the slot flags as the last row of NOTES'
  table (A not successful, 5 tries; B not successful, 7 tries; neither unbootable).
- **Stop if:** another product, a locked bootloader, a slot marked
  unbootable, or a retry count of 1 or less.
- **Risk:** none (read-only).

### 2. Dry run (read-only), posted for the maintainer's go

`tools/install-phone --device enchilada --images IMAGES --rootfs ROOTFS --serial SERIAL --bootloader-slots-match unreported --dry-run`

`--serial` is required: `sdm845` is the SoC's name, so any SDM845 phone in
fastboot answers to it. `--bootloader-slots-match unreported` is the
owner's word that both slots run the same bootloader. This ABL reports no
version, and the 2026-11-05 backup found every firmware partition
byte-identical between `_a` and `_b`.

- **Expect:** the `would run:` lines are exactly `flash boot_b`,
  `flash userdata`, `--set-active=b` and `reboot`, and boot-update.conf
  says `AUTO_WRITE=no`.
- **Pass:** the maintainer says go on #432, after reading the posted output
  with the serial removed.
- **Stop if:** any other partition, any other command, or no go.
- **Risk:** none (fastboot reads only).

### 3. Install (writes `boot_b`, `userdata` and the slot flags)

The same command without `--dry-run`; type the codename when asked.

- **Expect:** the two flashes, `--set-active=b`, and the phone restarts on
  slot B.
- **Stop if:** any flash fails: leave the phone in fastboot, record the
  output and ask on #432 before anything else.
- **Rollback:** `fastboot --set-active=a` restarts the rescue. `userdata`
  is erased by the install; the Arch root on it is rebuilt from this tree,
  and nothing else lives there.
- **Risk:** medium: `userdata` is gone, and `--set-active` writes `sde`'s
  GPT through the bootloader, as every slot switch so far has.

### 4. First boot on slot B (read-only)

Over `tools/phone-ssh`:

- `cat /proc/cmdline | tr ' ' '\n' | grep slot_suffix`: expect `androidboot.slot_suffix=_b`.
- `ls /dev/sde`: expect no such file (the guard removed the whole-disk node).
- `cat /sys/block/sde/ro`: expect `0`; then for each `sde` partition
  (`for p in /sys/block/sde/sde*; do echo "${p##*/} $(cat "$p/ro")"; done`),
  only `sde39` (`boot_b`) at `0`, the other 71 at `1`.
- `boot_b` holds the image: `head -c SIZE /dev/sde39 | sha256sum`, with
  SIZE the byte size of `IMAGES/boot.img`, equals that file's `sha256sum`.
- Which LUN holds `xbl` and `xbl_config` (`grep -l 'PARTNAME=xbl' /sys/class/block/*/uevent`):
  record it in NOTES; it is the last open question of NOTES "2026-11-11".

**The owner key:** a header-v0 `boot.img` carries no owner key in its
initramfs. The key reaches root's `authorized_keys` on the root image only, so
SSH answers once the init has handed off to the root on `userdata`, not
before.

- **Stop if:** another slot suffix, `/dev/sde` present, any partition but
  `sde39` and `userdata` writable, or a checksum mismatch. Then reboot to
  the rescue: `fastboot --set-active=a` from the buttons (Volume Down +
  Power).
- **Risk:** none (read-only).

### 5. A boot with no laptop (unmarked)

With the cable out, power the phone off and on, then reconnect it.

- **Expect:** it comes back on slot B. Compare B's `retry` before and
  after this boot, as the read-only plan of step 6 prints it. If it does
  not drop, as A's doesn't on a rescue boot (NOTES), say so on #432 before
  step 6: the mark may not be needed on this bootloader.
- **Stop if:** it comes up in the slot-A rescue: B is not booting on its own.
  Record the slot flags.
- **Risk:** low (one try).

### 6. Plan the mark (read-only), then write it

`tools/mark-slot-b --device enchilada` prints the plan: `boot_b` as
entry 38 of `sde`, its attributes before and after (bit 54 only), and
the four LBAs it changes: 1, 3, 786428 and 786431. Then, with the owner's
yes, `tools/mark-slot-b --device enchilada --write`.

- **Expect:** the plan's attributes show B active, not successful and not
  unbootable, and the write reads both copies back.
- **Stop if:** the plan names other LBAs or bits, or any check refuses.
- **Rollback:** the tool keeps the four old sectors on the laptop
  (`~/android/reference/enchilada/mark-slot-b-sde/`). A run cut off part
  way offers to finish or to put them back; a whole table can be put back
  from the 2026-11-09 copy.
- **Risk:** high: see "If both copies are lost" below.

### 7. Check the mark

`reboot-to bootloader`, then `fastboot -s SERIAL getvar slot-successful:b`
and the other slot flags, then `fastboot reboot`. With the cable out, power
the phone off and on again, as in step 5.

- **Expect:** `slot-successful:b: yes`. Only this proves that bit 54 means
  successful to OnePlus's ABL (NOTES "The bit layout": Qualcomm's
  `PartitionTableUpdate.h`, `PART_ATT_SUCCESS_BIT` 54, `PART_ATT_UNBOOTABLE_BIT`
  55). B boots again with no laptop and no try spent.
- **Stop if:** `no`, or B marked unbootable: record the flags and ask on #432.
- **Risk:** low.

## A RAM-only bring-up boot

`CMDLINE` has no `omamobile.initramfs`, so the image `bin/omamobile images`
packs hands off to the root on `userdata`, `fastboot boot` included. For a
bring-up boot that stays in the initramfs and mounts nothing, override the
header's command line for that one boot, without repacking:

```
fastboot -s SERIAL --cmdline "console=tty0 panic=10 omamobile.initramfs omamobile.ufs-probe" boot "$KERNEL_OUT/images/boot.img"
```

`--cmdline` replaces the boot image header's command line in the copy
fastboot sends; nothing on the phone is written. This ABL keeps the header's
command line and appends its own (NOTES "2026-11-04": `root=PARTUUID=...
skip_initramfs ro init=/init`, even on `fastboot boot`).

- **Expect** (over `tools/phone-ssh`): `/proc/cmdline` holds
  `omamobile.initramfs` and `omamobile.ufs-probe`, `findmnt` shows no
  `userdata` mount, and `/run/ufs-probe.txt` lists the disks.
- **Checked on this ABL:** 2026-11-28, `7.1.0-rc1-sdm845`, from slot A's
  fastboot. The image carried the project's shared `initramfs/init`,
  unmodified: byte for byte the one from `dd5c93e3` (#503; git blob
  `dfe2fca`). Its header already held `omamobile.initramfs`, and
  `--cmdline` added a marker word, `omamobile.cmdline-check`. `/proc/cmdline`
  began with exactly the `--cmdline` string, marker included, followed by
  ABL's own arguments (`androidboot.slot_suffix=_a`, `skip_initramfs`,
  `ro init=/init`, ...). `/proc/mounts` held no block device, and
  `/run/ufs-probe.txt` listed 6 disks and 103 partitions.

`CMDLINE` keeps `omamobile.ufs-probe`, as `boot_b`'s image of 2026-11-05 had
it: a read-only report of every disk and partition, written to
`/run/ufs-probe.txt`, the screen and the kernel log on each boot.

## The way back

The owner's acceptance, from #432 ([2026-11-10](https://github.com/derekross/omamobile/issues/432#issuecomment-6758389898)
and [2026-11-11](https://github.com/derekross/omamobile/issues/432#issuecomment-6786088654)):

> Slot A on my OnePlus 6 doesn't hold stock Android. Before I joined the
> project, I flashed my own minimal Arch rescue there (boot_a + system_a).
> It's my setup, not something the project did or will maintain.
>
> I accept that:
>
> - the project never writes slot A. Its tools write only boot_b, userdata,
>   and the boot_b "successful" mark described in this entry. The
>   bootloader's own --set-active=b changes slot A's active/priority flags,
>   and nothing else on A;
> - my way back is my rescue on slot A plus fastboot boot of a guarded
>   image, not stock Android. If the rescue ever breaks, fixing it is my
>   job, outside the project;
> - if I ever restore stock to slot A, I'll do it myself with OnePlus's own
>   images and record it on #432 the way you described (slot flags before
>   and after, what I flashed and from which image, and a fresh read-only
>   radio backup).
>
> abl_a and abl_b are on sde, the same disk whose partition table
> mark-slot-b changes. So if both copies of that table were ever broken, the
> phone couldn't load its bootloader. There would be no fastboot, no
> fastboot boot, and no rescue on slot A, and the buttons wouldn't help. The
> only way back would be Qualcomm's emergency download mode (EDL).
>
> I accept that too. If it happens, recovering the phone through EDL is my
> job, outside the project. That most likely means OnePlus's own recovery
> tool, which puts stock back on the whole phone and would also wipe my
> rescue on slot A. I keep the read-only copies of sde's partition table
> from 11-09 off the repository.

**With the buttons only** (slot B won't boot, no laptop needed to get
there): hold Volume Down + Power until fastboot shows, then from the laptop
`fastboot -s SERIAL --set-active=a` and `fastboot -s SERIAL reboot`. The
phone starts the rescue on slot A. Like `--set-active=b`, this has the
bootloader rewrite both slots' flags in `sde`'s GPT; no partition is
written. ABL also falls back to A by itself once B's tries run out
unmarked.

## If both copies are lost

If both GPT copies on `sde` became invalid, ABL could not be loaded from
either slot: no fastboot, no rescue, and the buttons would not help. The way
in is Qualcomm's emergency download mode (EDL, USB `05c6:9008`) with a
programmer that matches this phone, writing back the 2026-11-09 copy of
`sde`'s LBA 0-5 and 786426-786431. `tools/mark-slot-b` writes one copy and
reads it back before it touches the other, so this needs two failures in a
row, but it is the case the owner's acceptance has to name.
