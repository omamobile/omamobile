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


class DescribeMm(unittest.TestCase):
    def mm(self, **over):
        base = dict(State=10, StateFailedReason=0, AccessTechnologies=(1 << 14), UnlockRequired=1,
                    Sim='/', SimOperatorName='', RegistrationState=1, OperatorName='Example',
                    OperatorCode='00101', PrimaryPort='wwan0qmi0', SignalQuality=(70, True),
                    ModemPath='/org/freedesktop/ModemManager1/Modem/0', SimPath='/org/freedesktop/ModemManager1/Sim/0',
                    UnlockRetries={2: 3, 4: 5}, HasVoice=True, HasMessaging=True)
        base.update(over)
        return base

    def test_registered_lte(self):
        v = mn.describe_mm(self.mm(), {'device': 'wwan0qmi0', 'active': True, 'apn': ''})
        self.assertEqual((v['installed'], v['running'], v['stage']), (True, True, 'running'))
        self.assertEqual((v['carrier'], v['registration'], v['tech'], v['signal']), ('Example', 'home', 'LTE', 70))
        self.assertEqual(v['sim'], dict(state='ready', pin_lock='off', unlockable=False,
                                        pin_retries=3, puk_retries=5))
        self.assertEqual(v['data'], dict(enabled=True, up=False, available=True))
        self.assertEqual(v['roaming'], dict(now=False, allowed=True))
        self.assertEqual(v['apn']['source'], 'auto')
        self.assertEqual(v['apn']['configured'], 'auto')
        self.assertTrue(v['voice'])
        self.assertTrue(v['sms'])

    def test_roaming(self):
        v = mn.describe_mm(self.mm(RegistrationState=5), {'active': False, 'home_only': True})
        self.assertEqual((v['registration'], v['roaming']['now']), ('roaming', True))
        self.assertEqual(v['roaming']['allowed'], False)

    def test_sim_locked(self):
        v = mn.describe_mm(self.mm(State=2, UnlockRequired=2, RegistrationState=0), {})
        self.assertEqual(v['stage'], 'locked')
        self.assertEqual(v['sim'], dict(state='pin', pin_lock='on', unlockable=True,
                                        pin_retries=3, puk_retries=5))
        self.assertEqual(v['carrier'], '')

    def test_no_sim(self):
        v = mn.describe_mm(self.mm(StateFailedReason=2, State=-1, RegistrationState=0), {})
        self.assertEqual(v['sim'], dict(state='absent', pin_lock='off', unlockable=False,
                                        pin_retries=3, puk_retries=5))
        self.assertEqual(v['stage'], 'running')

    def test_connected_data(self):
        v = mn.describe_mm(self.mm(State=11), {'active': True})
        self.assertEqual(v['data'], dict(enabled=True, up=True, available=True))

    def test_apn_configured(self):
        v = mn.describe_mm(self.mm(), {'device': 'wwan0qmi0', 'active': True, 'apn': 'internet.example'})
        self.assertEqual(v['apn']['in_use'], 'internet.example')
        self.assertEqual(v['apn']['source'], 'configured')
        self.assertEqual(v['apn']['configured'], 'internet.example')

    def test_numeric_carrier_code_stays_out(self):
        v = mn.describe_mm(self.mm(OperatorName='00101'), {})
        self.assertEqual(v['carrier'], '')

    def test_signal_not_recent_is_minus_one(self):
        v = mn.describe_mm(self.mm(SignalQuality=(70, False)), {})
        self.assertEqual(v['signal'], -1)

    def test_sim_pin_state_with_retries(self):
        v = mn.describe_mm(self.mm(State=2, UnlockRequired=2), {})
        self.assertEqual(v['sim']['state'], 'pin')
        self.assertEqual(v['sim']['unlockable'], True)
        self.assertEqual(v['sim']['pin_retries'], 3)
        self.assertEqual(v['sim']['puk_retries'], 5)

    def test_sim_puk_state(self):
        v = mn.describe_mm(self.mm(State=-1, UnlockRequired=4), {})
        self.assertEqual(v['sim']['state'], 'puk')
        self.assertEqual(v['sim']['unlockable'], True)
        self.assertEqual(v['sim']['pin_retries'], 3)
        self.assertEqual(v['sim']['puk_retries'], 5)

    def test_sim_unknown_state(self):
        v = mn.describe_mm(self.mm(State=1, UnlockRequired=0), {})
        self.assertEqual(v['sim']['state'], 'unknown')
        self.assertEqual(v['sim']['unlockable'], False)

    def test_voice_sms_from_modem(self):
        v = mn.describe_mm(self.mm(HasVoice=False, HasMessaging=False), {})
        self.assertFalse(v['voice'])
        self.assertFalse(v['sms'])

    def test_voice_sms_absent_defaults(self):
        mm = self.mm()
        del mm['HasVoice'], mm['HasMessaging']
        v = mn.describe_mm(mm, {})
        self.assertFalse(v['voice'])
        self.assertFalse(v['sms'])

