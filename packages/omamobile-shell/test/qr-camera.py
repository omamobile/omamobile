# SPDX-License-Identifier: MIT
"""omamobile-qr-camera (the eSIM page's Camera QR scan) without a camera:
what a frame says (one eSIM code, two, another QR code, none) with QR codes
made here with qrencode and decoded by the real libzbar from GRAY8 frames
built in memory (placeholders only: smdp.example.com, TEST-1234; no image
is written), the same eSIM rule as the relay's, which camera it picks from
made-up camera lists, which lens it parks and how (steps of 64, ending at
0, never one jump), when a scan parks it (stand-in GStreamer and GLib: never
after a busy camera, once on every way out after a frame), the window's
idle inhibitor and when its being out of sight ends the scan. Real
decoding is skipped without qrencode or libzbar.
Run by test/all."""
import ctypes
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


def load(name, file):
    loader = importlib.machinery.SourceFileLoader(name, str(HERE.parent / 'bin' / file))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


cam = load('qr_camera', 'omamobile-qr-camera')
relay = load('mobile_network', 'omamobile-mobile-network')

CODE = 'LPA:1$smdp.example.com$TEST-1234'
CODE_A = 'LPA:1$smdp.example.com$TEST-AAAA'
CODE_B = 'LPA:1$smdp.example.com$TEST-BBBB'
OTHER = 'https://example.org/private-TEST-5678'


def zbar_present():
    try:
        ctypes.CDLL('libzbar.so.0')
        return True
    except OSError:
        return False


REAL = shutil.which('qrencode') is not None and zbar_present()


def modules(text):
    """qrencode's module matrix (True for black), from its ASCII output."""
    out = subprocess.run(['qrencode', '-t', 'ASCII', '-m', '4', text], check=True, capture_output=True, text=True).stdout
    return [[line[i] == '#' for i in range(0, len(line), 2)] for line in out.splitlines() if line]


def frame(texts, width=cam.WIDTH, height=cam.HEIGHT, scale=5):
    """A GRAY8 camera frame, grey (180) like paper under room light, with
    the QR codes for texts side by side in its middle: bytes, in memory."""
    pixels = bytearray([180]) * (width * height)
    mats = [modules(t) for t in texts]
    total = sum(len(m[0]) * scale for m in mats) + 16 * scale * (len(mats) - 1)
    x0 = (width - total) // 2
    for m in mats:
        size = len(m) * scale
        y0 = (height - size) // 2
        for y, row in enumerate(m):
            line = bytes(30 if black else 235 for black in row for _ in range(scale))
            for dy in range(scale):
                start = (y0 + y * scale + dy) * width + x0
                pixels[start:start + len(line)] = line
        x0 += len(m[0]) * scale + 16 * scale
    return bytes(pixels)


class Rule(unittest.TestCase):
    """The helper reads an eSIM code exactly as the relay does."""

    def test_same_rule_as_the_relay(self):
        cases = [[CODE], [' lpa:1$smdp.example.com$TEST-1234 '], [CODE, CODE], [CODE_A, CODE_B], [OTHER],
                 [OTHER, CODE], ['LPA:' + 'A' * 300], ['LPA:1$smdp.example.com$TEST-1234$$1'], ['']]
        for texts in cases:
            mine = cam.verdict(texts)
            theirs = relay.activation_in('\n'.join(texts))
            if mine[0] == 'code':
                self.assertEqual(theirs, dict(activation=mine[1]), texts)
            elif mine[0] == 'several':
                self.assertEqual(theirs, dict(code='several'), texts)
            else:
                self.assertEqual(theirs, dict(code='not-esim'), texts)

    def test_verdicts(self):
        self.assertEqual(cam.verdict([CODE]), ('code', CODE))
        self.assertEqual(cam.verdict(['lpa:1$smdp.example.com$TEST-1234']), ('code', CODE))
        self.assertEqual(cam.verdict([CODE_A, CODE_B]), ('several', None))
        self.assertEqual(cam.verdict([OTHER]), ('not-esim', None))
        self.assertEqual(cam.verdict([]), ('none', None))


