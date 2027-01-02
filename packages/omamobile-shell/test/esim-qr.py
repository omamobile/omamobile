# SPDX-License-Identifier: MIT
"""omamobile-mobile-network esim qr (the eSIM page's QR buttons): which
image it reads, the screen area kept off the disk, the answers it gives
(one eSIM code, never a pick between two), a stop from the page that leaves
no child running, and that nothing it decodes reaches stderr or leaves it
when it isn't an eSIM code. Real decoding uses QR codes made here with qrencode (no image is in
the repository; placeholders only: smdp.example.com, TEST-1234) and is
skipped without qrencode and zbarimg; the rest runs against stand-ins on
PATH, the camera source against a stand-in omamobile-qr-camera (its exit
codes, a stop that lets it park the lens, no orphan, not even after a
kill -9 of the relay). Run by test/all."""
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zlib

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / 'bin' / 'omamobile-mobile-network'
CODE = 'LPA:1$smdp.example.com$TEST-1234'
CODE_A = 'LPA:1$smdp.example.com$TEST-AAAA'
CODE_B = 'LPA:1$smdp.example.com$TEST-BBBB'
SEVERAL = dict(event='error', stage='qr', code='several')
OTHER = 'https://example.org/private-TEST-5678'
REAL = shutil.which('qrencode') is not None and shutil.which('zbarimg') is not None


def png(path, rows):
    """A greyscale PNG from rows of 0 (black) and 255 (white), without any
    image tool."""
    h, w = len(rows), len(rows[0])
    raw = b''.join(b'\0' + bytes(r) for r in rows)

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
    Path(path).write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 0, 0, 0, 0)) +
                          chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def blank_png(path, w=64, h=64):
    """A white PNG."""
    png(path, [[255] * w for _ in range(h)])


def modules(text):
    """qrencode's module matrix (True for black), from its ASCII output."""
    out = subprocess.run(['qrencode', '-t', 'ASCII', '-m', '4', text], check=True, capture_output=True, text=True).stdout
    return [[line[i] == '#' for i in range(0, len(line), 2)] for line in out.splitlines() if line]


def two_codes_png(path, left, right, scale=6):
    """One image with two QR codes side by side, as in a carrier's email for
    two lines."""
    a, b = modules(left), modules(right)
    rows = []
    for y in range(max(len(a), len(b))):
        line = (a[y] if y < len(a) else [False] * len(a[0])) + [False] * 8 + (b[y] if y < len(b) else [False] * len(b[0]))
        rows += [[0 if m else 255 for m in line for _ in range(scale)]] * scale
    png(path, rows)


def qrencode(text, path):
    subprocess.run(['qrencode', '-o', str(path), '-s', '6', text], check=True)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = self.d = Path(self.dir.name)
        self.home = d / 'home'
        self.pictures = self.home / 'Pictures'
        (self.pictures / 'Camera').mkdir(parents=True)
        (self.pictures / 'Screenshots').mkdir()
        self.bin = d / 'bin'
        self.bin.mkdir()
        self.run_dir = d / 'run'
        self.run_dir.mkdir(mode=0o700)
        self.log = d / 'calls.log'
        # PATH is this folder alone: the tools under test, and what the
        # stand-ins use.
        for tool in ('zbarimg', 'grim', 'slurp', 'qrencode', 'stat', 'cat'):
            real = shutil.which(tool)
            if real:
                (self.bin / tool).symlink_to(real)

    def tearDown(self):
        self.dir.cleanup()

    def stub(self, name, body):
        p = self.bin / name
        if p.is_symlink() or p.exists():
            p.unlink()
        p.write_text('#!/bin/bash\n' + body)
        p.chmod(0o755)

    def drop(self, name):
        p = self.bin / name
        if p.is_symlink() or p.exists():
            p.unlink()

    def run_tool(self, *args, **env_over):
        env = {'PATH': str(self.bin), 'HOME': str(self.home),
               'XDG_CONFIG_HOME': str(self.home / '.config'), 'XDG_RUNTIME_DIR': str(self.run_dir),
               'OMAMOBILE_MM': 'none', 'LOG': str(self.log), 'LANG': 'C.UTF-8'}
        env.update(env_over)
        r = subprocess.run([sys.executable, '-B', str(TOOL), *args], env=env, capture_output=True, text=True, timeout=60)
        # Nothing the relay decodes, or says, goes to stderr (the shell's
        # journal): not the code, not another QR code's text.
        self.assertEqual(r.stderr, '')
        return r

    def qr(self, source, **env):
        r = self.run_tool('esim', 'qr', source, **env)
        lines = r.stdout.splitlines()
        self.assertEqual(len(lines), 1, r.stdout)
        return r.returncode, json.loads(lines[0]), r.stdout

    def write_image(self, folder, name, text=None, mtime=None):
        p = folder / name
        if text is None:
            blank_png(p)
        else:
            qrencode(text, p)
        if mtime is not None:
            os.utime(p, (mtime, mtime))
        return p


