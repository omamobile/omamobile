# omamobile-shell

Omamobile's phone profile for Omarchy's own shell. It isn't a fork: these are ordinary Omarchy shell plugins plus a phone `shell.json`, linked into the user's config by `omamobile-setup-user`. A plugin folder there that is a real directory is the user's own copy of that plugin, and stays as it is.

| Path | What it is |
| --- | --- |
| `plugins/omamobile.bar` | Phone status bar (a full `bar` plugin) |
| `plugins/omamobile.quicksettings` | Pull-down quick settings |
| `plugins/omamobile.launcher` | Home bar: app search, app grid and a prompt to the user's Omarchy default agent; over an app, the home pill in a 44 px strip that reserves its height, so apps end above it (as on Android it is just the pill: double-tap for the keyboard, hold for the voice bar) |
| `plugins/omamobile.switcher` | Recent apps: swipe up on the dock, or swipe up and hold on the home pill over an app; hold a card to show the app with another one, or give it its own screen again |
| `plugins/omamobile.home` | Home screens: pages of apps and widgets on the wallpaper, with an edit mode. The built-ins include every widget in Simon Schubert's [omarchy-widgets](https://github.com/SimonSchubert/omarchy-widgets) `widgets/simonschubert/` (MIT): the OWL originals, from the `omamobile-owl-widgets` package, run by our own OWL runtime (`owl/`, see `owl/SPEC-NOTES.md`). `widgets/OWL.md` is his OWL language guide (MIT, `widgets/LICENSE-owl-guide`) |
| `plugins/omamobile.keyboard` | The on-screen keyboard's show and hide calls, for the home pill (double-tap it), the keyboard's Hide key and scripts; a keyboard shown by hand goes away when the home screen comes up; the language sheet for the keyboard's globe key |
| `squeekboard/keyboards/` | squeekboard's layouts (GPL-3.0-or-later, portrait and landscape) with an action row of Mic, Paste, Emoji and Hide, XF86 keysyms that `hypr/phone.lua` binds for squeekboard's virtual keyboard only (docs/VOICE-PLAN.md): the US terminal layout by hand, every language's (and the email and URL layouts) made from squeekboard 1.43.1's own by `squeekboard/generate`; `squeekboard/generate --check` (in `test/all`) proves each is upstream's plus the row and the globe key, which sends `XF86MediaLanguageMenu` (the language sheet) instead of opening squeekboard's popover |
| `bin/omamobile-keyboard-languages` | The keyboard's languages for the language sheet: lists `org.gnome.desktop.input-sources` `sources` with xkeyboard-config's names and the layouts that can be added, switches by moving one to the front, as squeekboard's own popover does, and `add` appends one without switching. How to pick, add or change a layout: [docs/KEYBOARD-LAYOUTS.md](../../docs/KEYBOARD-LAYOUTS.md) |
| `bin/omamobile-keyboard-theme` | squeekboard in the applied Omarchy theme: a stylesheet from `colors.toml` and Omarchy's monospace font, imported from `~/.config/gtk-3.0/gtk.css`; rewritten at login and, with a squeekboard restart, by Omarchy's theme-set hook (`hooks/theme-set-keyboard`) |
| `plugins/omamobile.back` | The back gesture: swipe in from a side edge for Escape |
| `plugins/omamobile.update` | The update sheet: Omarchy's update for a phone, through `omamobile-update` (package `omamobile-omarchy`) |
| `plugins/omamobile.voice` | The voice bar, through Voxtype: hold the pill in an app or the search bar on the home screen (or the keyboard's Mic key, Power + Volume Up, the Dictation tile, whose chevron opens the settings); it types into the app, sends to the agent in its terminal, or asks it from the home screen (docs/VOICE-PLAN.md) |
| `bin/omamobile-voice-preview` | The voice bar's live preview: a second capture of the microphone (in memory only), transcribed in chunks with tiny.en (base.en when tiny.en isn't downloaded) and Whisper's context cut to the chunk while Voxtype records, one JSON line per pass; the bar shows the words in the theme's muted colour until the daemon's final text replaces them. Voxtype 1.1.1 can't hand its own partial text over (docs/VOICE-PLAN.md, phase 3) |
| `plugins/omamobile.access` | The permission sheet: "Allow Camera to use the camera?" with the app's icon and two large buttons, in place of xdg-desktop-portal-gtk's desktop dialog |
| `plugins/omamobile.fingerprint` | The under-display fingerprint sensor: target during verification, enrollment screen |
| `profile/shell.json` | The phone layout the setup seeds once |
| `bin/omamobile-setup-user` | Omamobile's per-user setup (Omarchy lifecycle `setup-user`); at every login it also enables and starts the Phone and Messages agent's user unit (`omatel-agent.service`, when installed), so calls and texts notify with no app open; `--adopt`, for a user set up by hand rather than by firstboot, marks the once-only steps that would overwrite or repeat what that user has (the shell profile, the monitor scale and the per-screen scale, the cursor and keyboard lines, the screensaver, Files' click policy) done without running them; the other steps run as for a new user (missing phone plugins and an idle block go into `shell.json`, Chromium's flags are written), and the setup service then runs at each login |
| `bin/omamobile-display-scale` | Shows the scale each screen gets so the UI is the same physical size on every phone (read-only): for each output Hyprland has, its mode, its size in mm, pixels per inch, the scale `hypr/display-scale.lua` gives it, the logical size and how large the UI comes out against the Pixel 7 Pro's; with `W H MMW MMH [OUTPUT]`, the same for a panel without a compositor. Hyprland applies the scales itself, from `monitors.lua` |
| `bin/omamobile-launch` | One app per screen: every launch from the shell (drawer, home screen, widgets, links, the agent) gets a new empty workspace through a per-launch Hyprland exec rule, or focuses the app's open window; and the switcher's "Show with…" and "Move to its own screen" |
| `bin/omamobile-home` | The home screen, as the home pill's swipe shows it (an empty workspace and the home page). An app runs it when Back (Escape, from the edge swipe) reaches its top level, so Back is phone-wide and no app needs a Hyprland call: [plugins/README.md](plugins/README.md#omamobileback) |
| `bin/omamobile-osk-watch` | Reports the on-screen keyboard's visibility (sm.puri.OSK0, squeekboard's or Tactus's) to the fingerprint, keyboard and launcher plugins |
| `bin/omamobile-osk` | The on-screen keyboard the owner chose. With no argument it runs it (started through `mobi.phosh.OSK.service` with `Restart=on-failure` when a systemd user session and unit are available, via `systemd/user/mobi.phosh.OSK-omamobile.conf`, or directly with fallback to `squeekboard` where `omamobile-osk` is gone); `which` and `list` say what is chosen and installed; `use NAME` changes now. It is squeekboard unless the owner picked Tactus (`packages/tactus`, opt-in) in Setup > Keyboard, an entry shown only where Tactus is installed; a choice that can't be met means squeekboard. `hypr/phone.lua` keeps Tactus's virtual keyboard out of the hardware-key binds and Omarchy's own, as it does squeekboard's |
| `bin/omamobile-screenshot-open` | What a screenshot toast's tap ("Tap to view", patch 0020) opens on a phone (`OMARCHY_SCREENSHOT_EDITOR`, set in `environment.d/30-omamobile-screenshot.conf`; Omarchy passes the saved file's path): the screenshot in Loupe (omamobile-apps), fitted, with touch zoom, pan and swipe, and Loupe's copy, share and delete. Tensaku, Omarchy's default, can't be panned or zoomed by touch; without Loupe it is the fallback, through `omamobile-screenshot-edit` |
| `bin/omamobile-screenshot-edit` | Tensaku as Omarchy opens a screenshot in it (`tensaku-edit`), with GTK's simple input-method context so the on-screen keyboard doesn't come up over the image (show it by hand for the text tool). `omamobile-setup-user` gives Tensaku's own entry (drawer, Loupe's Open With) the same context once, and `hypr/phone.lua` maximizes its window, which Omarchy floats by class |
| `bin/omamobile-osk-guard` | Turns the on-screen keyboard (`screen-keyboard-enabled`) back on when it was left off with no screensaver running (a user unit for every graphical session) |
| `bin/omamobile-doubletap` | Double tap to wake, as on Android: two taps within 0.4 s and about 150 px of each other (14 % of the touchscreen's width) on a dark phone wake it as a short power press does (`omamobile-keys double-tap`, which leaves a lit screen alone). `hypr/phone.lua` turns Hyprland's `misc:mouse_move_enables_dpms` off, so a single touch no longer lights the screen; on the lock no touch wakes it either (patch 0029), and this daemon wakes it through `omamobile-keys double-tap`. With the phone in a pocket (proximity near, through iio-sensor-proxy, claimed only from the first dark tap until 2 s after the last) the double tap is skipped; without a proximity sensor it wakes as before. A screen that goes dark while unlocked (an idle blank, the panel powered off by hand) is locked at once (`omamobile-keys dark-unlocked`), as on Android: Hyprland sends a touch to the window under it whatever the screen's state, so on a dark unlocked phone it reached an app no one could see. It works while the phone is awake: a double tap can't wake it from sleep (with the sleep toggle on, the first 30 s after the screen goes off). It times a double tap from one lift to the next touch, and it only wakes: the lock itself ignores touches while dark (0029). The touchscreen is the first input device with `INPUT_PROP_DIRECT`, `BTN_TOUCH` and `ABS_MT_POSITION_X`, read without a grab (the user is in the `input` group). A user unit for every graphical session. With `~/.config/omamobile/pickup-wake` (`touch` it, then restart the service; off by default) picking the phone up wakes a dark screen too, unless something is close to the screen. It needs a sensor hub with omamobile-sensors' `pickup` gesture |
| `bin/omamobile-longpress-menu` | Long press for the context menu in Chromium-family browsers (Brave, Chromium, Chrome, Vivaldi, Edge, Thorium) and their app windows, which Omarchy's web apps are (class `chrome-<host>__…-Default`, `brave-…`); Electron apps report their own class and are not matched. On Wayland these never open one from touch, so a phone has no "open link in new tab". **Off by default**: Settings > Accessibility creates `~/.local/state/omarchy/toggles/omamobile-longpress-menu`, and the user unit runs only while it exists. It reads the touchscreen without a grab (the user is in the `input` group), and on one finger held still for 0.5 s asks Hyprland where that is in its layout (the monitor's position, scale and transform, so a rotated screen works). It acts only over a Chromium-family window and under no open shell surface, so the shell's own long presses and foot's selection are untouched: the overlays the shell keeps mapped with an input mask (launcher, notifications, dock, bar, back edges, home) count only while they take the keyboard (an open drawer, a reply), and any other top or overlay layer (quick settings, a call, a sheet) always does; keyboard interactivity comes from `hyprctl repl`, which `hyprctl -j layers` leaves out. When the finger lifts (Chromium drops pointer input while a touch is down) it moves the pointer there (`hl.dsp.cursor.move`) and right-clicks through `wlrctl`'s virtual pointer (`packages/wlrctl`, patched so a click reaches the surface under the pointer); without `wlrctl` it does nothing. `OMAMOBILE_LONGPRESS_DEBUG=1` logs each hold and cancel. Runs as the user; no uinput |
| `bin/omamobile-sleepd` | Sleep (s2idle) once the screen has been off behind a secure lock for `OMAMOBILE_SLEEP_AFTER_OFF` s (30), and again 5 s after a dark resume (`OMAMOBILE_SLEEP_NET_GRACE` s, 30, after a Wi-Fi wake); `now` for the power key (`omamobile-keys`), `check` to see what holds it awake. Refuses with the screen on, Stay awake on, an SSH session open, a logind sleep block inhibitor (calls, GNSS) or a RUNNING PipeWire sink. A user unit for every graphical session, **off until `omarchy-toggle omamobile-sleep on`** (device/cheetah/SUSPEND-PLAN.md 6.2) |
| `bin/omamobile-weather` | The current weather for the lock screen's glance (`~/.local/state/omamobile/weather.json`, with the `source` it used) from Open-Meteo, at login and every 30 minutes (`omamobile-weather.timer`, a user unit for every graphical session). Where, in order: the phone's position from GeoClue at city accuracy, at most every 3 h and only while the Location switch is on and GeoClue has an agent for the user (omamobile-gnss's unit, or any other instance of GeoClue's demo agent the user runs; never a prompt); the setting `~/.config/omamobile/weather.json` (`omamobile-weather set "State College, PA" F`, or `{"latitude", "longitude"}`; `"location": "fixed"` puts it before the position); the home screen's today widget's city, or the weather widget's named place. Unit: the setting's, else the locale's. A failure keeps the old reading; a run that starts before the network is back (login, or the catch-up run on resume) tries again with backoff for up to 75 s and then gives up without failing the unit. `omamobile-weather show` says where it would look |
| `bin/omamobile-fp-enroll` | fprintd enrollment helper the fingerprint screen runs (JSON lines) |
| `bin/omamobile-bt-agent` | BlueZ pairing agent and discovery helper the quick-settings Bluetooth panel runs while open. With `--pairable-window SECONDS` (the panel passes it when the adapter wasn't pairable as it opened) it also keeps BlueZ's Pairable off except while the panel asks for it, with BlueZ's `PairableTimeout` set to the window. A device that pairs to the phone (a car's "add phone") is marked Trusted once it has paired, if the owner said yes to its request, since a service is authorized for a Trusted device only: [plugins/README.md](plugins/README.md#omamobilequicksettings) |
| `systemd/user/bt-agent-omamobile.conf` | Omarchy's `bt-agent.service` (`bt-agent -c NoInputNoOutput`, which accepts every pairing) is held off on the phone by a `ConditionPathExists=` on `~/.config/omamobile/bt-agent` (touch it to run the agent anyway); a condition, not a mask, as for `omarchy-fcitx5.service`. `omamobile-setup-user` reloads a user manager that hasn't read the drop-in yet and stops an agent still running from before it |
| `bin/omamobile-portal-access` | The xdg-desktop-portal Access backend (`org.freedesktop.impl.portal.desktop.omamobile`, a D-Bus-activated user unit) that shows the permission sheet and answers the portal |
| `portal/` | `omamobile.portal`, its D-Bus activation file, and `/etc/xdg/xdg-desktop-portal/hyprland-portals.conf`, which picks it for Access and xdg-desktop-portal-gnome for FileChooser only (everything else stays `hyprland;gtk`) |
| `systemd/user/xdg-desktop-portal-gnome-omamobile.conf` | The file chooser's drop-in: xdg-desktop-portal-gnome on plain Wayland (`GDK_BACKEND=wayland`), since with Omarchy's `wayland,x11,*` it serves Settings only |
| `bin/omamobile-widget` | The user's own home-screen widgets: scan and check them, make one from the template, copy an example, remove one, start Omarchy's default agent in a widget's folder |
| `widgets/WIDGETS.md` | The contract for user widgets, for people and coding agents (installed to `/usr/share/omamobile/shell/`) |
| `widgets/template`, `widgets/examples` | The starter **Create a widget with AI** copies, and examples to copy (`widget-template/`, `widget-examples/`) |

## AI Agent shortcut

**AI Agent** in the app drawer opens Omarchy's default agent with
`omarchy-agent --pick`. If no agent is chosen, it opens the existing
**Setup > Default Agent** chooser, which installs the user's selection.
The shortcut does not choose or preinstall an agent. Existing choices are
preserved, and it can be added to a home screen like any other app.
Tapping it focuses the most recently used open agent window, including a
widget-building session, instead of starting another session. To start a
separate task, use Omarchy's normal agent command.
Foot and `xdg-terminal-exec` already ship in Omarchy's base package list,
which normal root images install. The explicit dependencies are a guard
for hand-built or partial installations: both agent launch and installing
a selection need Omarchy's terminal launcher.

## Voice input

Voice works out of the box on a fresh install: no Install > AI > Dictation
step and no download. The root image installs Voxtype (`voxtype-bin` from
[omarchy], in `rootfs/packages.base`) and Whisper's base.en speech model
(`packages/omamobile-voice`, 141 MiB in `/usr/share/omamobile/voice/models`).
The model counts twice in the image: the image also carries its own copy of
the [omamobile] repository (`/var/lib/omamobile/repo`, for offline
reinstalls), where the package archive is another 141 MiB that won't
compress. With voxtype-bin (71 MB installed, its archive is in Omarchy's
repository, not ours) the root image grows by about 370 MB unpacked and
about 325 MB compressed (2.8 GB before).

At the user's first setup `omamobile-setup-user` does what Omarchy's
`omarchy-voxtype-install` does, minus the download: it copies Omarchy's
Voxtype config, links the shipped model into
`~/.local/share/voxtype/models` (the only place Voxtype looks), enables
the packaged `voxtype.service` user daemon (it starts with the graphical
session) and marks Omarchy's "Install Dictation" invitation done. The
config and the link happen once per user, and a config or model the user
already has stays; the enable is retried at each login until it works
(firstboot may run without a user manager). The settings' Fast (tiny.en,
75 MB) and Accurate (small.en) models still download on request; without
tiny.en the live preview uses base.en, with a pass every 2.5 s instead of
1.2 s. Phones installed before this keep their setup: `omamobile-voice` is
an optional dependency, and Omarchy's own install works as before.