class UnlockHelpers(unittest.TestCase):
    def test_pin_valid(self):
        for ok in ('1234', '12345678', ' 9876 '):
            self.assertTrue(mn.pin_valid(ok))
        for bad in ('', '123', '123456789', '12a4', '  4'):
            self.assertFalse(mn.pin_valid(bad))

    def test_puk_valid(self):
        self.assertTrue(mn.puk_valid('12345678'))
        for bad in ('1234', '123456789', 'abcdefgh', ''):
            self.assertFalse(mn.puk_valid(bad))

    def test_unlock_pin_validates_before_any_modem_use(self):
        ok, msg = mn.unlock_pin('12a4', mm=None)
        self.assertFalse(ok)
        self.assertIn('4-8', msg)

    def test_unlock_puk_validates_both(self):
        ok, msg = mn.unlock_puk('1234', '1234', mm=None)
        self.assertFalse(ok)
        self.assertIn('8', msg)
        ok, msg = mn.unlock_puk('12345678', '123', mm=None)
        self.assertFalse(ok)
        self.assertIn('4-8', msg)

    def test_unlock_pin_refuses_without_modem(self):
        ok, msg = mn.unlock_pin('1234', mm=None)
        # mm=None means "no modem" only when the real modemmanager reports
        # nothing; with no D-Bus the helper returns a message, never raises.
        self.assertFalse(ok)
        self.assertTrue(isinstance(msg, str) and msg)

    def test_unlock_pin_success_and_wrong_pin(self):
        mm = {'ModemPath': '/org/freedesktop/ModemManager1/Modem/0',
              'SimPath': '/org/freedesktop/ModemManager1/SIM/1'}
        calls = []
        enabled = []
        orig_call, orig_en, orig_ret = mn._sim_call, mn._enable_modem, mn._sim_retries
        try:
            mn._sim_call = lambda path, method, *args: calls.append((path, method, args))
            mn._enable_modem = lambda path: enabled.append(path)
            ok, msg = mn.unlock_pin(' 1234 ', mm=mm)
            self.assertTrue(ok)
            self.assertEqual(calls, [('/org/freedesktop/ModemManager1/SIM/1', 'SendPin', ('1234',))])
            self.assertEqual(enabled, ['/org/freedesktop/ModemManager1/Modem/0'])

            class FakeDBusErr(Exception):
                def get_dbus_name(self):
                    return 'org.freedesktop.ModemManager1.Error.MobileEquipment.IncorrectPassword'

            def fail_call(*_args):
                raise FakeDBusErr('failed')

            mn._sim_call = fail_call
            mn._sim_retries = lambda mpath, key: 2 if (mpath == mm['ModemPath'] and key == 2) else None
            ok, msg = mn.unlock_pin('9999', mm=mm)
            self.assertFalse(ok)
            self.assertEqual(msg, 'Wrong SIM PIN (2 tries left)')
            self.assertNotIn('9999', msg)
        finally:
            mn._sim_call, mn._enable_modem, mn._sim_retries = orig_call, orig_en, orig_ret


if __name__ == '__main__':
    unittest.main()
