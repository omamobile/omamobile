#!/bin/bash
# SPDX-License-Identifier: MIT
# backends/ethernet.sh against canned nmcli answers, in a copy of the script with `fake` set: nmcli is not run.
# Each answer is a file named after the call's arguments; the calls that would change something are logged.
set -euo pipefail
src=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d); trap 'rm -rf -- "$tmp"' EXIT
fake=$tmp/nm
mkdir "$fake"
sed "s|^fake=.*|fake=$fake|" "$src/backends/ethernet.sh" > "$tmp/ethernet.sh"
grep -q "^fake=$fake" "$tmp/ethernet.sh"
run() { bash "$tmp/ethernet.sh" "$@" || true; }
eq() { [[ $1 == "$2" ]] || { echo "FAIL: got $1, want $2" >&2; exit 1; }; }
has() { grep -qxF -- "$1" "$fake/log" || { echo "FAIL: no call '$1' in:" >&2; cat "$fake/log" >&2; exit 1; }; }
# ans "nmcli args" "answer": the answer file for that call
ans() { printf '%s\n' "$2" > "$fake/$(python3 -I -c 'import re,sys; print(re.sub(r"[^A-Za-z0-9.-]+", "_", "_".join(sys.argv[1].split(" "))))' "$1")"; }
nolog() { rm -f "$fake/log"; }
# a real adapter has /sys/class/net/DEV/device
sysdev() { mkdir -p "$fake/sys/class/net/$1/device"; }
key() { python3 -I -c 'import re,sys; print(re.sub(r"[^A-Za-z0-9.-]+", "_", "_".join(sys.argv[1].split(" "))))' "$1"; }
# The answers below are in nmcli 1.5x terse format: the device list escapes colons (DEVICE\:x), `device show` and
# `connection show` with -f print the value as is (00:E0:4C:...).

# no NetworkManager answer at all, then only the USB gadget link and Wi-Fi: no adapter
eq "$(run get)" '{"available":true,"present":false}'
ans "-t -f DEVICE,TYPE,STATE device" 'wlan0:wifi:connected
usb0:ethernet:unmanaged
usb1:ethernet:disconnected
ncm0:ethernet:connected'
ans "-g GENERAL.DRIVER device show ncm0" 'g_ncm'
sysdev ncm0
eq "$(run get)" '{"available":true,"present":false}'
eq "$(run up)" '{"error":"no Ethernet adapter"}'
eq "$(run ipv4 auto)" '{"error":"no Ethernet adapter"}'

# the USB link to the computer is never picked, even when NetworkManager manages it: usb0 and rndis0 look like
# real adapters (a device in sysfs, a real driver) and only their names keep them out; eth1 has an ordinary
# name and only its g_ether driver keeps it out
ans "-t -f DEVICE,TYPE,STATE device" 'usb0:ethernet:connected
rndis0:ethernet:connected
eth1:ethernet:connected'
for d in usb0 rndis0 eth1; do sysdev "$d"; done
ans "-g GENERAL.DRIVER device show usb0" 'r8152'
ans "-g GENERAL.DRIVER device show rndis0" 'r8152'
ans "-g GENERAL.DRIVER device show eth1" 'g_ether'
nolog
eq "$(run get)" '{"available":true,"present":false}'
eq "$(run ipv4 manual 192.168.1.20/24 - -)" '{"error":"no Ethernet adapter"}'
# only calls that would change something are logged
[[ ! -e $fake/log ]] || { echo "FAIL: a change reached nmcli:" >&2; cat "$fake/log" >&2; exit 1; }