To remove dictation completely: Remove > Dictation (Omarchy's
`omarchy-voxtype-remove`) takes out voxtype-bin, the user's Voxtype config
and the model link, and setup leaves it removed; the shipped model stays
until `sudo pacman -R omamobile-voice` frees its 141 MiB. Installing
Dictation again through Omarchy's menu then downloads base.en itself.

Building `omamobile-voice` needs huggingface.co the first time on a build
machine: the model comes from a pinned commit of whisper.cpp's model
repository with a pinned sha256, and makepkg keeps it in its source cache
afterwards.

## File dialogs

Open, save and choose-a-folder requests through the portal (Qt, GTK, Electron and Flatpak apps alike) get Nautilus's libadwaita file chooser from xdg-desktop-portal-gnome, not xdg-desktop-portal-gtk's GTK 3 desktop chooser, whose Places sidebar took half of the 480 px width. Nautilus's chooser folds its sidebar away at phone width and has touch-sized rows; `hypr/phone.lua` tiles it, even when it has a parent window, so it fills the screen between the bar and the on-screen keyboard. Only FileChooser goes to the gnome backend: its other interfaces need gnome-shell. It runs without gnome-shell (its Mutter service channel is missing, so it falls back to a plain Wayland connection). xdg-desktop-portal-gtk stays as the fallback and for its other interfaces. Omarchy's Secret-portal migration writes the user's own `~/.config/xdg-desktop-portal/hyprland-portals.conf`, whose `default=hyprland;gtk` would hide these picks, so `omamobile-setup-user` adds the phone's lines that file doesn't name yet at each login (a line the user set stays, blanks around its `=` or not). A symlinked or read-only file, or one whose last group isn't `[preferred]`, is left alone with a line in the login's output. GTK apps that would draw their own chooser in-process are sent to the portal too (`GTK_USE_PORTAL=1` for GTK 3, `GDK_DEBUG=portals` for GTK 4, in `environment.d/20-omamobile-osk.conf`); Qt Widgets apps keep Omarchy's `QT_QPA_PLATFORMTHEME=gtk3` for now.

