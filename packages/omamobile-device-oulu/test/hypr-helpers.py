#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests for the oulu Hyprland helpers' guarded hyprctl calls, SAR
DPMS restoration when the opt-in file disappears, and autorotate config-reload
recovery."""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import types

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)


def fail(msg):
    print('not ok - ' + msg, file=sys.stderr)
    sys.exit(1)


def ok(msg):
    print('ok - ' + msg)


def install_gi_stub():
    gi = types.ModuleType('gi')
    gi.require_version = lambda *a, **k: None
    repo = types.ModuleType('gi.repository')
    repo.Gio = object()
    repo.GLib = object()
    repo.GLibUnix = object()
    gi.repository = repo
    sys.modules['gi'] = gi
    sys.modules['gi.repository'] = repo


def load_script(rel, name):
    path = os.path.join(PKG, rel)
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    loader.exec_module(mod)
    return mod


def fake_subprocess(raises):
    class FakeSubprocess:
        CompletedProcess = subprocess.CompletedProcess
        TimeoutExpired = subprocess.TimeoutExpired

        @staticmethod
        def run(*args, **kwargs):
            raise raises

    return FakeSubprocess()


install_gi_stub()
autorotate = load_script('userspace/bin/omamobile-oulu-autorotate', 'oulu_autorotate')
sar = load_script('userspace/bin/omamobile-oulu-sar', 'oulu_sar')

# --- guarded hyprctl: timeout and missing binary do not raise --------------
for mod in (autorotate, sar):
    saved = mod.subprocess
    try:
        mod.subprocess = fake_subprocess(subprocess.TimeoutExpired('hyprctl', 5))
        r = mod.hyprctl('-j', 'monitors')
        if r.returncode == 0 or 'timed out' not in r.stderr.lower():
            fail(mod.__name__ + ' hyprctl timeout did not return a failed result')
        mod.subprocess = fake_subprocess(FileNotFoundError('hyprctl'))
        r = mod.hyprctl('-j', 'monitors')
        if r.returncode == 0 or 'hyprctl' not in r.stderr:
            fail(mod.__name__ + ' hyprctl missing-binary did not return a failed result')
    finally:
        mod.subprocess = saved
ok('autorotate and SAR hyprctl calls return failed results on timeout or missing binary')

# --- autorotate re-applies rotation after a Hyprland config reload ---------
rot = object.__new__(autorotate.Rotator)
rot.args = types.SimpleNamespace(monitor=None, dry_run=False)
rot.current = 2
applied = []
saved = (autorotate.monitor_transform, autorotate.shell_locked, autorotate.apply)
try:
    autorotate.monitor_transform = lambda name: 0
    autorotate.shell_locked = lambda dry: False
    autorotate.apply = lambda t, name=None, dry_run=False: applied.append((t, name, dry_run))
    with contextlib.redirect_stderr(io.StringIO()):
        rot._config_reloaded()
    if applied != [(2, None, False)]:
        fail('config reload did not re-apply the remembered rotation: %r' % (applied,))
    applied.clear()
    autorotate.monitor_transform = lambda name: 2
    with contextlib.redirect_stderr(io.StringIO()):
        rot._config_reloaded()
    if applied:
        fail('config reload re-applied when Hyprland kept the transform')
    autorotate.monitor_transform = lambda name: 0
    autorotate.shell_locked = lambda dry: True
    with contextlib.redirect_stderr(io.StringIO()):
        rot._config_reloaded()
    if applied:
        fail('config reload overrode portrait-while-locked')
finally:
    autorotate.monitor_transform, autorotate.shell_locked, autorotate.apply = saved
ok('autorotate re-applies the remembered transform after configreloaded')

# --- autorotate parses Hyprland's event stream for configreloaded ----------
class FakeEventSocket:
    def __init__(self, data):
        self.data = data
        self.closed = False

    def recv(self, n):
        data, self.data = self.data, b''
        return data

    def close(self):
        self.closed = True


ev = object.__new__(autorotate.Rotator)
ev.events = FakeEventSocket(b'workspace>>1\nconfigreloaded>>\n')
ev.event_tail = b''
reloaded = []
ev._config_reloaded = lambda: reloaded.append(True)
if ev._hyprland_event(0, None) is not True or reloaded != [True]:
    fail('autorotate did not call configreloaded handler from event socket data')
ok('autorotate recognizes configreloaded on the Hyprland event stream')

# --- SAR: removing the opt-in file while blanked restores DPMS ------------
with tempfile.TemporaryDirectory() as td:
    enable = os.path.join(td, 'sar-blank-enable')
    state = os.path.join(td, 'state')
    calls = []

    class Args:
        dry_run = False

    obj = object.__new__(sar.Sar)
    obj.args = Args()
    obj.blanked = False
    obj.state_file = state
    obj.enable_monitor = None
    saved_enable = sar.ENABLE
    saved_hypr = sar.hyprctl
    try:
        sar.ENABLE = enable
        sar.hyprctl = lambda *a: (calls.append(a), subprocess.CompletedProcess(['hyprctl', *a], 0, '', ''))[1]
        with open(enable, 'w') as f:
            f.write('1\n')
        with contextlib.redirect_stderr(io.StringIO()):
            obj._set_near(True)
        if not obj.blanked or calls[-1] != ('dispatch', 'dpms', 'off'):
            fail('SAR near with opt-in did not dispatch dpms off: %r' % (calls,))
        os.unlink(enable)
        with contextlib.redirect_stderr(io.StringIO()):
            obj._set_near(False)
        if obj.blanked or calls[-1] != ('dispatch', 'dpms', 'on'):
            fail('SAR opt-in removal while blanked did not restore dpms on: %r' % (calls,))
        # Also exercise the file-monitor path while near stays active.
        with open(enable, 'w') as f:
            f.write('1\n')
        with contextlib.redirect_stderr(io.StringIO()):
            obj._set_near(True)
        calls.clear()
        os.unlink(enable)
        with contextlib.redirect_stderr(io.StringIO()):
            obj._enable_changed(None, None, None, None)
        if obj.blanked or calls != [('dispatch', 'dpms', 'on')]:
            fail('SAR enable-file monitor removal did not restore dpms on: %r' % (calls,))
    finally:
        sar.ENABLE = saved_enable
        sar.hyprctl = saved_hypr
ok('SAR restores DPMS when sar-blank-enable is removed while blanked')

print('ok - all Hyprland helper checks passed')
