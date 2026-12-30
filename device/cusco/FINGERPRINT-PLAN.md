<!-- SPDX-License-Identifier: MIT -->
# Motorola Edge 50 Fusion (cusco) fingerprint plan

Status: closed with known problems (2026-12-27). Fingerprint enrolls and unlocks
Omarchy's lock from a system in RAM. Not installed. See "Known problems".

[V] = read from the phone or from source, or measured. [I] = inference.

## How it works

- `omamobile-fp-chroot-cusco` runs two programs in a private mount namespace:
  `omamobile-fp-files-cusco` (the file services the trusted app needs, no
  more) and `omamobile-fp-bridge-cusco` (the vendor library on one side, the
  protocol of fprintd's `omamobile_udfps` driver on the other).
- RPMB is never reachable. `qseecomd` is not used, and the runner refuses to
  start if the kernel's `allow_rpmb` is anything but `N`.
- Calibration is read once from `persist`, while it is read-only. The trusted
  app works on that copy.
- The places where the trusted app could leave images are empty files.
- Only a comparison result of 500, with a finger ID that the trusted app lists,
  is a match. Everything else is a rejection.
- The panel driver draws the circle (`/dev/cusco-lhbm`, root only) with the
  commands and the dimming table of the stock device tree. It turns the circle
  off after the time asked for, 2.8 s at most, when the file is closed (so also
  when the bridge ends or is killed) and with the display. If the panel does not
  answer three times, the driver holds it in reset: a dark screen instead of a
  stuck light.
- Below level 1324 the panel runs at 1324 while the circle is lit, and the
  table dims the rest of the picture, as the stock driver does.

## Measured on the phone

Several sessions with the real sensor, on `omamobile-shell` 0.2.181 [V]. The first:

- Enrollment took 20 touches.
- The enrolled finger unlocked the lock screen 5 times out of 5 full readings.
- Another finger was rejected 5 times out of 5 (result 501); the power button
  cut one of those readings short. After that, fingerprint was locked out until the
  right password was used.
- With the screen turned off during a reading, the circle went off, the phone
  stayed locked, and the next touch unlocked it. The cut reading counted as one
  failed attempt.
- The circle lit 32 times and went off 32 times, after about 0.3 seconds.
- No RPMB request and no image. After deleting the finger, no template was left.

The later ones, with the final panel driver (kernel `7.3.0-rc6-cusco-fp14+`):

- Enrollment from the normal screen, through the administrator prompt. The prompt
  needs `omamobile-omarchy` 0.1.69 or later: before, its keyboard could close.
- At backlight level 1, the enrolled finger unlocked 5 times out of 5 full
  readings, and another finger was rejected 5 times out of 5.
- The circle worked at levels 1, 1323, 1324 and 4095, and the level was the same
  after it.
- It went off by its timer (1.99 s of 2 s), on close, when its program was killed
  or hung, and with the display (84 ms after lighting, in the middle of a
  reading).
- With failures forced by a test module, two were retried; with the panel never
  answering, the driver held it in reset, and the display came back when turned
  off and on.
- Brightness set while the display is off gave no kernel warning.
- Sensors, speakers, microphones, touch, Wi-Fi and Bluetooth worked on the same
  image.
- After 10 seconds of s2idle the phone was still locked and the service kept
  running. The enrolled finger was rejected twice (501) and unlocked on the third
  touch. That was tried once, so it is not known if suspend had a part in it.
- At the end, no fingerprint, template or image was left, and RPMB was not used.

## Known problems

- One start from RAM stopped answering when the test image handed over to the
  desktop, and the phone restarted. The desktop and the fingerprint service had
  not started. The cause is not known.
- After s2idle the enrolled finger unlocked on the third touch. Tried once.
- There may be a flash when a finger is read at low brightness. Not confirmed.
- The rejection of the right finger after 5 failures was confirmed by the owner
  with an earlier image, and was not repeated with the final one.
- The extraction tool only accepts the files of build U2UU34.40-108-3.
- Fingerprints are not to be kept permanently until the disk is encrypted.

## Limits on failed attempts

Fingerprint and password have separate limits:

| | Fingerprint | Password |
| --- | --- | --- |
| Failures allowed | 5 | 10 (Omarchy's setting) |
| Then | off until the right password is used | blocked for a time, see below |
| Counted by | the bridge, on disk | `pam_faillock`, in `/run/faillock/USER` |

The rest of this section is measured with the real fprintd and PAM and a simulated vendor
library [V]:

- After 5 failed fingers, a wrong password does not bring fingerprint back.
  The right one does, also when there were no failed passwords before it.
- A restart of the service or of the bridge does not end the lockout.
- If the tally file is missing or can't be read, fingerprint stays off and the
  password works.
- While the password is blocked, an enrolled finger still unlocks the screen
  (unless fingerprint is locked out too). It does not end the password's
  block.

### The tally file changes the password's limit

The lock screen runs as the user, who can't create a file in `/run/faillock`.
Without the file, wrong passwords on the lock are not counted at all, and the
bridge can't see that the right one was used. So the runner creates
`/run/faillock/USER` at each start if it is missing, as `pam_faillock` makes it
(owner `USER:root`, mode 0660). It never empties, changes or replaces one that
exists. From then on the lock's limit applies.

The count is shared [V]. `sudo`, console login, SSH and polkit prompts include
`system-auth`, which uses the same file:

- 10 wrong passwords on the lock block the password in all of them.
- 10 wrong passwords in `sudo` block the password on the lock.
- `su` does not use `pam_faillock`. SDDM's autologin asks for no password.

The block lasts 10 minutes, not 2 [V]. The right password worked again after
605 seconds. Omarchy sets `unlock_time=120` on the
`preauth` and `authfail` lines, but not on the last one, `authsucc`. That line
checks the count again with `/etc/security/faillock.conf`, which leaves the
default of 600 seconds. With `unlock_time = 120` in that file, the right
password works again after 2 minutes [V]. This port does not change it.

## What this does not show

- Few tests, with two fingers of one person. They say nothing about how often a
  wrong finger would be accepted, or about a fake one: this port does not
  measure the sensor's real security.
- RPMB is not used. The trusted app did not ask for it, but its protection
  against putting old templates back is not tested either.
- Fingerprint only ran from a system in RAM. Nothing was installed.
- L21B stays always on, as in the stock device tree. It was not tested off.
- Only the files of build U2UU34.40-108-3 were tested. The extraction tool
  refuses others: in the public U2UUS34.40-108-3-1 firmware, two of the 17 files
  differ (`ancapp64.mdt` and `ancapp64.b07`).