# an adapter without a cable, with no profile yet
ans "-t -f DEVICE,TYPE,STATE device" 'wlan0:wifi:connected
usb0:ethernet:unmanaged
enu1u1:ethernet:unavailable'
ans "-g GENERAL.DRIVER device show enu1u1" 'r8152'
# not yet in sysfs (as a veth would be): skipped
eq "$(run get)" '{"available":true,"present":false}'
sysdev enu1u1
ans "-t -f GENERAL.HWADDR device show enu1u1" 'GENERAL.HWADDR:00:00:5E:00:53:01'
ans "-t -f GENERAL.HWADDR,CAPABILITIES.SPEED,WIRED-PROPERTIES.CARRIER,IP4.ADDRESS,IP4.GATEWAY,IP4.DNS,IP6.ADDRESS,IP6.GATEWAY,IP6.DNS device show enu1u1" 'GENERAL.HWADDR:00:00:5E:00:53:01
CAPABILITIES.SPEED:unknown
WIRED-PROPERTIES.CARRIER:off'
eq "$(run get)" '{"available":true,"present":true,"device":"enu1u1","state":"unavailable","carrier":false,"speed":0,"mac":"00:00:5E:00:53:01","ipv4":[],"gateway4":"","ipv6":[],"gateway6":"","dns":[],"profile":false}'

# connected on "Wired connection 1"
uuid=0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0
ans "-t -f DEVICE,TYPE,STATE device" 'enu1u1:ethernet:connected
wlan0:wifi:connected'
ans "-g GENERAL.CON-UUID device show enu1u1" "$uuid"
ans "-t -f GENERAL.HWADDR,CAPABILITIES.SPEED,WIRED-PROPERTIES.CARRIER,IP4.ADDRESS,IP4.GATEWAY,IP4.DNS,IP6.ADDRESS,IP6.GATEWAY,IP6.DNS device show enu1u1" 'GENERAL.HWADDR:00:00:5E:00:53:01
CAPABILITIES.SPEED:1000 Mb/s
WIRED-PROPERTIES.CARRIER:on
IP4.ADDRESS[1]:192.168.1.50/24
IP4.GATEWAY:192.168.1.1
IP4.DNS[1]:192.168.1.1
IP6.ADDRESS[1]:fd00::50/64
IP6.ADDRESS[2]:fe80::2e0:4cff:fe68:1/64
IP6.GATEWAY:fe80::1
IP6.DNS[1]:fd00::1'
# the values apply() reads first, to put back if the profile does not come up
ans "-t -f ipv4.method,ipv4.addresses,ipv4.gateway,ipv4.dns connection show $uuid" 'ipv4.method:auto
ipv4.addresses:
ipv4.gateway:--
ipv4.dns:'
ans "-t -f ipv6.method,ipv6.addresses,ipv6.gateway,ipv6.dns connection show $uuid" 'ipv6.method:auto
ipv6.addresses:
ipv6.gateway:--
ipv6.dns:'
ans "-t -f 802-3-ethernet.mtu connection show $uuid" '802-3-ethernet.mtu:auto'
ans "-t -f connection.metered connection show $uuid" 'connection.metered:unknown'
ans "-t -f ipv4.method,ipv4.addresses,ipv4.gateway,ipv4.dns,ipv6.method,ipv6.addresses,ipv6.gateway,ipv6.dns,802-3-ethernet.mtu,connection.metered connection show $uuid" 'ipv4.method:auto
ipv4.addresses:
ipv4.gateway:--
ipv4.dns:
ipv6.method:auto
ipv6.addresses:
ipv6.gateway:--
ipv6.dns:
802-3-ethernet.mtu:auto
connection.metered:unknown'
want='{"available":true,"present":true,"device":"enu1u1","state":"connected","carrier":true,"speed":1000,"mac":"00:00:5E:00:53:01","ipv4":["192.168.1.50/24"],"gateway4":"192.168.1.1","ipv6":["fd00::50/64","fe80::2e0:4cff:fe68:1/64"],"gateway6":"fe80::1","dns":["192.168.1.1","fd00::1"],"profile":true,"method4":"auto","addr4":"","gw4":"","dns4":"","method6":"auto","addr6":"","gw6":"","dns6":"","mtu":0,"metered":"auto"}'
eq "$(run get)" "$want"

