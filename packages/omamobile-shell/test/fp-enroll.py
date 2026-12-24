# SPDX-License-Identifier: MIT
# Tests for bin/omamobile-fp-enroll's pure helpers; no D-Bus needed. Run by test/all.
import importlib.machinery
import importlib.util
import contextlib
import json
import os
import sys
import tempfile

here = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("fp_enroll", os.path.join(here, "..", "bin", "omamobile-fp-enroll"))
spec = importlib.util.spec_from_loader("fp_enroll", loader)
enroll = importlib.util.module_from_spec(spec)
loader.exec_module(enroll)

failed = 0


def check(name, fn):
    global failed
    try:
        fn()
        print("ok - fp enroll: " + name)
    except AssertionError as error:
        failed += 1
        print("not ok - fp enroll: %s\n  %s" % (name, error), file=sys.stderr)


def fingers():
    assert enroll.next_finger([]) == "right-index-finger"
    assert enroll.next_finger(["right-index-finger"]) == "left-index-finger"
    assert enroll.next_finger(["right-index-finger", "left-index-finger"]) == "right-thumb"
    assert enroll.next_finger(list(enroll.FINGERS)) is None
    # at most MAX_FINGERS (5): a sixth is refused, whatever the names
    assert enroll.MAX_FINGERS == 5
    assert enroll.next_finger(list(enroll.FINGERS[:4])) == "right-middle-finger"
    assert enroll.next_finger(list(enroll.FINGERS[:5])) is None
    assert enroll.next_finger(list(enroll.FINGERS[5:])) is None
    # a removed finger's name is free again
    assert enroll.next_finger(["right-index-finger", "right-thumb"]) == "left-index-finger"
    assert len(set(enroll.FINGERS)) == 10


def results():
    assert enroll.final_status("enroll-completed") == (True, True)
    assert enroll.final_status("enroll-stage-passed") == (False, False)
    assert enroll.final_status("enroll-retry-scan") == (False, False)
    for result in ("enroll-failed", "enroll-data-full", "enroll-disconnected",
                   "enroll-unknown-error", "enroll-duplicate"):
        assert enroll.final_status(result) == (True, False), result


def errors():
    assert enroll.error_kind("net.reactivated.Fprint.Error.AlreadyInUse") == "busy"
    assert enroll.error_kind("net.reactivated.Fprint.Error.PermissionDenied") == "denied"
    assert enroll.error_kind("net.reactivated.Fprint.Error.NoSuchDevice") == "no-device"
    assert enroll.error_kind("org.freedesktop.DBus.Error.ServiceUnknown") == "no-device"
    assert enroll.error_kind("net.reactivated.Fprint.Error.Internal") == "failed"


def commands():
    assert enroll.parse_command('{"cmd": "cancel"}') == {"cmd": "cancel"}
    assert enroll.parse_command("cancel") is None
    assert enroll.parse_command('{"event": "x"}') is None


def usage():
    assert enroll.main(["bogus"]) == 2
    # delete takes exactly one known finger name; anything else is refused before D-Bus (dbus is
    # poisoned here, so reaching it would raise, not return 2)
    saved_dbus = sys.modules.get("dbus", "absent")
    sys.modules["dbus"] = None
    try:
        for argv in (["delete"], ["delete", "thumb"], ["delete", "right-thumb", "x"],
                     ["delete", "../right-thumb"], ["list", "right-thumb"], ["delete-all", "right-thumb"], ["list", "a", "b"]):
            assert enroll.main(argv) == 2, argv
    finally:
        if saved_dbus == "absent":
            del sys.modules["dbus"]
        else:
            sys.modules["dbus"] = saved_dbus


