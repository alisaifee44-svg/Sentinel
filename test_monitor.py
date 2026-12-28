import time
import unittest
from unittest.mock import patch
from monitor import Lab


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)

    def test_approval_and_stale_actions(self):
        self.lab.action(dict(action='delay', version=0))
        for payload in [{}, dict(approved=1), dict(approved=False)]:
            with self.assertRaises(ValueError):
                self.lab.action(dict(action='restore', version=1, **payload))
        for action in ['outage','delete','restore']:
            with self.assertRaises(ValueError):
                self.lab.action(dict(action=action, version=0, approved=True))
        self.assertEqual(self.lab.fault, 'delay')
        self.lab.action(dict(action='restore', version=1, approved=True))
        self.assertEqual(self.lab.fault, 'normal')

    @patch('monitor.analyst.analyze')
    def test_model_has_no_control(self, analyze):
        self.lab.action(dict(action='outage', version=0))
        self.lab.samples.append(dict(version=1, status=503, ms=3, mb=45, cpu=1))
        with self.assertRaises(ValueError):
            self.lab.action(dict(action='review', version=1))
        analyze.assert_not_called()
        analyze.return_value = {'analysis':'restore'}
        self.lab.action(dict(action='review', version=1, approved=True))
        self.assertEqual(analyze.call_args.args[0],dict(fault='outage',samples=[dict(status=503,ms=3)]))
        self.assertEqual(self.lab.fault,'outage')

    def test_real_probes_and_expiry(self):
        self.lab.start()
        def wait(state):
            until = time.monotonic()+7
            while time.monotonic()<until:
                if self.lab.snapshot()['state']==state:
                    return
                time.sleep(.05)
            self.fail(state)
        self.lab.action(dict(action='delay',version=0))
        wait('Slow checkout')
        self.lab.action(dict(action='restore',version=1,approved=True))
        self.lab.action(dict(action='outage',version=2))
        wait('Unavailable')
        self.assertEqual(self.lab.snapshot()['points'][-1]['status'],503)
        with self.lab.lock:
            self.lab.deadline = 0
        wait('Healthy')
        self.assertEqual(self.lab.fault,'normal')
