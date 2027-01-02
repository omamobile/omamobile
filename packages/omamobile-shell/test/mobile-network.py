# SPDX-License-Identifier: MIT
"""omamobile-mobile-network (the Mobile network page's backend) against
made-up sitd states and settings: the view it prints, "No modem" without
the stack, and that changes go to the right commands. Run by test/all."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / 'bin' / 'omamobile-mobile-network'
loader = importlib.machinery.SourceFileLoader('omamobile_mobile_network', str(TOOL))
spec = importlib.util.spec_from_loader('omamobile_mobile_network', loader)
mn = importlib.util.module_from_spec(spec)
loader.exec_module(mn)

CONF = dict(apn='auto', attach_apn='auto', roaming=True)


def state(**modem):
    base = dict(stage='running', registration='home', tech='LTE', operator='Example', plmn='00101',
                operator_name='Example', voice=True, sms=True, data=True,
                sim=dict(state='ready', pin_retries=3, puk_retries=10, pin_lock='off'),
                apn=dict(value='internet.example', source='carrier-database', attach='internet.example',
                         attach_source='same'), data_available=True)
    base.update(modem)
    return dict(modem=base, calls=[], sms=dict(unread=0))


class Describe(unittest.TestCase):
    def test_registered(self):
        v = mn.describe(True, state(), CONF, True)
        self.assertEqual((v['carrier'], v['registration'], v['tech'], v['signal']), ('Example', 'home', 'LTE', -1))
        self.assertEqual(v['data'], dict(enabled=True, up=True, available=True))
        self.assertEqual(v['apn'], dict(in_use='internet.example', source='carrier-database', configured='auto',
                                        attach_in_use='internet.example', attach_source='same',
                                        attach_configured='auto'))
        self.assertEqual(v['sim'], dict(state='ready', pin_lock='off'))
        self.assertEqual(v['roaming'], dict(now=False, allowed=True))

    def test_no_stack_and_not_running(self):
        self.assertFalse(mn.describe(False, None, CONF, False)['installed'])
        v = mn.describe(True, None, CONF, False)
        self.assertEqual((v['installed'], v['running']), (True, False))

    def test_signal_from_modemmanager_only_when_recent(self):
        self.assertEqual(mn.describe(True, state(), CONF, True, dict(SignalQuality=(70, True)))['signal'], 70)
        self.assertEqual(mn.describe(True, state(), CONF, True, dict(SignalQuality=(70, False)))['signal'], -1)

    def test_unregistered_shows_no_carrier_and_no_apn_means_unavailable(self):
        v = mn.describe(True, state(registration='searching', data=False, data_available=False,
                                    apn=dict(value='', source='none')), dict(apn='auto', attach_apn='auto', roaming=False), False)
        self.assertEqual((v['carrier'], v['tech'], v['data']['available'], v['roaming']['allowed']),
                         ('', '', False, False))

    def test_modem_switch(self):
        self.assertIsNone(mn.describe(True, None, CONF, False)['modem'])
        sw = dict(available=True, enabled=False, running=True, started=True, provisioned=True,
                  sleep_blocked=True, restart_needed=True, extra='x')
        want = dict(sw)
        del want['extra']
        self.assertEqual(mn.describe(True, state(), CONF, True, switch=sw)['modem'], want)
        # An older helper without "available": the page hides the switch.
        self.assertFalse(mn.describe(True, state(), CONF, True, switch=dict(enabled=True))['modem']['available'])

    def test_no_identifiers_in_the_view(self):
        text = json.dumps(mn.describe(True, state(), CONF, True))
        self.assertNotIn('00101', text)
        self.assertNotIn('retries', text)


class Cli(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = Path(self.dir.name)
        (d / 'run').mkdir()
        (d / 'bin').mkdir()
        self.log = d / 'log'
        for name in ('systemctl', 'pkexec', 'omamobile-sit'):
            fake = d / 'bin' / name
            fake.write_text(f'#!/bin/sh\necho "{name} $*" >> "{self.log}"\n'
                            + ('exit 1\n' if name == 'systemctl' else ''))
            fake.chmod(0o755)
        self.helper = d / 'omamobile-sit-config'
        self.helper.write_text('#!/bin/sh\n')
        self.helper.chmod(0o755)
        (d / 'modem-sit.conf').write_text('[network]\napn = internet.example\n[data]\nroaming = no\n')
        self.switch = d / 'omamobile-modem-switch'
        self.switch.write_text('#!/bin/sh\n[ "$1" = status ] && echo \'{"available": true, "enabled": false, '
                               '"running": false, "started": false, "provisioned": true, "sleep_blocked": false, '
                               '"restart_needed": false}\'\n')
        self.switch.chmod(0o755)
        self.env = dict(os.environ, OMAMOBILE_SIT_RUN=str(d / 'run'), OMAMOBILE_SIT_CONFIG=str(d / 'modem-sit.conf'),
                        OMAMOBILE_SIT_CONFIG_HELPER=str(self.helper), OMAMOBILE_MM='none',
                        OMAMOBILE_MODEM_SWITCH=str(self.switch), PATH=str(d / 'bin'))
        self.d = d

    def tearDown(self):
        self.dir.cleanup()

    def run_tool(self, *args):
        return subprocess.run([sys.executable, str(TOOL), *args], env=self.env, capture_output=True,
                              text=True, timeout=20)

    def test_status(self):
        (self.d / 'run' / 'state.json').write_text(json.dumps(state()))
        v = json.loads(self.run_tool('status').stdout)
        self.assertEqual((v['installed'], v['running'], v['data']['enabled']), (True, True, False))
        self.assertEqual((v['apn']['configured'], v['roaming']['allowed']), ('internet.example', False))
        self.assertEqual((v['modem']['enabled'], v['modem']['provisioned']), (False, True))
        self.switch.unlink()
        self.assertIsNone(json.loads(self.run_tool('status').stdout)['modem'])

    def test_settings_that_are_not_text_still_give_a_status(self):
        (self.d / 'modem-sit.conf').write_bytes(b'[network]\napn = \xff\xfe\n')
        r = self.run_tool('status')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)['apn']['configured'], 'auto')

    def test_not_installed(self):
        self.helper.unlink()
        v = json.loads(self.run_tool('status').stdout)
        self.assertFalse(v['installed'])

    def test_changes(self):
        if os.geteuid() == 0:
            self.skipTest('runs the helper directly as root')
        self.run_tool('data', 'on')
        self.run_tool('roaming', 'off')
        self.run_tool('apn', 'internet.example')
        self.run_tool('attach-apn', 'ims')
        self.run_tool('modem', 'off')
        self.run_tool('modem', 'on')
        self.assertEqual(self.log.read_text().splitlines(), [
            'omamobile-sit data on',
            f'pkexec {self.helper} set roaming off',
            f'pkexec {self.helper} set apn internet.example',
            f'pkexec {self.helper} set attach_apn ims',
            f'pkexec {self.switch} off',
            f'pkexec {self.switch} on'])
        self.assertEqual(self.run_tool('data', 'maybe').returncode, 2)
        self.assertEqual(self.run_tool('modem', 'restart').returncode, 2)


# ---------------------------------------------------------------- eSIM
# Made-up identifiers only: 20 and 19 digit runs that look like an ICCID,
# 32 digits like an EID, an ISD-P AID with placeholder digits. The relay has
# to mask every one of them.
AID1 = 'A0000005591010FFFFFFFF8900001000'
AID2 = 'A0000005591010FFFFFFFF8900001100'
ICCID = '89000000000000000000'
ICCID19 = '8900000000000000000'
EID = '89000000000000000000000000000000'
CODE = 'LPA:1$smdp.example.com$SECRET-MATCHING-ID'
LONG_DIGITS = __import__('re').compile(r'[0-9]{19,}')


def profile(**over):
    p = dict(aid=AID1, state='enabled', nickname='Work', provider='Example Mobile', name='Example 5G',
             **{'class': 'operational'}, iccid_tail='0000', iccid=ICCID, profileOwner=dict(mcc='001'))
    p.update(over)
    return p


class Scrub(unittest.TestCase):
    def test_identifiers_never_pass(self):
        event = dict(event='result', ok=True, data=dict(
            eidValue=EID, profiles=[profile(), profile(aid=AID2, iccid_tail=ICCID, nickname='x' + ICCID19)],
            nested=dict(deep=[dict(ICCID=ICCID, note='eid ' + EID)], matchingId='SECRET'),
            count=int(ICCID)), detail='lpac said ' + CODE)
        out = mn.scrub_line(json.dumps(event))
        text = json.dumps(out)
        self.assertIsNone(LONG_DIGITS.search(text), text)
        for word in ('iccid"', 'ICCID', 'eidValue', 'SECRET', 'matchingId', 'profileOwner'):
            self.assertNotIn(word, text)
        p = out['data']['profiles']
        self.assertEqual(sorted(p[0]), sorted(mn.PROFILE_KEYS))
        self.assertEqual((p[0]['aid'], p[0]['iccid_tail']), (AID1, '0000'))
        self.assertNotIn('iccid_tail', p[1], 'a whole ICCID is no tail')
        self.assertEqual(out['detail'], 'lpac said LPA:…')

    def test_aid_rules(self):
        out = mn.scrub_line(json.dumps(dict(event='result', data=dict(profiles=[
            profile(aid=EID), profile(aid=AID1.lower()), profile(aid='A0' + '0' * 30)]))))
        aids = [p.get('aid') for p in out['data']['profiles']]
        self.assertEqual(aids, [None, AID1, 'A0' + '0' * 30], '32 digits alone is an EID and is dropped')

    def test_a_bare_list_is_profiles(self):
        out = mn.scrub_line(json.dumps(dict(event='result', ok=True, data=[profile()])))
        self.assertEqual(sorted(out['data']['profiles'][0]), sorted(mn.PROFILE_KEYS))

    def test_not_json(self):
        for line in ('plain text ' + ICCID, '[1, 2]', '"x"', '{broken'):
            self.assertEqual(mn.scrub_line(line), dict(event='error', stage='relay', code='lpac',
                                                       detail='unexpected output'))

    def test_test_helper_is_ignored_as_root(self):
        env = dict(os.environ, OMAMOBILE_ESIM_HELPER='/tmp/fake-helper')
        real = mn.os.geteuid
        try:
            with unittest.mock.patch.dict(os.environ, env):
                mn.os.geteuid = lambda: 0
                self.assertEqual(mn.esim_helper(), (mn.ESIM_HELPER, True))
                mn.os.geteuid = lambda: 1000
                self.assertEqual(mn.esim_helper(), ('/tmp/fake-helper', True))
            with unittest.mock.patch.dict(os.environ, {'OMAMOBILE_ESIM_HELPER': ''}):
                self.assertEqual(mn.esim_helper(), (mn.ESIM_HELPER, False))
        finally:
            mn.os.geteuid = real


FAKE_HELPER = r"""#!/usr/bin/env python3
import json, os, sys, time
log = os.environ.get('ESIM_LOG') or os.path.join(os.path.dirname(os.path.realpath(__file__)), 'helper.log')
with open(log, 'a') as f:
    f.write(json.dumps(dict(argv=[os.path.basename(sys.argv[0])] + sys.argv[1:])) + '\n')