class Tools(Base):
    def status_qr(self):
        r = self.run_tool('status')
        return json.loads(r.stdout)['esim']['qr']

    def test_hidden_without_zbarimg(self):
        self.drop('zbarimg')
        self.stub('grim', 'exit 0\n')
        self.stub('slurp', 'exit 0\n')
        self.assertEqual(self.status_qr(), dict(available=False, screen=False, camera=False))
        for source in ('photo', 'screenshot', 'screen', 'camera'):
            rc, e, _ = self.qr(source)
            self.assertEqual((rc, e), (1, dict(event='error', stage='qr', source=source, code='unavailable')))

    def test_screen_needs_grim_and_slurp(self):
        self.stub('zbarimg', 'exit 4\n')
        self.drop('grim')
        self.stub('slurp', 'exit 0\n')
        self.assertEqual(self.status_qr(), dict(available=True, screen=False, camera=False))
        self.assertEqual(self.qr('screen')[1]['code'], 'unavailable')
        self.stub('grim', 'exit 0\n')
        self.assertEqual(self.status_qr(), dict(available=True, screen=True, camera=False))

    def test_usage(self):
        r = subprocess.run([sys.executable, '-B', str(TOOL), 'esim', 'qr', 'file'], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (2, ''))


class Folders(Base):
    """Which image is read, with a zbarimg stand-in that logs its argv."""

    def setUp(self):
        super().setUp()
        # It also talks on stderr, as zbar can: none of that may reach the
        # relay's stderr (the shell's journal).
        self.stub('zbarimg', 'printf "%s\\n" "$*" >> "$LOG"; printf "%s\\n" "$ZBAR_OUT"; printf "decoded %s\\n" "$ZBAR_OUT" >&2\n'
                             'exit ${ZBAR_RC:-0}\n')

    def args(self):
        return self.log.read_text().splitlines()

    def test_newest_photo_in_camera(self):
        self.write_image(self.pictures / 'Camera', 'IMG_1.jpg', mtime=1000)
        self.write_image(self.pictures / 'Camera', 'IMG_2.jpg', mtime=2000)
        self.write_image(self.pictures / 'Camera', 'notes.txt', mtime=3000)
        (self.pictures / 'Camera' / 'IMG_3.jpg').symlink_to(self.pictures / 'Camera' / 'IMG_1.jpg')
        os.utime(self.pictures / 'Camera' / 'IMG_3.jpg', (4000, 4000), follow_symlinks=False)
        rc, e, _ = self.qr('photo', ZBAR_OUT=CODE)
        self.assertEqual((rc, e), (0, dict(event='qr', source='photo', activation=CODE)))
        # QR codes only, no D-Bus announcement, the newest regular image.
        self.assertEqual(self.args(), ['-q --raw --nodbus -Sdisable -Sqrcode.enable %s' % (self.pictures / 'Camera' / 'IMG_2.jpg')])

    def test_pictures_from_user_dirs(self):
        other = self.home / 'Bilder'
        (other / 'Camera').mkdir(parents=True)
        (self.home / '.config').mkdir()
        (self.home / '.config' / 'user-dirs.dirs').write_text('XDG_PICTURES_DIR="$HOME/Bilder"\n')
        self.write_image(self.pictures / 'Camera', 'IMG_1.png', mtime=5000)
        self.write_image(other / 'Camera', 'IMG_1.png', mtime=1000)
        self.qr('photo', ZBAR_OUT=CODE)
        self.assertEqual(self.args()[0].split()[-1], str(other / 'Camera' / 'IMG_1.png'))

    def test_screenshot_folders(self):
        self.write_image(self.pictures, 'loose.png', mtime=9000)
        self.write_image(self.pictures / 'Screenshots', 'shot.png', mtime=1000)
        self.qr('screenshot', ZBAR_OUT=CODE)
        # Pictures/Screenshots before the loose files in Pictures.
        self.assertEqual(self.args()[-1].split()[-1], str(self.pictures / 'Screenshots' / 'shot.png'))
        own = self.d / 'shots'
        own.mkdir()
        self.write_image(own, 'mine.png', mtime=1)
        self.qr('screenshot', ZBAR_OUT=CODE, OMARCHY_SCREENSHOT_DIR=str(own))
        self.assertEqual(self.args()[-1].split()[-1], str(own / 'mine.png'))

    def test_no_image(self):
        rc, e, _ = self.qr('photo')
        self.assertEqual((rc, e['code']), (1, 'no-image'))
        shutil.rmtree(self.pictures)
        self.assertEqual(self.qr('photo')[1]['code'], 'no-image')
        self.assertEqual(self.qr('screenshot')[1]['code'], 'no-image')
        self.assertFalse(self.log.exists())

    def test_answers(self):
        self.write_image(self.pictures / 'Camera', 'IMG_1.jpg')
        self.assertEqual(self.qr('photo', ZBAR_RC='4')[1]['code'], 'no-qr')
        self.assertEqual(self.qr('photo', ZBAR_RC='1')[1]['code'], 'unreadable')
        self.assertEqual(self.qr('photo', ZBAR_OUT='')[1]['code'], 'no-qr')
        # Several symbols: the one eSIM code, its prefix's case made LPA:,
        # whitespace removed; the same code twice is still one.
        rc, e, _ = self.qr('photo', ZBAR_OUT='%s\n lpa:1$smdp.example.com$TEST-1234 \n%s\n' % (OTHER, CODE))
        self.assertEqual(e, dict(event='qr', source='photo', activation=CODE))
        # Two different eSIM codes: no pick in zbar's order, and neither code
        # leaves the relay.
        for out in ('%s\n%s\n' % (CODE_B, CODE_A), '%s\n%s\n%s\n' % (OTHER, CODE_A, CODE_B)):
            rc, e, text = self.qr('photo', ZBAR_OUT=out)
            self.assertEqual((rc, e), (1, dict(SEVERAL, source='photo')))
            self.assertNotIn('TEST-AAAA', text)
            self.assertNotIn('TEST-BBBB', text)
        # Not an eSIM code: the QR code's text never leaves the relay.
        for text in (OTHER, 'LPA:' + 'A' * 300):
            rc, e, out = self.qr('photo', ZBAR_OUT=text)
            self.assertEqual((rc, e['code']), (1, 'not-esim'))
            self.assertNotIn('TEST-5678', out)
            self.assertNotIn('AAAA', out)


