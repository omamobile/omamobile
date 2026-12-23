#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check descriptor packing, legacy handover and fail-closed development modes."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

repo = Path(__file__).resolve().parent.parent
source = (repo / 'initramfs/init').read_text()


def function(name):
    return name + '() {' + source.split(name + '() {', 1)[1].split('\n}\n', 1)[0] + '\n}\n'


with tempfile.TemporaryDirectory() as tmp:
    p = Path(tmp)
    fixture = p / 'repo'
    (fixture / 'bin').mkdir(parents=True)
    (fixture / 'device/six').mkdir(parents=True)
    shutil.copy2(repo / 'bin/omamobile', fixture / 'bin/omamobile')
    (fixture / 'omamobile.conf').write_text('DEVICE="${DEVICE:-six}"\nSRC_DIR=/nonexistent\n')
    descriptor = (repo / 'device/bluejay/device.conf').read_text().replace('CODENAME=bluejay', 'CODENAME=six')
    conf = fixture / 'device/six/device.conf'

    def pack(extra, name, valid=True):
        conf.write_text(descriptor + '\n' + extra)
        out = p / name
        result = subprocess.run([str(fixture / 'bin/omamobile'), 'initramfs-config', str(out)],
                                env={**os.environ, 'DEVICE': 'six'}, capture_output=True, text=True)
        assert (result.returncode == 0) == valid, result.stderr
        if not valid:
            assert not out.exists(), name
        return out

    names = ('omamobile-root-label', 'omamobile-root-mode', 'omamobile-usb-recovery')
    default = pack('', 'default')
    assert not any((default / n).exists() for n in names)
    for mode in ('persistent-development', 'ram-rescue'):
        out = pack('INITRAMFS_ROOT_LABEL=omamobile-root\nINITRAMFS_ROOT_MODE=' + mode +
                   '\nINITRAMFS_USB_RECOVERY=no\n', mode)
        assert [(out / n).read_text().strip() for n in names] == ['omamobile-root', mode, 'no']
    for i, bad in enumerate(('INITRAMFS_ROOT_LABEL=wrong\n', 'INITRAMFS_ROOT_LABEL=""\n',
                             'INITRAMFS_ROOT_MODE=unknown\n', 'INITRAMFS_ROOT_MODE=ram-rescue\n',
                             'INITRAMFS_USB_RECOVERY=maybe\n')):
        pack(bad, 'bad-' + str(i), False)
    print('ok - default packing is unchanged; explicit policies validated before output')

    (fixture / 'initramfs').mkdir()
    (fixture / 'initramfs/init').write_text('#!/bin/sh\n')
    for i, (extra, message) in enumerate((
        ('INITRAMFS_ROOT_LABEL=omamobile-root\nINITRAMFS_ROOT_MODE=persistent-development\n', 'INITRAMFS_ROOT_MODE'),
        ('INITRAMFS_ROOT_LABEL=omamobile-root\nINITRAMFS_ROOT_MODE=ram-rescue\n', 'INITRAMFS_ROOT_MODE'),
        ('INITRAMFS_USB_RECOVERY=no\n', 'INITRAMFS_USB_RECOVERY=no'),
    )):
        conf.write_text(descriptor + '\n' + extra)
        output = p / ('release-' + str(i))
        result = subprocess.run([str(fixture / 'bin/omamobile'), 'initramfs', '--release'],
                                env={**os.environ, 'DEVICE': 'six', 'KERNEL_OUT': str(output), 'WORK': str(p / 'work')},
                                capture_output=True, text=True)
        assert result.returncode != 0 and message in result.stderr and 'not --release' in result.stderr, result
        assert not output.exists() and not (p / 'work').exists()
    print('ok - development root mode and disabled USB recovery refuse release builds before downloads')

    nfsfile = p / 'nfsroot'
    dispatch = source.rsplit('# A requested NFS root must not silently fall through', 1)[1].split('\nfi', 1)[0].split('\n', 1)[1] + '\nfi\n'
    assert len(dispatch.splitlines()) == 6 and dispatch.count('boot_nfs') == 1 and dispatch.count('boot_root') == 1
    assert all(word not in dispatch for word in ('/sys/', 'mount', 'kill', 'blockdev', 'devmem'))
    for requested in (False, True):
        nfsfile.write_text('host:/export\n' if requested else '')
        spies = 'say() { :; }; boot_nfs() { echo nfs; return 1; }; boot_root() { echo userdata; return 1; }\n'
        result = subprocess.run(['/bin/sh', '-c', spies + dispatch.replace('/etc/omamobile-nfsroot', str(nfsfile))], capture_output=True, text=True)
        assert result.stdout.strip() == ('nfs' if requested else 'userdata'), result
    print('ok - requested NFS failure never falls through to userdata policy')

    modefile = p / 'mode'
    for value, calls_arch in ((None, True), ('persistent-development', True),
                              ('ram-rescue', False), ('unknown', False), ('', False)):
        if value is None:
            modefile.unlink(missing_ok=True)
        else:
            modefile.write_text(value + '\n')
        script = 'say() { :; }; boot_arch() { echo handover; return 1; }\n'
        script += function('boot_root').replace('/etc/omamobile-root-mode', str(modefile))
        result = subprocess.run(['/bin/sh', '-c', script + 'boot_root'], capture_output=True, text=True)
        assert result.returncode == 1
        assert ('handover' in result.stdout) == calls_arch, (value, result)
    print('ok - absent mode preserves boot; rescue and malformed modes cannot hand over')

    block = p / 'block/sda/sda27'
    block.mkdir(parents=True)
    (block / 'uevent').write_text('PARTNAME=userdata\n')
    (block / 'ro').write_text('0\n')
    (p / 'cmdline').write_text('console=null\n')
    script = function('boot_arch').replace('/sys/block', str(p / 'block'))
    script = script.replace('/proc/cmdline', str(p / 'cmdline'))
    script = script.replace('/etc/omamobile-root-label', str(p / 'absent-label'))
    script = script.replace('/etc/omamobile-root-mode', str(p / 'absent-mode'))
    # A legacy unlabelled root retains repair/growth/mount ordering, even if
    # repair returns 4. Tightening that policy requires the descriptor opt-in.
    spies = '''
say() { :; }
dumpe2fs() { echo UNEXPECTED_HEADER; return 1; }
mkdir() { :; }
e2fsck() { echo fsck >> "$LOG"; return 4; }
grow_root() { echo grow >> "$LOG"; }
mount() { echo mount >> "$LOG"; return 1; }
'''
    log = p / 'calls'
    result = subprocess.run(['/bin/sh', '-c', spies + script + 'boot_arch'],
                            env={**os.environ, 'LOG': str(log)}, capture_output=True, text=True)
    assert result.returncode == 1 and not result.stdout
    assert log.read_text().splitlines() == ['fsck', 'grow', 'mount']
    print('ok - unlabelled legacy roots retain their existing handover path')

