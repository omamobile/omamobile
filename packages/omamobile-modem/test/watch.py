#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""omamobile-modem-cp watch: orderly stop intent suppresses false CP crash logs
only on OFFLINE (state 0) with a valid regular intent-<INVOCATION_ID> file."""
from importlib.machinery import SourceFileLoader
import importlib.util
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

_spec = importlib.util.spec_from_loader('modem_cp', SourceFileLoader('modem_cp', 'lib/omamobile-modem-cp'))
cp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cp)
INVOCATION = 'a' * 32


class StopLoop(Exception):
    pass


class WatchTests(unittest.TestCase):
    def run_watch(self, states, intent):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = root / 'run'
            run.mkdir()
            boot = root / 'boot'
            boot.write_bytes(b'')
            marker = run / ('intent-' + INVOCATION)
            if intent == 'valid':
                marker.write_text(INVOCATION + '\n')
            elif intent == 'wrong':
                marker.write_text('another invocation\n')
            elif intent == 'symlink':
                target = root / 'target'
                target.write_text(INVOCATION + '\n')
                marker.symlink_to(target)
            elif intent == 'dir':
                marker.mkdir()
            seq = iter(states)
            stderr = io.StringIO()

            def next_state(_fd, _cmd):
                try:
                    return next(seq)
                except StopIteration:
                    raise StopLoop()

            env = dict(os.environ, INVOCATION_ID=INVOCATION)
            with patch.object(cp, 'BOOT', str(boot)), \
                 patch.object(cp, 'RUN', run), \
                 patch.object(cp.fcntl, 'ioctl', side_effect=next_state), \
                 patch.object(cp, 'record_crash') as record_crash, \
                 patch.object(cp.time, 'sleep'), \
                 patch.dict(os.environ, env, clear=True), \
                 patch('sys.stderr', stderr):
                with self.assertRaises(StopLoop):
                    cp.watch()
                crashed_file = (run / 'crashed').read_text() if (run / 'crashed').exists() else None
                return record_crash.call_count, crashed_file, stderr.getvalue()

    def test_orderly_offline_skips_crash_recording(self):
        calls, crashed, log = self.run_watch([cp.ONLINE, 0], 'valid')
        self.assertEqual(calls, 0)
        self.assertIsNone(crashed)
        self.assertIn('CP OFFLINE during orderly stop', log)
        self.assertNotIn('crash recorded', log)

    def test_missing_wrong_nonregular_or_symlinked_intent_still_records_crash(self):
        for intent in (None, 'wrong', 'symlink', 'dir'):
            with self.subTest(intent=intent):
                calls, crashed, log = self.run_watch([cp.ONLINE, 0], intent)
                self.assertEqual(calls, 1)
                self.assertEqual(crashed, 'OFFLINE\n')
                self.assertIn('crash recorded', log)

    def test_crash_state_still_records_even_with_valid_intent(self):
        calls, crashed, log = self.run_watch([cp.ONLINE, 1], 'valid')
        self.assertEqual(calls, 1)
        self.assertEqual(crashed, 'CRASH_RESET\n')
        self.assertIn('crash recorded', log)


if __name__ == '__main__':
    unittest.main()
