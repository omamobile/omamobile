#!/bin/bash
# SPDX-License-Identifier: MIT
# Ethernet settings for the Settings app, through NetworkManager's nmcli (a USB Ethernet adapter on a phone).
# Prints one line of JSON.
#   ethernet.sh get                          the adapter, its link and addresses, and the profile's settings
#   ethernet.sh up | down                    connect or disconnect the adapter
#   ethernet.sh ipv4 auto                    DHCP (clears the profile's static addresses, gateway and DNS)
#   ethernet.sh ipv4 manual ADDR/PFX GW DNS  GW and DNS may be "-" (none); DNS is a comma list of up to 4
#   ethernet.sh ipv6 auto|disabled
#   ethernet.sh ipv6 manual ADDR/PFX GW DNS
#   ethernet.sh mtu N                        0 is automatic, else 576 to 9000
#   ethernet.sh metered yes|no|auto
# The adapter is the first NetworkManager device of type ethernet that NetworkManager manages, never the USB
# gadget link to the computer (usb*, rndis*, a g_* driver). The changes go to the profile the adapter is using,
# else a saved wired profile for it, else a new one ("Ethernet"); an active profile is brought up again so the
# change applies. Every value is checked here (Python's ipaddress) before nmcli sees it: an address with its
# prefix, a gateway inside that subnet, DNS servers that are addresses (no loopback, multicast, unspecified or
# reserved ones, no "%zone"). If the profile does not come up again after a change, the old values go back.
# A saved profile bound to another hardware address, or one matched by match.interface-name, is left alone.
# nmcli runs with LC_ALL=C so its answers are not translated.
# The test runs a copy of this script with `fake` set to a directory of canned nmcli answers (one file per
# call, named after its arguments) and a log of the calls that would change something: nmcli is not run then;
# the sysfs it reads is under that directory too.
# Nothing in the environment sets it.
set -euo pipefail
set +x
fake=''
exec /usr/bin/python3 -I -c '
import ipaddress, json, os, re, subprocess, sys
fake = sys.argv[1]
args = sys.argv[2:]
sysfs = os.path.join(fake, "sys") if fake else "/sys"

def out(d, code=0):
    print(json.dumps(d, separators=(",", ":")))
    sys.exit(code)

def fail(why):
    out({"error": why}, 2)