def names():
    E = enroll
    # the phone on 12-06: four prints from before names existed -> Finger 1..4 in FINGERS order
    have = ["right-thumb", "left-index-finger", "right-index-finger", "left-thumb"]
    store = E.reconcile({}, have)
    rows = E.entries(store, have)
    assert [r["finger"] for r in rows] == ["right-index-finger", "left-index-finger", "right-thumb", "left-thumb"], rows
    assert [r["name"] for r in rows] == ["Finger 1", "Finger 2", "Finger 3", "Finger 4"], rows
    # stored at once: removing Finger 2 doesn't renumber the others
    store = E.reconcile(store, ["right-thumb", "right-index-finger", "left-thumb"])
    assert [r["name"] for r in E.entries(store, list(store))] == ["Finger 1", "Finger 3", "Finger 4"]
    # the next enroll takes the free name, a fresh time, and sorts last
    store = E.record_enroll(store, "left-index-finger", 100)
    rows = E.entries(store, list(store))
    assert rows[-1] == {"finger": "left-index-finger", "name": "Finger 2", "enrolled_at": 100}, rows
    # a reused slot never keeps the old print's name
    store["left-thumb"]["name"] = "Work"
    store = E.record_enroll(store, "left-thumb", 200)
    assert store["left-thumb"] == {"name": "Finger 4", "enrolled_at": 200}, store
    # names are cleaned: one line, no control characters, at most NAME_MAX
    assert E.clean_name("  My\n\tthumb\x00 ") == "My thumb"
    assert E.clean_name("x" * 80) == "x" * E.NAME_MAX
    assert E.clean_name(" \n ") == ""
    # junk in the file is dropped, not trusted
    assert E.valid_store({"left-thumb": {"name": "A", "enrolled_at": 5}, "../x": {"name": "B"},
                          "right-thumb": "nope", "left-index-finger": {"name": " ", "enrolled_at": 1},
                          "right-index-finger": {"name": "C", "enrolled_at": True}}) == \
        {"left-thumb": {"name": "A", "enrolled_at": 5}, "right-index-finger": {"name": "C", "enrolled_at": 0}}
    assert E.valid_store([1, 2]) == {}
    # a time that isn't a finite number reads as 0, so the list stays valid JSON
    assert E.valid_store({"left-thumb": {"name": "A", "enrolled_at": float("inf")}}) == {"left-thumb": {"name": "A", "enrolled_at": 0}}


def names_file():
    E = enroll
    d = tempfile.mkdtemp()
    path = os.path.join(d, "state", "omamobile", "fingerprint-names.json")
    assert E.load_names(path) == {}
    E.update_names(path, lambda old: E.reconcile(old, ["right-index-finger", "left-thumb"]))
    assert json.load(open(path)) == {"left-thumb": {"enrolled_at": 0, "name": "Finger 2"},
                                     "right-index-finger": {"enrolled_at": 0, "name": "Finger 1"}}
    assert E.rename(path, "left-thumb", "  Thumb ") == "Thumb"
    assert E.load_names(path)["left-thumb"]["name"] == "Thumb"
    # an empty name gives the default back; an unknown finger is refused
    assert E.rename(path, "left-thumb", "") == "Finger 2"
    assert E.rename(path, "right-thumb", "X") is None
    # names stay unique
    assert E.rename(path, "left-thumb", "Finger 1") == "Finger 1 (2)"
    # a corrupt file reads as empty and is replaced whole
    open(path, "w").write("{not json")
    assert E.load_names(path) == {}
    E.update_names(path, lambda old: E.reconcile(old, ["left-thumb"]))
    assert E.load_names(path) == {"left-thumb": {"name": "Finger 1", "enrolled_at": 0}}
    assert not [n for n in os.listdir(os.path.dirname(path)) if n.endswith(".tmp")]
    # a file that can't be written: no false "renamed", no temp file left
    ro = os.path.join(d, "ro")
    os.makedirs(ro)
    E.update_names(os.path.join(ro, "n.json"), lambda old: {"left-thumb": {"name": "Finger 1", "enrolled_at": 0}})
    os.chmod(ro, 0o500)
    try:
        if os.access(ro, os.W_OK):   # root ignores the mode
            pass
        else:
            assert E.rename(os.path.join(ro, "n.json"), "left-thumb", "X") is None
            assert sorted(os.listdir(ro)) == ["n.json", "n.json.lock"], os.listdir(ro)
    finally:
        os.chmod(ro, 0o700)
    # rename runs without D-Bus (dbus poisoned), through main
    os.environ["OMAMOBILE_FP_NAMES"] = path
    saved_dbus = sys.modules.get("dbus", "absent")
    sys.modules["dbus"] = None
    try:
        with open(os.devnull, "w") as quiet, contextlib.redirect_stdout(quiet), contextlib.redirect_stderr(quiet):
            codes = [E.main(["rename", "left-thumb", "Left"]), E.main(["rename", "left-index-finger", "Nope"]),
                     E.main(["rename", "../left-thumb", "x"]), E.main(["rename", "left-thumb"])]
        assert codes == [0, 1, 2, 2], codes
    finally:
        del os.environ["OMAMOBILE_FP_NAMES"]
        if saved_dbus == "absent":
            del sys.modules["dbus"]
        else:
            sys.modules["dbus"] = saved_dbus
    assert E.load_names(path)["left-thumb"]["name"] == "Left"


check("the next free finger, index fingers first", fingers)
check("names: Finger N in enroll order, stable after a remove, fresh per enroll", names)
check("fprintd results that end an enrollment", results)
check("D-Bus errors become kinds the plugin words", errors)
check("stdin commands parse, junk doesn't", commands)
devnull = open(os.devnull, "w")
check("the names file: atomic, corrupt reads empty, rename without D-Bus", names_file)
sys.stderr, saved = devnull, sys.stderr
try:
    check("an unknown mode is refused", usage)
finally:
    sys.stderr = saved
sys.exit(1 if failed else 0)
