#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""omamobile-lockhint against a made-up hyprland-lock-notify-v1 compositor."""
import os
import runpy
import socket
import struct
import tempfile
import threading
import time

m = runpy.run_path('bin/omamobile-lockhint', run_name='lockhint_under_test')
pack_msg = m['pack_msg']
pack_str = m['pack_str']
drain_messages = m['drain_messages']
read_u32 = m['read_u32']
read_str = m['read_str']


class FakeCompositor:
    """Minimal Wayland server implementing registry + hyprland_lock_notifier_v1."""

    def __init__(self, *, advertise=True, initially_locked=False,
                 events=(), send_display_error=False, remove_global=False):
        self.advertise = advertise
        self.initially_locked = initially_locked
        self.events = events
        self.send_display_error = send_display_error
        self.remove_global = remove_global
        self.client, self.server = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        self.notif_id = None
        self.notifier_id = None
        self.registry_id = None
        self.thread = threading.Thread(target=self._serve, daemon=True)

    def _serve(self):
        buf = bytearray()
        with self.server:
            def read_msgs():
                chunk = self.server.recv(4096)
                if not chunk:
                    return None
                buf.extend(chunk)
                return list(drain_messages(buf))

            # Handshake 1: get_registry + sync
            while True:
                msgs = read_msgs()
                if msgs is None:
                    return
                for obj_id, op, payload in msgs:
                    if obj_id == 1 and op == 1:
                        self.registry_id, _ = read_u32(payload, 0)
                    elif obj_id == 1 and op == 0:
                        cb_id, _ = read_u32(payload, 0)
                        out = bytearray()
                        if self.advertise:
                            out += pack_msg(
                                self.registry_id, 0,
                                struct.pack('=I', 7) + pack_str('wl_compositor') + struct.pack('=I', 6),
                            )
                            out += pack_msg(
                                self.registry_id, 0,
                                struct.pack('=I', 42) + pack_str('hyprland_lock_notifier_v1') + struct.pack('=I', 1),
                            )
                        out += pack_msg(cb_id, 0, struct.pack('=I', 1))
                        self.server.sendall(out)
                        break
                else:
                    continue
                break

            if not self.advertise:
                return

            # Handshake 2: bind + get_lock_notification + sync
            while True:
                msgs = read_msgs()
                if msgs is None:
                    return
                for obj_id, op, payload in msgs:
                    if obj_id == self.registry_id and op == 0:
                        name, off = read_u32(payload, 0)
                        iface, off = read_str(payload, off)
                        ver, off = read_u32(payload, off)
                        new_id, _ = read_u32(payload, off)
                        assert (name, iface, ver) == (42, 'hyprland_lock_notifier_v1', 1)
                        self.notifier_id = new_id
                    elif obj_id == self.notifier_id and op == 1:
                        self.notif_id, _ = read_u32(payload, 0)
                    elif obj_id == 1 and op == 0:
                        cb_id, _ = read_u32(payload, 0)
                        out = bytearray()
                        if self.initially_locked:
                            out += pack_msg(self.notif_id, 0)
                        out += pack_msg(cb_id, 0, struct.pack('=I', 2))
                        self.server.sendall(out)
                        break
                else:
                    continue
                break

            for ev in self.events:
                if callable(ev):
                    ev(self)
                else:
                    self.server.sendall(pack_msg(self.notif_id, 0 if ev else 1))

            if self.send_display_error:
                self.server.sendall(
                    pack_msg(1, 0, struct.pack('=II', self.notif_id, 1) + pack_str('boom'))
                )
            if self.remove_global:
                self.server.sendall(pack_msg(self.registry_id, 1, struct.pack('=I', 42)))

    def start(self):
        self.thread.start()
        return self

    def finish(self):
        self.thread.join(timeout=2)
        self.client.close()


def run_watch(comp, tell_fn, *, retry_start=0.02, retry_max=0.05):
    comp.start()
    err = None
    try:
        m['watch'](comp.client, tell_fn=tell_fn, retry_start=retry_start, retry_max=retry_max)
    except Exception as e:
        err = e
    finally:
        comp.finish()
    return err


def wait_count(cond, n):
    with cond:
        assert cond.wait_for(lambda: len(cond.told) >= n, timeout=2), f'expected {n}, got {cond.told}'


# 1. Path selection matches wl_display_connect.
os.environ.pop('WAYLAND_DISPLAY', None)
assert m['wayland_socket']('/run/user/1') == '/run/user/1/wayland-0'
os.environ['WAYLAND_DISPLAY'] = 'wayland-7'
assert m['wayland_socket']('/run/user/1') == '/run/user/1/wayland-7'
assert m['wayland_socket']('/run/user/1', '/tmp/wl') == '/tmp/wl'

