# SPDX-License-Identifier: GPL-2.0-only
"""The WCNSS FM channel through the kernel's rpmsg character devices."""
import fcntl
import os
import select
import struct
import time
from pathlib import Path

CHANNEL = "APPS_FM"
CREATE_EPT = 0x4028B501  # _IOW(0xb5, 1, struct rpmsg_endpoint_info)
DESTROY_EPT = 0x0000B502  # _IO(0xb5, 2)
ANY = 0xFFFFFFFF


def find_control(sys=Path("/sys")):
    """The control device on the same edge as APPS_FM. Never guess: the others
    belong to the modem and the audio DSP."""
    channels = [d for d in (sys / "bus/rpmsg/devices").glob(f"*.{CHANNEL}.*")]
    if len(channels) != 1:
        return None
    edge = channels[0].resolve().parent
    found = [c.name for c in (sys / "class/rpmsg").glob("rpmsg_ctrl*")
             if (c / "device").resolve().parent == edge]
    return found[0] if len(found) == 1 else None


def endpoints(sys=Path("/sys")):
    names = set()
    for entry in (sys / "class/rpmsg").glob("rpmsg*"):
        try:
            if (entry / "name").read_text().strip() == CHANNEL:
                names.add(entry.name)
        except OSError:
            pass
    return names


class Channel:
    def __init__(self):
        control = find_control()
        if not control:
            raise OSError("this phone's radio chip offers no FM channel")
        before = endpoints()
        fd = os.open(f"/dev/{control}", os.O_RDWR | os.O_CLOEXEC)
        try:
            fcntl.ioctl(fd, CREATE_EPT, struct.pack("32sII", CHANNEL.encode(), ANY, ANY))
        finally:
            os.close(fd)
        self.fd = self.open_new(before)
        self.poll = select.poll()
        self.poll.register(self.fd, select.POLLIN)

    @staticmethod
    def open_new(before):
        end = time.monotonic() + 3
        while True:
            for name in endpoints() - before:
                try:
                    return os.open(f"/dev/{name}", os.O_RDWR | os.O_CLOEXEC | os.O_NONBLOCK)
                except FileNotFoundError:
                    pass
            if time.monotonic() > end:
                raise OSError("the FM channel did not open")
            time.sleep(0.05)

    def fileno(self):
        return self.fd

    def send(self, packet):
        os.write(self.fd, packet)

    def recv(self, wait):
        for _, flags in self.poll.poll(max(0, int(wait * 1000))):
            if flags & select.POLLIN:
                return os.read(self.fd, 4096)
            raise OSError("the FM channel closed")
        return b""

    def close(self):
        if self.fd < 0:
            return
        try:
            fcntl.ioctl(self.fd, DESTROY_EPT)
        except OSError:
            pass
        os.close(self.fd)
        self.fd = -1
