#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A claimed gesture the hub refuses to start again gets another try, until the claim ends."""
import types

from gi.repository import GLib

import sensor_proxy

sensor_proxy.GESTURE_RETRY_S = 1
starts = []


def start(name):
    starts.append(name)
    if len(starts) < 3:
        raise RuntimeError('refused')


proxy = types.SimpleNamespace(gestures={'pickup': {':1.1': 'its switch'}},
                              backend=types.SimpleNamespace(start_gesture=start, stop_gesture=lambda name: None))
proxy._gesture_again = lambda name: sensor_proxy.Proxy._gesture_again(proxy, name)


def wait(ms):
    loop = GLib.MainLoop()
    GLib.timeout_add(ms, loop.quit)
    loop.run()


assert proxy._gesture_again('pickup') is False
wait(4500)
assert starts == ['pickup'] * 3, starts          # refused twice, then started, then left alone

starts.clear()
proxy._gesture_again('pickup')
proxy.gestures['pickup'].clear()                 # nobody wants it any more
wait(2500)
assert starts == ['pickup'], starts