# static IPv4: checked, written to the active profile, and the profile brought up again
nolog
eq "$(run ipv4 manual 192.168.1.20/24 192.168.1.1 1.1.1.1,9.9.9.9)" "$want"
has "connection modify $uuid ipv4.method manual ipv4.addresses 192.168.1.20/24 ipv4.gateway 192.168.1.1 ipv4.dns 1.1.1.1,9.9.9.9"
has "-w 10 connection up $uuid"
nolog
run ipv4 manual 10.0.0.5/8 - - >/dev/null
has "connection modify $uuid ipv4.method manual ipv4.addresses 10.0.0.5/8 ipv4.gateway  ipv4.dns "
# back to DHCP clears the static values
nolog
run ipv4 auto >/dev/null
has "connection modify $uuid ipv4.method auto ipv4.addresses  ipv4.gateway  ipv4.dns "
# bad input never reaches nmcli
nolog
eq "$(run ipv4 manual 192.168.1.20 192.168.1.1 -)" '{"error":"the address needs a prefix, like 192.168.1.20/24"}'
eq "$(run ipv4 manual 192.168.1.20/24 192.168.2.1 -)" '{"error":"the gateway must be in the same subnet as the address"}'
eq "$(run ipv4 manual 192.168.1.20/24 192.168.1.20 -)" '{"error":"the gateway must be in the same subnet as the address"}'
eq "$(run ipv4 manual 192.168.1.0/24 - -)" '{"error":"that address is the network or broadcast address"}'
eq "$(run ipv4 manual 192.168.1.255/24 - -)" '{"error":"that address is the network or broadcast address"}'
eq "$(run ipv4 manual 300.1.1.1/24 - -)" '{"error":"the address needs a prefix, like 192.168.1.20/24"}'
eq "$(run ipv4 manual 192.168.1.20/33 - -)" '{"error":"the address needs a prefix, like 192.168.1.20/24"}'
eq "$(run ipv4 manual fd00::1/64 - -)" '{"error":"the address needs a prefix, like 192.168.1.20/24"}'
eq "$(run ipv4 manual 192.168.1.20/24 - 1.1.1.1,nope)" '{"error":"bad DNS server"}'
eq "$(run ipv4 manual 192.168.1.20/24 - 1.1.1.1,1.0.0.1,8.8.8.8,8.8.4.4,9.9.9.9)" '{"error":"one to four DNS servers"}'
eq "$(run ipv4 manual 192.168.1.20/24 x -)" '{"error":"bad gateway"}'
eq "$(run ipv4 manual 192.168.1.20/24)" '{"error":"bad value"}'
eq "$(run ipv4 manual 127.0.0.2/8 - -)" '{"error":"that address cannot be used (loopback, multicast or reserved)"}'
eq "$(run ipv4 manual 224.0.0.5/24 - -)" '{"error":"that address cannot be used (loopback, multicast or reserved)"}'
eq "$(run ipv4 manual 240.0.0.5/24 - -)" '{"error":"that address cannot be used (loopback, multicast or reserved)"}'
eq "$(run ipv4 manual 0.0.0.0/32 - -)" '{"error":"that address cannot be used (loopback, multicast or reserved)"}'
eq "$(run ipv4 manual 192.168.1.20/0 - -)" '{"error":"bad prefix"}'
eq "$(run ipv4 manual 192.168.1.20/24 192.168.1.255 -)" '{"error":"that gateway cannot be used"}'
eq "$(run ipv4 manual 192.168.1.20/24 192.168.1.0 -)" '{"error":"that gateway cannot be used"}'
eq "$(run ipv4 manual 192.168.1.20/32 192.168.1.1 -)" '{"error":"a /32 address takes no gateway"}'
eq "$(run ipv4 manual 192.168.1.20/24 - 127.0.0.53)" '{"error":"bad DNS server"}'
eq "$(run ipv4 manual 192.168.1.20/24 - 0.0.0.0)" '{"error":"bad DNS server"}'
eq "$(run ipv4 manual 192.168.1.20/24 - 224.0.0.251)" '{"error":"bad DNS server"}'
eq "$(run ipv4 dhcp)" '{"error":"bad value"}'
[[ ! -e $fake/log ]] || { echo "FAIL: a bad value reached nmcli" >&2; cat "$fake/log" >&2; exit 1; }

