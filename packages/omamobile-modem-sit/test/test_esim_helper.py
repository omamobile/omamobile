#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""omamobile-esim-helper (the eSIM page's root side) against a fake modem
(test_esim.FakeModem) and a fake lpac that speaks lpac's stdio driver through
the real bridge and replays lpac's JSON with made-up identifiers. No modem,
radio, network or eSIM access; nothing runs as root."""
import env  # noqa: F401  (paths and sys.path first)
import fcntl
import importlib.machinery
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

from test_esim import FakeModem   # first: it points the eSIM stack at the fake modem
import esim  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
HELPER = os.path.join(HERE, '..', 'lib', 'omamobile-esim-helper')
WRITE = os.path.join(HERE, '..', 'lib', 'omamobile-esim-helper-write')
RUN = os.environ['OMAMOBILE_SIT_RUN']

# Made-up identifiers: 89 followed by zeros, which no issuer hands out. The
# helper must never print any of them (only the ICCIDs' last four digits).
ICCID_ON, ICCID_OFF, ICCID_NEW = '89000000000000000012', '8900000000000000034', '89000000000000000078'
EID = '89000000000000000000000000000001'
AID_ON, AID_OFF, AID_NEW = ('A0000005591010FFFFFFFF8900001000', 'a0000005591010ffffffff8900001100',
                            'A0000005591010FFFFFFFF8900001200')
MATCHING_ID = 'TEST-0000-PLACEHOLDER-MATCHING-ID'
CODE = 'LPA:1$smdp.example.test$' + MATCHING_ID


def profile(iccid, aid, state, nickname, provider, name):
    return {'iccid': iccid, 'isdpAid': aid, 'profileState': state, 'profileNickname': nickname,
            'serviceProviderName': provider, 'profileName': name, 'iconType': 'none', 'icon': None,
            'profileClass': 'operational'}


PROFILES = [profile(ICCID_ON, AID_ON, 'enabled', 'Work line', 'Example Mobile', 'Example 1'),
            # a profile name carrying a long number: masked on the way out
            profile(ICCID_OFF, AID_OFF, 'disabled', None, 'Example Travel', 'Travel 8900000000000000000056')]
NEW = profile(ICCID_NEW, AID_NEW, 'disabled', None, 'Example New', 'New line')
INFO = {'eidValue': EID,
        'EuiccConfiguredAddresses': {'defaultDpAddress': None, 'rootDsAddress': 'lpa.ds.example.test'},
        'EUICCInfo2': {'profileVersion': '2.1.0', 'svn': '2.2.2', 'euiccFirmwareVer': '4.6.0',
                       'extCardResource': {'installedApplication': 0, 'freeNonVolatileMemory': 421888,
                                           'freeVolatileMemory': 3000},
                       'nested': [{'eid': EID, 'note': 'chip ' + EID}]}}
METADATA = {'iccid': ICCID_NEW, 'serviceProviderName': 'Example New', 'profileName': 'New line',
            'iconType': 'none', 'icon': None, 'profileClass': 'operational'}

FAKE_LPAC = textwrap.dedent('''\
    import json, os, signal, sys, time
    S = json.loads(os.environ.get("FAKE_LPAC") or "{}")
    argv = sys.argv[1:]
    got = []
    cancelled = False
    def on_int(_s, _f):
        global cancelled
        cancelled = True
        got.append("sigint")
    def out(obj):
        print(json.dumps(obj), flush=True)
    def progress(m, d=None):
        out({"type": "progress", "payload": {"code": 0, "message": m, "data": d}})
    def lpa(code, m, d):
        out({"type": "lpa", "payload": {"code": code, "message": m, "data": d}})
    def done(code=0):
        with open(os.environ["FAKE_LPAC_LOG"], "a") as f:
            f.write(json.dumps({"argv": argv, "got": got}) + "\\n")
        sys.exit(code)
    def ask(func, param=None):
        out({"type": "apdu", "payload": {"func": func, "param": param}})
        return json.loads(sys.stdin.readline())["payload"]
    def transmit():
        r = ask("transmit", "8%dE2910003BF2D00" % ch)
        assert r["data"] == "BF2D02A0009000", r
    # what lpac writes to stderr (curl's errors) must never be repeated
    print("fake lpac argv: " + " ".join(argv), file=sys.stderr, flush=True)
    for line in S.get("stderr", []):
        print(line, file=sys.stderr, flush=True)
    if S.get("garbage") or S.get("only_garbage"):
        print("garbage %s not json" % "''' + ICCID_ON + '''", flush=True)
    if S.get("only_garbage"):
        done(1)
    key = " ".join(argv[:2])
    assert ask("connect")["ecode"] == 0
    ch = ask("logic_channel_open", "''' + esim.ISD_R.hex().upper() + '''")["ecode"]
    transmit()
    def leave():
        ask("logic_channel_close", "%02X" % ch)
        ask("disconnect")
    def cancel_point():
        if cancelled:
            progress("es10b_cancel_session", "smdp.example.test")
            transmit()
            progress("es9p_cancel_session", "smdp.example.test")
            leave()
            lpa(-1, "cancelled", "")
            done(1)
    STEPS = ["es10b_get_euicc_challenge_and_info", "es9p_initiate_authentication",
             "es10b_authenticate_server", "es9p_authenticate_client", "es10b_prepare_download",
             "es9p_get_bound_profile_package", "es10b_load_bound_profile_package"]
    fail = S.get("fail", {}).get(key)
    if key == "profile download":
        signal.signal(signal.SIGINT, on_int)    # as lpac: just before step 1
        delay = S.get("delay", 0)
        for n, name in enumerate(STEPS, 1):
            if n == 5:
                progress("es8p_metadata_parse", S.get("metadata"))
                progress("preview", "y/n")
                c = sys.stdin.read(1)
                got.append("preview " + c)
                if c != "y":
                    cancelled = True
            cancel_point()
            progress(name, "smdp.example.test")
            if fail and fail[0] == name:
                progress("es10b_cancel_session", "smdp.example.test")
                leave()
                lpa(-1, fail[0], fail[1])
                done(1)
            transmit()
            time.sleep(S.get("final_delay", delay) if n == 7 else delay)
        leave()
        lpa(0, "success", {"seqNumber": 1, "iccid": S.get("new_iccid"),
                           "bppCommandId": "profileInstallationResult", "errorReason": "undefined"})
        done()
    leave()
    if fail:
        lpa(-1, fail[0], fail[1])
        done(1)
    if key == "profile list":
        lpa(0, "success", S.get("profiles", []))
    elif key == "chip info":
        lpa(0, "success", S.get("info"))
    else:
        lpa(0, "success", None)
    done()
''')

FORBIDDEN = re.compile(r'[0-9]{19,}|"iccid"|eidValue|"eid"|' + re.escape(MATCHING_ID))


def load_helper():
    loader = importlib.machinery.SourceFileLoader('omamobile_esim_helper_test', HELPER)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class HelperTests(unittest.TestCase):
    def setUp(self):
        self.tray = FakeModem(os.environ['OMAMOBILE_SIT_DEVICE'][5:], euicc=False)
        self.chip = FakeModem(os.environ['OMAMOBILE_SIT_DEVICE_ESIM'][5:], euicc=True)
        self.dir = tempfile.TemporaryDirectory()
        self.lpac = os.path.join(self.dir.name, 'lpac')
        with open(self.lpac, 'w') as f:
            f.write('#!' + sys.executable + '\n' + FAKE_LPAC)
        os.chmod(self.lpac, 0o755)
        self.log = os.path.join(self.dir.name, 'lpac.log')
        self.refused = os.path.join(self.dir.name, 'modem-refused')
        self.scenario = {'profiles': PROFILES, 'info': INFO}
        self.modem = 'on'
        # what root would read from systemd and the device tree; sitd runs
        self.board = 'google,gs201-cheetah'
        self.sitd = {'LoadState': 'loaded', 'ActiveState': 'active', 'UnitFileState': 'enabled'}
        for name in ('esim-restart-needed',):
            try:
                os.unlink(os.path.join(RUN, name))
            except FileNotFoundError:
                pass
        try:
            os.unlink(os.environ['OMAMOBILE_SIT_CONFIG'])
        except FileNotFoundError:
            pass

    def tearDown(self):
        self.tray.stop()
        self.chip.stop()
        self.dir.cleanup()

    def env(self):
        return dict(os.environ, OMAMOBILE_LPAC=self.lpac, FAKE_LPAC=json.dumps(self.scenario),
                    FAKE_LPAC_LOG=self.log, OMAMOBILE_ESIM_STATE=json.dumps(self.state()),
                    OMAMOBILE_MODEM_REFUSED=self.refused)

    def state(self):
        modem = {'on': ('loaded', 'active'), 'off': ('loaded', 'inactive'),
                 'masked': ('masked', 'inactive')}[self.modem]
        return {'board': self.board, 'omamobile-sitd.service': self.sitd,
                'omamobile-modem.service': {'LoadState': modem[0], 'ActiveState': modem[1],
                                            'UnitFileState': 'disabled'}}

    def clean(self, text):
        self.assertIsNone(FORBIDDEN.search(text), text)

    def run_helper(self, *args, stdin='', write=False):
        r = subprocess.run([sys.executable, WRITE if write else HELPER, *args], input=stdin,
                           capture_output=True, text=True, env=self.env(), timeout=60)
        self.clean(r.stdout)
        self.clean(r.stderr)
        self.assertNotIn('fake lpac', r.stderr)
        events = [json.loads(line) for line in r.stdout.splitlines()]
        self.assertTrue(events, r.stderr)
        self.assertIn(events[-1]['event'], ('result', 'error', 'busy'))
        return r, events

    def start(self, *args, write=True):
        return subprocess.Popen([sys.executable, WRITE if write else HELPER, *args], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1,
                                env=self.env())

    def send(self, proc, message):
        proc.stdin.write(json.dumps(message) + '\n')
        proc.stdin.flush()

    def until(self, proc, test):
        """Events up to and including the first that test() accepts."""
        seen = []
        while True:
            line = proc.stdout.readline()
            self.assertTrue(line, f'helper ended early: {seen}')
            self.clean(line)
            seen.append(json.loads(line))
            if test(seen[-1]):
                return seen

    def finish(self, proc):
        out, err = proc.communicate(timeout=60)
        self.clean(out)
        self.clean(err)
        self.assertNotIn('fake lpac', err)
        return proc.returncode, [json.loads(line) for line in out.splitlines()], err

    def lpac_runs(self):
        try:
            with open(self.log) as f:
                return [json.loads(line) for line in f]
        except FileNotFoundError:
            return []

    def argvs(self):
        return [run['argv'] for run in self.lpac_runs()]

    # -- reading

    def test_list_passes_the_allow_list_only(self):
        r, events = self.run_helper('list')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(events[-1]['event'], 'result')
        data = events[-1]['data']
        self.assertEqual(data[0], {'aid': AID_ON, 'state': 'enabled', 'nickname': 'Work line',
                                   'provider': 'Example Mobile', 'name': 'Example 1', 'class': 'operational',
                                   'iccid_tail': '0012'})
        self.assertEqual(data[1]['aid'], AID_OFF.upper())
        self.assertEqual(data[1]['iccid_tail'], '0034')
        self.assertEqual(data[1]['name'], 'Travel [hidden]')
        self.assertEqual(self.argvs(), [['profile', 'list']])

    def test_info_without_the_eid(self):
        r, events = self.run_helper('info')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(events[-1]['data'], {'free_memory': 421888, 'sgp22_version': '2.2.2',
                                              'profile_version': '2.1.0', 'firmware': '4.6.0'})
        self.assertEqual(self.argvs(), [['chip', 'info']])

    def test_notifications(self):
        r, events = self.run_helper('notifications', write=True)
        self.assertEqual((r.returncode, events[-1]['event']), (0, 'result'))
        self.assertEqual(self.argvs(), [['notification', 'process', '-a', '-r']])

    def test_scrub_reaches_nested_data_and_error_text(self):
        helper = load_helper()
        out = helper.scrub({'iccid': ICCID_ON, 'a': [{'eidValue': EID, 'x': 'id ' + EID}],
                            'detail': f'profile {ICCID_OFF}F not found, code {MATCHING_ID}'},
                           [MATCHING_ID])
        self.assertEqual(out, {'a': [{'x': 'id [hidden]'}], 'detail': 'profile [hidden]F not found, code [hidden]'})
        self.scenario['fail'] = {'profile list': ['es10c_get_profiles_info', f'ICCID {ICCID_ON} EID {EID}']}
        r, events = self.run_helper('list')
        self.assertEqual(r.returncode, 1)
        self.assertEqual((events[-1]['code'], events[-1]['stage']), ('chip', 'list'))
        self.assertEqual(events[-1]['detail'], 'ICCID [hidden] EID [hidden]')

    def test_output_that_is_not_json_is_never_echoed(self):
        self.scenario['only_garbage'] = True
        r, events = self.run_helper('list')
        self.assertEqual(r.returncode, 1)
        self.assertEqual(events[-1], {'event': 'error', 'stage': 'list', 'code': 'lpac', 'detail': 'unexpected output'})
        self.assertNotIn('garbage', r.stdout + r.stderr)
        self.scenario = dict(self.scenario, only_garbage=False, garbage=True)
        r, events = self.run_helper('list')
        self.assertEqual(r.returncode, 0)
        self.assertEqual(events[-1]['warnings'], [{'code': 'lpac', 'detail': 'unexpected output'}])
        self.assertNotIn('garbage', r.stdout + r.stderr)

    def test_probe_never_runs_lpac(self):
        r, events = self.run_helper('probe')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(events[-1]['data'], {'euicc': True, 'stack': 1, 'busy': None, 'sitd_esim_slot': False,
                                              'modem': 'on', 'restart_needed': False})
        self.assertEqual(self.lpac_runs(), [])
        self.assertEqual([i for i, _ in self.chip.requests], [esim.GET_SIM_STATUS])
        with open(os.environ['OMAMOBILE_SIT_CONFIG'], 'w') as f:
            f.write('[network]\nsim_slot = auto\n')
        self.assertTrue(self.run_helper('probe')[1][-1]['data']['sitd_esim_slot'])

    def test_probe_with_the_modem_off_or_refused_asks_the_modem_nothing(self):
        self.modem = 'off'
        data = self.run_helper('probe')[1][-1]['data']
        self.assertEqual((data['modem'], data['euicc'], data['busy']), ('off', None, None))
        with open(self.refused, 'w') as f:
            f.write('Modem held: two unclean ends\nmore\n')
        data = self.run_helper('probe')[1][-1]['data']
        self.assertEqual((data['modem'], data['modem_refused']), ('refused', 'Modem held: two unclean ends'))
        self.assertEqual(self.chip.requests + self.tray.requests, [])
        r, events = self.run_helper('list')
        self.assertEqual((r.returncode, events[-1]['code'], events[-1]['stage']), (1, 'refused', 'modem'))
        self.assertEqual(self.lpac_runs(), [])

    def test_no_euicc(self):
        self.sitd = {'LoadState': 'loaded', 'ActiveState': 'failed', 'UnitFileState': 'enabled'}
        self.chip.euicc = False
        self.assertFalse(self.run_helper('probe')[1][-1]['data']['euicc'])
        r, events = self.run_helper('list')
        self.assertEqual((r.returncode, events[-1]['code'], events[-1]['stage']), (1, 'chip', 'connect'))
        self.assertEqual(self.lpac_runs(), [])

    def test_stack_0_only_once_sitd_can_no_longer_start(self):
        """ipc0.lock free, the chip not on stack 1: while sitd runs, waits
        for the CP or may still start, nothing goes to stack 0 (its start
        takes that lock once and never retries); once it can't start any
        more, the tray is asked."""
        self.chip.euicc = False
        may_start = (('loaded', 'activating', 'enabled'), ('loaded', 'inactive', 'enabled'),
                     ('loaded', 'active', 'enabled'), ('loaded', 'inactive', 'static'), ('', '', ''))
        for load, active, enabled in may_start:
            self.sitd = {'LoadState': load, 'ActiveState': active, 'UnitFileState': enabled}
            data = self.run_helper('probe')[1][-1]['data']
            self.assertEqual((data['euicc'], data['busy']), (None, 'sitd'), self.sitd)
            r, events = self.run_helper('list')
            self.assertEqual((r.returncode, events), (0, [{'event': 'busy', 'by': 'sitd'}]), self.sitd)
            for args, stdin in ((('enable', AID_OFF), ''), (('delete', AID_OFF), '{"confirm":"delete"}\n'),
                                (('download',), json.dumps({'code': CODE}) + '\n'), (('notifications',), '')):
                r, events = self.run_helper(*args, write=True, stdin=stdin)
                self.assertEqual((r.returncode, events), (0, [{'event': 'busy', 'by': 'sitd'}]), args)
        self.assertEqual(self.tray.requests, [])
        self.assertEqual(self.lpac_runs(), [])
        for load, active, enabled in (('loaded', 'failed', 'enabled'), ('loaded', 'inactive', 'disabled'),
                                      ('masked', 'inactive', 'masked'), ('not-found', 'inactive', '')):
            self.sitd = {'LoadState': load, 'ActiveState': active, 'UnitFileState': enabled}
            self.tray.requests.clear()
            data = self.run_helper('probe')[1][-1]['data']
            self.assertEqual((data['euicc'], data['busy']), (False, None), self.sitd)
            self.assertEqual([i for i, _ in self.tray.requests], [esim.GET_SIM_STATUS], self.sitd)

    def test_unsupported_board_or_masked_modem_unit(self):
        for board, modem in (('google,gs201-cheetah', 'masked'), ('google,zumapro-tegu', 'on'),
                             ('google,gs101-raven', 'on'), ('', 'on')):
            self.board, self.modem = board, modem
            data = self.run_helper('probe')[1][-1]['data']
            self.assertEqual((data['modem'], data['euicc'], data['busy']), ('unsupported', None, None), board)
            r, events = self.run_helper('list')
            self.assertEqual((r.returncode, events[-1]['code'], events[-1]['stage']), (1, 'refused', 'modem'))
            r, events = self.run_helper('enable', AID_OFF, write=True)
            self.assertEqual((r.returncode, events[-1]['code'], events[-1]['stage']), (1, 'refused', 'modem'))
        self.assertEqual(self.chip.requests + self.tray.requests, [])
        self.assertEqual(self.lpac_runs(), [])

    # -- busy

    def test_busy_esim_and_sitd(self):
        fd = os.open(os.path.join(RUN, 'esim-gui.lock'), os.O_CREAT | os.O_RDWR, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            r, events = self.run_helper('list')
            self.assertEqual((r.returncode, events), (0, [{'event': 'busy', 'by': 'esim'}]))
            self.assertEqual(self.run_helper('probe')[1][-1]['data']['busy'], 'esim')
        finally:
            os.close(fd)
        held = esim.Stack(1)     # omamobile-esim in a terminal
        try:
            self.assertEqual(self.run_helper('list')[1], [{'event': 'busy', 'by': 'esim'}])
        finally:
            held.close()
        self.chip.euicc = False  # the eUICC on sitd's stack, which sitd holds
        held = esim.Stack(0)
        try:
            r, events = self.run_helper('list')
            self.assertEqual((r.returncode, events), (0, [{'event': 'busy', 'by': 'sitd'}]))
            self.assertEqual(self.run_helper('probe')[1][-1]['data']['busy'], 'sitd')
        finally:
            held.close()
        self.assertEqual(self.lpac_runs(), [])

    def test_a_second_run_is_busy_while_one_runs(self):
        self.scenario.update(metadata=METADATA, new_iccid=ICCID_NEW, profiles=PROFILES + [NEW])
        proc = self.start('download')
        self.send(proc, {'code': CODE})
        self.until(proc, lambda e: e['event'] == 'preview')
        r, events = self.run_helper('list')
        self.assertEqual((r.returncode, events), (0, [{'event': 'busy', 'by': 'esim'}]))
        self.send(proc, {'preview': 'reject'})
        self.assertEqual(self.finish(proc)[1][-1]['code'], 'cancelled')

    # -- entry points and arguments

    def test_each_entry_point_refuses_the_others_verbs(self):
        for verb in ('download', 'enable', 'disable', 'nickname', 'delete', 'notifications'):
            args = (verb,) if verb in ('download', 'notifications') else (verb, AID_OFF)
            r, events = self.run_helper(*args, stdin='{"confirm":"delete"}\n')
            self.assertEqual((r.returncode, events[-1]['code']), (2, 'refused'), verb)
        for verb in ('probe', 'info', 'list'):
            r, events = self.run_helper(verb, write=True)
            self.assertEqual((r.returncode, events[-1]['code']), (2, 'refused'), verb)
        self.assertEqual(self.lpac_runs(), [])
        self.assertEqual(self.chip.requests, [])

    def test_no_extra_arguments_no_purge_no_bad_aid(self):
        for args, write in ((('list', 'extra'), False), (('info', '--', 'chip', 'purge'), False),
                            (('purge',), False), (('chip', 'purge', 'yes'), True), (('purge',), True),
                            (('enable', AID_OFF, '1'), True), (('enable',), True),
                            (('enable', AID_OFF[:31]), True), (('disable', 'G' * 32), True),
                            (('delete', AID_OFF + '0'), True), (('nickname', ICCID_OFF), True),
                            (('download', CODE), True)):
            r, events = self.run_helper(*args, write=write, stdin='{"confirm":"delete"}\n')
            self.assertEqual(r.returncode, 2, args)
            self.assertIn(events[-1]['code'], ('invalid', 'refused'), args)
        self.assertEqual(self.lpac_runs(), [])
        self.assertEqual(self.chip.requests, [])

    def test_an_unknown_aid_is_refused_before_the_change(self):
        unknown = 'A0000005591010FFFFFFFF8900009900'
        for verb in ('enable', 'disable', 'delete'):
            r, events = self.run_helper(verb, unknown, write=True, stdin='{"confirm":"delete"}\n')
            self.assertEqual((r.returncode, events[-1]['code']), (1, 'refused'), verb)
        self.assertEqual(self.argvs(), [['profile', 'list']] * 3)

    # -- writing

    def test_enable_and_disable_use_the_refresh_flag_and_ask_for_a_restart(self):
        r, events = self.run_helper('enable', AID_OFF.upper(), write=True)
        self.assertEqual((r.returncode, events[-1]), (0, {'event': 'result', 'ok': True, 'data': None,
                                                         'warnings': []}), r.stderr)
        self.assertEqual(self.argvs(), [['profile', 'list'], ['profile', 'enable', AID_OFF, '1'],
                                        ['notification', 'process', '-a', '-r']])
        self.assertTrue(os.path.exists(os.path.join(RUN, 'esim-restart-needed')))
        self.assertTrue(self.run_helper('probe')[1][-1]['data']['restart_needed'])
        r, events = self.run_helper('disable', AID_ON, write=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.argvs()[-2], ['profile', 'disable', AID_ON, '1'])
        for verb, aid in (('enable', AID_ON), ('disable', AID_OFF)):
            r, events = self.run_helper(verb, aid, write=True)
            self.assertEqual((r.returncode, events[-1]['code']), (1, 'refused'), verb)
        self.assertEqual(self.argvs()[-2:], [['profile', 'list']] * 2)

    def test_a_failed_notification_is_only_a_warning(self):
        self.scenario['fail'] = {'notification process': ['es9p_handle_notification', 'HTTP transport failed']}
        r, events = self.run_helper('enable', AID_OFF, write=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(events[0]['event'], 'warning')
        self.assertEqual(events[-1]['warnings'][0]['code'], 'notifications')
        r, events = self.run_helper('notifications', write=True)
        self.assertEqual((r.returncode, events[-1]['event']), (1, 'error'))

    def test_delete_needs_the_confirm_line_and_a_disabled_profile(self):
        for stdin in ('', '{"confirm":"yes"}\n', '{"confirm":"delete","extra":1}\n', 'delete\n'):
            r, events = self.run_helper('delete', AID_OFF, write=True, stdin=stdin)
            self.assertEqual((r.returncode, events[-1]['code'], events[-1]['stage']), (1, 'refused', 'confirm'))
        self.assertEqual(self.lpac_runs(), [])
        self.assertEqual(self.chip.requests, [])
        r, events = self.run_helper('delete', AID_ON, write=True, stdin='{"confirm":"delete"}\n')
        self.assertEqual((r.returncode, events[-1]['code']), (1, 'refused'))
        self.assertEqual(self.argvs(), [['profile', 'list']])
        r, events = self.run_helper('delete', AID_OFF, write=True, stdin='{"confirm":"delete"}\n')
        self.assertEqual((r.returncode, events[-1]['event']), (0, 'result'), r.stderr)
        self.assertEqual(self.argvs()[1:], [['profile', 'list'], ['profile', 'delete', AID_OFF],
                                            ['notification', 'process', '-a', '-r']])

    def test_nickname(self):
        for name in ('x' * 65, 'é' * 33, 'tab\there', 'line\nbreak', 7):
            r, events = self.run_helper('nickname', AID_OFF, write=True, stdin=json.dumps({'nickname': name}) + '\n')
            self.assertEqual((r.returncode, events[-1]['code']), (2, 'invalid'), name)
        r, events = self.run_helper('nickname', AID_OFF, write=True)
        self.assertEqual((r.returncode, events[-1]['code']), (2, 'invalid'))
        self.assertEqual(self.lpac_runs(), [])
        r, events = self.run_helper('nickname', AID_OFF, write=True, stdin='{"nickname": "Holiday - 2"}\n')
        self.assertEqual(r.returncode, 0, r.stderr)
        # the AID is mapped to the ICCID inside the helper
        self.assertEqual(self.argvs()[1], ['profile', 'nickname', ICCID_OFF, 'Holiday - 2'])
        self.assertFalse(os.path.exists(os.path.join(RUN, 'esim-restart-needed')))

    # -- download

    def test_activation_codes(self):
        helper = load_helper()
        good = {'LPA:1$smdp.example.test$ABC-123': False, 'lpa:1$smdp.example.test$X': False,
                'LPA:1$smdp.example.test$ABC$1.3.6.1$1': True, 'LPA:1$smdp.example.test$ABC$$1': True,
                'LPA:1$smdp.example.test$ABC$$0': False}
        for code, required in good.items():
            self.assertEqual(helper.parse_code(code)['confirmation_required'], required, code)
        for code in ('LPA:2$smdp.example.test$ABC', 'LPA:1$smdp.example.test$', 'LPA:1$localhost$ABC',
                     'LPA:1$smdp.example.test$AB C', 'LPA:1$smdp.example.test$AB;rm', '1$smdp.example.test$ABC',
                     'LPA:1$-bad.example.test$ABC', 'LPA:1$smdp.example.test$ABC$x$1',
                     'LPA:1$smdp.example.test$' + 'A' * 240, 'LPA:1$smdp.example.test$A\nB', None, 5):
            with self.assertRaises(ValueError, msg=code):
                helper.parse_code(code)
        for request in ({'code': 'LPA:1$smdp.example.test$AB C'},
                        {'code': 'LPA:1$smdp.example.test$ABC$$1'},           # needs a confirmation
                        {'code': CODE, 'confirmation': 'has space'},
                        {'code': CODE, 'confirmation': 'x' * 65}, {'nothing': True}):
            r, events = self.run_helper('download', write=True, stdin=json.dumps(request) + '\n')
            self.assertEqual((r.returncode, events[-1]['code']), (2, 'invalid'), request)
        self.assertEqual(self.lpac_runs(), [])

    def download(self, answer, confirmation=None):
        self.scenario.update(metadata=METADATA, new_iccid=ICCID_NEW, profiles=PROFILES + [NEW])
        proc = self.start('download')
        request = {'code': CODE}
        if confirmation:
            request['confirmation'] = confirmation
        self.send(proc, request)
        seen = self.until(proc, lambda e: e['event'] == 'preview')
        # the code is in neither the helper's command line nor its log
        with open(f'/proc/{proc.pid}/cmdline', 'rb') as f:
            cmdline = f.read()
        self.assertNotIn(MATCHING_ID.encode(), cmdline)
        if answer == 'eof':
            proc.stdin.close()
        else:
            self.send(proc, {'preview': answer})
        rc, events, err = self.finish_open(proc)   # stdin stays open: EOF would cancel
        self.assertNotIn(MATCHING_ID, err)
        self.assertNotIn('LPA:', err)
        return rc, seen + events

    def test_download_preview_accepted(self):
        rc, events = self.download('accept', confirmation='0000')
        self.assertEqual(rc, 0, events)
        steps = [e for e in events if e['event'] == 'step']
        self.assertEqual([(e['n'], e['of'], e['cancellable']) for e in steps],
                         [(n, 7, n < 7) for n in range(1, 8)])
        self.assertEqual([e['name'] for e in steps],
                         ['chip_challenge', 'server_hello', 'verify_server', 'authenticate_client',
                          'prepare', 'fetch_profile', 'install'])
        preview = next(e for e in events if e['event'] == 'preview')
        self.assertEqual(preview, {'event': 'preview', 'provider': 'Example New', 'name': 'New line',
                                   'class': 'operational'})
        self.assertLess(events.index(steps[3]), events.index(preview))
        self.assertLess(events.index(preview), events.index(steps[4]))
        self.assertEqual(events[-1]['data'], {'aid': AID_NEW, 'provider': 'Example New', 'name': 'New line',
                                              'class': 'operational', 'iccid_tail': '0078', 'enabled': False})
        runs = self.lpac_runs()
        # lpac got the code (its one way in: -a), then the list and the notices
        self.assertEqual(runs[0]['argv'], ['profile', 'download', '-p', '-a', CODE, '-c', '0000'])
        self.assertEqual(runs[0]['got'], ['preview y'])
        self.assertEqual([r['argv'] for r in runs[1:]], [['profile', 'list'], ['notification', 'process', '-a', '-r']])
        self.assertNotIn(['profile', 'enable', AID_NEW, '1'], [r['argv'] for r in runs])

    def test_download_preview_rejected_or_eof(self):
        for answer in ('reject', 'eof'):
            os.unlink(self.log) if os.path.exists(self.log) else None
            rc, events = self.download(answer)
            self.assertEqual((rc, events[-1]['event'], events[-1]['code']), (1, 'error', 'cancelled'), answer)
            self.assertEqual(max(e['n'] for e in events if e['event'] == 'step'), 4)
            runs = self.lpac_runs()
            self.assertEqual(len(runs), 1, answer)
            # EOF rejects the pending preview; lpac cancels on that "n", so no
            # SIGINT follows it
            self.assertEqual(runs[0]['got'], ['preview n'])

    def test_cancel_before_step_7_sends_sigint(self):
        self.scenario.update(metadata=METADATA, delay=0.3)
        proc = self.start('download')
        self.send(proc, {'code': CODE})
        self.until(proc, lambda e: e['event'] == 'step' and e['n'] == 2)
        self.send(proc, {'cancel': True})
        rc, events, _ = self.finish(proc)
        self.assertEqual((rc, events[-1]['code']), (1, 'cancelled'))
        self.assertFalse([e for e in events if e['event'] == 'preview'])
        self.assertEqual(self.lpac_runs()[0]['got'], ['sigint'])
        self.assertEqual(self.chip.requests[-1][0], esim.CLOSE_CHANNEL)

    def test_cancel_and_signals_are_ignored_at_step_7(self):
        self.scenario.update(metadata=METADATA, new_iccid=ICCID_NEW, profiles=PROFILES + [NEW], final_delay=1.0)
        proc = self.start('download')
        self.send(proc, {'code': CODE})
        self.until(proc, lambda e: e['event'] == 'preview')
        self.send(proc, {'preview': 'accept'})
        seen = self.until(proc, lambda e: e['event'] == 'step' and e['n'] == 7)
        self.assertFalse(seen[-1]['cancellable'])
        self.send(proc, {'cancel': True})
        proc.send_signal(signal.SIGTERM)
        proc.send_signal(signal.SIGINT)
        time.sleep(0.2)
        proc.stdin.close()
        rc, events, _ = self.finish(proc)
        self.assertEqual((rc, events[-1]['event']), (0, 'result'), events)
        self.assertEqual(self.lpac_runs()[0]['got'], ['preview y'])

    def test_cancel_before_lpac_starts(self):
        r, events = self.run_helper('download', write=True, stdin=json.dumps({'cancel': True}) + '\n')
        self.assertEqual((r.returncode, events[-1]['code']), (1, 'cancelled'))
        # a request and then EOF straight away: the caller has gone, nothing starts
        r, events = self.run_helper('download', write=True, stdin=json.dumps({'code': CODE}) + '\n')
        self.assertEqual((r.returncode, events[-1]['code']), (1, 'cancelled'))
        self.assertEqual(self.lpac_runs(), [])

    def test_errors_are_classed(self):
        cases = (
            (['curl_easy_perform() failed: Could not resolve host: smdp.example.test'],
             ['es9p_initiate_authentication', 'HTTP transport failed'], 'network', 'server_hello'),
            (['libcurl: TLS handshake failed: SSL connect error, see known issues at <https://example.test>.'],
             ['es9p_initiate_authentication', 'HTTP transport failed'], 'tls', 'server_hello'),
            ([], ['es9p_authenticate_client', f'Profile {ICCID_NEW} not released'], 'smdp', 'authenticate_client'),
            ([], ['es10b_authenticate_server', ''], 'chip', 'verify_server'),
        )
        for stderr, fail, code, stage in cases:
            self.scenario = {'metadata': METADATA, 'stderr': stderr, 'fail': {'profile download': fail}}
            proc = self.start('download')
            self.send(proc, {'code': CODE})
            rc, events, err = self.finish_open(proc)
            self.assertEqual((rc, events[-1]['code'], events[-1]['stage']), (1, code, stage), (fail, events))
            self.assertNotIn('see known issues', events[-1]['detail'])
            self.assertNotIn('libcurl', err)

    def finish_open(self, proc):
        """Read to the end with stdin left open (a closed stdin cancels)."""
        events = []
        for line in proc.stdout:
            self.clean(line)
            events.append(json.loads(line))
        proc.stdin.close()
        err = proc.stderr.read()
        proc.wait(timeout=30)
        self.clean(err)
        return proc.returncode, events, err


if __name__ == '__main__':
    unittest.main()
