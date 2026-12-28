import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import analyst
import knowledge as k


class Retrieval(unittest.TestCase):
    def test_local(self):
        for i in range(3):
            provider,refs=k.search(i,"Why did checkout fail, and which fix should I test first?")
            self.assertEqual(refs[0]['title'],k.GUIDES[i][0])
            self.assertEqual(len(refs),2)

    def test_url(self):
        self.assertEqual(k.endpoint("https://x.aws.cloud.qdrant.io/"),"https://x.aws.cloud.qdrant.io:6333")
        for raw in ("http://abc.cloud.qdrant.io","https://cloud.qdrant.io","https://xyz.invalid"):
            with self.assertRaises(ValueError):
                k.endpoint(raw)

    @patch.object(k,'ACTIVE',True)
    @patch.object(k,'call',side_effect=TimeoutError())
    def test_fallback(self,call):
        self.assertEqual(k.search(0,'why')[0],"Local fallback")

    @patch.object(k,'ACTIVE',True)
    @patch.object(k,'call')
    def test_untrusted_source(self,call):
        call.return_value={"points":[{"id":1,"payload":{}},{"id":2,"payload":{}}]}
        self.assertEqual(k.search(0,"why")[0],"Local fallback")

    def test_bootstrap_and_reuse(self):
        points=[]
        writes=[]
        def fake(method,suffix="",body=None):
            if method=="GET":
                if not points:raise HTTPError("x",404,"missing",{},None)
                return {"config":{"params":{"vectors":{"size":len(k.VOCAB)}}}}
            if method=="PUT":
                writes.append(suffix)
                if suffix:points.extend(body['points'])
                return True
            if suffix=="/points":return points
            self.assertEqual(suffix,"/points/query")
            self.assertNotIn("question",body)
            return {"points":points[:2]}
        with patch.dict(k.os.environ,QDRANT_URL="https://x.aws.cloud.qdrant.io",QDRANT_API_KEY="test"), patch.object(k,"call",fake),patch.object(k,'ACTIVE',False),patch.object(k,'KEY',''),patch.object(k,'URL',''),patch("builtins.input",return_value="yes"):
            k.configure()
            k.configure()
            self.assertTrue(k.ACTIVE)
            self.assertEqual(writes,["","/points?wait=true"])
            result=analyst.prepare(0,[],"why")
            self.assertEqual(result['retrieval'],'Qdrant')
            self.assertEqual(result['evidence']['runbooks'][0]['source'],'RB-01')

    def test_diagnostics(self):
        for code in [401,403,429]:
            exc=HTTPError("secret",code,"secret",{},None)
            msg=k.explain(exc,"collection lookup")
            self.assertIn(str(code),msg)
            self.assertNotIn("secret",msg)
        self.assertIn("Q07",k.explain(TimeoutError(),"vector search"))

    def test_incomplete(self):
        with patch.dict(k.os.environ,QDRANT_URL="https://x.aws.cloud.qdrant.io",QDRANT_API_KEY="test"),patch.object(k,'ACTIVE',False),patch.object(k,'KEY',''),patch.object(k,'URL',''),patch.object(k,'STATUS',''),patch.object(k,'call',side_effect=[{"config":{"params":{"vectors":{"size":len(k.VOCAB)}}}},[]]):
            k.configure()
            self.assertFalse(k.ACTIVE)
            self.assertIn('Q12',k.status())

    def test_clipboard(self):
        sample="eyJExample.XyZ.Abc"
        for raw in [sample, "“"+sample+"”", "\ufeff"+sample+"\u200b", " "+sample+" "]:
            self.assertEqual(k.clean_key(raw),sample)
        for bad in ["eyJ…", "eyJ...", "gsk_example", "key with spaces","\x16"]:
            with self.assertRaises(ValueError):
                k.clean_key(bad)

    def test_fresh(self):
        with patch.dict(k.os.environ,QDRANT_API_KEY="bad",QDRANT_URL="bad"),patch.object(k,"prompt_key",side_effect=["\x16","eyJExample"]),patch("builtins.input",return_value="x.aws.cloud.qdrant.io"),patch.object(k,"call",side_effect=HTTPError("x",401,"bad",{},None)) as call,patch.object(k,"KEY",""),patch.object(k,"URL",""),patch.object(k,"STATUS",""):
            k.configure(fresh=True)
            self.assertEqual(k.KEY,"eyJExample")
            self.assertIn('401',k.status())
            call.assert_called_once()