# IPv6: manual with a link-local gateway, disabled
nolog
run ipv6 manual fd00::20/64 fe80::1 fd00::1 >/dev/null
has "connection modify $uuid ipv6.method manual ipv6.addresses fd00::20/64 ipv6.gateway fe80::1 ipv6.dns fd00::1"
eq "$(run ipv6 manual fd00::20/64 fd01::1 -)" '{"error":"the gateway must be in the same subnet as the address"}'
eq "$(run ipv6 manual 192.168.1.20/24 - -)" '{"error":"the address needs a prefix, like fd00::20/64"}'
nolog
eq "$(run ipv6 manual fd00::20/0 - -)" '{"error":"bad prefix"}'
eq "$(run ipv6 manual fd00::20/129 - -)" '{"error":"the address needs a prefix, like fd00::20/64"}'
eq "$(run ipv6 manual ::1/128 - -)" '{"error":"that address cannot be used (loopback, multicast or reserved)"}'
eq "$(run ipv6 manual ff02::1/64 - -)" '{"error":"that address cannot be used (loopback, multicast or reserved)"}'
eq "$(run ipv6 manual fd00::20/64 fe80::1%enu1u1 -)" '{"error":"no %zone in addresses"}'
eq "$(run ipv6 manual fd00::20/64 - fe80::1%eth0)" '{"error":"no %zone in addresses"}'
eq "$(run ipv6 manual fd00::20/64 - ::1)" '{"error":"bad DNS server"}'
[[ ! -e $fake/log ]] || { echo "FAIL: a bad value reached nmcli" >&2; cat "$fake/log" >&2; exit 1; }
nolog
run ipv6 disabled >/dev/null
has "connection modify $uuid ipv6.method disabled ipv6.addresses  ipv6.gateway  ipv6.dns "
eq "$(run ipv4 disabled)" '{"error":"bad value"}'

# MTU and metered
nolog
run mtu 1400 >/dev/null; has "connection modify $uuid 802-3-ethernet.mtu 1400"
run mtu 0 >/dev/null; has "connection modify $uuid 802-3-ethernet.mtu 0"
eq "$(run mtu 100)" '{"error":"the MTU is 0 (automatic) or 576 to 9000"}'
eq "$(run mtu 9001)" '{"error":"the MTU is 0 (automatic) or 576 to 9000"}'
eq "$(run mtu x)" '{"error":"the MTU is 0 (automatic) or 576 to 9000"}'
run metered yes >/dev/null; has "connection modify $uuid connection.metered yes"
run metered auto >/dev/null; has "connection modify $uuid connection.metered unknown"

# the profile does not come up after the change: the old values go back and it is brought up again
nolog
echo 1 > "$fake/$(key "-w 10 connection up $uuid").fail"
eq "$(run ipv4 manual 192.168.1.20/24 192.168.1.1 -)" '{"error":"not applied, restored the previous settings"}'
has "connection modify $uuid ipv4.method manual ipv4.addresses 192.168.1.20/24 ipv4.gateway 192.168.1.1 ipv4.dns "
has "connection modify $uuid ipv4.method auto ipv4.addresses  ipv4.gateway  ipv4.dns "
[[ $(grep -c "^-w 10 connection up $uuid\$" "$fake/log") == 2 ]] || { echo "FAIL: not brought up twice" >&2; cat "$fake/log" >&2; exit 1; }
nolog
echo 1 > "$fake/$(key "-w 10 connection up $uuid").fail"
run mtu 1400 >/dev/null; has "connection modify $uuid 802-3-ethernet.mtu 0"
# it does not come up even then
: > "$fake/$(key "-w 10 connection up $uuid").fail"
nolog
eq "$(run metered yes)" '{"error":"not applied: previous settings restored, but the link did not come back up"}'
has "connection modify $uuid connection.metered unknown"
rm "$fake/$(key "-w 10 connection up $uuid").fail"
# the restore itself is refused: not brought up again
nolog
echo 1 > "$fake/$(key "-w 10 connection up $uuid").fail"
: > "$fake/$(key "connection modify $uuid connection.metered unknown").fail"
eq "$(run metered yes)" '{"error":"not applied, and the previous settings could not be brought back"}'
rm "$fake/$(key "connection modify $uuid connection.metered unknown").fail"
[[ $(grep -c "^-w 10 connection up $uuid\$" "$fake/log") == 1 ]] || { echo "FAIL: brought up after a refused restore" >&2; cat "$fake/log" >&2; exit 1; }
eq "$(run metered maybe)" '{"error":"bad value"}'