mode = open(os.path.join(os.path.dirname(os.path.realpath(__file__)), 'mode')).read().strip()
verb = sys.argv[1]
def say(**e):
    print(json.dumps(e), flush=True)
if mode == 'busy':
    say(event='busy', by='sitd'); sys.exit(0)
if mode == 'garbage':
    print('lpac: card 89000000000000000000 said hello', flush=True); sys.exit(0)
if verb == 'probe':
    # The helper's words: "on", "off", "refused" (with its own line) or
    # "unsupported".
    modem = {'modem-off': 'off', 'modem-refused': 'refused', 'modem-unsupported': 'unsupported'}.get(mode, 'on')
    data = dict(euicc=True, stack=1, busy=None, sitd_esim_slot=False, modem=modem, restart_needed=False)
    if modem == 'refused':
        data['modem_refused'] = 'Off: not provisioned'
    say(event='result', ok=True, data=data)
elif verb == 'info':
    say(event='result', ok=True, data=dict(free_memory=421888, sgp22_version='2.2.0', profile_version='2.1.0',
        firmware='1.0.0'), warnings=[])
elif verb == 'list':
    # The helper's list is the array itself; one row carries what it would
    # never send, so the relay's own scrub shows.
    say(event='result', ok=True, data=[dict(aid='A0000005591010FFFFFFFF8900001000', state='enabled',
        nickname='Work', provider='Example Mobile', name='Example 5G', iccid='89000000000000000000',
        iccid_tail='0000', eidValue='89000000000000000000000000000000')], warnings=[])