## Windows on a phone screen

`hypr/phone.lua` maximizes every app between the bar and the dock, with no gaps, no border and full opacity (Omarchy's 0.96-0.985 let the home widgets show through). When the maximized window closes, the next one takes the screen (`misc:exit_window_retains_fullscreen`). Going home and switching apps are workspace switches (one app per screen), and Omarchy turns the workspace animation off, as a desktop wants; on the phone they fade over 200 ms instead of cutting (`hl.animation({ leaf = "workspaces", enabled = false })` after the line that loads `phone.lua` gets the cut back). Modal dialogs float centred at their own size, never bigger than the screen; picture-in-picture is 16:9 in the top-right corner, 62.5% of the screen's shorter side wide (300x169 on the 7 Pro). `omamobile-setup-user` loads `hypr/display-scale.lua` at the top of the user's `monitors.lua` (once, while the monitor scale is still a default): every screen's scale comes from its pixels and the millimetres DRM reports, so a phone's panel gets the Pixel 7 Pro's 170.7 logical px per inch (3 on the 7 Pro, 2.4 on the 9a, 8/3 on the 8 Pro) and an external screen 110 px per inch, each snapped to a scale Hyprland takes; the panel's goes through Omarchy's `omarchy_monitor_scale` (3 until Hyprland has read the panel) and `GDK_SCALE` follows it rounded up, and a number there or a rule for one output further down still wins. The Galaxy Tab A7 Lite keeps its seeded 1.25 with `GDK_SCALE` 1. It also gives foot 6 px padding, a scrollback multiplier of 3 and a 300 ms long press, and adds Chromium's Wayland input-method flags, each once and only over Omarchy's own values.

## The same size on every phone

The shell was laid out on the Pixel 7 Pro: 1440x3120 at 512 px/in, scale 3, 480x1040 logical px. `hypr/display-scale.lua` gives every phone's panel that density, 170.7 logical px per inch, from the mode and the millimetres DRM reports (`hyprctl monitors -j` shows them as `physicalWidth` and `physicalHeight`), snapped to the nearest scale that divides the mode into whole logical pixels in 120ths, which is all Hyprland takes:

| Phone | Panel | px/in | Scale | Logical | UI size against the 7 Pro |
| --- | --- | --- | --- | --- | --- |
| Pixel 7 Pro (`cheetah`) | 1440x3120, 71x155 mm | 512 | 3 | 480x1040 | 100% |
| Pixel 9a (`tegu`) | 1080x2424, 64x145 mm | 425 | 2.4 | 450x1010 | 96% |
| Pixel 8 Pro (`husky`) | 1344x2992, 70x155 mm | 489 | 8/3 | 504x1122 | 93% |

At one scale of 3 for every phone the 9a's UI was 21% larger than the 7 Pro's, and the 8 Pro's 2992 px don't divide by 3 (Hyprland moved it to 3.2, with a warning). A phone that isn't listed gets its scale the same way, from what its panel reports; a panel that reports no size, or simpledrm's 96 dpi guess (285x635 mm on a 1080x2400 panel), keeps 3. An external screen gets 110 px/in (a 27-inch 4K is 1.5, 1440p 1), and one of unknown size (a headless output) 1. `omamobile-display-scale` shows the numbers for every output, or for a panel given as `W H MMW MMH`.

It all comes from the config, so a reload keeps it: `monitors.lua` loads the module, Omarchy's rule for every output takes the panel's scale through `omarchy_monitor_scale`, and every other output gets a rule of its own. A rule a user copies from Omarchy's line (a 60 Hz mode, say) keeps the panel's scale as long as it keeps `scale = omarchy_monitor_scale`; a number in `omarchy_monitor_scale`, or a rule with a number for one output further down (Omarchy's display scaling writes one), wins. Nothing changes an output's mode: the module makes no rule for the panel, its rule for any other output keeps the mode that output already has, a user's rule replaces it whole, and the setup changes only the two `local` lines of `monitors.lua`. Hyprland reads the config before it has any outputs, so on a cold start the panel comes up at 3 and, where its own scale differs (the 9a, the 8 Pro), Hyprland reloads its config once, before the shell has drawn. An output plugged in later does the same. A panel whose scale a later rule already set (Omarchy's display scaling) is left alone: that reload would change nothing.

The cost of a fractional scale (2.4, 8/3; the 7 Pro's 3 is whole). Clients that speak `wp-fractional-scale-v1` draw at the exact size: Qt 6 (the shell itself), GTK 4, foot, Chromium and Electron, Firefox. The others get a buffer scale of 3, the scale rounded up, and Hyprland scales their buffer down to the panel: their text is a little softer, and they draw more pixels than the panel has (1350x3030 for the 9a's 1080x2424, 1.56 times; 1512x3366 for the 8 Pro's 1344x2992, 1.27 times), which costs some GPU time and battery while they redraw. GTK 3 apps are among them, and so is squeekboard, the on-screen keyboard. X11 apps under XWayland are drawn unscaled with `GDK_SCALE` 3 (the panel's scale rounded up), so on the 9a they come out 25% larger than the rest, and on the 8 Pro 12.5%, rather than smaller.

The package contract follows omarchy-mac's: `./install DESTDIR` stages files and enables nothing, `test/all` runs the package's own tests, and `version` holds the version.

Develop on a desktop with `phone/dev/run-desktop` from the repo root.

### Chromium, Grok Bot and 1Password sizing

`omamobile-browser-setup`, called by user setup and again by the phone bar at
shell start, fits Chromium and Grok Bot to the same
578 px layout from the internal output's short logical side. It keeps the
reference phone's 0.83 cap: 480 px gives 0.83, 450 px gives 0.77, 405 px gives
0.70 and 360 px gives 0.62. When 1Password is installed, the same helper fits its Electron main
window (hardcoded 640 px minimum width) to at least 640 px (0.75 at 480 px,
0.70 at 450 px, 0.63 at 405 px, 0.56 at 360 px, capped at 1; at 360 px the 0.56 factor yields
small text) by writing a once-only user `.desktop` override and a
`app-com.onepassword.OnePassword@autostart.service` systemd user drop-in
(1Password rewrites `~/.config/autostart/` on every start without a scale flag,
and its single-instance lock would otherwise keep an unscaled background
instance alive). The user `.desktop` copy shadows the package's file across
updates; delete `~/.local/share/applications/1password.desktop` and the
`omamobile-browser-fit-1password` marker to regenerate a fresh copy.
`hypr/phone.lua` routes Omarchy's `SUPER + SHIFT + SLASH` hotkey through
`omamobile-launch app 1password` when 1Password is installed and the user
hasn't bound that key.

Geometry comes from Hyprland when available, or an internal DRM
mode plus the numeric scale in `hypr/monitors.lua` before the compositor runs.
A line that calls `omamobile_display.monitor_scale(...)` is a computed scale:
the helper does not treat the fallback argument as the live width, and waits
for Hyprland. DSI, eDP and simpledrm's Unknown outputs are supported; external outputs are
ignored. Missing geometry defers only the scale factor. Chromium's user agent,
input-method and no-first-run defaults are written independently. The shell
retry obtains live geometry for an auto or computed Lua scale; helper failure
does not stop the remaining user setup.

Defaults run once, tracked by `omamobile-browser-fit-chromium`,
`omamobile-browser-fit-grok-bot` and `omamobile-browser-fit-1password` in Omarchy's done directory, with
`omamobile-browser-defaults-chromium` preserving removals while scale is
deferred. Old Chromium
per-feature markers also count: deleting a mobile UA, input-method flag or
scale after its original setup remains a user choice. Only the exact generated,
unquoted 0.83 scale line migrates once; custom values and quoted overrides
stay. Chromium's version is read only immediately before writing a missing UA.
No browser profile or site zoom changes. Chrome defaults are deferred until
its quote-aware launcher is released separately in omarchy-pkgs.

## Device settings

After the shared rules, `hypr/phone.lua` loads `/usr/share/omamobile/hypr/device.lua` if a device package installs one, for settings only that phone needs (an inner and an outer panel, its own input devices). Every session that loads `phone.lua` (setup-user adds it to `looknfeel.lua`) gets it, new and existing users alike. It runs under `pcall`: a syntax or runtime error in the device file is logged and the shared rules stay in force. With no device file nothing changes, so every phone today is unaffected.