@unittest.skipUnless(REAL, 'needs qrencode and libzbar')
class Decode(unittest.TestCase):
    """Frames as the GRAY8 appsink hands them over, through the real libzbar."""

    @classmethod
    def setUpClass(cls):
        cls.zbar = cam.Zbar()

    def scan(self, texts):
        return cam.verdict(self.zbar.scan(frame(texts), cam.WIDTH, cam.HEIGHT))

    def test_one_esim_code(self):
        self.assertEqual(self.scan([CODE]), ('code', CODE))
        self.assertEqual(self.scan([CODE + '$$1']), ('code', CODE + '$$1'))

    def test_two_codes_keep_scanning(self):
        self.assertEqual(self.scan([CODE_A, CODE_B]), ('several', None))

    def test_another_qr_code(self):
        self.assertEqual(self.scan([OTHER]), ('not-esim', None))

    def test_nothing(self):
        self.assertEqual(self.scan([]), ('none', None))
        self.assertEqual(self.zbar.scan(b'\x00' * 10, cam.WIDTH, cam.HEIGHT), [])


def fake(id_, model, location, lens=False, w=4000, h=3000, cell=1000, rotation=90):
    return dict(id=id_, model=model, location=location, lens=lens, area=w * h * cell * cell, rotation=rotation)


CHEETAH = ['google,gs201-cheetah', 'google,gs201']
FRONT = fake('/base/x/camera-sensor@10', 's5k3j1', 'front', w=3936, h=2736, cell=1220)
MAIN = fake('/base/x/camera-sensor@3d', 's5kgn1', 'back', lens=True, w=8168, h=6175, cell=1200)
WIDE = fake('/base/x/camera-sensor@1a', 'imx386', 'back', lens=True, w=4032, h=3016, cell=1250, rotation=270)
TELE = fake('/base/x/camera-sensor@2d', 's5kgm5', 'back', w=8072, h=6080, cell=700, rotation=270)


class Select(unittest.TestCase):
    def test_the_7_pros_main_camera_by_its_sensor(self):
        for order in ([FRONT, MAIN, WIDE, TELE], [WIDE, TELE, FRONT, MAIN], [MAIN]):
            self.assertEqual(cam.select_camera(order, CHEETAH)['model'], 's5kgn1')

    def test_no_other_camera_stands_in_on_the_7_pro(self):
        self.assertIsNone(cam.select_camera([FRONT, WIDE, TELE], CHEETAH))
        self.assertIsNone(cam.select_camera([], CHEETAH))

    def test_elsewhere_the_largest_back_camera_with_a_lens(self):
        board = ['example,phone']
        self.assertEqual(cam.select_camera([FRONT, WIDE, TELE, MAIN], board)['model'], 's5kgn1')
        # A lens beats a larger sensor without one.
        self.assertEqual(cam.select_camera([TELE, WIDE], board)['model'], 'imx386')
        # No lens anywhere: the largest back camera.
        flat = [dict(WIDE, lens=False), TELE]
        self.assertEqual(cam.select_camera(flat, board)['model'], 's5kgm5')
        # Equal sensors: the first one listed.
        twins = [fake('/base/a', 'a', 'back'), fake('/base/b', 'b', 'back')]
        self.assertEqual(cam.select_camera(twins, board)['model'], 'a')

    def test_never_a_front_camera(self):
        self.assertIsNone(cam.select_camera([FRONT, dict(FRONT, location='external')], ['example,phone']))
        self.assertIsNone(cam.select_camera([], ['example,phone']))

    def test_properties_from_the_device_provider(self):
        text = ('camera-properties, api.libcamera.SystemDevices=(gint64)< 20739 >, api.libcamera.PipelineHandler=(string)simple, '
                'api.libcamera.PixelArraySize=(int)< 8168, 6175 >, api.libcamera.Rotation=(int)90, '
                'api.libcamera.Location=(string)CameraLocationBack, api.libcamera.UnitCellSize=(int)< 1200, 1200 >, '
                'api.libcamera.Model=(string)s5kgn1;')
        props = cam.camera_props(text)
        self.assertEqual(props['api.libcamera.PixelArraySize'], [8168, 6175])
        d = cam.describe('/base/none/camera-sensor@3d', props, root='/nonexistent')
        self.assertEqual((d['model'], d['location'], d['rotation'], d['area'], d['lens']),
                         ('s5kgn1', 'back', 90, 8168 * 6175 * 1200 * 1200, False))
        self.assertEqual(cam.describe('/x', {})['location'], '')

    def test_upright(self):
        self.assertEqual([cam.flip_method(r) for r in (0, 90, 180, 270, 450)],
                         ['none', 'clockwise', 'rotate-180', 'counterclockwise', 'clockwise'])