elif verb == 'download':
    first = json.loads(sys.stdin.readline())
    with open(log, 'a') as f:
        f.write(json.dumps(dict(stdin_keys=sorted(first))) + '\n')
    for n in range(1, 5):
        say(event='step', n=n, of=7, name='s%d' % n, cancellable=True)
    say(event='preview', provider='Example Mobile', name='Example 5G', **{'class': 'operational'})
    answer = sys.stdin.readline()
    with open(log, 'a') as f:
        f.write(json.dumps(dict(answer=answer.strip())) + '\n')
    if '"accept"' not in answer:
        say(event='error', stage='preview', code='cancelled', detail='')
        sys.exit(1)
    for n in range(5, 8):
        say(event='step', n=n, of=7, name='s%d' % n, cancellable=n < 7)
        if mode == 'slow':
            time.sleep(0.3)
    if mode == 'slow':
        for i in range(20000):
            say(event='warning', code='notifications', detail='x' * 50)
    say(event='result', ok=True, data=dict(provider='Example Mobile', aid='A0000005591010FFFFFFFF8900001100',
        detail=first.get('code', '')), warnings=[])
    open(os.path.join(os.path.dirname(os.path.realpath(__file__)), 'finished'), 'w').close()
elif verb in ('delete', 'nickname'):
    line = sys.stdin.readline()
    with open(log, 'a') as f:
        f.write(json.dumps(dict(stdin=line.strip())) + '\n')
    say(event='result', ok=True, data={}, warnings=[])
