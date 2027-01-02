<!-- SPDX-License-Identifier: MIT -->
# Orange France carrier settings (MCC/MNC 208/01)

UNTESTED (needs phone). Values below come from public sources only.
Nothing here was checked on an Orange SIM or on this phone.

The default dodge NetworkManager profile stays APN `internet`. This
profile is optional and is not installed by `device/dodge/modem/install`.
With an Orange SIM, as root from `device/dodge/modem`:

    install -m 600 orange-fr-cellular.nmconnection /etc/NetworkManager/system-connections/
    nmcli connection reload

It connects only with an Orange France SIM (`sim-operator-id=20801`) and
ranks above the default profile.

IMS settings for Orange France wait on `imsd`. They are not in this
change.

## Identity

| Field | Value | Source |
| --- | --- | --- |
| MCC | 208 | Orange assistance, Samsung Android 14 APN check (updated 2026-02-17) |
| MNC | 01 | same |
| Operator | Orange France | same |

https://assistance.orange.fr/article/comment-verifier-le-parametrage-internet-et-d-envoi-des-mms-sur-votre-mobile-samsung-sous-android-14_965272

## Which APN is authoritative

Orange's current smartphone assistance pages (Android 14 Orange World
profile) give APN `orange`, username `orange`, password `orange`,
MMSC `http://mms.orange.fr`, APN protocol IPv6, roaming protocol
IPv4v6. That is the profile a phone is expected to use.

GNOME `mobile-broadband-provider-info` (`serviceproviders.xml`, Orange,
MCC 208 MNC 01 and 00) lists:

- `orange.fr` as "Orange Internet" (usage internet)
- `orange` as "No Contract / Mobicarte" (usage internet, username
  and password `orange`)
- `orange-acte` as "Orange MMS" (usage mms, MMSC `http://mms.orange.fr`,
  proxy `192.168.10.200:8080`)

Orange's Airbox / router assistance pages use APN `orange.fr` for
those devices, not for a phone. The optional phone profile therefore
uses `orange`, matching Orange's smartphone pages. `orange.fr` remains
the provider-info "Orange Internet" value and the router APN. Which
one a live Orange SIM actually accepts is UNTESTED (needs phone).

## Data

| Field | Value | Source |
| --- | --- | --- |
| APN | `orange` | Orange assistance, Samsung Android 14 |
| Username | `orange` | same |
| Password | `orange` | same |
| Authentication | PAP | same |
| APN protocol | IPv6 | same |
| Roaming protocol | IPv4v6 | same |
| APN type | `default,dun,supl,mms,xcap` | same |

Config file:

- `device/dodge/modem/orange-fr-cellular.nmconnection`

The NetworkManager profile enables both IPv4 and IPv6 (`method=auto`,
`route-metric=700`), matching `omamobile-cellular.nmconnection`.
Roaming is IPv4v6, so IPv4 is not disabled.

## MMS

dodge does not ship `mmsd-tng`. `docs/TELEPHONY-APPS-PLAN.md` treats
mmsd-tng as a later, optional client (AUR-only on the reference
phone; not installed). This change therefore ships no MMS settings
file.

If an owner later installs mmsd-tng, that daemon writes
`$HOME/.mms/modemmanager/mms` with keys `CarrierMMSC`,
`CarrierMMSProxy` and `MMS_APN` (mmsd-tng README). Orange's
smartphone pages give MMSC `http://mms.orange.fr` and no MMS proxy.
Those would be optional mmsd-tng settings, not a dodge package file.

UNTESTED (needs phone): Orange data, MMS, and whether the live APN
is `orange` or `orange.fr`.