class Screen(Base):
    def setUp(self):
        super().setUp()
        self.stub('slurp', 'printf "%s\\n" "slurp $*" >> "$LOG"; printf "%s\\n" "${AREA-10,20 200x200}"; exit ${SLURP_RC:-0}\n')
        self.stub('grim', 'printf "%s\\n" "grim $*" >> "$LOG"; printf "PNGDATA"; exit ${GRIM_RC:-0}\n')
        # The stand-in zbarimg records the file argument and what came on
        # its stdin.
        self.stub('zbarimg', 'f=${!#}; printf "zbarimg %s %s\\n" "$f" "$(cat)" >> "$LOG"\n'
                             'printf "%s\\n" "$ZBAR_OUT"; exit ${ZBAR_RC:-0}\n')
        self.tmp = self.d / 'tmp'
        self.tmp.mkdir()

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def nothing_on_disk(self):
        self.assertEqual(list(self.run_dir.iterdir()), [])
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_area_through_a_pipe_never_a_file(self):
        rc, e, _ = self.qr('screen', ZBAR_OUT=CODE, TMPDIR=str(self.tmp))
        self.assertEqual((rc, e), (0, dict(event='qr', source='screen', activation=CODE)))
        self.assertEqual(self.calls(), ['slurp -f %x,%y %wx%h', 'grim -g 10,20 200x200 -t png -', 'zbarimg - PNGDATA'])
        self.nothing_on_disk()

    def test_cancelled_and_failed(self):
        for env in (dict(SLURP_RC='1', AREA=''), dict(AREA='10,20 0x0'), dict(AREA='10,20 5x300'), dict(AREA='garbage')):
            rc, e, _ = self.qr('screen', **env)
            self.assertEqual((rc, e['code']), (1, 'cancelled'), env)
        self.assertFalse(any(c.startswith(('grim', 'zbarimg')) for c in self.calls()))
        self.assertEqual(self.qr('screen', GRIM_RC='1')[1]['code'], 'capture')
        self.assertEqual(self.qr('screen', ZBAR_RC='4')[1]['code'], 'no-qr')
        self.assertEqual(self.qr('screen', ZBAR_OUT=OTHER)[1]['code'], 'not-esim')
        self.assertEqual(self.qr('screen', ZBAR_OUT='%s\n%s' % (CODE_A, CODE_B))[1]['code'], 'several')
        self.nothing_on_disk()