# --- grow_root robustness: e2fsck status 0/1/2+, retry, resize failure/success
grow_source = function('grow_root')
for case, fsck_seq, resize_seq, want_rc, want_resize, want_text in (
    ('clean-0', '0', '0', 0, 1, 'arch: root file system grown'),
    ('corrected-1', '1', '0', 0, 1, 'arch: root file system grown'),
    ('status-2-retry-ok', '2 0', '0', 0, 1, 'retrying e2fsck -f -y'),
    ('status-4-unresolvable', '4 4', '0', 1, 0, 'e2fsck failed (status 4)'),
    ('resize-fail-retry-ok', '0 0', '1 0', 0, 2, 'forcing e2fsck -f -y and retrying once'),
    ('resize-always-fail', '0 0', '1 1', 1, 2, 'resize2fs failed; staying in the initramfs'),
):
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp); (p / 'run').mkdir()
        (p / 'cmdline').write_text('console=null\n')
        (p / 'sequence').write_text(f'{fsck_seq}\n{resize_seq}\n')
        script = grow_source.replace('/proc/cmdline', str(p / 'cmdline')).replace('/run/', str(p / 'run') + '/')
        spies = r'''
say() { echo "say $*" >> "$LOG"; }
sync() { echo "sync $*" >> "$LOG"; }
dumpe2fs() {
  echo "Filesystem volume name: omamobile-root"
  echo "Block count: 16384"
  echo "Block size: 4096"
}
blockdev() { echo 268435456; }
e2fsck() {
  echo "e2fsck $*" >> "$LOG"
  n=$(cat "$STATE/e2fsck.count" 2>/dev/null || echo 0); n=$((n + 1)); echo "$n" > "$STATE/e2fsck.count"
  seq=$(sed -n 1p "$STATE/sequence"); v=$(printf '%s\n' $seq | sed -n "${n}p"); [ -n "$v" ] || v=$(printf '%s\n' $seq | tail -n 1)
  return "$v"
}
resize2fs() {
  echo "resize2fs $*" >> "$LOG"
  n=$(cat "$STATE/resize.count" 2>/dev/null || echo 0); n=$((n + 1)); echo "$n" > "$STATE/resize.count"
  seq=$(sed -n 2p "$STATE/sequence"); v=$(printf '%s\n' $seq | sed -n "${n}p"); [ -n "$v" ] || v=$(printf '%s\n' $seq | tail -n 1)
  if [ "$v" != 0 ]; then echo "resize2fs: Please run 'e2fsck -f /dev/sdc96' first." >&2; fi
  return "$v"
}
'''
        log = p / 'calls'
        f = p / 'run.sh'; f.write_text(spies + script + 'grow_root /dev/sdc96\n')
        result = subprocess.run(['/bin/sh', str(f)], env={**os.environ, 'LOG': str(log), 'STATE': str(p), 'STATE_DIR': tmp}, capture_output=True, text=True, timeout=5)
        calls = log.read_text().splitlines()
        assert result.returncode == want_rc, (case, result.returncode, calls)
        assert sum(1 for c in calls if c.startswith('resize2fs ')) == want_resize, (case, calls)
        assert want_text in "\n".join(calls), (case, result.stdout, calls)
        if case in ('clean-0', 'corrected-1'):
            assert sum(1 for c in calls if c.startswith('e2fsck ')) == 1 and any(c.startswith('e2fsck -f -p ') for c in calls), (case, calls)
        if case == 'status-2-retry-ok':
            assert any(c.startswith('e2fsck -f -p ') for c in calls) and any(c.startswith('e2fsck -f -y ') for c in calls), calls
        if case == 'status-4-unresolvable':
            assert sum(1 for c in calls if c.startswith('e2fsck ')) == 2, calls
            assert not any(c.startswith('resize2fs ') for c in calls), calls
        if case == 'resize-fail-retry-ok':
            assert calls.count('sync ') + calls.count('sync') >= 2, calls
        assert not (p / 'run' / 'omamobile-resizing').exists(), (case, 'resize marker left behind')
        # The fsck log is kept for diagnosis and flushed to kmsg on failure.
        if want_rc:
            assert (p / 'run' / 'e2fsck.log').exists() or (p / 'run' / 'resize2fs.log').exists(), case
        print('ok - grow_root', case)

