import gzip
import json
import unittest
from unittest.mock import patch, MagicMock

import stage4b_transport as t

F=t.Request("finder",category=123)
H=t.Request("history",asins=("B000000002","B000000001"))
KEY="mock_key_not_a_real_secret"

def finder(**kw):
    d=dict(tokensConsumed=11,tokensLeft=30,asinList=["B000000001"],totalResults=100)
    d.update(kw)
    return json.dumps(d).encode()

def history(**kw):
    d=dict(tokensConsumed=2,tokensLeft=28,products=[dict(asin="B000000001",domainId=2)])
    d.update(kw)
    return json.dumps(d).encode()

class TransportTests(unittest.TestCase):
    def test_domain_and_request_options(self):
        path,params=H.params()
        self.assertEqual(path,"product")
        self.assertEqual(params,dict(domain=2,asin="B000000001,B000000002",
                                      history=1,days=400,update=-1))
        path,params=F.params()
        self.assertEqual(path,"query")
        self.assertEqual(params["domain"],2)
        self.assertEqual(json.loads(params["selection"])["perPage"],50)
        self.assertNotIn("stats",params)

    def test_bad_requests(self):
        for kwargs in (dict(kind="other"),dict(kind="finder",category=True),
                       dict(kind="finder",category=1,page=200),
                       dict(kind="history",asins=("X",)),
                       dict(kind="history",asins=("B000000001",)*2)):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                t.Request(**kwargs)

    def test_history_fingerprint_order_independent(self):
        self.assertEqual(H.fingerprint,t.Request("history",asins=tuple(reversed(H.asins))).fingerprint)

    def test_valid_finder_history(self):
        self.assertEqual(t.parse(finder(),F)[:2],(11,30))
        self.assertEqual(t.parse(history(),H)[:2],(2,28))

    def test_bad_envelope(self):
        for raw in (b'null',b'{"tokensConsumed":1,"tokensConsumed":2}',b'{"x":NaN}',
                    finder(tokensConsumed=True),finder(tokensConsumed=None),
                    finder(tokensLeft=-1),finder(error={"message":"hidden"})):
            with self.subTest(raw=raw),self.assertRaises(t.TransportError):
                t.parse(raw,F)

    def test_overrun_preserves_cost(self):
        with self.assertRaises(t.TransportError) as err:
            t.parse(finder(tokensConsumed=13),F)
        self.assertEqual(err.exception.actual,13)
        self.assertEqual(err.exception.code,"TOKEN_OVERRUN")

    def test_invalid_finder(self):
        for raw in (finder(asinList=["bad"]),finder(asinList=["B000000001"]*2),
                    finder(totalResults=0),finder(asinList=[["B000000001"]])):
            with self.assertRaises(t.TransportError): t.parse(raw,F)

    def test_invalid_history(self):
        for product in (dict(asin="B000000003",domainId=2),
                        dict(asin="B000000001",domainId=1),
                        dict(asin="B000000001",domainId=True),
                        dict(asin=[],domainId=2)):
            with self.assertRaises(t.TransportError): t.parse(history(products=[product]),H)

    def test_live_disabled_even_with_key(self):
        with patch.object(t,"_exchange") as call:
            self.assertEqual(t.run_live(ledger=None,spec=F,key=KEY)["status"],"LIVE_RELEASE_BLOCKED")
            call.assert_not_called()

    def test_https_fixed_host_and_gzip(self):
        with patch.object(t.http.client,"HTTPSConnection") as factory:
            conn=factory.return_value
            response=conn.getresponse.return_value
            response.status=200
            response.getheader.return_value="gzip"
            response.read1.side_effect=[gzip.compress(finder()),b""]
            self.assertEqual(t._exchange(F,KEY),finder())
            self.assertEqual(factory.call_args.args,(t.HOST,443))
            self.assertEqual(conn.request.call_args.args[0],"GET")
            self.assertTrue(conn.request.call_args.args[1].startswith("/query?"))
            self.assertEqual(conn.request.call_args.kwargs["headers"]["Accept-Encoding"],"gzip")
            conn.close.assert_called_once()

    def test_no_retry_redirect_or_http_failure(self):
        for status in (301,429,503):
            with patch.object(t.http.client,"HTTPSConnection") as factory:
                conn=factory.return_value
                conn.getresponse.return_value.status=status
                with self.assertRaises(t.TransportError): t._exchange(F,KEY)
                conn.request.assert_called_once()

    def test_network_exception_redacted(self):
        with patch.object(t.http.client,"HTTPSConnection") as factory:
            factory.return_value.request.side_effect=RuntimeError(KEY)
            with self.assertRaises(t.TransportError) as err: t._exchange(F,KEY)
            self.assertNotIn(KEY,str(err.exception))
            self.assertIsNone(err.exception.__cause__)

    def test_wire_and_decompressed_limit(self):
        for encoding,wire,limit in (("identity",b"x"*20,8),("gzip",gzip.compress(b"x"*100),100)):
            with patch.object(t.http.client,"HTTPSConnection") as factory, patch.object(t,"MAX_WIRE",limit), patch.object(t,"MAX_BODY",10):
                response=factory.return_value.getresponse.return_value
                response.status=200
                response.getheader.return_value=encoding
                response.read1.side_effect=[wire,b""]
                with self.assertRaises(t.TransportError): t._exchange(F,KEY)

    def test_invalid_key_no_connection(self):
        with patch.object(t.http.client,"HTTPSConnection") as factory:
            with self.assertRaises(t.TransportError): t._exchange(F,"bad&key")
            factory.assert_not_called()