def nm(*a, change=False):
    """nmcli with a fixed argument list; returns stdout or None on failure."""
    if fake:
        if change:
            with open(os.path.join(fake, "log"), "a") as f:
                f.write(" ".join(a) + "\n")
        name = os.path.join(fake, re.sub(r"[^A-Za-z0-9.-]+", "_", "_".join(a)))
        if os.path.exists(name + ".fail"):  # fails that many more times (empty: always)
            with open(name + ".fail") as f:
                n = f.read().strip()
            if not n:
                return None
            if int(n) > 0:
                with open(name + ".fail", "w") as f:
                    f.write(str(int(n) - 1))
                return None
        if change and not os.path.exists(name):
            return ""
        try:
            with open(name) as f:
                return f.read()
        except OSError:
            return None
    try:
        env = dict(os.environ, LC_ALL="C")
        p = subprocess.run(["nmcli"] + list(a), capture_output=True, text=True, timeout=15, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return p.stdout if p.returncode == 0 else None

def unesc(v):
    return re.sub(r"\\(.)", r"\1", v)

def terse(text):
    """KEY:VALUE lines of nmcli -t; a key that repeats ([1], [2]) becomes a list."""
    d = {}
    for line in (text or "").splitlines():
        k, sep, v = line.partition(":")
        if not sep:
            continue
        v = unesc(v)
        base = re.sub(r"\[\d+\]$", "", k)
        if base != k:
            d.setdefault(base, []).append(v)
        else:
            d[k] = v
    return d

def device():
    """(name, state) of the adapter, or (None, None)."""
    text = nm("-t", "-f", "DEVICE,TYPE,STATE", "device")
    if text is None:
        return None, None
    found = []
    for line in text.splitlines():
        parts = re.split(r"(?<!\\):", line)
        if len(parts) < 3:
            continue
        dev, typ, state = unesc(parts[0]), parts[1], parts[2]
        if typ != "ethernet" or state.startswith("unmanaged"):
            continue
        if re.match(r"(usb|rndis)\d", dev) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", dev):
            continue
        # a real adapter has a device behind it (veth, bridges, dummies do not)
        if not os.path.exists(os.path.join(sysfs, "class/net", dev, "device")):
            continue
        drv = nm("-g", "GENERAL.DRIVER", "device", "show", dev)
        if drv is None or not drv.strip() or drv.strip().startswith("g_"):
            continue
        found.append((dev, state))
    if not found:
        return None, None
    found.sort(key=lambda x: not x[1].startswith("connected"))
    return found[0]

UUID = re.compile(r"[0-9a-fA-F-]{36}")
created = False

def profile(dev, create=False):
    """The UUID of the profile to change, or None."""
    u = (nm("-g", "GENERAL.CON-UUID", "device", "show", dev) or "").strip()
    if UUID.fullmatch(u):
        return u
    mac = terse(nm("-t", "-f", "GENERAL.HWADDR", "device", "show", dev)).get("GENERAL.HWADDR", "").upper()
    for line in (nm("-t", "-f", "UUID,TYPE", "connection", "show") or "").splitlines():
        cu, _, typ = line.partition(":")
        if typ != "802-3-ethernet" or not UUID.fullmatch(cu):
            continue
        c = nm("-t", "-f", "connection.interface-name,802-3-ethernet.mac-address,match.interface-name", "connection", "show", cu)
        if c is None:
            continue
        c = terse(c)
        bound = c.get("802-3-ethernet.mac-address", "").strip().upper()
        if bound in ("--",):
            bound = ""
        if bound and bound != mac:
            continue
        if c.get("match.interface-name", "").strip() not in ("", "--"):
            continue
        if c.get("connection.interface-name", "").strip() in ("", "--", dev):
            return cu
    if not create:
        return None
    # made with autoconnect off, so NetworkManager does not bring it up with the defaults before the change is
    # in; apply() turns autoconnect on together with the change
    global created
    r = nm("connection", "add", "type", "ethernet", "ifname", dev, "con-name", "Ethernet", "connection.autoconnect", "no",
           change=True)
    m = UUID.search(r or "")
    if not m:
        fail("could not create a wired profile")
    created = True
    return m.group(0)

def status():
    if not fake and not any(os.access(os.path.join(p, "nmcli"), os.X_OK) for p in os.environ.get("PATH", "/usr/bin").split(":")):
        out({"available": False, "present": False})
    dev, state = device()
    if dev is None:
        out({"available": True, "present": False})
    s = terse(nm("-t", "-f", "GENERAL.HWADDR,CAPABILITIES.SPEED,WIRED-PROPERTIES.CARRIER,IP4.ADDRESS,IP4.GATEWAY,IP4.DNS,"
                 "IP6.ADDRESS,IP6.GATEWAY,IP6.DNS", "device", "show", dev))
    speed = re.match(r"(\d+)", s.get("CAPABILITIES.SPEED", ""))
    r = {"available": True, "present": True, "device": dev,
         "state": state.split(" ")[0],
         "carrier": s.get("WIRED-PROPERTIES.CARRIER") == "on" or state.startswith("connected"),
         "speed": int(speed.group(1)) if speed else 0,
         "mac": s.get("GENERAL.HWADDR", ""),
         "ipv4": s.get("IP4.ADDRESS", []), "gateway4": s.get("IP4.GATEWAY", ""),
         "ipv6": [a for a in s.get("IP6.ADDRESS", [])], "gateway6": s.get("IP6.GATEWAY", ""),
         "dns": s.get("IP4.DNS", []) + s.get("IP6.DNS", [])}
    u = profile(dev)
    r["profile"] = u is not None
    if u:
        c = terse(nm("-t", "-f", "ipv4.method,ipv4.addresses,ipv4.gateway,ipv4.dns,ipv6.method,ipv6.addresses,ipv6.gateway,"
                     "ipv6.dns,802-3-ethernet.mtu,connection.metered", "connection", "show", u))
        r.update({"method4": c.get("ipv4.method", "auto"), "addr4": c.get("ipv4.addresses", "").split(",")[0].strip(),
                  "gw4": c.get("ipv4.gateway", ""), "dns4": c.get("ipv4.dns", ""),
                  "method6": c.get("ipv6.method", "auto"), "addr6": c.get("ipv6.addresses", "").split(",")[0].strip(),
                  "gw6": c.get("ipv6.gateway", ""), "dns6": c.get("ipv6.dns", "")})
        mtu = re.match(r"(\d+)", c.get("802-3-ethernet.mtu", ""))
        r["mtu"] = int(mtu.group(1)) if mtu else 0
        met = c.get("connection.metered", "unknown")
        r["metered"] = "yes" if met.startswith("yes") else "no" if met.startswith("no") else "auto"
        for k in ("gw4", "gw6"):
            if r[k] == "--":
                r[k] = ""
    out(r)

def usable(ip):
    return not (ip.is_loopback or ip.is_multicast or ip.is_unspecified or ip.is_reserved)

def check(version, addr, gw, dns):
    if "%" in addr + gw + dns:
        fail("no %zone in addresses")
    need = "the address needs a prefix, like 192.168.1.20/24" if version == 4 else "the address needs a prefix, like fd00::20/64"
    try:
        iface = ipaddress.ip_interface(addr)
    except ValueError:
        fail(need)
    if iface.version != version or "/" not in addr:
        fail(need)
    net = iface.network
    if version == 4 and net.prefixlen < 31 and iface.ip in (net.network_address, net.broadcast_address):
        fail("that address is the network or broadcast address")
    if net.prefixlen == 0:
        fail("bad prefix")
    if not usable(iface.ip):
        fail("that address cannot be used (loopback, multicast or reserved)")
    gws = ""
    if gw != "-":
        try:
            g = ipaddress.ip_address(gw)
        except ValueError:
            fail("bad gateway")
        if version == 4 and net.prefixlen == 32:
            fail("a /32 address takes no gateway")
        if g.version != version or g == iface.ip or not (g in net or (version == 6 and g.is_link_local)):
            fail("the gateway must be in the same subnet as the address")
        if not usable(g) or (version == 4 and net.prefixlen < 31 and g in (net.network_address, net.broadcast_address)):
            fail("that gateway cannot be used")
        gws = str(g)
    servers = []
    if dns != "-":
        for d in dns.split(","):
            try:
                ip = ipaddress.ip_address(d)
            except ValueError:
                fail("bad DNS server")
            if not usable(ip):
                fail("bad DNS server")
            servers.append(str(ip))
        if not servers or len(servers) > 4:
            fail("one to four DNS servers")
    return str(iface), gws, ",".join(servers)

def apply(dev, u, settings):
    keys = [k for k, _ in settings]
    old = nm("-t", "-f", ",".join(keys), "connection", "show", u)
    if old is None:
        fail("could not read the current settings")
    old = terse(old)
    back = []
    for k in keys:
        v = old.get(k, "")
        if isinstance(v, list):
            v = ",".join(v)
        v = v.strip()
        if v == "--":
            v = ""
        if k == "802-3-ethernet.mtu" and not v.isdigit():
            v = "0"
        back += [k, v]
    flat = []
    for k, v in settings:
        flat += [k, v]
    if created:
        flat += ["connection.autoconnect", "yes"]
    if nm("connection", "modify", u, *flat, change=True) is None:
        fail("NetworkManager did not accept the change")
    if state_of(dev).startswith("connected"):
        if nm("-w", "10", "connection", "up", u, change=True) is None:
            if nm("connection", "modify", u, *back, change=True) is None:
                fail("not applied, and the previous settings could not be brought back")
            if nm("-w", "10", "connection", "up", u, change=True) is None:
                fail("not applied: previous settings restored, but the link did not come back up")
            fail("not applied, restored the previous settings")
    status()

def state_of(dev):
    return device()[1] or ""

if not args:
    fail("usage: get|up|down|ipv4|ipv6|mtu|metered")
verb = args[0]
if verb == "get":
    status()
dev, state = device()
if verb not in ("up", "down", "ipv4", "ipv6", "mtu", "metered"):
    fail("usage: get|up|down|ipv4|ipv6|mtu|metered")
if dev is None:
    fail("no Ethernet adapter")
if verb == "up":
    u = profile(dev)
    ok = nm("-w", "10", "connection", "up", u, "ifname", dev, change=True) if u else nm("-w", "10", "device", "connect", dev, change=True)
    if ok is None:
        fail("could not connect")
    status()
if verb == "down":
    if nm("-w", "10", "device", "disconnect", dev, change=True) is None:
        fail("could not disconnect")
    status()
v = args[1] if len(args) > 1 else ""
if verb in ("ipv4", "ipv6"):
    n = verb[3]
    if v in ("auto",) or (verb == "ipv6" and v == "disabled"):
        if len(args) != 2:
            fail("bad value")
        u = profile(dev, create=True)
        apply(dev, u, [(verb + ".method", v), (verb + ".addresses", ""), (verb + ".gateway", ""), (verb + ".dns", "")])
    if v != "manual" or len(args) != 5:
        fail("bad value")
    a, g, d = check(int(n), args[2], args[3], args[4])
    u = profile(dev, create=True)
    apply(dev, u, [(verb + ".method", "manual"), (verb + ".addresses", a), (verb + ".gateway", g), (verb + ".dns", d)])
if verb == "mtu":
    if not re.fullmatch(r"\d{1,4}", v) or len(args) != 2 or not (int(v) == 0 or 576 <= int(v) <= 9000):
        fail("the MTU is 0 (automatic) or 576 to 9000")
    u = profile(dev, create=True)
    apply(dev, u, [("802-3-ethernet.mtu", str(int(v)))])
if verb == "metered":
    if v not in ("yes", "no", "auto") or len(args) != 2:
        fail("bad value")
    u = profile(dev, create=True)
    apply(dev, u, [("connection.metered", "unknown" if v == "auto" else v)])
' "$fake" "$@"
