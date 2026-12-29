import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import analyst
import console
import diagnostics
import knowledge
from services import Registry


class KeyFree(unittest.TestCase):
    @patch.dict(os.environ, {'SENTINEL_WASITAI': '1'})
    def test_new_owner(self):
        with tempfile.TemporaryDirectory() as temp:
            registry = Registry(Path(temp)/'checks.sqlite')
            self.assertEqual(console.route(registry)['services'], [])

    def test_disconnect_and_local_search(self):
        with patch.multiple(knowledge, ACTIVE=True, KEY='test', URL='test'), \
                patch.object(analyst, 'KEY', 'test'), patch.object(knowledge, 'remote') as remote, \
                patch.object(analyst.request, 'urlopen') as groq, patch.object(knowledge,'STATUS','test'), \
                patch.object(knowledge, 'REQUEST', type('Note', (), {})()):
            console.route(None, {'action': 'local'})
            self.assertFalse(analyst.KEY or knowledge.KEY or knowledge.URL or knowledge.ACTIVE)
            source, guides = knowledge.search(0, 'query latency')
            self.assertEqual(source, 'Local index')
            self.assertEqual(len(guides), 2)
            analyst.handle(0, [], {'question': 'Why did requests time out?'})
            remote.assert_not_called()
            groq.assert_not_called()

    def test_check_state(self):
        entry = dict(state='Down', checked=1, points=[dict(code=503, reason='HTTP 503')]*2)
        self.assertIn('unavailable', diagnostics.explain(entry))
        entry['points'].append(dict(code=200, reason=''))
        self.assertIn('second consecutive', diagnostics.explain(entry))
        entry['state'] = 'Stale'
        self.assertIn('overdue', diagnostics.explain(entry))
        self.assertIn('hostname', diagnostics.guidance(0,'DNS lookup failed')[0])
        self.assertIn('certificate', diagnostics.guidance(0,'TLS verification failed')[1])
        self.assertIn('rate limiting', diagnostics.guidance(429,'HTTP 429')[0])

    @patch('analyst.analyze')
    @patch('http.client.HTTPConnection')
    def test_local_model(self, connection, cloud):
        registry = Mock()
        registry.list.return_value = dict(services=[dict(id=1, name='private',
            points=[dict(code=503, ms=10, reason='HTTP 503')])])
        data = dict(action='review', provider='ollama', approved=True, id=1,
                    model='small:1b', counts={'Database': 1})
        client = connection.return_value
        response = client.getresponse.return_value.__enter__.return_value
        response.status = 200
        response.read.side_effect = [b'{"details":{}}', b'{"message":{"content":"Review"}}',
                                     b'{"remote_host":"remote"}']
        self.assertEqual(console.route(registry,data)['analysis'], 'Review')
        body = json.loads(client.request.call_args.args[2])
        self.assertNotIn('private', str(body))
        self.assertIn('Database', str(body))
        self.assertIn('error', console.route(registry,data))
        self.assertEqual(client.request.call_count, 3)
        connection.side_effect = TimeoutError
        self.assertIn('error', console.route(registry,data))
        for name in ['http://other/', 'model:cloud']:
            with self.assertRaises(ValueError):
                console.route(registry, dict(data, model=name))
        cloud.assert_not_called()
