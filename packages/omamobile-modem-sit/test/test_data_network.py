# SPDX-License-Identifier: MIT
import env  # noqa: F401  (paths and sys.path first)
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, patch
import data_network
from data_network import Resolver, SleepHold, configuration, counters, guarded, internet_path, looks_silent, sleep_signal

class ResolverTests(unittest.TestCase):
    def test_fallback_restoration_preserves_new_wifi_dns(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/'resolv'; p.write_text('wifi original\n'); r=Resolver(p)
            r.update(True,['192.0.2.53']); self.assertIn('192.0.2.53',p.read_text())
            r.update(False,[]); self.assertEqual(p.read_text(),'wifi original\n')
            r.update(True,['192.0.2.53']); p.write_text('wifi new\n')
            r.update(False,[]); self.assertEqual(p.read_text(),'wifi new\n')
    def test_rejects_inactive_or_wrong_bearer(self):
        for data in (b'',bytes(132),b'\0\0\2\1\3'+bytes(127)):
            with self.assertRaises(ValueError): configuration(data)

class RouteTests(unittest.TestCase):
    def test_only_logind_sleep_announcements_count(self):
        line = '{"type":"signal","member":"PrepareForSleep","payload":{"type":"b","data":[%s]}}'
        self.assertIs(sleep_signal(line % 'true'), True)
        self.assertIs(sleep_signal(line % 'false'), False)
        self.assertIsNone(sleep_signal(line.replace('PrepareForSleep', 'PrepareForShutdown') % 'true'))
        self.assertIsNone(sleep_signal('{"member":"PrepareForSleep","payload":{"data":["yes"]}}'))
        self.assertIsNone(sleep_signal('not json'))
        self.assertIsNone(sleep_signal('[]'))

    def test_the_route_goes_at_the_announcement_and_waits_for_wifi_after(self):
        hold = SleepHold(grace=10)
        self.assertFalse(hold.active)
        self.assertTrue(hold.announced(routed=True))     # remove it now
        self.assertFalse(hold.announced(routed=False))   # a second announcement changes nothing
        self.assertTrue(hold.active)
        self.assertFalse(hold.returns(others=True, now=0))   # not while asleep
        hold.over(now=100)
        self.assertTrue(hold.active)
        self.assertFalse(hold.returns(others=False, now=105))    # Wi-Fi not back, grace not over
        self.assertTrue(hold.returns(others=True, now=106))      # Wi-Fi leads out again
        self.assertFalse(hold.active)
        self.assertFalse(hold.returns(others=True, now=107))     # once

    def test_without_wifi_the_route_returns_after_the_grace(self):
        hold = SleepHold(grace=10)
        hold.announced(routed=True)
        hold.over(now=100)
        self.assertFalse(hold.returns(others=False, now=109.9))
        self.assertTrue(hold.returns(others=False, now=110))

    def test_a_route_that_was_not_there_is_not_brought_back(self):
        hold = SleepHold(grace=10)
        self.assertFalse(hold.announced(routed=False))   # removed earlier: silent bearer, roaming
        hold.over(now=100)
        self.assertFalse(hold.active)
        self.assertFalse(hold.returns(others=True, now=200))

    def test_a_sleep_during_the_wait_keeps_the_route_owed(self):
        hold = SleepHold(grace=10)
        hold.announced(routed=True)
        hold.over(now=100)
        self.assertFalse(hold.announced(routed=False))   # asleep again before it came back
        hold.over(now=200)
        self.assertTrue(hold.returns(others=True, now=201))

    def test_roaming_ends_the_wait(self):
        hold = SleepHold(grace=10)
        hold.announced(routed=True)
        hold.over(now=100, allowed=False)
        self.assertFalse(hold.active)
        hold.announced(routed=True)
        hold.over(now=300)
        hold.cancel()
        self.assertFalse(hold.returns(others=True, now=301))

    def test_counters_read_ip_json(self):
        stats=[{'stats64':{'rx':{'bytes':0,'packets':0},'tx':{'bytes':900,'packets':12}}}]
        self.assertEqual(counters(stats),(0,12))
    def test_sending_without_receiving_looks_silent(self):
        self.assertTrue(looks_silent(True,(0,10),(0,14)))
    def test_the_journal_names_the_path_and_says_none_when_nothing_leads_out(self):
        wifi={'dst':'default','gateway':'192.168.178.1','dev':'wlp1s0','metric':600}
        self.assertEqual(internet_path(True,[]),'cellular')
        self.assertEqual(internet_path(True,[wifi]),'Wi-Fi/other')    # the bearer behind Wi-Fi
        self.assertEqual(internet_path(False,[wifi]),'Wi-Fi/other')
        self.assertEqual(internet_path(False,[]),'none')              # no default route at all
    def test_receiving_idle_or_unrouted_is_not_silent(self):
        self.assertFalse(looks_silent(True,(100,10),(900,40)))
        self.assertFalse(looks_silent(True,(0,10),(0,10)))
        self.assertFalse(looks_silent(False,(0,10),(0,40)))

class WatchTests(unittest.TestCase):
    def test_a_stalled_or_failed_ip_is_retried(self):
        def stalled(): raise subprocess.TimeoutExpired(('ip','route'),20)
        def failed(): raise RuntimeError('Cellular network operation failed: ip')
        def garbled(): raise ValueError('Expecting value')
        for step in (stalled,failed,garbled):
            self.assertIsNotNone(guarded(step))
        self.assertIsNone(guarded(lambda: None))
    def test_other_errors_still_end_the_service(self):
        def broken(): raise KeyError('dev')
        with self.assertRaises(KeyError): guarded(broken)


class DeviceTests(unittest.TestCase):
    def run_find(self, carrier, busy=(), cid=1, fail=None, stopped=lambda: False, probe=None):
        commands = []
        def run(*args):
            commands.append(args)
            if args[:3] == ('ip', '-j', 'address'):
                dev = args[-1]
                return ('[{"flags": ["%s"], "addr_info": [%s]}]' % (
                    'UP' if dev in busy else 'DOWN', '{}' if dev in busy else '')).encode()
            if fail and fail(args):
                raise RuntimeError('Cellular network operation failed: ip')
            return b''
        class Done:
            returncode = 0
        def undo(args, **kwargs):
            commands.append(tuple(args))
            return Done()
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(data_network, 'run', run), \
             patch.object(data_network.subprocess, 'run', undo), \
             patch.object(data_network.paths, 'RUN', Path(temp)), \
             patch.object(data_network, 'INTERFACE', Path(temp) / 'data-interface'):
            try:
                dev = data_network.find_device('192.0.2.10', cid, probe=probe or (lambda d: d == carrier),
                                               stopped=stopped)
            except (RuntimeError, InterruptedError):
                dev = None
            recorded = (Path(temp) / 'data-interface').read_text().strip() \
                if (Path(temp) / 'data-interface').exists() else None
        return dev, recorded, commands

    def test_stock_name_first_then_the_others(self):
        self.assertEqual(data_network.candidates(1)[:3], ['rmnet0', 'rmnet1', 'rmnet2'])
        self.assertEqual(data_network.candidates(2)[:2], ['rmnet1', 'rmnet0'])

    def test_the_device_that_answers_is_kept_and_recorded(self):
        dev, recorded, commands = self.run_find('rmnet1')
        self.assertEqual((dev, recorded), ('rmnet1', 'rmnet1'))
        # rmnet0 was tried and put back exactly; rmnet1 keeps address and route.
        self.assertIn(('ip', 'addr', 'del', '192.0.2.10/32', 'dev', 'rmnet0'), commands)
        self.assertIn(('ip', 'link', 'set', 'dev', 'rmnet0', 'down'), commands)
        self.assertIn(('ip', 'route', 'del', 'default', 'dev', 'rmnet0', 'metric', '700'), commands)
        self.assertNotIn(('ip', 'addr', 'del', '192.0.2.10/32', 'dev', 'rmnet1'), commands)
        self.assertEqual(commands[-1], ('ip', 'route', 'add', 'default', 'dev', 'rmnet1',
                                        'src', '192.0.2.10', 'metric', '700'))

    def test_a_configured_device_is_never_touched(self):
        dev, _, commands = self.run_find('rmnet2', busy=('rmnet0',))
        self.assertEqual(dev, 'rmnet2')
        self.assertFalse([c for c in commands if 'rmnet0' in c and c[:3] != ('ip', '-j', 'address')])

    def test_no_answer_anywhere_fails_and_leaves_nothing(self):
        dev, recorded, commands = self.run_find(None)
        self.assertEqual((dev, recorded), (None, None))
        ups = [c[-2] for c in commands if c[:4] == ('ip', 'link', 'set', 'dev') and c[-1] == 'up']
        downs = [c[-2] for c in commands if c[:4] == ('ip', 'link', 'set', 'dev') and c[-1] == 'down']
        self.assertEqual(ups, downs)

    def test_a_failed_step_puts_the_candidate_back(self):
        # The route add on rmnet0 fails (a stop kills the ip child): rmnet0 is
        # still put back, then rmnet1 is tried and kept.
        dev, recorded, commands = self.run_find(
            'rmnet1', fail=lambda a: a[:3] == ('ip', 'route', 'add') and 'rmnet0' in a)
        self.assertEqual((dev, recorded), ('rmnet1', 'rmnet1'))
        for step in (('ip', 'route', 'del', 'default', 'dev', 'rmnet0', 'metric', '700'),
                     ('ip', 'addr', 'del', '192.0.2.10/32', 'dev', 'rmnet0'),
                     ('ip', 'link', 'set', 'dev', 'rmnet0', 'down')):
            self.assertIn(step, commands)

    def test_a_stop_during_the_probe_puts_the_candidate_back_and_ends(self):
        state = {'stopped': False}
        def probe(dev):
            state['stopped'] = True      # SIGTERM arrives while rmnet0 is probed
            return True
        dev, recorded, commands = self.run_find(None, probe=probe, stopped=lambda: state['stopped'])
        self.assertEqual((dev, recorded), (None, None))
        self.assertIn(('ip', 'link', 'set', 'dev', 'rmnet0', 'down'), commands)
        self.assertIn(('ip', 'route', 'del', 'default', 'dev', 'rmnet0', 'metric', '700'), commands)
        # nothing after rmnet0 was touched
        self.assertFalse([c for c in commands if 'rmnet1' in c])

    def run_carrier(self, results, routes='[]', stop_at=None, end_at=None):
        """find_carrier on a clock that only its sleeps move. results: what
        each find_device call does, a device or None for no answer."""
        clock = {'now': 0}
        looked = []
        results = list(results)
        def find(address, cid, stopped):
            looked.append(clock['now'])
            dev = results.pop(0)
            if dev is None:
                raise data_network.NothingAnswered('no answer')
            return dev
        def sleep(seconds):
            clock['now'] += seconds
        def run(*args):
            text = routes(clock['now']) if callable(routes) else routes
            if text is None:
                raise RuntimeError('Cellular network operation failed: ip')
            return text.encode()
        with patch.object(data_network, 'find_device', find), \
             patch.object(data_network, 'run', run), \
             patch.object(data_network.time, 'sleep', sleep), \
             patch.object(data_network.time, 'monotonic', lambda: clock['now']), \
             patch('builtins.print') as printed:
            try:
                dev = data_network.find_carrier(
                    '192.0.2.10', 1, stopped=lambda: stop_at is not None and clock['now'] >= stop_at,
                    ended=lambda: end_at is not None and clock['now'] >= end_at)
            except InterruptedError:
                dev = 'interrupted'
        return dev, looked, clock['now'], printed.call_count

    def test_no_answer_is_tried_again_with_a_growing_wait(self):
        wifi = '[{"dst": "default", "dev": "wlan0", "metric": 600}]'
        dev, looked, _, lines = self.run_carrier([None] * 7 + ['rmnet1'], routes=wifi)
        self.assertEqual(dev, 'rmnet1')
        self.assertEqual([b - a for a, b in zip(looked, looked[1:])], [10, 20, 40, 80, 160, 300, 300])
        self.assertEqual(lines, 1)      # said once, not at every try

    def test_with_no_other_way_out_the_wait_stays_at_a_minute(self):
        for routes in ('[]', None):     # None: `ip` fails
            _, looked, _, _ = self.run_carrier([None] * 5 + ['rmnet0'], routes=routes)
            self.assertEqual([b - a for a, b in zip(looked, looked[1:])], [10, 20, 40, 60, 60])

    def test_losing_wifi_ends_a_long_wait(self):
        wifi = '[{"dst": "default", "dev": "wlan0", "metric": 600}]'
        # The sixth wait would be 300 s from 310; Wi-Fi goes at 400.
        _, looked, _, _ = self.run_carrier([None] * 6 + ['rmnet0'],
                                           routes=lambda now: wifi if now < 400 else '[]')
        self.assertEqual(looked[-2], 310)
        self.assertLessEqual(looked[-1], 405)

    def test_a_stop_or_the_bearers_end_stops_the_wait(self):
        for when in ({'stop_at': 4}, {'end_at': 4}):
            dev, looked, now, _ = self.run_carrier([None], **when)
            self.assertEqual((dev, looked, now), ('interrupted', [0], 4))

    def test_only_an_unanswered_probe_is_tried_again(self):
        with patch.object(data_network, 'find_device', side_effect=RuntimeError('other')):
            with self.assertRaisesRegex(RuntimeError, 'other'):
                data_network.find_carrier('192.0.2.10', 1, lambda: False, lambda: False)

    def run_main(self, find):
        """main() up to the end of its first look for a device, with a real
        socket in systemd's place. Returns what was told when find_carrier ran
        and everything told by the end."""
        told = []
        with tempfile.TemporaryDirectory() as temp, \
             socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.bind(temp + '/notify')
            sock.setblocking(False)
            def heard():
                while True:
                    try:
                        told.append(sock.recv(200).decode())
                    except BlockingIOError:
                        return list(told)
            during = []
            def carrier(*args, **kwargs):
                during.extend(heard())
                return find()
            response = Path(temp) / 'response'
            response.write_bytes(bytes(132))
            with patch.dict('os.environ', NOTIFY_SOCKET=temp + '/notify'), \
                 patch.object(data_network.paths, 'RUN', Path(temp)), \
                 patch.object(data_network, 'RESPONSE', response), \
                 patch.object(data_network, 'INTERFACE', Path(temp) / 'data-interface'), \
                 patch.object(data_network, 'configuration', lambda data: ('192.0.2.10', ['192.0.2.53'])), \
                 patch.object(data_network, 'switched_off', lambda: False), \
                 patch.object(data_network, 'roaming_blocked', lambda: False), \
                 patch.object(data_network, 'find_carrier', carrier), \
                 patch.object(data_network, 'resolver_for', MagicMock()), \
                 patch.object(data_network, 'SleepWatch', MagicMock()), \
                 patch.object(data_network, 'counters', lambda stats: (0, 0)), \
                 patch.object(data_network, 'run', lambda *args: b'[]'), \
                 patch.object(data_network.signal, 'signal'), \
                 patch.object(data_network.cp, 'online', lambda: False), \
                 patch('builtins.print'):
                data_network.main()
            return during, heard()

    def test_the_status_says_connecting_until_a_device_answers(self):
        self.assertEqual(self.run_main(lambda: 'rmnet0'),
                         (['STATUS=connecting'], ['STATUS=connecting', 'STATUS=connected']))

    def test_a_wait_that_ends_without_a_device_never_says_connected(self):
        def ended():
            raise InterruptedError('the bearer ended')
        self.assertEqual(self.run_main(ended), (['STATUS=connecting'], ['STATUS=connecting']))

    def test_the_status_is_only_told_where_somebody_listens(self):
        with patch.dict('os.environ', NOTIFY_SOCKET='/nonexistent/notify'):
            data_network.set_status('connecting')
        with patch.dict('os.environ', clear=True):
            data_network.set_status('connecting')

    def test_a_stale_record_is_cleared_at_start(self):
        commands = []
        class Done:
            returncode = 0
        def undo(args, **kwargs):
            commands.append(tuple(args))
            return Done()
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(data_network.subprocess, 'run', undo), \
             patch.object(data_network, 'INTERFACE', Path(temp) / 'data-interface'):
            (Path(temp) / 'data-interface').write_text('rmnet2\n')
            data_network.clear_stale()
            self.assertFalse((Path(temp) / 'data-interface').exists())
        self.assertEqual(commands, [('ip', 'route', 'del', 'default', 'dev', 'rmnet2', 'metric', '700'),
                                    ('ip', 'addr', 'flush', 'dev', 'rmnet2'),
                                    ('ip', 'link', 'set', 'dev', 'rmnet2', 'down')])


class SwitchedOffTests(unittest.TestCase):
    """Boot and sitd's reconnect start the service; the stored choice holds."""

    def start(self, config):
        class Started(Exception):
            pass
        commands = []
        with tempfile.TemporaryDirectory() as temp:
            conf = Path(temp) / 'modem-sit.conf'
            conf.write_text(config)
            with patch.object(data_network.paths, 'CONFIG', conf), \
                 patch.object(data_network.paths, 'RUN', Path(temp)), \
                 patch.object(data_network, 'INTERFACE', Path(temp) / 'data-interface'), \
                 patch.object(data_network, 'run', lambda *a: commands.append(a)), \
                 patch.object(data_network, 'wait_for_bearer', side_effect=Started):
                try:
                    data_network.main()
                    started = False
                except Started:
                    started = True
        self.assertEqual(commands, [])
        return started

    def test_off_ends_the_service_before_it_touches_the_network(self):
        self.assertFalse(self.start('[data]\nenabled = no\n'))

    def test_on_missing_or_unknown_goes_on(self):
        for config in ('[data]\nenabled = yes\n', '[data]\nroaming = yes\n', '', '[data]\nenabled = maybe\n'):
            self.assertTrue(self.start(config), config)


class RoamingServiceTests(unittest.TestCase):
    """The whole service against a stand-in ip: when the route is there."""

    def serve(self, states, roaming='no', probe=None, sleeps=None, wifi=(), roaming_on=None):
        """Runs main() through the registration states (None: no state file),
        one per wait; the default route's presence at each, and the state at
        every time it was added. sleeps: {wait number: sleep starts or ends};
        wifi: the wait numbers from which on Wi-Fi leads out, or not;
        roaming_on: the wait number that ends with data roaming switched on."""
        import json
        states = list(states)
        seen, routes, log = [], set(), []
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            conf, state, response = temp / 'conf', temp / 'state.json', temp / 'response'
            conf.write_text(f'[data]\nroaming = {roaming}\n')
            response.write_bytes(bytes([0, 0, 1, 0]))

            def become(value):
                state.unlink(missing_ok=True)
                if value is not None:
                    state.write_text(json.dumps(dict(modem=dict(registration=value))))

            def step(*_):
                seen.append((states.pop(0), bool(routes)))
                if len(seen) == roaming_on:
                    conf.write_text('[data]\nroaming = yes\n')
                events = [sleeps[len(seen)]] if sleeps and len(seen) in sleeps else []
                if states:
                    become(states[0])
                else:
                    response.unlink(missing_ok=True)
                return events

            def run(*args):
                if args[:3] == ('ip', 'route', 'add'):
                    log.append(json.loads(state.read_text())['modem']['registration'] if state.exists() else None)
                    routes.add(args[5])
                elif args[:3] == ('ip', 'route', 'del'):
                    routes.discard(args[5])
                elif args[:4] == ('ip', '-j', 'route', 'show'):
                    others = [dict(dev='wlan0', metric=600)] if len(seen) in wifi else []
                    return json.dumps([dict(dev=d, metric=700) for d in routes] + others).encode()
                elif args[:3] == ('ip', '-j', '-s'):
                    return json.dumps([dict(stats64=dict(rx=dict(packets=0, bytes=0), tx=dict(packets=0, bytes=0)))]).encode()
                elif args[:3] == ('ip', '-j', 'address'):
                    return b'[{"flags": [], "addr_info": []}]'
                return b''

            def undo(args, **_):
                if tuple(args[:3]) == ('ip', 'route', 'del'):
                    routes.discard(args[5])

            class Watch:
                wait = staticmethod(step)
                close = staticmethod(lambda: None)

            class NoResolver:
                update = restore = staticmethod(lambda *_: None)
            become(states[0])
            with patch.object(data_network.paths, 'CONFIG', conf), patch.object(data_network.paths, 'RUN', temp), \
                 patch.object(data_network, 'INTERFACE', temp / 'data-interface'), \
                 patch.object(data_network, 'RESPONSE', response), \
                 patch.object(data_network, 'configuration', lambda _: ('192.0.2.1', [])), \
                 patch.object(data_network, 'run', run), \
                 patch.object(data_network.subprocess, 'run', undo), \
                 patch.object(data_network, 'answers', probe(become) if probe else lambda _: True), \
                 patch.object(data_network, 'resolver_for', lambda *_: NoResolver), \
                 patch.object(data_network, 'SleepWatch', Watch), \
                 patch.object(data_network.cp, 'online', lambda: True), \
                 patch.object(data_network.signal, 'signal', lambda *_: None), \
                 patch.object(data_network.time, 'sleep', step):
                data_network.main()
        self.assertEqual(routes, set())
        return seen, log

    def test_start_waits_for_the_home_network(self):
        seen, added = self.serve([None, 'unknown', 'searching', 'home', 'home'])
        self.assertEqual(seen, [(None, False), ('unknown', False), ('searching', False), ('home', True), ('home', True)])
        self.assertEqual(added, ['home'])

    def test_abroad_it_never_adds_the_route(self):
        seen, added = self.serve(['unknown', 'roaming', 'searching', 'roaming'])
        self.assertEqual((len(seen), added), (4, []))

    def test_a_gap_or_sitd_gone_takes_the_route_away_until_home(self):
        seen, added = self.serve(['home', 'searching', 'roaming', 'searching', None, 'home'])
        self.assertEqual([routed for _, routed in seen], [True, False, False, False, False, True])
        self.assertEqual(added, ['home', 'home'])

    def test_roaming_switched_on_abroad_brings_the_route_back(self):
        out = StringIO()
        with redirect_stdout(out):
            seen, added = self.serve(['home', 'roaming', 'roaming'], roaming_on=2)
        self.assertEqual([routed for _, routed in seen], [True, False, True])
        self.assertEqual(added, ['home', 'roaming'])
        self.assertIn('the cellular default route is back', out.getvalue())
        self.assertNotIn('On the home network', out.getvalue())   # it isn't

    def test_with_roaming_on_nothing_waits(self):
        seen, added = self.serve([None, 'searching', 'roaming'], roaming='yes')
        self.assertEqual([routed for _, routed in seen], [True, True, True])
        self.assertEqual(added, [None])

    def test_roaming_found_while_probing_waits_again(self):
        tries = []
        def probe(become):
            def answers(_):
                tries.append(1)
                if len(tries) == 1:
                    become('roaming')
                return True
            return answers
        seen, added = self.serve(['home', 'home', 'home'], probe=probe)
        self.assertEqual([routed for _, routed in seen], [False, True, True])
        self.assertEqual(added, ['home', 'home'])
        self.assertEqual(len(tries), 2)   # the first device was put back, not kept

    def test_a_gap_with_wifi_up_puts_the_route_back_behind_it(self):
        # Otherwise the next sleep would find no route to hold, and the wake
        # would add it at once, before Wi-Fi is back.
        seen, added = self.serve(['home', 'searching', 'home', 'home'], wifi=(0, 1, 2, 3, 4))
        self.assertEqual([routed for _, routed in seen], [True, False, True, True])
        self.assertEqual(added, ['home', 'home'])

    def test_asleep_while_searching_still_waits_for_wifi_at_home(self):
        # The route was away for the search when the sleep was announced; at
        # the wake it waits for Wi-Fi like one that was there.
        seen, added = self.serve(['home', 'searching', 'searching', 'home', 'home', 'home'],
                                 sleeps={2: True, 3: False}, wifi=(5, 6))
        self.assertEqual([routed for _, routed in seen], [True, False, False, False, False, True])
        self.assertEqual(added, ['home', 'home'])

    def test_a_flapping_network_keeps_the_growing_wait(self):
        # No device answers and the phone keeps losing its home network: the
        # wait goes on growing, it isn't started over at every return.
        now, probes, waits = [0.0], [], []
        home = lambda: int(now[0]) % 7 == 1   # away at the end of every wait
        def probe(*_, **__):
            probes.append(now[0])
            raise data_network.NothingAnswered('No device answers')
        def sleep(seconds):
            now[0] += seconds
        with patch.object(data_network, 'find_device', probe), \
             patch.object(data_network, 'others_lead_out', lambda: False), \
             patch.object(data_network.time, 'sleep', sleep), \
             patch.object(data_network.time, 'monotonic', lambda: now[0]):
            with self.assertRaises(InterruptedError):
                data_network.find_carrier('192.0.2.1', 1, stopped=lambda: False,
                                          ended=lambda: now[0] > 600, withheld=lambda: not home())
        for i, (a, b) in enumerate(zip(probes, probes[1:]), 1):
            self.assertGreaterEqual(b - a, data_network.retry_delay(i, False))
        self.assertGreater(len(probes), 2)

    def test_the_modem_gone_while_probing_ends_the_service(self):
        # The modem leaves the home network and goes offline in one probe.
        def probe(become):
            def answers(_):
                become('searching')
                data_network.RESPONSE.unlink()
                return False
            return answers
        seen, added = self.serve(['home', 'home'], probe=probe)
        self.assertEqual((seen, added), ([], ['home']))

    def test_searching_at_a_wake_keeps_the_wait_for_wifi(self):
        # Asleep after wait 1, awake after wait 2, then a short search. With
        # Wi-Fi back at wait 4 the route returns behind it: SleepHold still
        # had it to bring back.
        seen, added = self.serve(['home', 'home', 'searching', 'searching', 'home', 'home'],
                                 sleeps={1: True, 2: False}, wifi=(4, 5, 6))
        self.assertEqual([routed for _, routed in seen], [True, False, False, False, True, True])
        self.assertEqual(added, ['home', 'home'])


class RunDirTests(unittest.TestCase):
    def test_clients_keep_sitd_mode_0710(self):
        import paths as p
        with tempfile.TemporaryDirectory() as temp:
            run = Path(temp) / 'run'
            run.mkdir(mode=0o710); run.chmod(0o710)
            with patch.object(p, 'RUN', run):
                p.run_dir()
                self.assertEqual(run.stat().st_mode & 0o777, 0o710)
                run.chmod(0o777)          # anything wider is narrowed to 0710 at most
                p.run_dir()
                self.assertEqual(run.stat().st_mode & 0o777, 0o710)
            missing = Path(temp) / 'new'
            with patch.object(p, 'RUN', missing):
                p.run_dir()
                self.assertEqual(missing.stat().st_mode & 0o777, 0o700)

    def test_data_service_and_sit_client_do_not_use_private_dir_on_run(self):
        for name in ('data_network.py', 'sit.py'):
            text = (Path(__file__).resolve().parent.parent / 'lib' / name).read_text()
            self.assertNotIn('private_dir(paths.RUN)', text)
            self.assertNotIn('private_dir(RUN)', text)
