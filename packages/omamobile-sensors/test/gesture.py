#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The pickup gesture over D-Bus: only who claimed it hears it, again and again, until the claim ends."""
import os
import sys

from gi.repository import Gio, GLib

NAME = 'net.hadess.SensorProxy'
PATH = '/net/hadess/SensorProxy/Gestures'
IFACE = 'org.omamobile.SensorProxy.Gestures1'
SWITCH = sys.argv[1]                 # the caller's ~/.config/omamobile/pickup-wake


def connect():
    address = Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION)
    flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
    bus = Gio.DBusConnection.new_for_address_sync(address, flags)
    heard = []
    bus.signal_subscribe(NAME, IFACE, 'Gesture', PATH, None, Gio.DBusSignalFlags.NONE,
                         lambda *a: heard.append(a[5].unpack()[0]))
    return bus, heard


def call(bus, method, name):
    bus.call_sync(NAME, PATH, IFACE, method, GLib.Variant('(s)', (name,)), None, 0, 3000)


def wait(ms):
    loop = GLib.MainLoop()
    GLib.timeout_add(ms, loop.quit)
    loop.run()


one, heard = connect()
other, silence = connect()
offered = one.call_sync(NAME, PATH, 'org.freedesktop.DBus.Properties', 'Get',
                        GLib.Variant('(ss)', (IFACE, 'Gestures')), None, 0, 3000).unpack()[0]
assert offered == ['pickup'], offered
try:
    call(one, 'ClaimGesture', 'nonsense')
    sys.exit('an unknown gesture was accepted')
except GLib.Error as e:
    assert 'NoSensor' in e.message, e.message
try:
    call(one, 'ClaimGesture', 'pickup')
    sys.exit('claimed with the switch off')
except GLib.Error as e:
    assert 'AccessDenied' in e.message, e.message
wait(700)
assert not heard, 'heard with the switch off'
os.makedirs(os.path.dirname(SWITCH))
open(SWITCH, 'w').close()
call(one, 'ClaimGesture', 'pickup')
wait(1100)                           # the test backend detects one after 300 ms
assert len(heard) >= 2 and set(heard) == {'pickup'}, heard
assert not silence, 'heard without a claim'
call(one, 'ReleaseGesture', 'pickup')
n = len(heard)
wait(700)
assert len(heard) == n, 'heard after the release'
call(one, 'ClaimGesture', 'pickup')
os.remove(SWITCH)                    # switched off with a claim running: nobody hears the next one
n = len(heard)
wait(1100)
assert len(heard) == n, 'heard after the switch went off'
open(SWITCH, 'w').close()
call(other, 'ClaimGesture', 'pickup')
wait(700)                            # detections run: the log no longer ends in "stopped"
other.close_sync()                   # leaving the bus ends the claim too: test/all sees that the detections stop
