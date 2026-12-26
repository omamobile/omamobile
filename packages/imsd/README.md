# imsd

[imsd](https://forgejo.catcrafts.net/Catcrafts/imsd) (GPL-3.0-only), a
userspace IMS/VoLTE client: SIP registration with AKA through the SIM,
kernel ESP, calls with AMR-WB/AMR/G.711 through PipeWire, served on the
system bus as `net.catcrafts.IMS1`. Upstream ships an Alpine binary built
with crafter-build; this builds the same products from a pinned commit with
plain clang and libc++ (`build-imsd.sh`) for Arch Linux ARM. Used on the
OnePlus 13 (dodge), whose ModemManager modem has no VoLTE of its own; the
Phone app reaches it through `omatel-agent`
([ADR 0001](../../docs/adr/0001-ims-call-backend.md)), and the boot units
are in [device/dodge/ims](../../device/dodge/ims). The package enables
nothing. **Works** on dodge (TDC, 2026-12-04: VoLTE out, in and rejected,
AMR-WB, automatic earpiece switching through omatel-agent, the microphone
released after each call, registered unattended at boot through
device/dodge/ims). Known gaps: speakerphone and mute need callaudiod;
CSFB fallback, a modem call with audio and a mid-call agent restart are
not tested on the phone.

Patches on 1.2.5 (dodge):

- **0001** USIM AKA through QMI UIM Authenticate (`imsd-uim-auth`, a small
  libqmi helper) when the card opens no logical channel to its USIM.
- **0002** (pkgrel 4) the call's `pw-record` and `pw-play` end with the
  call: each helper runs in a process group of its own with default signal
  dispositions, over a close-on-exec pipe, and is stopped as a group. Before
  it the recorder kept the microphone after a call (an inherited ignored
  SIGPIPE; `sudo` killed without the recorder under it). `tests/Proc`
  covers it and runs in `check()` with the other nine suites.

Build: `tools/build-packages packages/imsd`, or the container's makepkg
with `--check`. Needs an ESP/xfrm-capable kernel at run time.
