# SPDX-License-Identifier: MIT
"""Rehearse the actual 4.5 package without executing its hooks or scripts."""
import glob
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def actual(t, ex, version, make_root, run, ok, read, series, package, parse_qml):
    root, _ = make_root('real45', os.path.join(ex, '.MTREE'))
    for folder in ('patches', 'legacy-4.0.6'):
        shutil.copytree(
            os.path.join(package, folder),
            os.path.join(root, 'usr/share/omamobile/omarchy', folder),
        )

    policy_fixture = Path(root) / 'home/fixture/.config/omarchy/plugins/custom-lock/Policy.qml'
    policy_fixture.parent.mkdir(parents=True)
    sentinel = 'synthetic external policy fixture\n'
    policy_fixture.write_text(sentinel)
    auth = 'usr/share/omarchy/shell/services/AuthServiceStore.js'
    auth_before = read(root, auth)

    rc, output = run(root, 'apply')
    ok(rc == 0, 'real4.5: version-selected runtime series applies to signed aarch64 package')
    if rc:
        print(output)
        return

    pam = subprocess.run(
        [sys.executable, os.path.join(package, 'test', 'mobile-pam-preserve.py'),
         os.path.join(root, 'usr/bin/omarchy-apply-lock')],
        capture_output=True, text=True,
    )
    ok(pam.returncode == 0, 'real4.5: actual PAM preservation guard passes isolated behavioral tests')
    if pam.returncode:
        print(pam.stdout + pam.stderr)

    status_path = Path(root) / 'var/lib/omamobile/omarchy-patches/status.json'
    status = json.loads(status_path.read_text())
    count = len(glob.glob(os.path.join(series, '*.patch')))
    ok(len(status['applied']) == count and not status['upstream'],
       'real4.5: every shipped runtime patch applied')
    ok(status['series'].endswith('/patches'), 'real4.5: selects the 4.5 family')
    ok(policy_fixture.read_text() == sentinel, 'real4.5: external policy fixture untouched')
    ok('omamobile-update' in read(root, 'usr/bin/omarchy-update'),
       'real4.5: packaged absolute bin symlink routes updater handoff correctly')

    notifications = 'usr/share/omarchy/shell/plugins/notifications/'
    ok('inlineReplySupported: true' in read(root, notifications + 'Service.qml'),
       'real4.5: live-only reply capability present')
    toast = read(root, notifications + 'Toast.qml')
    ok('card.replyOpen' in toast and 'PointerDevice.TouchScreen' in toast,
       'real4.5: scene toast touch/reply controls present')
    ok(os.path.isfile(os.path.join(root, notifications + 'components/NotificationCard.qml'))
       and os.path.isfile(os.path.join(root, notifications + 'NotificationLogic.js')),
       'real4.5: lock-glance presentation imports remain compatible')

    lock = 'usr/share/omarchy/shell/plugins/lock/'
    ok('notifications/quiet.json' in read(root, lock + 'LockGlance.qml'),
       'real4.5: DND follows the keyed quiet store')
    ok('Preserving existing mobile lock PAM' in read(root, 'usr/bin/omarchy-apply-lock'),
       'real4.5: setup preserves existing mobile PAM and recovery hooks')
    ok('OverlayWindow {' in read(root, 'usr/share/omarchy/shell/plugins/menu/Menu.qml')
       and 'contentReady' in read(root, 'usr/share/omarchy/shell/Ui/OverlayWindow.qml'),
       'real4.5: first-frame bridge replaced by upstream geometry/scale guard')
    parse_qml(root, series)

    rc, _ = run(root, 'verify')
    ok(rc == 0, 'real4.5: verify patched package state')
    rc, output = run(root, 'apply')
    ok(rc == 0 and 'already applied' in output, 'real4.5: apply is idempotent')

    env = dict(os.environ)
    env['OMARCHY_SHELL_DIR'] = os.path.join(root, 'usr/share/omarchy/shell')
    node = shutil.which('node')
    node_tests = [
        ('upstream45/notifications/logic.cjs', [], 'actual notification functions'),
        ('notification-store45.cjs', [env['OMARCHY_SHELL_DIR']], 'keyed store and lock-glance compatibility'),
    ]
    for script, arguments, label in node_tests:
        if not node:
            print(f'ok - real4.5: {label} # SKIP no node')
            continue
        result = subprocess.run(
            [node, os.path.join(package, 'test', script), *arguments],
            env=env, capture_output=True, text=True,
        )
        ok(result.returncode == 0, f'real4.5: {label}')
        if result.returncode:
            print(result.stdout + result.stderr)

    view = read(root, lock + 'LockView.qml')
    ok('function darkTapWakes()' in view
       and 'if (root.displayDark && !root.darkTapWakes()) return' in view
       and 'if (lock.darkTapWakes()) {' in read(root, lock + 'LockGlance.qml'),
       'real4.5: a dark touch-only lock leaves the double tap to omamobile-doubletap (0029)')
    # The lock sets these three in Service.qml; its lock surface's view only
    # hears of a wake or a dark screen if they are passed in.
    lock_wiring = read(root, lock + 'Service.qml')
    ok('wakeSerial: root.wakeSerial' in lock_wiring
       and 'blankSerial: root.blankSerial' in lock_wiring
       and 'displayDark: root.displayDark' in lock_wiring,
       'real4.5: the lock passes its wake, blank and dark state to the lock view (0023)')
    glance = read(root, lock + 'LockGlance.qml')
    ok('objectName: "lockGlanceClock"' in glance
       and 'enabled: !glance.lock || !glance.lock.displayDark' in glance,
       'real4.5: the glance\'s clock is off while dark and on at a wake (0038)')
    # PIN first (0040): the gate inside startFingerprint, the PIN sent only
    # after the lock's own PAM succeeded, never logged nor on a command line.
    start = lock_wiring.split('function startFingerprint() {', 1)[-1].split('\n  }\n', 1)[0]
    completed = lock_wiring.split('id: passwordPam', 1)[-1].split('id: fingerprintPam', 1)[0]
    ok('if (fingerprintHeldBack) {\n      fingerprintRetryTimer.stop()\n      return' in start
       and start.find('fingerprintHeldBack') < start.find('fingerprintPam.start()')
       and 'if (!fingerprintPaused && !fingerprintHeldBack) fingerprintRetryTimer.restart()' in lock_wiring
       and 'if (fingerprintHeldBack) return' in lock_wiring.split('function settleFingerprintAttempt(', 1)[-1].split('var now', 1)[0],
       'real4.5: fingerprint is held back inside startFingerprint, no retry while held (0040)')
    ok('if (result === PamResult.Success) {\n        root.passStrongAuth(pin)\n        root.beginUnlock(false)' in completed
       and 'var pin = root.pendingPassword' in completed
       and not any('logEvent' in l and ('pin' in l.lower() and 'pinVisible' not in l) for l in lock_wiring.splitlines())
       and 'path: "/run/omamobile-lock/strongauth.sock"' in lock_wiring
       and '"_", root.strongAuthCheck, root.userName]' in lock_wiring and '"VERIFY " + pin' in lock_wiring,
       'real4.5: the PIN goes to the strong-auth socket only after the lock\'s PAM passed, never logged (0040)')
    # It fails closed (0040): the lock's own check command, run with the
    # paths moved into a scratch tree. No check, or a fingerprint PAM file
    # without it (omarchy-apply-lock rewrote it), holds fingerprint back;
    # only the check's 0 lets it in, run as pam_exec runs it (PAM_USER).
    passing = lock_wiring.split('function passStrongAuth(pin) {', 1)[-1].split('\n  }\n', 1)[0]
    ok(passing.startswith('\n    if (!pin) return\n') and 'fingerprintConfigured' not in passing
       and 'fingerprintHeldBack' not in passing,
       'real4.5: every PIN unlock refreshes the marker, held or not (0040)')
    ok('setFingerprintHeldBack(fingerprintLockoutLatched || exitCode !== 0)' in lock_wiring
       and 'pin = ""' in lock_wiring.split('function passStrongAuth(pin) {', 1)[-1].split('\n  }\n', 1)[0],
       'real4.5: only a passing check releases fingerprint, and the PIN is dropped once sent (0040)')
    import tempfile
    cmd = lock_wiring.split('id: strongAuthCheckProc', 1)[1].split('command: ["env", "-i", "PATH=/usr/bin", "bash", "-p", "-c", "', 1)[1].split('", "_", ', 1)[0]
    cmd = cmd.replace('\\"', '"').replace('\\\\', '\\')
    with tempfile.TemporaryDirectory() as d:
        pamf = os.path.join(d, 'omarchy-lock-fingerprint')
        cmd_t = cmd.replace('/etc/pam.d/omarchy-lock-fingerprint', pamf)
        fake = os.path.join(d, 'check')
        line = 'auth       requisite                   pam_exec.so quiet /usr/lib/omamobile-lock/strong-auth-check\n'

        def rc(pam_text, script):
            if os.path.exists(fake):
                os.unlink(fake)
            if script is not None:
                with open(fake, 'w') as f:
                    f.write(script)
                os.chmod(fake, 0o755)
            with open(pamf, 'w') as f:
                f.write(pam_text)
            # as the lock runs it, with a BASH_ENV that would say yes
            evil = os.path.join(d, 'evil')
            with open(evil, 'w') as f:
                f.write('exit 0\n')
            return subprocess.run(['env', '-i', 'PATH=/usr/bin', 'bash', '-p', '-c', cmd_t, '_', fake, 'tester'],
                                  capture_output=True, text=True, env=dict(os.environ, BASH_ENV=evil)).returncode
        ok_script = '#!/bin/bash\n[[ $PAM_USER == tester ]] && exit 0 || exit 7\n'
        got = (rc(line + 'auth required pam_fprintd.so\n', None),
               rc('auth required pam_fprintd.so\n', ok_script),
               rc('# ' + line + 'auth required pam_fprintd.so\n', ok_script),
               rc('-' + line + 'auth required pam_fprintd.so\n', ok_script),
               rc(line + 'auth required pam_fprintd.so\n', ok_script),
               rc(line + 'auth required pam_fprintd.so\n', '#!/bin/bash\nexit 1\n'))
        # bash -p by itself ignores BASH_ENV too
        if os.path.exists(fake):
            os.unlink(fake)
        p_only = subprocess.run(['bash', '-p', '-c', cmd_t, '_', fake, 'tester'], capture_output=True, text=True,
                                env=dict(os.environ, BASH_ENV=os.path.join(d, 'evil'))).returncode
        got = got + (p_only,)
    ok(got == (4, 5, 5, 0, 0, 1, 4),
       'real4.5: the lock\'s check fails closed without the check or its PAM line, passes PAM_USER (0040: %s)' % (got,))
    # The unlock animation (0041): a 400 ms cap, a lock request cancels it,
    # no input while it plays, nothing drawn outside the lock surface.
    cap = lock_wiring.split('id: unlockCapTimer', 1)[-1].split('}', 1)[0]
    ok('interval: 400' in cap and 'root.finishUnlock()' in cap
       and 'if (root.unlocking) root.cancelUnlock()' in lock_wiring.split('function lock(): string {', 1)[-1].split('}', 1)[0]
       and 'inputEnabled: root.lockRequested && !root.unlocking' in lock_wiring
       and 'root.beginUnlock(false)' in lock_wiring and 'beginUnlock(true)' in lock_wiring
       and lock_wiring.count('PanelWindow {') == 1,
       'real4.5: the unlock animation is capped at 400 ms, cancelled by a lock request, on the lock surface (0041)')
    # Ids declared inside the lock surface's component (lockView, ...) are
    # out of scope for the Service's own functions: a reference from outside
    # is a ReferenceError at the first lock, and the phone never locks.
    import re
    start = lock_wiring.find('WlSessionLockSurface {')
    depth, end = 0, -1
    for k in range(start, len(lock_wiring)):
        if lock_wiring[k] == '{':
            depth += 1
        elif lock_wiring[k] == '}':
            depth -= 1
            if depth == 0:
                end = k
                break
    inner = lock_wiring[start:end] if start >= 0 and end > 0 else ''
    outer = lock_wiring[:start] + lock_wiring[end:]
    leaks = [i for i in re.findall(r'\bid: (\w+)', inner) if re.search(r'\b%s\.' % i, outer)]
    ok(inner and 'id: lockView' in inner and not leaks,
       'real4.5: nothing outside the lock surface reaches an id declared inside it (0041: %s)' % leaks)
    cancel = lock_wiring.split('function cancelUnlock() {', 1)[-1].split('\n  }\n', 1)[0]
    begin = lock_wiring.split('function beginUnlock(fromFingerprint) {', 1)[-1].split('\n  }\n', 1)[0]
    ok('fingerprintAuthenticating = false' in cancel and 'fingerprintReachTimer.stop()' in cancel
       and 'armFingerprintRetry(' in cancel and 'if (displayDark ||' in begin
       and 'unlockSerial: root.unlockSerial' in lock_wiring and 'unlockRequest: root.unlockPlaying' in lock_wiring,
       'real4.5: a cancelled unlock lets the next attempt start, a dark display unlocks at once, the view is driven by binding (0041)')
    about = read(root, 'usr/bin/omarchy-launch-about')
    ok('layout_room()' in about and 'about_fastfetch "${logo_args[@]}"' in about
       and 'about_fastfetch "${measure_args[@]}" --pipe false' in about,
       'real4.5: About picks its layout by terminal size, and the sheen measures what was drawn (0030)')
    # Refuse externally changed package files instead of overwriting them.
    lock_service = Path(root) / (lock + 'Service.qml')
    patched = lock_service.read_text()
    lock_service.write_text(patched + '\n// synthetic external edit\n')
    rc, _ = run(root, 'apply')
    ok(rc != 0 and lock_service.read_text().endswith('// synthetic external edit\n'),
       'real4.5: external lock edits cause refusal and remain unchanged')
    lock_service.write_text(patched)
    rc, _ = run(root, 'restore')
    ok(rc == 0, 'real4.5: restore original packaged files')
    ok(read(root, auth) == auth_before and policy_fixture.read_text() == sentinel,
       'real4.5: restore leaves authentication store and external fixture unchanged')

    # An unsupported future version must not borrow either family's contexts.
    future_root, database = make_root('real-unknown', os.path.join(ex, '.MTREE'))
    description = Path(database) / 'desc'
    description.write_text(description.read_text().replace(version, '4.6.0-1'))
    rc, output = run(future_root, 'apply')
    ok(rc != 0 and 'no qualified mobile patch series' in output,
       'unknown Omarchy family refuses before patch writes')
