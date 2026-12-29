from contextlib import closing
from http.server import HTTPServer, BaseHTTPRequestHandler
import os
import tempfile
import threading
import unittest
from unittest.mock import patch
import probes
import console
from services import Registry

URL='https://app.example.com/health'
OK=(200,32,'')
FAIL=(503,6,'HTTP 503')


class Tests(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ,{'SENTINEL_HOSTS':'','SENTINEL_LOCAL_ENDPOINTS':'','SENTINEL_FIRST_URL':''})
        env.start()
        self.addCleanup(env.stop)
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=temp.name+'/test.db'
        self.reg=Registry(self.path)
        self.id=self.reg.register('Checkout',URL,15)

    def test_policy(self):
        for url in ['http://example.com','https://localhost','https://user:x@example.com/',
                    'https://example.com:8443','https://127.0.0.1/','https://[::1]/',
                    'https://example.com/?key=foo','https://example.com/#fragment','file:///etc/hosts']:
            with self.assertRaises(ValueError):
                probes.target(url)
        with patch.dict(os.environ,SENTINEL_HOSTS='example.com'):
            with self.assertRaises(ValueError):
                probes.target(URL)

    def test_mixed_dns(self):
        with patch('socket.getaddrinfo',return_value=[(0,0,0,'',('1.1.1.1',443)),(0,0,0,'',('10.1.2.3',443))]),patch('socket.create_connection') as connect:
            self.assertEqual(probes.check(URL)[2],'Blocked by target policy')
            connect.assert_not_called()

    def test_real_http(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(self.server.status)
                self.send_header('Location','https://example.com/')
                self.end_headers()
            def log_message(self,*args):
                pass
        with (HTTPServer(('127.0.0.1',0),Handler)) as server:
            url=f'http://127.0.0.1:{server.server_port}/health'
            with patch.dict(os.environ,SENTINEL_LOCAL_ENDPOINTS=url):
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    for code in [200,301,503,204]:
                        server.status=code
                        out=probes.bounded_check(url)
                        self.assertEqual(out[0],code)
                        self.assertEqual(bool(out[2]),code in (301,503))
                finally:
                    server.shutdown()

    def test_transitions(self):
        for i,result in enumerate([FAIL,OK,FAIL,FAIL,FAIL,OK,OK]):
            self.reg.record(self.id,0,result,100+i*15)
        item=Registry(self.path).list(191)['services'][0]
        self.assertEqual(item['state'],'Healthy')
        self.assertEqual(item['availability'],42.86)
        self.assertEqual(item['incidents'],[dict(opened=145,resolved=190,reason='HTTP 503')])
        self.assertEqual(self.reg.list(300)['services'][0]['state'],'Stale')

    def test_pause_and_delete(self):
        self.reg.change(self.id,'pause')
        self.reg.record(self.id,0,FAIL,100)
        self.reg.change(self.id,'resume')
        self.reg.record(self.id,0,OK,120)
        self.assertEqual(self.reg.list(125)['services'][0]['count'],0)
        self.reg.change(self.id,'delete')
        self.assertFalse(self.reg.list()['services'])

    @patch('services.enabled',return_value=True)
    @patch('services.notify')
    def test_email(self,send,enabled):
        for i,r in enumerate([FAIL,FAIL,FAIL,OK,OK]):
            self.reg.record(self.id,0,r,100+i*15)
        self.assertEqual(self.reg.list()['pending'],2)
        send.side_effect=TimeoutError()
        self.reg.deliver(161)
        self.assertEqual(self.reg.list()['pending'],2)
        send.side_effect=None
        self.reg.deliver(201)
        self.reg.deliver(202)
        self.assertEqual(self.reg.list()['pending'],0)
        self.assertIn('Recovered',send.call_args.args[0])

    @patch('analyst.analyze')
    def test_private(self,model):
        self.reg.record(self.id,0,OK,100)
        payload=dict(id=self.id,action='review',counts={'Database':1})
        with self.assertRaises(ValueError):
            console.route(self.reg,payload)
        model.assert_not_called()
        console.route(self.reg,dict(payload,approved=True))
        self.assertNotIn(URL,str(model.call_args))
        with self.assertRaises(ValueError):
            console.route(self.reg,dict(payload,approved=True,counts={'private':1}))

    def test_duplicates(self):
        with self.assertRaises(ValueError):
            self.reg.register('checkout','https://elsewhere.example/',60)
        with self.assertRaises(ValueError):
            self.reg.register('other',URL,60)
