# Stdlib tests for the Replyz Python SDK. No network: a fake sender records requests and returns canned answers.
import hashlib
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from replyz import Replyz, ReplyzError, solve_challenge, zero_bits  # noqa: E402
from replyz._http import RawResponse  # noqa: E402


class Fake:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append({"method": method, "url": url, "headers": headers, "body": body, "timeout": timeout})
        status, data, headers_out = self.answers.pop(0)
        raw = data if isinstance(data, bytes) else json.dumps(data).encode()
        return RawResponse(status, headers_out or {}, raw)


class SdkTest(unittest.TestCase):
    def test_bearer_and_json(self):
        f = Fake((200, {"plan": "free"}, None))
        r = Replyz("rk_test", sender=f).get_account()
        self.assertEqual(r["plan"], "free")
        self.assertEqual(f.calls[0]["headers"]["authorization"], "Bearer rk_test")
        self.assertTrue(f.calls[0]["headers"]["user-agent"].startswith("replyz-sdk-python/"))
        self.assertEqual(f.calls[0]["url"], "https://api.replyz.io/v1/account")

    def test_missing_key(self):
        with self.assertRaises(ReplyzError) as e:
            Replyz("", sender=Fake()).get_account()
        self.assertEqual(e.exception.code, "missing_api_key")

    def test_problem_error(self):
        prob = {"code": "rate_limited", "message": "Slow down.", "fix": "Wait 5 s.", "status": 429}
        f = Fake((429, prob, {"retry-after": "5"}))
        with self.assertRaises(ReplyzError) as e:
            Replyz("k", sender=f).list_inboxes()
        self.assertEqual((e.exception.code, e.exception.status, e.exception.retry_after), ("rate_limited", 429, 5))
        self.assertEqual(e.exception.fix, "Wait 5 s.")

    def test_wait_query_and_timeout(self):
        f = Fake((200, {"messages": []}, None))
        Replyz("k", sender=f).wait_for_messages("ibx_1", extract=["otp", "link"], exclude_returned=True, wait_timeout=60, from_="a@b.c")
        url = f.calls[0]["url"]
        self.assertIn("/v1/inboxes/ibx_1/wait?", url)
        self.assertIn("extract=otp%2Clink", url)
        self.assertIn("exclude_returned=true", url)
        self.assertIn("timeout=60", url)
        self.assertIn("from=a%40b.c", url)
        self.assertEqual(f.calls[0]["timeout"], 90.0)  # 30 s default + 60 s hold

    def test_body_and_idempotency(self):
        f = Fake((201, {"id": "ibx_2"}, None))
        Replyz("k", sender=f).create_inbox({"display_name": "x"}, idempotency_key="abc")
        c = f.calls[0]
        self.assertEqual(c["method"], "POST")
        self.assertEqual(json.loads(c["body"]), {"display_name": "x"})
        self.assertEqual(c["headers"]["idempotency-key"], "abc")

    def test_download(self):
        hdr = {
            "content-disposition": "attachment; filename*=UTF-8''f%C3%A9.pdf",
            "x-replyz-content-type": "application/pdf",
            "x-replyz-risky": "false",
        }
        f = Fake((200, b"%PDF", hdr))
        d = Replyz("k", sender=f).get_attachment("msg_1", "att_1")
        self.assertEqual((d.data, d.filename, d.declared_type, d.risky), (b"%PDF", "fé.pdf", "application/pdf", False))

    def test_pow(self):
        n = solve_challenge("ch", 12)
        self.assertGreaterEqual(zero_bits(hashlib.sha256(f"ch:{n}".encode()).digest()), 12)
        self.assertEqual(zero_bits(bytes([0, 0x0F])), 12)

    def test_sign_up(self):
        f = Fake(
            (200, {"challenge": "c1", "difficulty": 8}, None),
            (201, {"api_key": "rk_new", "inbox": {"id": "ibx_9"}}, None),
        )
        client, signup = Replyz.sign_up("atlas", sender=f)
        self.assertNotIn("authorization", f.calls[0]["headers"])
        body = json.loads(f.calls[1]["body"])
        self.assertEqual((body["challenge"], body["agent_name"]), ("c1", "atlas"))
        self.assertEqual(signup["api_key"], "rk_new")
        f.answers.append((200, {"plan": "free"}, None))
        client.get_account()
        self.assertEqual(f.calls[2]["headers"]["authorization"], "Bearer rk_new")

    def test_network_error(self):
        def boom(*a):
            raise OSError("down")

        with self.assertRaises(ReplyzError) as e:
            Replyz("k", sender=boom).get_health()
        self.assertEqual(e.exception.code, "network_error")


if __name__ == "__main__":
    unittest.main()
