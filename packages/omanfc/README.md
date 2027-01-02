<!-- SPDX-License-Identifier: MIT -->
# omanfc

"NFC Tags": shows what is on an NFC tag, and writes a link or a text to one.
Python, GTK 4 and libadwaita, on top of `neard` (`packages/neard`).

```sh
tools/phone-install-package packages/omanfc
```

It needs `omamobile-shell` 0.2.186 or newer, and a running `neard`:
`omamobile-nfc-open.service`, which the device packages enable, starts it.

| Piece | Use |
| --- | --- |
| `app/tags.py` | The neard side: which tag is there, its records, writing. No GTK |
| `app/omanfc.py` | The window |
| `test/all` | Both, against a stand-in neard (`test/fake_neard.py`) on a private bus; the window opens on a Broadway display, so it needs no screen |

## Reading

- Text and links are shown as they are on the tag, never as markup.
- A link's address comes first, above the title the tag gives it.
- Nothing opens by itself. "Open" is offered for web, phone, e-mail and map
  links only; any other link can be copied.
- Wi-Fi logins, contacts and other data are named, not used.
- The tag's number (its UID) is not shown, stored or logged.

## Writing

- **"Written" means read back.** neard 0.20 answers `Tag.Write` with success
  as soon as the write starts; if it then fails, that second answer is lost
  (`write_ndef()` and `write_cb()` in its `src/tag.c`). After a write that
  worked, neard reads the tag again and publishes its records again. The app
  waits for that and compares. If nothing comes back in 8 seconds, it says
  the tag wasn't written.
- **It always asks first**, and lists the records that would be replaced: the
  first four, a line each, then how many more there are.
- **An empty-looking tag gets a stronger warning.** neard formats a tag that
  has no NFC data before it writes to it. On Type 2 chips (NTAG, Ultralight)
  that is the capability container in page 3, which can't be erased again
  (`nfctype2_format()` in neard's `plugins/nfctype2.c`). Transit
  tickets and game figures can use the same chips and look the same, and neard
  doesn't say which is which.
- **A long record on a blank tag gets another sentence.** neard sets the tag up
  as one of 48 bytes, whatever its real size, and checks the length after that:
  more than about 38 characters may be refused with the tag already changed.
- A locked tag is refused before any write. The app never locks one.
- One record, up to 800 bytes. neard refuses what is too big for the tag.

## Together with `omamobile-nfc-open`

That service opens a tag's web link in the browser. While this app is in front
it holds a lock on `$XDG_RUNTIME_DIR/omanfc.lock`, and the service then leaves
the link to the app. It is a lock and not a flag file, so a crash can't leave
links switched off.

The poll loop belongs to that service too. The app starts one only if there is
none when it comes to the front, once, and ends it when it leaves. A loop that
is stopped meanwhile, as the service does for a dark screen, stays stopped.

## Access

No rule of our own. neard's D-Bus policy allows root and `at_console` users,
and on the phone (`dbus-broker`) that covers the session's user: checked on a
Pixel 3a with no policy file added.

## Checked on

The Pixel 3a only. No other phone has run this app yet.
