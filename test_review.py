import unittest
from unittest.mock import patch
from io import BytesIO
import analyst
import engine


@patch.object(analyst, "KEY", "fake-for-test")
@patch.object(analyst.request, "urlopen")
class ReviewTests(unittest.TestCase):
    def test_preview(self, fetch):
        for i in range(3):
            result = analyst.handle(i, [], {"question":"Why?"})
            self.assertEqual(len(result["evidence"]["automatic_trials"]),4)
            self.assertNotIn("fake-for-test",str(result))
        fetch.assert_not_called()

    def test_confirm(self, fetch):
        fetch.return_value = BytesIO(b'{"choices":[{"finish_reason":"stop","message":{"content":"Example answer"}}]}')
        preview = analyst.prepare(0, [], "Why?")
        result = analyst.handle(0, [], dict(question="Why?",confirm=True,evidence=preview["evidence"]))
        self.assertEqual(result["analysis"], "Example answer")
        fetch.assert_called_once()
        req = fetch.call_args.args[0]
        self.assertEqual(req.full_url,"https://api.groq.com/openai/v1/chat/completions")
        self.assertEqual(req.get_header("Authorization"),"Bearer fake-for-test")
        self.assertNotIn(b"fake-for-test",req.data)

    def test_reject_groq_secret(self, fetch):
        with self.assertRaises(ValueError):
            analyst.prepare(0, [], "gsk_example")
        fetch.assert_not_called()

    def test_no_key(self, fetch):
        with patch.object(analyst,"KEY",""):
            self.assertIn("error",analyst.analyze({}))
        fetch.assert_not_called()


    def test_changed_evidence(self, fetch):
        preview = analyst.prepare(0, [], "Why?")
        records = [engine.replay(0,engine.BASE)]
        self.assertIn("error",analyst.handle(0,records,dict(question="Why?",confirm=True,evidence=preview["evidence"])))
        fetch.assert_not_called()

    def test_unavailable(self, fetch):
        fetch.side_effect=TimeoutError
        self.assertIn("error",analyst.analyze({}))

    def test_secret(self, fetch):
        with self.assertRaises(ValueError):
            analyst.prepare(1, [], "fake-for-test")
        fetch.assert_not_called()

    def test_probe(self, fetch):
        fetch.return_value=BytesIO(b'{"choices":[{"finish_reason":"stop","message":{"content":"OK"}}]}')
        result=analyst.handle(0,[],dict(check_groq=True))
        self.assertTrue(result["verified"])
        body=analyst.json.loads(fetch.call_args.args[0].data)
        self.assertEqual(list(body),["model","messages"])
        self.assertEqual(len(body["messages"]),1)
        self.assertNotIn("checkout",str(body))

    def test_http_400(self, fetch):
        from urllib.error import HTTPError
        data=b'{"error":{"type":"invalid_request_error","code":"model_decommissioned","message":"fake-for-test","param":"model"}}'
        fetch.side_effect=HTTPError("unused",400,"bad",{},BytesIO(data))
        msg=analyst.analyze()["error"]
        self.assertIn("model_decommissioned",msg)
        self.assertNotIn("fake-for-test",msg)

    def test_swap(self,fetch):
        with patch.object(analyst,"KEY","eyJExample"):
            self.assertIn("database key",analyst.analyze()["error"])
            fetch.assert_not_called()
