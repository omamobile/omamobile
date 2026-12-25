#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check descriptor packing, legacy handover and fail-closed development modes."""
import os
from pathlib import Path
import re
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

    (p / 'cmdline').write_text('console=null\n')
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

    # boot_arch takes userdata from LUN 0, found by its SCSI address
    # (ufs_lun_name) on the UFS host, whatever name the kernel gave the disk.
    # The UFS host is the one SCSI host whose proc_name is ufshcd (ufs_host).
    def scsi_host(root, host, driver='ufshcd'):
        h = root / 'sys/class/scsi_host' / ('host%d' % host)
        h.mkdir(parents=True, exist_ok=True)
        (h / 'proc_name').write_text(driver + '\n')

    def disk(root, name, lun, parts, host=0, driver='ufshcd'):
        scsi_host(root, host, driver)
        d = root / 'sys/block' / name
        d.mkdir(parents=True)
        (d / 'device').symlink_to('../../../%d:0:0:%d' % (host, lun))
        for n, part in parts:
            s = d / ('%s%d' % (name, n))
            s.mkdir()
            (s / 'uevent').write_text('PARTNAME=%s\n' % part)
            (s / 'ro').write_text('0\n')

    def run_arch(root):
        script = function('ufs_host') + function('ufs_lun_name') + function('boot_arch')
        script = script.replace('/sys/block/', str(root / 'sys/block') + '/')
        script = script.replace('/sys/class/', str(root / 'sys/class') + '/')
        assert not re.search(r'(?<![\w./-])/sys/', script), 'boot_arch would read the host\'s own sysfs'
        script = script.replace('/proc/cmdline', str(p / 'cmdline'))
        script = script.replace('/etc/omamobile-root-label', str(p / 'absent-label'))
        script = script.replace('/etc/omamobile-root-mode', str(p / 'absent-mode'))
        log = root / 'calls'
        result = subprocess.run(['/bin/sh', '-c', spies + script + 'boot_arch'],
                                env={**os.environ, 'LOG': str(log)}, capture_output=True, text=True)
        return result, (log.read_text().splitlines() if log.exists() else [])

    in_order = p / 'in-order'
    disk(in_order, 'sda', 0, [(27, 'userdata')])
    disk(in_order, 'sdb', 1, [(1, 'bl1_a')])
    result, calls = run_arch(in_order)
    assert result.returncode == 1 and not result.stdout
    assert calls == ['fsck', 'grow', 'mount'], calls
    print('ok - unlabelled legacy roots retain their existing handover path')

    # enchilada, 2026-12-12: LUN 0 came up as sdb and LUN 1 as sda
    swapped = p / 'swapped'
    disk(swapped, 'sdb', 0, [(17, 'userdata')])
    disk(swapped, 'sda', 1, [(1, 'bl1_a')])
    result, calls = run_arch(swapped)
    assert result.returncode == 1 and not result.stdout
    assert calls == ['fsck', 'grow', 'mount'], calls
    print('ok - with the disks out of LUN order, userdata is found on LUN 0 under the name sdb')

    # A partition named userdata on another LUN is never the root, even when
    # that LUN has the name sda
    elsewhere = p / 'elsewhere'
    disk(elsewhere, 'sda', 1, [(27, 'userdata')])
    disk(elsewhere, 'sdb', 0, [(1, 'persist')])
    result, calls = run_arch(elsewhere)
    assert result.returncode == 1 and not result.stdout
    assert calls == [], calls
    print('ok - userdata on a LUN other than LUN 0 is not handed over to, whatever its name')

    # kodiak, 2026-12: a UFS host probed again during boot came back as SCSI
    # host 2. The UFS host is found by its driver, not by its number.
    reprobed = p / 'reprobed'
    disk(reprobed, 'sda', 0, [(27, 'userdata')], host=2)
    disk(reprobed, 'sdb', 1, [(1, 'bl1_a')], host=2)
    result, calls = run_arch(reprobed)
    assert result.returncode == 1 and not result.stdout
    assert calls == ['fsck', 'grow', 'mount'], calls
    print('ok - userdata on LUN 0 of a UFS host numbered 2 is handed over to')

    # No single UFS host: a second SCSI host named ufshcd, or LUN 0 of a host
    # with another driver (a USB stick) while the UFS host has no disks
    two_hosts = p / 'two-hosts'
    disk(two_hosts, 'sda', 0, [(27, 'userdata')])
    scsi_host(two_hosts, 1)
    usb = p / 'usb'
    scsi_host(usb, 0)
    disk(usb, 'sda', 0, [(27, 'userdata')], host=1, driver='usb-storage')
    for root in two_hosts, usb:
        result, calls = run_arch(root)
        assert result.returncode == 1 and not result.stdout
        assert calls == [], (root.name, calls)
    print('ok - with two UFS hosts, or userdata on a USB disk, nothing is handed over to')