else:
    say(event='result', ok=True, data={}, warnings=[])
"""


class EsimCli(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = Path(self.dir.name)
        self.d = d
        (d / 'bin').mkdir()
        self.helper = d / 'omamobile-esim-helper'
        self.helper.write_text(FAKE_HELPER)
        self.helper.chmod(0o755)
        (d / 'omamobile-esim-helper-write').symlink_to(self.helper)
        (d / 'mode').write_text('ok\n')
        self.log = d / 'helper.log'
        self.env = dict(os.environ, OMAMOBILE_ESIM_HELPER=str(self.helper), OMAMOBILE_MM='none',
                        OMAMOBILE_SIT_RUN=str(d / 'run'), OMAMOBILE_SIT_CONFIG=str(d / 'none.conf'),
                        OMAMOBILE_SIT_CONFIG_HELPER=str(d / 'none'), OMAMOBILE_MODEM_SWITCH=str(d / 'none'),
                        OMAMOBILE_MODEM_REFUSED=str(d / 'refused'),
                        PATH=str(d / 'bin') + os.pathsep + os.path.dirname(sys.executable) + os.pathsep + '/usr/bin:/bin')
        if os.geteuid() == 0:
            self.skipTest('the test helper is ignored as root')

    def tearDown(self):
        self.dir.cleanup()

    def run_tool(self, *args, stdin=''):
        return subprocess.run([sys.executable, str(TOOL), *args], env=self.env, capture_output=True,
                              text=True, timeout=30, input=stdin)

    def calls(self):
        if not self.log.exists():
            return []
        return [json.loads(l) for l in self.log.read_text().splitlines()]

    def events(self, out):
        return [json.loads(l) for l in out.splitlines() if l.strip()]

    def test_available(self):
        r = self.run_tool('esim', 'available')
        self.assertEqual((r.returncode, json.loads(r.stdout)), (0, dict(available=True)))
        self.assertEqual(json.loads(self.run_tool('status').stdout)['esim']['available'], True)
        self.helper.chmod(0o644)
        r = self.run_tool('esim', 'available')
        self.assertEqual((r.returncode, json.loads(r.stdout)), (1, dict(available=False)))
        self.assertEqual(json.loads(self.run_tool('status').stdout)['esim']['available'], False)
        r = self.run_tool('esim', 'list')
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.events(r.stdout)[0]['code'], 'unavailable')
        self.assertEqual(self.calls(), [], 'status and available never run the helper')

    def test_reads_and_writes_take_their_own_paths(self):
        for verb in ('probe', 'info', 'list', 'notifications'):
            self.assertEqual(self.run_tool('esim', verb).returncode, 0, verb)
        for verb in ('enable', 'disable'):
            self.assertEqual(self.run_tool('esim', verb, AID1.lower()).returncode, 0, verb)
        self.assertEqual([c['argv'] for c in self.calls()], [
            ['omamobile-esim-helper', 'probe'], ['omamobile-esim-helper', 'info'],
            ['omamobile-esim-helper', 'list'], ['omamobile-esim-helper-write', 'notifications'],
            ['omamobile-esim-helper-write', 'enable', AID1], ['omamobile-esim-helper-write', 'disable', AID1]])

    def test_refused_before_the_helper_runs(self):
        bad = [('esim',), ('esim', 'purge'), ('esim', 'chip', 'purge', 'yes'), ('esim', 'list', '--extra'),
               ('esim', 'probe', '-a'), ('esim', 'enable'), ('esim', 'enable', 'nope'), ('esim', 'enable', AID1, '1'),
               ('esim', 'delete', AID1 + '0'), ('esim', 'delete', EID[:31] + 'G'), ('esim', 'download', CODE),
               ('esim', 'nickname', AID1, 'Work'), ('esim', 'raw', 'profile', 'list')]
        for args in bad:
            self.assertEqual(self.run_tool(*args).returncode, 2, args)
        self.assertEqual(self.calls(), [])

    def test_list_is_scrubbed(self):
        r = self.run_tool('esim', 'list')
        self.assertEqual(r.returncode, 0)
        self.assertIsNone(LONG_DIGITS.search(r.stdout), r.stdout)
        self.assertNotIn('iccid"', r.stdout)
        self.assertNotIn('eidValue', r.stdout)
        p = self.events(r.stdout)[0]['data']['profiles'][0]
        self.assertEqual((p['aid'], p['iccid_tail'], p['provider']), (AID1, '0000', 'Example Mobile'))

    def test_busy_and_garbage(self):
        (self.d / 'mode').write_text('busy\n')
        r = self.run_tool('esim', 'list')
        self.assertEqual((r.returncode, self.events(r.stdout)), (0, [dict(event='busy', by='sitd')]))
        (self.d / 'mode').write_text('garbage\n')
        r = self.run_tool('esim', 'probe')
        self.assertEqual(self.events(r.stdout), [dict(event='error', stage='relay', code='lpac', detail='unexpected output')])
        self.assertNotIn(ICCID, r.stdout + r.stderr)

    def test_probe_names_a_refused_modem(self):
        (self.d / 'refused').write_text('Off after a hang or reset\nmore\n')
        (self.d / 'mode').write_text('modem-off\n')
        data = self.events(self.run_tool('esim', 'probe').stdout)[0]['data']
        self.assertEqual(data['modem_refused'], 'Off after a hang or reset')
        (self.d / 'mode').write_text('modem-refused\n')
        data = self.events(self.run_tool('esim', 'probe').stdout)[0]['data']
        self.assertEqual((data['modem'], data['modem_refused']), ('refused', 'Off: not provisioned'), "the helper's own line stays")
        for mode, word in (('ok', 'on'), ('modem-unsupported', 'unsupported')):
            (self.d / 'mode').write_text(mode + '\n')
            data = self.events(self.run_tool('esim', 'probe').stdout)[0]['data']
            self.assertEqual(data['modem'], word)
            self.assertNotIn('modem_refused', data, word)

    def test_info_passes_the_helpers_shape(self):
        data = self.events(self.run_tool('esim', 'info').stdout)[0]['data']
        self.assertEqual(data['free_memory'], 421888)

    def test_download_over_stdin(self):
        stdin = json.dumps(dict(code=CODE)) + '\n' + json.dumps(dict(preview='accept')) + '\n'
        r = self.run_tool('esim', 'download', stdin=stdin)
        self.assertEqual(r.returncode, 0, r.stderr)
        ev = self.events(r.stdout)
        self.assertEqual([e['n'] for e in ev if e['event'] == 'step'], [1, 2, 3, 4, 5, 6, 7])
        self.assertEqual([e['event'] for e in ev if e['event'] != 'step'], ['preview', 'result'])
        self.assertNotIn('SECRET', r.stdout + r.stderr, 'the code never comes back')
        calls = self.calls()
        self.assertEqual(calls[0]['argv'], ['omamobile-esim-helper-write', 'download'])
        self.assertEqual(calls[1], dict(stdin_keys=['code']))
        self.assertEqual(calls[2], dict(answer='{"preview": "accept"}'))
        self.assertNotIn('SECRET', json.dumps([c.get('argv') for c in calls]), 'nor reaches an argv')

    def test_download_rejected_and_eof(self):
        for stdin in (json.dumps(dict(code=CODE)) + '\n{"preview": "reject"}\n', json.dumps(dict(code=CODE)) + '\n'):
            ev = self.events(self.run_tool('esim', 'download', stdin=stdin).stdout)
            self.assertEqual(ev[-1]['code'], 'cancelled')

    def test_delete_and_nickname_answers_go_to_the_helper(self):
        self.run_tool('esim', 'delete', AID2, stdin='{"confirm": "delete"}\n')
        self.run_tool('esim', 'nickname', AID2, stdin='{"nickname": "Travel"}\n')
        calls = self.calls()
        self.assertEqual(calls[0]['argv'], ['omamobile-esim-helper-write', 'delete', AID2])
        self.assertEqual(calls[1], dict(stdin='{"confirm": "delete"}'))
        self.assertEqual(calls[2]['argv'], ['omamobile-esim-helper-write', 'nickname', AID2])

    def test_a_download_outlives_its_page(self):
        """SIGTERM to the relay and a page that stopped reading: the helper
        still runs to its end (no SIGPIPE half way through the chip)."""
        (self.d / 'mode').write_text('slow\n')
        proc = subprocess.Popen([sys.executable, str(TOOL), 'esim', 'download'], env=self.env,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        proc.stdin.write((json.dumps(dict(code=CODE)) + '\n{"preview": "accept"}\n').encode())
        proc.stdin.flush()
        for line in proc.stdout:
            if b'"n": 5' in line:
                break
        proc.send_signal(__import__('signal').SIGTERM)
        proc.stdout.close()
        proc.stdin.close()
        proc.wait(timeout=30)
        self.assertTrue((self.d / 'finished').exists(), 'the helper finished')

    def test_inhibits_sleep_while_downloading(self):
        inhibit = self.d / 'bin' / 'systemd-inhibit'
        inhibit.write_text('#!/bin/sh\necho "$@" >> "%s"\nwhile [ "${1#--}" != "$1" ]; do shift; done\nexec "$@"\n'
                           % (self.d / 'inhibit.log'))
        inhibit.chmod(0o755)
        self.run_tool('esim', 'download', stdin=json.dumps(dict(code=CODE)) + '\n{"preview": "reject"}\n')
        self.run_tool('esim', 'list')
        lines = (self.d / 'inhibit.log').read_text().splitlines()
        self.assertEqual(len(lines), 1, 'only the download')
        self.assertIn('--what=sleep:idle', lines[0])
        self.assertIn('--mode=block', lines[0])
        self.assertNotIn('SECRET', lines[0])


class EsimPkexec(unittest.TestCase):
    """The real helper path goes through pkexec, and a refusal there is
    said as one."""
    def run_main(self, d, args, pkexec_rc):
        (d / 'bin').mkdir(exist_ok=True)
        pk = d / 'bin' / 'pkexec'
        pk.write_text('#!/bin/sh\necho "pkexec $*" >> "%s"\nexit %d\n' % (d / 'pk.log', pkexec_rc))
        pk.chmod(0o755)
        for f in ('helper', 'lpac'):
            (d / f).write_text('#!/bin/sh\n')
            (d / f).chmod(0o755)
        script = ('import importlib.machinery, importlib.util, sys\n'
                  'l = importlib.machinery.SourceFileLoader("m", sys.argv[1])\n'
                  's = importlib.util.spec_from_loader("m", l); m = importlib.util.module_from_spec(s); l.exec_module(m)\n'
                  'm.ESIM_HELPER = sys.argv[2]; m.LPAC = sys.argv[3]\n'
                  'sys.exit(m.main(sys.argv[4:]))\n')
        env = dict(os.environ, PATH=str(d / 'bin') + os.pathsep + '/usr/bin:/bin')
        env.pop('OMAMOBILE_ESIM_HELPER', None)
        return subprocess.run([sys.executable, '-c', script, str(TOOL), str(d / 'helper'), str(d / 'lpac'), *args],
                              env=env, capture_output=True, text=True, timeout=20)

    def setUp(self):
        if os.geteuid() == 0:
            self.skipTest('runs the helper directly as root')

    def test_pkexec_paths_and_refusal(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            r = self.run_main(d, ['esim', 'list'], 0)
            self.assertEqual((r.returncode, r.stdout), (0, ''))
            r = self.run_main(d, ['esim', 'enable', AID1], 126)
            self.assertEqual(r.returncode, 126)
            self.assertEqual(json.loads(r.stdout), dict(event='error', stage='auth', code='refused',
                                                        detail='permission refused'))
            self.assertEqual((d / 'pk.log').read_text().splitlines(),
                             ['pkexec %s list' % (d / 'helper'), 'pkexec %s-write enable %s' % (d / 'helper', AID1)])


if __name__ == '__main__':
    unittest.main()