class Stop(Base):
    """The page stops a scan with SIGTERM (its Process set to not running,
    when it closes or the sheet is cancelled): no child may outlive the
    relay, nothing may be left on disk, and nothing is said."""

    def setUp(self):
        super().setUp()
        self.pids = self.d / 'pids'
        self.pids.mkdir()
        self.tmp = self.d / 'tmp'
        self.tmp.mkdir()
        # A tool that hangs: it records its pid and becomes sleep (exec, so
        # the pid is the process that has to die).
        self.hang = 'echo $$ > "%s/$(basename "$0")"; exec sleep 60\n' % self.pids
        self.stub('slurp', 'echo "10,20 200x200"\n')
        self.stub('grim', 'printf PNGDATA\n')
        self.stub('zbarimg', 'cat >/dev/null; echo "%s"\n' % CODE)
        for tool in ('sleep', 'basename'):
            real = shutil.which(tool)
            if real and not (self.bin / tool).exists():
                (self.bin / tool).symlink_to(real)

    def stopped_while(self, tool, source, sig=15):
        self.stub(tool, self.hang)
        if source == 'photo':
            self.write_image(self.pictures / 'Camera', 'IMG_1.png')
        env = {'PATH': str(self.bin), 'HOME': str(self.home), 'XDG_CONFIG_HOME': str(self.home / '.config'),
               'XDG_RUNTIME_DIR': str(self.run_dir), 'TMPDIR': str(self.tmp), 'OMAMOBILE_MM': 'none', 'LANG': 'C.UTF-8'}
        relay = subprocess.Popen([sys.executable, '-B', str(TOOL), 'esim', 'qr', source], env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        pidfile = self.pids / tool
        for _ in range(200):
            if pidfile.exists() and pidfile.read_text().strip():
                break
            time.sleep(0.05)
        else:
            relay.kill()
            self.fail('%s never started' % tool)
        pid = int(pidfile.read_text())
        time.sleep(0.2)  # the stand-in has become sleep
        relay.send_signal(sig)
        try:
            out, err = relay.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            relay.kill()
            os.kill(pid, 9)
            self.fail('the relay outlived the stop during %s' % tool)
        alive = Path('/proc/%d' % pid).exists()
        if alive:
            os.kill(pid, 9)
        self.assertFalse(alive, '%s survived the relay' % tool)
        self.assertEqual((relay.returncode, out, err), (128 + 15, b'', b''))
        self.assertEqual(list(self.run_dir.iterdir()), [])
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_during_slurp(self):
        self.stopped_while('slurp', 'screen')

    def test_during_grim(self):
        self.stopped_while('grim', 'screen')

    def test_during_zbarimg_on_the_screen(self):
        self.stopped_while('zbarimg', 'screen')

    def test_during_zbarimg_on_a_photo(self):
        self.stopped_while('zbarimg', 'photo')

    def test_sighup(self):
        self.stopped_while('slurp', 'screen', sig=1)


class Camera(Base):
    """esim qr camera against a stand-in omamobile-qr-camera (its exit
    codes, its one line on stdout), with the camera scan's files under
    OMAMOBILE_QR_CAMERA_ROOT."""

    def setUp(self):
        super().setUp()
        self.root = self.d / 'root'
        for f in ('usr/lib/libzbar.so.0', 'usr/lib/gstreamer-1.0/libgstlibcamera.so',
                  'usr/lib/gstreamer-1.0/libgstvideofilter.so', 'usr/lib/girepository-1.0/Gtk-4.0.typelib'):
            (self.root / f).parent.mkdir(parents=True, exist_ok=True)
            (self.root / f).write_bytes(b'')
        self.sensor(1, 0)  # front
        self.sensor(3, 1)  # back
        self.stub('zbarimg', 'exit 4\n')
        self.pids = self.d / 'pids'
        self.pids.mkdir()
        for tool in ('sleep', 'touch'):
            real = shutil.which(tool)
            if real:
                (self.bin / tool).symlink_to(real)
        # The stand-in: logs its argv, says what CAM_OUT holds (and on
        # stderr, which must not reach the relay's), exits CAM_RC.
        self.stub('omamobile-qr-camera', 'echo "$*" >> "$LOG"; [ -n "$CAM_OUT" ] && printf "%s\\n" "$CAM_OUT"\n'
                                         'echo "decoded $CAM_OUT" >&2; exit ${CAM_RC:-0}\n')

    def sensor(self, n, orientation):
        d = self.root / 'sys/class/video4linux' / ('v4l-subdev%d' % n) / 'device' / 'of_node'
        d.mkdir(parents=True)
        (d / 'orientation').write_bytes(struct.pack('>I', orientation))

    def env(self, **over):
        return dict(dict(OMAMOBILE_QR_CAMERA_ROOT=str(self.root)), **over)

    def status_qr(self, **env):
        return json.loads(self.run_tool('status', **self.env(**env)).stdout)['esim']['qr']

    def test_probe(self):
        self.assertEqual({k: v for k, v in self.status_qr().items() if k != 'screen'}, dict(available=True, camera=True))
        # Each piece missing hides the button: a library, the helper, a back camera.
        (self.root / 'usr/lib/gstreamer-1.0/libgstlibcamera.so').unlink()
        self.assertFalse(self.status_qr()['camera'])
        (self.root / 'usr/lib/gstreamer-1.0/libgstlibcamera.so').write_bytes(b'')
        shutil.rmtree(self.root / 'sys/class/video4linux/v4l-subdev3')
        self.assertFalse(self.status_qr()['camera'])
        self.sensor(3, 1)
        self.drop('omamobile-qr-camera')
        self.assertFalse(self.status_qr()['camera'])
        self.stub('omamobile-qr-camera', 'exit 0\n')
        self.drop('zbarimg')
        self.assertEqual(self.status_qr(), dict(available=False, screen=False, camera=False))
        # Nothing ran: the probe is file checks only.
        self.assertFalse(self.log.exists())

    def test_answers(self):
        rc, e, _ = self.qr('camera', **self.env(CAM_OUT=CODE))
        self.assertEqual((rc, e), (0, dict(event='qr', source='camera', activation=CODE)))
        self.assertEqual(self.log.read_text(), '\n')  # no argument: the helper picks the camera itself
        for cam_rc, code in (('3', 'no-camera'), ('4', 'camera-busy'), ('5', 'cancelled'), ('6', 'no-qr'),
                             ('1', 'camera'), ('2', 'camera'), ('143', 'camera')):
            rc, e, _ = self.qr('camera', **self.env(CAM_RC=cam_rc))
            self.assertEqual((rc, e), (1, dict(event='error', stage='qr', source='camera', code=code)), cam_rc)
        # What it printed goes through the relay's own eSIM check.
        rc, e, out = self.qr('camera', **self.env(CAM_OUT=OTHER))
        self.assertEqual((rc, e['code']), (1, 'not-esim'))
        self.assertNotIn('TEST-5678', out)
        rc, e, out = self.qr('camera', **self.env(CAM_OUT='%s\n%s' % (CODE_A, CODE_B)))
        self.assertEqual((rc, e['code']), (1, 'several'))
        self.assertNotIn('TEST-', out)
        self.assertEqual(self.qr('camera', **self.env())[1]['code'], 'no-qr')

    def test_unavailable(self):
        shutil.rmtree(self.root / 'sys')
        rc, e, _ = self.qr('camera', **self.env(CAM_OUT=CODE))
        self.assertEqual((rc, e), (1, dict(event='error', stage='qr', source='camera', code='unavailable')))
        self.assertFalse(self.log.exists())

    def stopped(self, body, sig=15):
        self.stub('omamobile-qr-camera', body)
        env = {'PATH': str(self.bin), 'HOME': str(self.home), 'XDG_CONFIG_HOME': str(self.home / '.config'),
               'XDG_RUNTIME_DIR': str(self.run_dir), 'OMAMOBILE_MM': 'none', 'LANG': 'C.UTF-8',
               'OMAMOBILE_QR_CAMERA_ROOT': str(self.root)}
        relay = subprocess.Popen([sys.executable, '-B', str(TOOL), 'esim', 'qr', 'camera'], env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        pidfile = self.pids / 'camera'
        for _ in range(200):
            if pidfile.exists() and pidfile.read_text().strip():
                break
            time.sleep(0.05)
        else:
            relay.kill()
            self.fail('the helper never started')
        pid = int(pidfile.read_text())
        time.sleep(0.2)
        started = time.monotonic()
        relay.send_signal(sig)
        try:
            out, err = relay.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            relay.kill()
            os.kill(pid, 9)
            self.fail('the relay outlived the stop')
        alive = Path('/proc/%d' % pid).exists()
        if alive:
            os.kill(pid, 9)
        self.assertFalse(alive, 'the helper survived the relay')
        self.assertEqual((relay.returncode, out, err), (128 + 15, b'', b''))
        return time.monotonic() - started

    def test_a_stop_lets_the_helper_park_its_lens(self):
        # The helper gets SIGTERM, not SIGKILL: it releases the camera and
        # parks the lens (here: touches a file) and exits 128+15.
        parked = self.d / 'parked'
        self.stopped('echo $$ > "%s/camera"; trap \'touch "%s"; exit 143\' TERM; while :; do sleep 0.1; done\n'
                     % (self.pids, parked))
        self.assertTrue(parked.exists())

    def test_sighup_too(self):
        parked = self.d / 'parked'
        self.stopped('echo $$ > "%s/camera"; trap \'touch "%s"; exit 143\' TERM; while :; do sleep 0.1; done\n'
                     % (self.pids, parked), sig=1)
        self.assertTrue(parked.exists())

    def test_a_helper_that_ignores_the_stop_is_killed(self):
        took = self.stopped('echo $$ > "%s/camera"; trap "" TERM; exec sleep 60\n' % self.pids)
        self.assertGreaterEqual(took, 2.5)

    def test_a_killed_relay_takes_the_helper_along(self):
        # kill -9 runs no stop path in the relay: the helper's parent-death
        # signal (SIGTERM) does, and it parks its lens on the way out.
        parked = self.d / 'parked'
        self.stub('omamobile-qr-camera', 'echo $$ > "%s/camera"; trap \'touch "%s"; exit 143\' TERM; '
                                         'while :; do sleep 0.1; done\n' % (self.pids, parked))
        env = {'PATH': str(self.bin), 'HOME': str(self.home), 'XDG_CONFIG_HOME': str(self.home / '.config'),
               'XDG_RUNTIME_DIR': str(self.run_dir), 'OMAMOBILE_MM': 'none', 'LANG': 'C.UTF-8',
               'OMAMOBILE_QR_CAMERA_ROOT': str(self.root)}
        relay = subprocess.Popen([sys.executable, '-B', str(TOOL), 'esim', 'qr', 'camera'], env=env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        pidfile = self.pids / 'camera'
        for _ in range(200):
            if pidfile.exists() and pidfile.read_text().strip():
                break
            time.sleep(0.05)
        else:
            relay.kill()
            self.fail('the helper never started')
        pid = int(pidfile.read_text())
        relay.kill()
        relay.wait()
        for _ in range(100):
            if parked.exists() and not Path('/proc/%d' % pid).exists():
                break
            time.sleep(0.05)
        alive = Path('/proc/%d' % pid).exists()
        if alive:
            os.kill(pid, 9)
        self.assertTrue(parked.exists(), 'the helper got no SIGTERM')
        self.assertFalse(alive, 'the helper outlived the relay')


class ChildSetup(unittest.TestCase):
    """The relay's preexec: a parent already gone ends the child before exec."""

    def test_orphan_before_exec(self):
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader('mobile_network', str(TOOL))
        spec = importlib.util.spec_from_loader('mobile_network', loader)
        relay = importlib.util.module_from_spec(spec)
        loader.exec_module(relay)
        calls = []
        pid = os.fork()
        if pid == 0:
            relay.child_setup(-1, lambda *a: calls.append(a))
            os._exit(0)
        _, status = os.waitpid(pid, 0)
        self.assertEqual(os.waitstatus_to_exitcode(status), 128 + 15)
        pid = os.fork()
        if pid == 0:
            relay.child_setup(os.getppid(), lambda *a: os._exit(40 + a[0] + a[1]))
            os._exit(0)
        _, status = os.waitpid(pid, 0)
        # prctl(PR_SET_PDEATHSIG, SIGTERM) came first.
        self.assertEqual(os.waitstatus_to_exitcode(status), 40 + 1 + 15)


@unittest.skipUnless(REAL, 'needs qrencode and zbarimg')
class Decode(Base):
    """Real QR codes, made here, through the real zbarimg."""

    def test_photo_with_an_esim_code(self):
        self.write_image(self.pictures / 'Camera', 'IMG_20261214_120000.png', CODE)
        self.assertEqual(self.qr('photo')[:2], (0, dict(event='qr', source='photo', activation=CODE)))

    def test_lower_case_prefix_and_confirmation_flag(self):
        self.write_image(self.pictures / 'Screenshots', 's.png', 'lpa:1$smdp.example.com$TEST-1234$$1')
        self.assertEqual(self.qr('screenshot')[1]['activation'], CODE + '$$1')

    def test_not_an_esim_code(self):
        self.write_image(self.pictures / 'Screenshots', 's.png', OTHER)
        rc, e, out = self.qr('screenshot')
        self.assertEqual((rc, e['code']), (1, 'not-esim'))
        self.assertNotIn('TEST-5678', out)

    def test_newest_wins(self):
        self.write_image(self.pictures / 'Camera', 'IMG_1.png', CODE, mtime=1000)
        self.write_image(self.pictures / 'Camera', 'IMG_2.png', OTHER, mtime=2000)
        self.assertEqual(self.qr('photo')[1]['code'], 'not-esim')

    def test_no_qr_and_unreadable(self):
        self.write_image(self.pictures / 'Camera', 'IMG_1.png')
        self.assertEqual(self.qr('photo')[1]['code'], 'no-qr')
        (self.pictures / 'Camera' / 'IMG_2.jpg').write_bytes(b'not an image')
        self.assertEqual(self.qr('photo')[1]['code'], 'unreadable')

    def test_screen_area(self):
        src = self.d / 'area.png'
        qrencode(CODE, src)
        self.stub('slurp', 'echo "0,0 300x300"\n')
        self.stub('grim', 'cat "%s"\n' % src)
        self.assertEqual(self.qr('screen')[:2], (0, dict(event='qr', source='screen', activation=CODE)))
        self.assertEqual(list(self.run_dir.iterdir()), [])

    def test_two_codes_in_one_image(self):
        two_codes_png(self.pictures / 'Screenshots' / 'email.png', CODE_A, CODE_B)
        rc, e, out = self.qr('screenshot')
        self.assertEqual((rc, e), (1, dict(SEVERAL, source='screenshot')))
        self.assertNotIn('TEST-', out)
        # Either code alone, made the same way, decodes: the image is sound.
        two_codes_png(self.pictures / 'Screenshots' / 'one.png', CODE_A, CODE_A)
        self.assertEqual(self.qr('screenshot')[1], dict(event='qr', source='screenshot', activation=CODE_A))


if __name__ == '__main__':
    if not REAL:
        # test/all shows this line: the Decode class is skipped, not passed.
        print('esim-qr: skipping real decoding (needs qrencode and zbarimg)', file=sys.stderr)
    unittest.main()
