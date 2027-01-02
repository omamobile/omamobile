# SPDX-License-Identifier: MIT
"""No SIM at boot (an empty tray, an eUICC with no profile enabled): sitd
stays up, waits in its loop without tight polling, refuses calls, SMS and
the radio, and runs the start-up once a USIM is READY."""
import env  # noqa: F401  (paths and sys.path first)
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import Mock, patch
import bringup
import data_network
import paths
import service as app_service
from sit import ModemError, Sit

SETTINGS = paths.config('/nonexistent')
SETTINGS['network']['apn'] = 'internet.example'


def sim(card, *apps):
    payload = bytes([card, 0, len(apps)])
    for app_type, state in apps:
        record = bytearray(63)
        record[0], record[1] = app_type, state
        payload += bytes(record)
    return payload


ABSENT = sim(0)
READY = sim(1, (2, 5))


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class SimStageTests(unittest.TestCase):
    """bringup.start's SIM stage: only "nothing to register with" is NoSim."""

    def run_sim_stage(self, payload):
        service = Mock()
        service.client.request.return_value = payload
        service.client.next_indication.return_value = None
        now = [0.0]

        def tick():
            now[0] += .5
            return now[0]
        with patch.object(bringup.time, 'monotonic', side_effect=tick), \
             patch.object(bringup, 'radio') as radio, patch.object(bringup, 'radio_state') as state, \
             patch('builtins.print'):
            with self.assertRaises(TimeoutError) as raised:
                bringup.start(service, SETTINGS)
        radio.assert_not_called()
        state.assert_not_called()
        return raised.exception

    def test_no_card_is_no_sim_and_still_a_timeout(self):
        error = self.run_sim_stage(ABSENT)
        self.assertIsInstance(error, bringup.NoSim)
        self.assertIn('no SIM card detected', str(error))

    def test_the_boot_wait_polls_quietly(self):
        service = Mock()
        service.client.quiet = set()
        quiet_while_polling = []

        def request(ident, payload=b'', timeout=8):
            if ident != 0x0200:   # a slot choice (#1207) is no SIM poll
                raise ModemError(2, b'')
            quiet_while_polling.append(ident in service.client.quiet)
            return ABSENT
        service.client.request.side_effect = request
        now = [0.0]

        def tick():
            now[0] += .5
            return now[0]
        with patch.object(bringup.time, 'monotonic', side_effect=tick), patch('builtins.print'):
            with self.assertRaises(bringup.NoSim):
                bringup.start(service, SETTINGS)
        self.assertGreater(len(quiet_while_polling), 10)
        # No "SIT GET_SIM_STATUS: error=0" line a second for sim_timeout,
        # and the replies are logged again afterwards.
        self.assertTrue(all(quiet_while_polling))
        self.assertEqual(service.client.quiet, set())

    def test_sit_leaves_out_quiet_replies_but_not_errors(self):
        client = object.__new__(Sit)
        client.quiet = {0x0200}
        client.token = 7
        client.fd = -1
        error = [0]

        def reply(_timeout):
            # The answer to the request just written, with its token.
            return struct.pack('<BBHHIBB', 1, 0, 0x0200, 12, client.token, error[0], 0)
        with patch('sit.os.write', side_effect=lambda fd, data: len(data)), \
             patch.object(Sit, 'read_packet', side_effect=reply), patch('builtins.print') as printed:
            client.request(0x0200)
            printed.assert_not_called()
            client.quiet.clear()
            client.request(0x0200)
            self.assertEqual(printed.call_count, 1)
            client.quiet.add(0x0200)
            error[0] = 2
            with self.assertRaises(ModemError):
                client.request(0x0200)
            self.assertEqual(printed.call_count, 2)

    def test_a_card_with_no_application_is_no_sim(self):
        self.assertIsInstance(self.run_sim_stage(sim(1)), bringup.NoSim)

    def test_a_card_error_or_a_stuck_usim_still_ends_startup(self):
        for payload in (sim(2), sim(1, (2, 1))):
            error = self.run_sim_stage(payload)
            self.assertNotIsInstance(error, bringup.NoSim)

    def test_no_answer_still_ends_startup(self):
        service = Mock()
        service.client.request.side_effect = TimeoutError('SIT GET_SIM_STATUS')
        service.client.next_indication.return_value = None
        now = [0.0]

        def tick():
            now[0] += .5
            return now[0]
        with patch.object(bringup.time, 'monotonic', side_effect=tick), patch('builtins.print'):
            with self.assertRaises(TimeoutError) as raised:
                bringup.start(service, SETTINGS)
        self.assertNotIsInstance(raised.exception, bringup.NoSim)
        self.assertIn('no answer', str(raised.exception))


class WaitForSimTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.paths = patch.object(paths, 'RUN', self.root)
        self.paths.start()
        self.db = app_service.database(self.root / 'db')
        self.client = Mock()
        self.client.next_indication.return_value = None
        self.replies = []
        self.sim_requests = 0

        def request(ident, payload=b'', timeout=8, **kwargs):
            if ident == 0x0200:
                self.sim_requests += 1
                self.assertTrue(kwargs.get('quiet'), 'the wait polls quietly')
                return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
            if ident == 0x0801:
                return bytes([3, 0, 0, 0])
            raise AssertionError(f'unexpected request {ident:#06x} while waiting for a SIM')
        self.client.request.side_effect = request
        self.service = app_service.Service(self.client, self.db, SETTINGS)
        self.clock = Clock()
        self.time = patch.object(app_service.time, 'monotonic', self.clock)
        self.time.start()
        self.out = patch('builtins.print')
        self.printed = self.out.start()

    def tearDown(self):
        self.out.stop()
        self.time.stop()
        self.db.close()
        self.paths.stop()
        self.temp.cleanup()

    def lines(self):
        return [' '.join(str(a) for a in c.args) for c in self.printed.call_args_list]

    def run_loop(self, seconds, step=app_service.SIM_WAIT_TICK):
        """The loop's turns while waiting, one per tick (the loop's sleep)."""
        start = Mock()
        with patch.object(bringup, 'start', start):
            ran = False
            for _ in range(int(seconds / step)):
                if app_service.start_when_sim_ready(self.service, SETTINGS, lambda: False):
                    ran = True
                    break
                self.clock.now += step
        return ran, start

    def test_no_sim_forever_keeps_running_quietly(self):
        self.replies = [ABSENT]
        self.service.wait_for_sim(bringup.NoSim('No ready USIM within 120 s (no SIM card detected)'))
        ran, start = self.run_loop(6 * 3600)
        self.assertFalse(ran)
        start.assert_not_called()
        self.assertTrue(self.service.sim_wait)
        # One GET_SIM_STATUS every SIM_WAIT s, not every turn of the loop.
        self.assertLessEqual(self.sim_requests, 6 * 3600 // app_service.SIM_WAIT + 1)
        self.assertGreater(self.sim_requests, 6 * 3600 // app_service.SIM_WAIT - 2)
        # A single line for six hours without a SIM.
        self.assertEqual(len(self.lines()), 1, self.lines())
        self.assertIn('waiting for a SIM', self.lines()[0])
        state = json.loads((self.root / 'state.json').read_text())['modem']
        self.assertEqual((state['sim'], state['waiting_for_sim'], state['radio']),
                         (dict(state='absent'), True, 'off'))

    def test_sim_ready_after_some_polls_runs_the_startup_once(self):
        self.replies = [ABSENT] * 4 + [READY]
        self.service.wait_for_sim(bringup.NoSim('No ready USIM within 120 s (no SIM card detected)'))
        ran, start = self.run_loop(3600)
        self.assertTrue(ran)
        start.assert_called_once()
        self.assertIs(start.call_args.args[0], self.service)
        self.assertEqual(self.sim_requests, 5)
        self.assertFalse(self.service.sim_wait)
        self.assertEqual(self.service.current_stage, 'running')
        self.assertIn('SIM ready: starting registration', self.lines())

    def test_sim_status_indication_checks_at_once(self):
        self.replies = [ABSENT, READY]
        self.service.wait_for_sim(bringup.NoSim('no SIM'))
        self.assertFalse(app_service.start_when_sim_ready(self.service, SETTINGS, lambda: False))
        self.clock.now += 1
        # IND_SIM_STATUS_CHANGED, well before the next SIM_WAIT poll.
        self.service.event(bytes([2, 0, 0x10, 0x02, 8, 0, 0, 0]))
        with patch.object(bringup, 'start') as start:
            self.assertTrue(app_service.start_when_sim_ready(self.service, SETTINGS, lambda: False))
        start.assert_called_once()

    def test_a_sim_gone_again_during_startup_means_waiting_again(self):
        self.replies = [READY]
        self.service.wait_for_sim(bringup.NoSim('no SIM'))
        with patch.object(bringup, 'start', side_effect=bringup.NoSim('No ready USIM within 120 s')):
            self.assertFalse(app_service.start_when_sim_ready(self.service, SETTINGS, lambda: False))
        self.assertTrue(self.service.sim_wait)

    def test_other_startup_failures_end_the_service_as_at_boot(self):
        self.replies = [READY]
        self.service.wait_for_sim(bringup.NoSim('no SIM'))
        with patch.object(bringup, 'start', side_effect=TimeoutError('Modem registration deadline exceeded')):
            with self.assertRaises(TimeoutError):
                app_service.start_when_sim_ready(self.service, SETTINGS, lambda: False)

    def test_a_failing_poll_is_logged_once(self):
        self.replies = [ABSENT]
        self.service.wait_for_sim(bringup.NoSim('no SIM'))
        self.client.request.side_effect = ModemError(2, b'')
        for _ in range(10):
            self.assertFalse(self.service.poll_sim())
            self.clock.now += app_service.SIM_WAIT
        self.assertEqual(sum('SIM status poll failed' in line for line in self.lines()), 1)

    def test_calls_sms_and_radio_are_refused_without_a_sim(self):
        self.replies = [ABSENT]
        self.service.wait_for_sim(bringup.NoSim('no SIM'))
        for request in (dict(action='dial', number='+12025550199'),
                        dict(action='sms-send', request_id='0' * 32, number='+12025550199', text='x'),
                        dict(action='radio', on=True)):
            with self.assertRaises(RuntimeError) as raised:
                self.service.dispatch(request)
            self.assertIn('No SIM', str(raised.exception))
        self.assertEqual(self.service.dispatch(dict(action='status'))['modem']['waiting_for_sim'], True)

    def test_a_locked_card_while_waiting_says_why_and_keeps_waiting(self):
        self.replies = [ABSENT, sim(1, (2, 2))]
        self.service.wait_for_sim(bringup.NoSim('no SIM'))
        ran, start = self.run_loop(3600)
        self.assertFalse(ran)
        start.assert_not_called()
        self.assertTrue(self.service.sim_wait)
        advice = [line for line in self.lines() if line.startswith('SIM not usable')]
        self.assertEqual(len(advice), 1, self.lines())
        self.assertIn('PIN', advice[0])
        with self.assertRaises(RuntimeError) as raised:
            self.service.dispatch(dict(action='dial', number='+12025550199'))
        self.assertIn('SIM not usable: the SIM PIN lock is on', str(raised.exception))
        # The lock taken off (another phone) and the card back: no advice.
        self.replies = [READY]
        self.clock.now += app_service.SIM_WAIT
        with patch.object(bringup, 'start') as start:
            self.assertTrue(app_service.start_when_sim_ready(self.service, SETTINGS, lambda: False))
        self.assertIsNone(self.service.sim_lock_advice)

    def test_with_a_sim_nothing_is_gated(self):
        self.assertFalse(self.service.sim_wait)
        self.assertFalse(self.service.status()['modem']['waiting_for_sim'])
        with patch.object(app_service, 'radio') as radio:
            self.service.dispatch(dict(action='radio', on=True))
        radio.assert_called_once_with(True)


class BufferedPacketTests(unittest.TestCase):
    """The idle sleep is skipped when a whole packet is already buffered (two
    indications in one read), and kept for a partial one."""

    def test_has_packet(self):
        client = object.__new__(Sit)
        client.buffer = bytearray()
        self.assertFalse(client.has_packet())
        indication = bytes([2, 0, 0x10, 0x02, 8, 0, 0, 0])
        client.buffer.extend(indication[:5])
        self.assertFalse(client.has_packet())
        client.buffer.extend(indication[5:] + indication[:3])
        self.assertTrue(client.has_packet())
        self.assertEqual(client.read_packet(0), indication)
        self.assertFalse(client.has_packet())


class DataServiceTests(unittest.TestCase):
    def test_the_data_fallback_exits_while_sitd_waits_for_a_sim(self):
        with tempfile.TemporaryDirectory() as temp:
            state = Path(temp) / 'state.json'
            self.assertFalse(data_network.waiting_for_sim(state))
            state.write_text(json.dumps(dict(modem=dict(waiting_for_sim=True))))
            self.assertTrue(data_network.waiting_for_sim(state))
            state.write_text(json.dumps(dict(modem=dict(waiting_for_sim=False))))
            self.assertFalse(data_network.waiting_for_sim(state))
            state.write_text('[]')
            self.assertFalse(data_network.waiting_for_sim(state))

    def test_started_after_a_late_startup_only_when_enabled(self):
        calls = []

        def run(args, check=False):
            calls.append(args)
            return Mock(returncode=1 if 'is-enabled' in args else 0)
        with patch.object(app_service.subprocess, 'run', side_effect=run):
            app_service.start_data_service()
        self.assertEqual(calls, [['systemctl', 'is-enabled', '--quiet', 'omamobile-sit-data.service']])
        calls.clear()
        with patch.object(app_service.subprocess, 'run',
                          side_effect=lambda args, check=False: calls.append(args) or Mock(returncode=0)):
            app_service.start_data_service()
        self.assertEqual(calls[-1], ['systemctl', 'start', '--no-block', 'omamobile-sit-data.service'])
        with patch.object(app_service.subprocess, 'run', side_effect=FileNotFoundError), patch('builtins.print'):
            app_service.start_data_service()


if __name__ == '__main__':
    unittest.main()