# 2. Starts unlocked, then locked -> unlocked, duplicates ignored.
cond = threading.Condition()
cond.told = []


def record_tell(v):
    with cond:
        cond.told.append(v)
        cond.notify_all()
    return True


def step_events(comp):
    wait_count(cond, 1)
    comp.server.sendall(pack_msg(comp.notif_id, 0))
    comp.server.sendall(pack_msg(comp.notif_id, 0))
    wait_count(cond, 2)
    comp.server.sendall(pack_msg(comp.notif_id, 1))
    comp.server.sendall(pack_msg(comp.notif_id, 1))
    wait_count(cond, 3)


comp = FakeCompositor(initially_locked=False, events=[step_events])
err = run_watch(comp, record_tell)
assert isinstance(err, ConnectionError), err
assert cond.told == [False, True, False], cond.told

# 3. Starts already locked -> immediate locked event before sync sets True first.
cond = threading.Condition()
cond.told = []


def locked_then_unlock(comp):
    wait_count(cond, 1)
    comp.server.sendall(pack_msg(comp.notif_id, 1))
    wait_count(cond, 2)


comp = FakeCompositor(initially_locked=True, events=[locked_then_unlock])
err = run_watch(comp, record_tell)
assert isinstance(err, ConnectionError), err
assert cond.told == [True, False], cond.told

# 4. Failed logind call is retried with backoff until it succeeds.
calls = []
retry_ok = threading.Event()
unlock_done = threading.Event()


def flaky_tell(value):
    calls.append(value)
    if len(calls) < 3:
        return False
    if value is True:
        retry_ok.set()
    else:
        unlock_done.set()
    return True


def wait_for_retry(comp):
    assert retry_ok.wait(timeout=2), f'expected retry, got {calls}'
    comp.server.sendall(pack_msg(comp.notif_id, 1))
    assert unlock_done.wait(timeout=2), f'expected unlock, got {calls}'


comp = FakeCompositor(initially_locked=True, events=[wait_for_retry])
err = run_watch(comp, flaky_tell, retry_start=0.02, retry_max=0.04)
assert isinstance(err, ConnectionError), err
assert calls == [True, True, True, False], calls

# 5. A new compositor event supersedes a pending failed state immediately.
superseded_calls = []
first_failed = threading.Event()
second_done = threading.Event()


def supersede_tell(value):
    superseded_calls.append(value)
    if len(superseded_calls) == 1:
        first_failed.set()
        return False
    second_done.set()
    return True


def send_unlock_quickly(comp):
    assert first_failed.wait(timeout=2)
    comp.server.sendall(pack_msg(comp.notif_id, 1))
    assert second_done.wait(timeout=2)


start = time.monotonic()
comp = FakeCompositor(initially_locked=True, events=[send_unlock_quickly])
err = run_watch(comp, supersede_tell, retry_start=5.0, retry_max=5.0)
assert isinstance(err, ConnectionError), err
assert time.monotonic() - start < 2.0, 'new event should not wait for retry backoff'
assert superseded_calls == [True, False], superseded_calls

# 6. Compositor missing hyprland_lock_notifier_v1 exits with ProtocolError.
told = []
comp = FakeCompositor(advertise=False)
err = run_watch(comp, lambda v: told.append(v) or True)
assert isinstance(err, m['ProtocolError']) and 'hyprland_lock_notifier_v1' in str(err), err
assert not told, told

# 7. wl_display.error and global_remove surface as ProtocolError.
comp = FakeCompositor(send_display_error=True)
err = run_watch(comp, lambda v: True)
assert isinstance(err, m['ProtocolError']) and 'boom' in str(err), err

comp = FakeCompositor(remove_global=True)
err = run_watch(comp, lambda v: True)
assert isinstance(err, m['ProtocolError']) and 'removed' in str(err), err

# 8. Fragmented writes across header/body still decode cleanly.
cond = threading.Condition()
cond.told = []


def send_split(comp):
    wait_count(cond, 1)
    for byte in pack_msg(comp.notif_id, 0):
        comp.server.sendall(bytes([byte]))
        time.sleep(0.002)
    wait_count(cond, 2)


comp = FakeCompositor(initially_locked=False, events=[send_split])
err = run_watch(comp, record_tell)
assert isinstance(err, ConnectionError), err
assert cond.told == [False, True], cond.told

# 9. main() returns 1 when the socket does not exist (systemd restarts on failure).
with tempfile.TemporaryDirectory() as run:
    os.environ['XDG_RUNTIME_DIR'] = run
    os.environ['WAYLAND_DISPLAY'] = 'wayland-missing'
    assert m['main']() == 1

print('ok - omamobile-lockhint follows hyprland-lock-notify-v1 and retries failed logind calls')