class Lens(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = self.dir.name

    def tearDown(self):
        self.dir.cleanup()

    def node(self, path, **props):
        d = Path(self.root + cam.DT + path)
        d.mkdir(parents=True, exist_ok=True)
        for k, v in props.items():
            (d / k.replace('_', '-')).write_bytes(v)
        return d

    def subdev(self, n, name, of_node):
        d = Path(self.root + cam.V4L) / ('v4l-subdev%d' % n)
        (d / 'device').mkdir(parents=True)
        (d / 'name').write_text(name + '\n')
        (d / 'device' / 'of_node').symlink_to(of_node)

    def test_the_lens_the_sensor_names(self):
        # Two AK7375s, as on the 7 Pro: the one whose phandle the sensor's
        # lens-focus names, whatever its number.
        sensor = '/base/soc@0/i2c@0/camera-sensor@3d'
        self.node(sensor, lens_focus=struct.pack('>I', 0xd0))
        a = self.node('/base/soc@0/i2c@0/lens@c', phandle=struct.pack('>I', 0xd0))
        b = self.node('/base/soc@0/i2c@2/lens@f', phandle=struct.pack('>I', 0xd5))
        self.subdev(7, 'ak7375 2-000f', b)
        self.subdev(12, 'ak7375 0-000c', a)
        self.subdev(3, 's5kgn1 0-003d', self.node(sensor))
        self.assertEqual(cam.lens_device(sensor, self.root), ('/dev/v4l-subdev12', 'ak7375 0-000c'))
        self.assertEqual(cam.lens_device('/base/soc@0/i2c@2/camera-sensor@1a', self.root), (None, ''))
        self.assertEqual(cam.lens_device('/base/../etc', self.root), (None, ''))
        self.assertEqual(cam.lens_device('usb-camera', self.root), (None, ''))

    def test_steps_of_64_ending_at_0(self):
        for start in (1, 63, 64, 65, 128, 1156, 2048, 3110, 4095):
            steps = cam.lens_steps(start)
            self.assertEqual(steps[-1], 0)
            self.assertLessEqual(start - steps[0], 64)
            self.assertTrue(all(0 < a - b <= 64 for a, b in zip(steps, steps[1:])), (start, steps))
        self.assertEqual(cam.lens_steps(0), [])
        self.assertEqual(cam.lens_steps(-5), [])
        self.assertEqual(cam.lens_steps(130), [66, 2, 0])

    def test_park(self):
        dev = Path(self.root) / 'v4l-subdev4'
        dev.write_bytes(b'')
        written, slept = [], []
        state = {'value': 300}

        def fake_focus(fd, value=None):
            if value is not None:
                written.append(value)
                state['value'] = value
            return state['value']
        real = cam.focus
        cam.focus = fake_focus
        try:
            self.assertEqual(cam.park_lens(str(dev), 'ak7375 0-000c', sleep=slept.append), (300, 0))
            self.assertEqual(written, [236, 172, 108, 44, 0])
            self.assertEqual(slept, [cam.LENS_PAUSE] * 5)
            # A parked lens isn't written; another lens driver never is.
            written.clear()
            self.assertEqual(cam.park_lens(str(dev), 'ak7375 0-000c', sleep=slept.append), (0, 0))
            state['value'] = 500
            self.assertEqual(cam.park_lens(str(dev), 'sem1215 3-0010'), (None, None))
            self.assertEqual(cam.park_lens(None, ''), (None, None))
            self.assertEqual(cam.park_lens(str(dev) + '-missing', 'ak7375'), (None, None))
            self.assertEqual(written, [])
        finally:
            cam.focus = real



# ---------------------------------------------------------------- the scan, with stand-ins

class FakeGLib:
    """GLib's sources as lists: nothing runs until the test fires it."""
    PRIORITY_HIGH = -100

    class IOCondition:
        HUP, ERR = 16, 8

    class MainLoop:
        def __init__(self):
            self.quit_count = 0

        def quit(self):
            self.quit_count += 1

    def __init__(self):
        self.idle, self.timeouts, self.signals, self.watches, self.removed = [], {}, {}, [], []
        self.next_id = 0

    def idle_add(self, fn, *args):
        self.idle.append((fn, args))
        return 1

    def run_idle(self):
        while self.idle:
            fn, args = self.idle.pop(0)
            fn(*args)

    def timeout_add_seconds(self, seconds, fn, *args):
        self.next_id += 1
        self.timeouts[self.next_id] = (seconds, fn, args)
        return self.next_id

    timeout_add = timeout_add_seconds

    def source_remove(self, sid):
        self.removed.append(sid)
        self.timeouts.pop(sid, None)

    def fire(self, seconds):
        for sid, (s, fn, args) in list(self.timeouts.items()):
            if s == seconds:
                del self.timeouts[sid]
                fn(*args)

    def unix_signal_add(self, priority, sig, fn, *args):
        self.signals[sig] = (fn, args)

    def io_add_watch(self, fd, priority, cond, fn):
        self.watches.append((fd, cond, fn))


class FakeError:
    def __init__(self, message, busy):
        self.message, self.busy = message, busy

    def matches(self, quark, code):
        return self.busy


class FakeMessage:
    def __init__(self, error=None, src=None, new=None):
        self.error, self.src, self.new = error, src, new

    def parse_error(self):
        return self.error, None

    def parse_state_changed(self):
        return None, self.new, None


class FakeBuffer:
    def __init__(self, data):
        self.data = data

    def get_size(self):
        return len(self.data)

    def extract_dup(self, offset, size):
        return self.data[offset:offset + size]


class FakeCaps:
    def get_structure(self, i):
        return self

    def get_value(self, key):
        return dict(width=cam.WIDTH, height=cam.HEIGHT)[key]


class FakeSample:
    def get_caps(self):
        return FakeCaps()

    def get_buffer(self):
        return FakeBuffer(b'\0' * 16)


class FakeSink:
    """The GRAY8 appsink: hands out frames samples, then nothing."""

    def __init__(self, scan_ref, frames):
        self.scan_ref, self.frames = scan_ref, frames

    def try_pull_sample(self, timeout):
        if self.frames > 0:
            self.frames -= 1
            return FakeSample()
        self.scan_ref[0].running = False  # the thread's loop ends with the frames
        return None


class FakePipeline:
    def __init__(self):
        self.states = []
        self.sink = None

    def get_by_name(self, name):
        return self.sink if name == 'scan' else self

    def connect(self, *a):
        pass

    def get_bus(self):
        return self

    def add_signal_watch(self):
        pass

    def set_state(self, state):
        self.states.append(state)
        return 'ok'


class FakeGst:
    MSECOND = 1000000

    class State:
        NULL, PLAYING = 'null', 'playing'

    class StateChangeReturn:
        FAILURE = 'failure'

    class ResourceError:
        BUSY = 4

    class FlowReturn:
        OK = 0

    def __init__(self):
        self.pipeline = FakePipeline()

    def parse_launch(self, text):
        return self.pipeline

    @staticmethod
    def resource_error_quark():
        return 1


class FakeZbar:
    def __init__(self, texts=(), raises=False):
        self.texts, self.raises = list(texts), raises

    def scan(self, gray, width, height):
        if self.raises:
            raise RuntimeError('decoder broke')
        return self.texts


class ScanStops(unittest.TestCase):
    """When a scan parks the lens: exactly once on every way out after a
    frame, never for a camera that was busy from the start."""

    def setUp(self):
        self.parks = []
        self.real_park, self.real_pipe = cam.park_lens, cam.pipe_out
        cam.park_lens = lambda *a, **k: (self.parks.append(a), (300, 0))[1]
        cam.pipe_out = lambda fd=1: True

    def tearDown(self):
        cam.park_lens, cam.pipe_out = self.real_park, self.real_pipe

    def make(self, frames=0, zbar=None):
        self.glib, self.gst = FakeGLib(), FakeGst()
        ref = [None]
        self.gst.pipeline.sink = FakeSink(ref, frames)
        scan = cam.Scan(self.gst, self.glib, zbar or FakeZbar(), dict(id='/base/none', rotation=90),
                        headless=True, timeout=120)
        scan.loop = FakeGLib.MainLoop()
        ref[0] = scan
        self.real_thread = cam.threading.Thread
        return scan

    def start(self, scan):
        # The decoder thread runs in place, to its end.
        class Inline:
            def __init__(self, target, daemon):
                self.target = target

            def start(self):
                self.target()
        cam.threading.Thread = Inline
        try:
            scan.start()
        finally:
            cam.threading.Thread = self.real_thread
        scan.running = True  # the stand-in sink ended the thread's loop, not the scan

    def finish(self, scan):
        self.glib.run_idle()
        scan.stop(scan.status)  # main()'s finally
        return scan.status

    def test_busy_before_any_frame_leaves_the_lens(self):
        scan = self.make(frames=0)
        self.start(scan)
        scan.bus_error(None, FakeMessage(FakeError('Device or resource busy', busy=True)))
        self.assertEqual(self.finish(scan), cam.EXIT_BUSY)
        self.assertEqual(self.parks, [])
        self.assertIn('null', self.gst.pipeline.states)
        # Another failure before a frame: no park either.
        scan = self.make(frames=0)
        self.start(scan)
        scan.bus_error(None, FakeMessage(FakeError('Internal data stream error', busy=False)))
        self.assertEqual(self.finish(scan), cam.EXIT_FAILED)
        self.assertEqual(self.parks, [])

    def after_a_frame(self, zbar=None):
        scan = self.make(frames=1, zbar=zbar)
        self.start(scan)
        self.assertTrue(scan.streamed)
        return scan

    def test_sigterm_parks_once(self):
        scan = self.after_a_frame()
        fn, args = self.glib.signals[cam.signal.SIGTERM]
        fn(*args)
        fn(*args)
        self.assertEqual(self.finish(scan), 128 + 15)
        self.assertEqual(len(self.parks), 1)
        self.assertEqual(scan.loop.quit_count, 1)

    def test_cancel_parks_once(self):
        scan = self.after_a_frame()
        scan.stop(cam.EXIT_CANCELLED)  # the Cancel button, Escape, close-request
        self.assertEqual(self.finish(scan), cam.EXIT_CANCELLED)
        self.assertEqual(len(self.parks), 1)

    def test_timeout_parks_once(self):
        scan = self.after_a_frame()
        self.glib.fire(120)
        self.assertEqual(self.finish(scan), cam.EXIT_TIMEOUT)
        self.assertEqual(len(self.parks), 1)

    def test_found_parks_once(self):
        scan = self.after_a_frame(FakeZbar([CODE]))
        self.assertEqual(self.finish(scan), 0)
        self.assertEqual(scan.code, CODE)
        self.assertEqual(len(self.parks), 1)

    def test_a_decoder_that_raises_parks_once(self):
        scan = self.after_a_frame(FakeZbar(raises=True))
        self.assertEqual(self.finish(scan), cam.EXIT_FAILED)
        self.assertIsNone(scan.code)
        self.assertEqual(len(self.parks), 1)

    def test_the_relay_gone_parks_once(self):
        scan = self.after_a_frame()
        [(fd, cond, fn)] = self.glib.watches
        self.assertEqual((fd, cond), (1, FakeGLib.IOCondition.HUP | FakeGLib.IOCondition.ERR))
        fn(fd, cond)
        self.assertEqual(self.finish(scan), cam.EXIT_CANCELLED)
        self.assertEqual(len(self.parks), 1)

    def test_no_hangup_watch_on_a_terminal(self):
        cam.pipe_out = lambda fd=1: False
        self.start(self.make(frames=0))
        self.assertEqual(self.glib.watches, [])

    def test_the_idle_hold_ends_at_the_stop(self):
        scan = self.after_a_frame()
        released = []
        scan.on_stop.append(lambda: released.append(1))
        scan.on_stop.append(lambda: 1 / 0)  # a failing release is in nobody's way
        scan.stop(cam.EXIT_CANCELLED)
        scan.stop(cam.EXIT_CANCELLED)
        self.assertEqual((released, len(self.parks)), ([1], 1))


class Away(unittest.TestCase):
    """Presence: the scan ends as cancelled when its window is out of sight
    for good (the lock takes the keyboard, the screen goes off, another app),
    not for a blink."""

    def setUp(self):
        self.glib = FakeGLib()
        self.stops = []
        scan = self.scan = type('S', (), {})()
        scan.running = True
        scan.stop = lambda status: self.stops.append(status)
        self.p = cam.Presence(scan, self.glib, grace=5)

    def test_the_lock_takes_the_keyboard(self):
        self.p.update(mapped=True, active=True)
        self.assertEqual(self.glib.timeouts, {})
        self.p.update(mapped=True, active=False)  # the session lock's surface has the keyboard
        self.glib.fire(5)
        self.assertEqual(self.stops, [cam.EXIT_CANCELLED])

    def test_back_in_time_keeps_scanning(self):
        self.p.update(mapped=True, active=True)
        self.p.update(mapped=True, active=False)
        self.p.update(mapped=True, active=True)
        self.glib.fire(5)
        self.assertEqual(self.stops, [])
        self.assertEqual(len(self.glib.removed), 1)

    def test_suspended_or_unmapped(self):
        self.p.update(mapped=True, active=False)
        self.assertEqual(self.glib.timeouts, {})  # never had the keyboard: not away
        self.p.update(mapped=True, active=False, suspended=True)
        self.glib.fire(5)
        self.assertEqual(self.stops, [cam.EXIT_CANCELLED])
        p = cam.Presence(self.scan, self.glib, grace=5)
        p.update(mapped=True, active=False)
        p.update(mapped=False, active=False)
        self.glib.fire(5)
        self.assertEqual(self.stops, [cam.EXIT_CANCELLED] * 2)

    def test_not_before_the_first_map(self):
        self.p.update(mapped=False, active=False)
        self.assertEqual(self.glib.timeouts, {})

    def test_a_stopped_scan_arms_nothing(self):
        self.p.update(mapped=True, active=True)
        self.scan.running = False
        self.p.update(mapped=False, active=False)
        self.assertEqual(self.glib.timeouts, {})


class IdleHold(unittest.TestCase):
    """The window's idle inhibitor: Wayland's through GtkApplication where
    it can, logind's otherwise, released by what hold_idle returns."""

    class Gtk:
        class ApplicationInhibitFlags:
            IDLE = 8

    class App:
        def __init__(self, cookie=7):
            self.cookie, self.calls = cookie, []

        def inhibit(self, win, flags, reason):
            self.calls.append(('inhibit', win, flags))
            return self.cookie

        def uninhibit(self, cookie):
            self.calls.append(('uninhibit', cookie))

    def gdk(self, name):
        display = type(name, (), {'__gtype__': type('T', (), {'name': name})})()
        return type('Gdk', (), {'Display': type('D', (), {'get_default': staticmethod(lambda: display)})})

    def logind(self, log):
        def take(Gio, GLib):
            log.append('logind')
            return lambda: log.append('logind-closed')
        return take

    def test_wayland(self):
        app, log = self.App(), []
        release = cam.hold_idle('win', app, self.Gtk, self.gdk('GdkWaylandDisplay'), None, None, logind=self.logind(log))
        self.assertEqual(app.calls, [('inhibit', 'win', 8)])
        release()
        self.assertEqual(app.calls[-1], ('uninhibit', 7))
        self.assertEqual(log, [])

    def test_logind_otherwise(self):
        for app, display in ((None, 'GdkWaylandDisplay'), (self.App(), 'GdkX11Display'), (self.App(cookie=0), 'GdkWaylandDisplay')):
            log = []
            release = cam.hold_idle('win', app, self.Gtk, self.gdk(display), None, None, logind=self.logind(log))
            release()
            self.assertEqual(log, ['logind', 'logind-closed'], (app, display))

    def test_neither(self):
        def broken(Gio, GLib):
            raise OSError('no system bus')
        self.assertIsNone(cam.hold_idle('win', None, self.Gtk, self.gdk('GdkX11Display'), None, None, logind=broken))


if __name__ == '__main__':
    if not REAL:
        print('qr-camera: skipping real decoding (needs qrencode and libzbar)', flush=True)
    unittest.main()