# boot_arch must hold the handover when grow_root fails and mount with safer
# options (noatime,errors=remount-ro) on success.
for case, grow_rc, mount_expect in (('grow-failure-holds', 1, False), ('grow-success-mounts-safer', 0, True)):
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp); (p / 'block/sda/sda96').mkdir(parents=True)
        (p / 'block/sda/sda96/uevent').write_text('PARTNAME=userdata\n')
        (p / 'block/sda/sda96/ro').write_text('0\n')
        (p / 'cmdline').write_text('console=null\n')
        (p / 'policy').write_text('omamobile-root\n')
        script = function('boot_arch').replace('/sys/block', str(p / 'block')).replace('/proc/cmdline', str(p / 'cmdline'))
        script = script.replace('/etc/omamobile-root-label', str(p / 'policy')).replace('/etc/omamobile-root-mode', str(p / 'absent-mode'))
        script = script.replace('/newroot', str(p / 'newroot'))
        spies = f'''
say() {{ echo "say $*" >> "$LOG"; }}
dumpe2fs() {{ echo "Filesystem volume name:   omamobile-root"; }}
e2fsck() {{ echo "fsck $*" >> "$LOG"; return 0; }}
grow_root() {{ echo "grow $*" >> "$LOG"; return {grow_rc}; }}
mkdir() {{ :; }}
mount() {{ echo "mount $*" >> "$LOG"; return 1; }}
umount() {{ echo "umount $*" >> "$LOG"; }}
ufs_ro_pass() {{ :; }}
ufs_unguarded() {{ :; }}
'''
        log = p / 'calls'
        f = p / 'run.sh'; f.write_text(spies + script + 'boot_arch\n')
        result = subprocess.run(['/bin/sh', str(f)], env={**os.environ, 'LOG': str(log)}, capture_output=True, text=True, timeout=5)
        lines = log.read_text().splitlines()
        assert result.returncode == 1, (case, result.returncode)
        if mount_expect:
            mline = [x for x in lines if x.startswith('mount ')]
            assert len(mline) == 1 and '-o rw,noatime,errors=remount-ro' in mline[0], (case, lines)
        else:
            assert not any(x.startswith('mount ') for x in lines), (case, lines)
            assert any('root check/grow failed (status 1)' in x for x in lines), (case, lines)
        print('ok - boot_arch', case)
