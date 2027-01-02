#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The plugins' string catalogs (plugins/<id>/i18n/<code>.json), read by
Omarchy's Commons.Translations. For each plugin that has one:

- every key the plugin's QML and JS look up is in en.json, and every key in
  en.json is looked up (a lookup is strings.t/tn("key"), tr/trn("key") or
  t("key", English) in a JS model; keys built at run time, as TilesModel's
  "tile." + id, are listed in DYNAMIC);
- every other language's keys are in en.json, with the same %1-style holes
  and, for a plural entry, plural forms only;
- an English fallback written beside a key (t or tr("key", "English"), in
  QML or JS, or a JS model's tn("key", n, "one", "other") for a plural) is
  en.json's text, so the node tests (which run without a catalog) see what
  the phone shows in English; the same holds for a run-time key's English,
  as a tile's label in TilesModel.
Run by test/all."""
import json
import pathlib
import re
import sys

here = pathlib.Path(__file__).resolve().parent
plugins = here.parent / "plugins"

LOOKUP = re.compile(r'(?:\.t|\.tn|\btr|\btrn|\btn|\bt|\benglish\))\(\s*"([A-Za-z](?:[\w.-]*[\w-])?)"')
FALLBACK = re.compile(r'(?:\bt|\btr)\(\s*"([A-Za-z][\w.-]*)",\s*"((?:[^"\\]|\\.)*)"')
PLURAL_FALLBACK = re.compile(r'\btn\(\s*"([A-Za-z][\w.-]*)",[^"]*"((?:[^"\\]|\\.)*)",\s*"((?:[^"\\]|\\.)*)"\)')
HOLES = re.compile(r"%\d")
PLURAL_FORMS = {"zero", "one", "two", "few", "many", "other"}
# Keys built at run time: plugin -> {prefix: (source, pattern)}. A match is
# one id, a list of quoted ids, or (id, English text), whose text is then
# checked against en.json too.
DYNAMIC = {
    "omamobile.quicksettings": {"tile.": ("TilesModel.js", re.compile(r'\{\s*id:\s*"([\w-]+)",\s*label:\s*"((?:[^"\\]|\\.)*)"'))},
    "omamobile.home": {"widget.": ("HomeModel.js", re.compile(r'var BASE_TYPES = \[([^\]]*)\]'))},
    "omamobile.fingerprint": {"finger.": ("SensorModel.js", re.compile(r'var FINGERS = \[([^\]]*)\]'))},
}

failures = []


def fail(message):
    failures.append(message)


def holes(value):
    if isinstance(value, dict):
        return sorted({h for v in value.values() for h in HOLES.findall(v)})
    return sorted(set(HOLES.findall(value)))


for directory in sorted(plugins.glob("*/i18n")):
    plugin = directory.parent
    name = plugin.name
    try:
        english = json.loads((directory / "en.json").read_text())
    except (OSError, ValueError) as e:
        fail(f"{name}: en.json: {e}")
        continue
    sources = sorted(plugin.glob("*.qml")) + sorted(plugin.glob("*.js"))
    used = set()
    for source in sources:
        text = source.read_text()
        used |= set(LOOKUP.findall(text))
        for key, fallback in FALLBACK.findall(text):
            want = english.get(key)
            if isinstance(want, dict):
                want = want.get("other")
            if want is not None and json.loads(f'"{fallback}"') != want:
                fail(f"{name}: {source.name}: {key}'s English {fallback!r} is not en.json's {want!r}")
        for key, one, other in PLURAL_FALLBACK.findall(text):
            want = english.get(key)
            have = {"one": json.loads(f'"{one}"'), "other": json.loads(f'"{other}"')}
            if want is not None and want != have:
                fail(f"{name}: {source.name}: {key}'s English {have!r} is not en.json's {want!r}")
    for prefix, (file, pattern) in DYNAMIC.get(name, {}).items():
        for match in pattern.findall((plugin / file).read_text()):
            if isinstance(match, tuple):
                i, label = match
                used.add(prefix + i)
                want = english.get(prefix + i)
                if want is not None and json.loads(f'"{label}"') != want:
                    fail(f"{name}: {file}: {prefix + i}'s English {label!r} is not en.json's {want!r}")
                continue
            used |= {prefix + i for i in (re.findall(r'"([\w-]+)"', match) if '"' in match else [match])}
    for key in sorted(used - english.keys()):
        fail(f"{name}: {key} is looked up but not in en.json")
    for key in sorted(english.keys() - used):
        fail(f"{name}: en.json's {key} is never looked up")
    for path in sorted(directory.glob("*.json")):
        if path.name == "en.json":
            continue
        try:
            catalog = json.loads(path.read_text())
        except ValueError as e:
            fail(f"{name}: {path.name}: {e}")
            continue
        for key, value in catalog.items():
            if key not in english:
                fail(f"{name}: {path.name}: {key} is not in en.json")
                continue
            if isinstance(english[key], dict) != isinstance(value, dict):
                fail(f"{name}: {path.name}: {key} is {'a plural' if isinstance(value, dict) else 'a string'} in one catalog only")
                continue
            if isinstance(value, dict) and (not value.keys() <= PLURAL_FORMS or "other" not in value):
                fail(f"{name}: {path.name}: {key} needs CLDR plural forms with other")
            if holes(value) != holes(english[key]):
                fail(f"{name}: {path.name}: {key} has holes {holes(value)}, en.json {holes(english[key])}")
    print(f"ok - i18n catalogs: {name} ({len(english)} strings, "
          + ", ".join(p.stem for p in sorted(directory.glob("*.json"))) + ")")

# The allow sheet's warnings: every risk owl/phone.js can report is in
# HomeSheets' riskText table.
home = plugins / "omamobile.home"
if (home / "i18n").is_dir():
    risks = (home / "owl/phone.js").read_text()
    sheet = (home / "HomeSheets.qml").read_text()
    said = re.findall(r'says: "([^"]+)"', risks) + re.findall(r'\brisk\("[\w-]+", "([^"]+)"', risks)
    if not said:
        fail("omamobile.home: no risks found in owl/phone.js")
    for says in said:
        if f'"{says}": tr(' not in sheet:
            fail(f"omamobile.home: the risk {says!r} is not in HomeSheets' riskText")

for message in failures:
    print("not ok - " + message)
sys.exit(1 if failures else 0)