# connect and disconnect the device
nolog
run down >/dev/null; has "-w 10 device disconnect enu1u1"
run up >/dev/null; has "-w 10 connection up $uuid ifname enu1u1"

# disconnected, no active profile: a saved wired profile for another adapter is skipped, one for any is used
rm "$fake/$(key "-g GENERAL.CON-UUID device show enu1u1")"
ans "-t -f DEVICE,TYPE,STATE device" 'enu1u1:ethernet:disconnected'
other=11111111-2222-3333-4444-555555555555
ans "-t -f UUID,TYPE connection show" "$other:802-3-ethernet
22222222-2222-3333-4444-555555555555:802-11-wireless
$uuid:802-3-ethernet"
f="connection.interface-name,802-3-ethernet.mac-address,match.interface-name"
ans "-t -f $f connection show $other" 'connection.interface-name:enx001122334455
802-3-ethernet.mac-address:
match.interface-name:'
# bound to another adapter's hardware address
mac=44444444-2222-3333-4444-555555555555
ans "-t -f $f connection show $mac" 'connection.interface-name:
802-3-ethernet.mac-address:00:00:5e:00:53:55
match.interface-name:'
# matched by interface-name patterns
mat=55555555-2222-3333-4444-555555555555
ans "-t -f $f connection show $mat" 'connection.interface-name:
802-3-ethernet.mac-address:
match.interface-name:enu*'
ans "-t -f UUID,TYPE connection show" "$other:802-3-ethernet
22222222-2222-3333-4444-555555555555:802-11-wireless
$mac:802-3-ethernet
$mat:802-3-ethernet
$uuid:802-3-ethernet"
# bound to this adapter's address (other case): used
ans "-t -f $f connection show $uuid" 'connection.interface-name:
802-3-ethernet.mac-address:00:00:5e:00:53:01
match.interface-name:'
nolog
run ipv4 auto >/dev/null
has "connection modify $uuid ipv4.method auto ipv4.addresses  ipv4.gateway  ipv4.dns "
! grep -q "connection up" "$fake/log" || { echo "FAIL: a disconnected adapter was brought up" >&2; exit 1; }
! grep -q -e "$mac" -e "$mat" -e "$other" "$fake/log" || { echo "FAIL: a profile for another adapter was changed" >&2; exit 1; }
nolog
run up >/dev/null; has "-w 10 connection up $uuid ifname enu1u1"
# no saved profile at all: one is made
ans "-t -f UUID,TYPE connection show" "$other:802-3-ethernet"
new=33333333-2222-3333-4444-555555555555
ans "-t -f 802-3-ethernet.mtu connection show $new" '802-3-ethernet.mtu:auto'
nolog
run up >/dev/null; has "-w 10 device connect enu1u1"
ans "connection add type ethernet ifname enu1u1 con-name Ethernet connection.autoconnect no" "Connection 'Ethernet' ($new) successfully added."
nolog
run mtu 1500 >/dev/null
has "connection add type ethernet ifname enu1u1 con-name Ethernet connection.autoconnect no"
# autoconnect goes on with the change, so the first activation already has it
has "connection modify $new 802-3-ethernet.mtu 1500 connection.autoconnect yes"

# the driver query fails: skipped; a veth (no device in sysfs) next to it: skipped
ans "-t -f DEVICE,TYPE,STATE device" 'veth0:ethernet:connected
enu1u1:ethernet:disconnected'
ans "-g GENERAL.DRIVER device show veth0" 'veth'
: > "$fake/$(key "-g GENERAL.DRIVER device show enu1u1").fail"
eq "$(run get)" '{"available":true,"present":false}'

eq "$(run)" '{"error":"usage: get|up|down|ipv4|ipv6|mtu|metered"}'
eq "$(run reboot)" '{"error":"usage: get|up|down|ipv4|ipv6|mtu|metered"}'
echo "ethernet backend: ok"
