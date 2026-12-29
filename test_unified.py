import unittest
from unittest.mock import patch
from pathlib import Path
from urllib.error import HTTPError
import console
import knowledge
import analyst


class UnifiedTests(unittest.TestCase):
    def test_single_launcher(self):
        self.assertEqual([p.name for p in Path(__file__).parent.glob('*.bat')],['Start-Sentinel.bat'])
        self.assertIn('docker compose up',Path(__file__).with_name('Start-Sentinel.bat').read_text())

    def test_shared_assets(self):
        self.assertIn('function scene()',console.HOME)
        self.assertIn('function paint()',console.HOME)
        self.assertIn('font-family:Barlow',console.HOME)
        self.assertIn('sentinel.adaptive.palette',console.HOME)
        self.assertIn('href="/lab"',console.HOME)

    @patch('builtins.input',side_effect=AssertionError('Interactive prompt'))
    @patch.object(knowledge,'call',side_effect=HTTPError('x',404,'missing',{},None))
    def test_no_creation_without_consent(self,call,prompt):
        with patch.multiple(knowledge,ACTIVE=True,URL='old',KEY='oldkey',STATUS='old status'):
            result=console.connect(dict(endpoint='https://example.cloud.qdrant.io',key='newkey'))
            self.assertIn('Existing settings kept',result['message'])
            self.assertEqual(knowledge.KEY,'oldkey')
            self.assertTrue(knowledge.ACTIVE)
            self.assertEqual(call.call_count,1)
            prompt.assert_not_called()

    def test_session(self):
        with patch.object(analyst,'KEY',''),patch.object(analyst.request,'urlopen') as remote:
            result=console.route(None,dict(action='connect',groq='Bearer gsk_example'))
            self.assertNotIn('gsk_example',str(result))
            self.assertEqual(analyst.KEY,'gsk_example')
            remote.assert_not_called()
            with self.assertRaises(ValueError):
                console.connect(dict(endpoint='https://example.com',key='unknown'))
