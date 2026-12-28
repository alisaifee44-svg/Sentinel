import tempfile
import os
import unittest
from pathlib import Path
from engine import SCENARIOS, simulate, investigate, replay
from pydantic import ValidationError


class LabTests(unittest.TestCase):
    def test_baselines(self):
        for config, expected in zip(SCENARIOS, [472,287,575]):
            data = simulate(config)
            self.assertEqual(data['failed'],expected)
            self.assertEqual(sum(data['errors'][:10]),0)

    def test_recommendations(self):
        for i, expected in enumerate([0,2,1]):
            report = investigate(i)
            self.assertEqual(report['recommended'],expected)
            choice = report['trials'][expected]
            self.assertEqual(choice['failed'],0)
            self.assertEqual(choice['count'],SCENARIOS[i]['rps']*20)

    def test_bad_fix(self):
        self.assertFalse(replay(0, dict(ms=250,limit=1,rps=40))['pass'])

    def test_history_and_validation(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ['SENTINEL_DB'] = str(Path(d)/'test.sqlite3')
            import server
            with self.assertRaises(ValidationError):
                server.Settings(ms=80,limit=13,rps=40)
            for index in (0,1):
                server.run(index,server.Settings(ms=80, limit=4, rps=40))
            self.assertEqual(len(server.history(0)),1)
            self.assertEqual(server.reset(0)['removed'],1)
            self.assertEqual(server.history(0),[])
            self.assertEqual(len(server.history(1)),1)


if __name__ == '__main__':
    unittest.main()
