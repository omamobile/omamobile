<!-- SPDX-License-Identifier: MIT -->
# dodge clock

The phone's RTC stays at 1970 (it is not battery-backed in a useful way).
`systemd-timesyncd` is enabled and keeps `/var/lib/systemd/timesync/clock`,
but the stock unit starts `After=systemd-resolved.service`, which is after
the network is up (about 50 s on a typical boot). Until then the system
clock is 1970: early journal lines get a 1970 timestamp and journald
vacuums them once the clock jumps (the journal sits at the size cap), and
EFS snapshots taken in that window used to be pruned by mtime.

`omamobile-clock-load` is an early oneshot (`Before=sysinit.target`) that
sets the clock from that clock file's mtime if the current time is behind
it. It never writes the RTC and never moves the clock backwards. Install
on the phone with `./install` from this directory.

`dodge-timesync.service` and `dodge-timesync.timer` are **host** user units
that can still push the time over USB; they are not installed on the phone.
