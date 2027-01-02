<!-- SPDX-License-Identifier: MIT -->
# omamobile-modem-sit

The SIT RIL for the Pixel 7 Pro's S5300 modem: `omamobile-sitd`
(registration, IMS calls and SMS), `omamobile-sit-data` (the cellular route
on `rmnet0`), the `omamobile-sit` command, and the eSIM tools below. What
works and what doesn't is in
[MODEM-CLIENT](../../device/cheetah/MODEM-CLIENT.md); the bring-up and the
runbooks are in [MODEM-PLAN](../../device/cheetah/MODEM-PLAN.md).

## The eSIM

Both eSIM tools run [lpac](../lpac/README.md) (an optional dependency, not in
the nightly repository) on the eSIM chip through the modem's SIT channel to
the chip's ISD-R (`lib/esim.py`). lpac runs as `nobody` with no capabilities,
and checks the SM-DP+'s certificate against the GSMA eSIM CI the chip trusts
(`share/gsma-ci.pem`). The chip is reached only while sitd doesn't hold it:
without a slot mapping it sits on the modem's second stack, beside sitd.

- **`omamobile-esim`**, the terminal tool (root): lpac's own commands, with
  the preview and the deletes asked on the terminal.
- **`omamobile-esim-helper`**, the shell's eSIM page's root side, below. It
  has fixed verbs and builds every lpac command line itself.

### The eSIM page's helper

For the Pixel 7 Pro only: on another board, or where
`omamobile-modem.service` is masked or missing (the Pixel 9a starts its
modem another way, and its eSIM path has never been checked), `probe`
answers `"modem": "unsupported"` and every other verb is refused, with
nothing sent to the modem.

Two entry points of one program, because pkexec picks the polkit action by
the program's path (`polkit/org.omamobile.modem-sit.esim.policy`); each
refuses the other's verbs. Both are for the active local session only.

| Entry point (`/usr/lib/omamobile-sit/`) | polkit action | Asks | Verbs |
| --- | --- | --- | --- |
| `omamobile-esim-helper` | `org.omamobile.modem-sit.esim` | nothing | `probe`, `info`, `list` |
| `omamobile-esim-helper-write` | `org.omamobile.modem-sit.esim-write` | the owner's PIN, every time (`auth_self`) | `download`, `enable AID`, `disable AID`, `nickname AID`, `delete AID`, `notifications` |

The write action keeps no authorization (`auth_self`, not
`auth_self_keep`): a delete always asks for the PIN, never riding on one
given for an earlier change. `notifications` is a write: it sends the chip's
pending operator notices to their SM-DP+ and removes the sent ones from the
chip.

There is no purge and no raw lpac argument. An AID is 32 hex digits and must
be in a fresh profile list. Enable and disable use lpac's refresh flag and
then leave `/run/omamobile-sit/esim-restart-needed`; a downloaded profile
stays off; delete refuses an enabled profile. After every change the helper
sends the chip's pending operator notices (`notification process -a -r`); a
failure there is only a warning.

**Protocol.** JSON lines. Each stdout line is one event; the last is always
`result`, `error` or `busy`:

```
{"event":"step","n":3,"of":7,"name":"verify_server","cancellable":true}   download only
{"event":"preview","provider":"..","name":"..","class":".."}               download, after step 4
{"event":"warning","code":"notifications","detail":".."}
{"event":"busy","by":"sitd"|"esim"}                                        exit 0, nothing done
{"event":"error","stage":"..","code":"..","detail":".."}                   exit 1 (2: a bad call)
{"event":"result","ok":true,"data":..,"warnings":[..]}                     exit 0
```

- Step names, in order: `chip_challenge`, `server_hello`, `verify_server`,
  `authenticate_client`, `prepare`, `fetch_profile`, `install`. Step 7
  (`install`) can't be cancelled.
- Error codes: `tls`, `network`, `smdp`, `chip`, `cancelled`, `invalid`,
  `refused`, and `lpac` (lpac said something unexpected; never echoed).
- `busy`: `esim` while another eSIM operation runs (the page's or
  `omamobile-esim`), `sitd` while the chip isn't on the eSIM stack and sitd
  holds the other one or may still take it. The helper never stops sitd, and
  opens sitd's stack only once `omamobile-sitd.service` can't start any more
  this boot (failed, masked or missing, or inactive and not enabled): sitd
  takes that stack's lock once, at its start, and doesn't restart, so a probe
  holding it while sitd waits for the CP would leave the phone without
  service until a reboot.
- `probe` data: `{"euicc", "stack", "busy", "sitd_esim_slot", "modem",
  "restart_needed"}`, plus `"modem_refused"` (the first line of
  `/run/omamobile/modem-refused`) when `modem` is `refused`; `modem` is `on`,
  `off`, `refused` or `unsupported`. It never runs lpac, and with the modem
  not on it sends the modem nothing. `euicc` is `false` only when both
  stacks were asked. `sitd_esim_slot` says whether sitd can take the eUICC
  onto its own stack (`[network] sim_slot` `auto` or `esim`); until it can,
  a profile on the chip gives no service.
- `list` data: `[{"aid", "state", "nickname", "provider", "name", "class",
  "iccid_tail"}]`. `info`: `{"free_memory", "sgp22_version",
  "profile_version", "firmware"}`. `download`: the new profile's `aid`,
  `provider`, `name`, `class`, `iccid_tail` and `"enabled": false`.

stdin, one JSON object per line:

- `download`: first `{"code": "LPA:1$host$matching-id", "confirmation":
  ".."}` (the confirmation code only when the activation code asks for one),
  then `{"preview": "accept"|"reject"}` and `{"cancel": true}`.
- `nickname`: first `{"nickname": ".."}`, at most 64 printable characters
  (64 bytes); `""` clears it.
- `delete`: first `{"confirm": "delete"}`, or nothing is deleted.

Keep stdin open while a download runs: EOF rejects a pending preview and
then cancels. A cancel reaches lpac as SIGINT, which lpac acts on between
steps (it then cancels the session with the chip and the server); from step 7
on it is ignored. The helper never sends lpac SIGTERM, and SIGINT, SIGTERM or
SIGHUP sent to the helper are a cancel.

**Identifiers.** Nothing identifying leaves the helper. Profiles pass the
allow-list above, the ICCID only as its last four digits, never the EID.
Every string out is then masked for any run of 19 or more digits (ICCIDs
have 19-20, EIDs 32), and any `iccid` or `eidValue` key is dropped. Its
stderr carries verb, step and stage names only; lpac's own stderr is read
for the error class and never repeated.

**The activation code on lpac's command line.** lpac takes the code only as
`-a` (and a confirmation code as `-c`), with no environment or stdin form. So
while lpac runs, about a minute, any local process can read the code in
`/proc/<lpac pid>/cmdline`. The owner accepted that rather than carry an lpac
patch: lpac runs as `nobody`, the matching ID is single-use at the SM-DP+,
and the code never appears in the helper's own command line, output or log.
A nickname change puts the ICCID and the new name on lpac's command line in
the same way, and enable, disable and delete put the AID there.

From a terminal, for a check (read verbs need no PIN):

```sh
pkexec /usr/lib/omamobile-sit/omamobile-esim-helper probe </dev/null
pkexec /usr/lib/omamobile-sit/omamobile-esim-helper list </dev/null
```

## Tests

`test/all`: the unit tests (the eSIM bridge and the helper against a fake
modem and a fake lpac with made-up identifiers among them), then the whole
RIL against `tools/sit-sim` when the repository is there.
