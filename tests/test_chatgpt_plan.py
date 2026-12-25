import base64
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import sleep, time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import ProxyHandler, build_opener

from cryptography.hazmat.primitives.asymmetric import rsa
import jwt

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import chatgpt_plan as plan
import engine


class ChatGPTPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.signing_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(cls.signing_key.public_key())) | {"kid": "unit-test", "use": "sig"}

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.config = {"provider": plan.PROVIDER, "subscription_dir": str(self.folder), "model": "gpt-test",
                       "llm_params": {"reasoning_effort": "low"}, "retries": 0}
        self.cancel = Event()

    def _jwt(self, client, expected_nonce, **kwargs):
        now = int(time())
        claims = {"iss": plan.ISSUER, "aud": client, "sub": "example-identity", "exp": now + 3600,
                  "iat": now, "nonce": expected_nonce, "name": "Example User"} | kwargs
        return jwt.encode(claims, self.signing_key, algorithm="RS256", headers={"kid": "unit-test"})

    def _record(self, **kwargs):
        return {"client_id": "oaiapp_demo", "subject": "example-identity", "name": "Example User",
                "id_token": "test-id-value", "access_token": "test-access-value", "refresh_token": "test-refresh-value",
                "scopes": plan.SCOPE.split(), "expires_at": time() + 300, "earliest_refresh_at": 0,
                "expired": False} | kwargs

    def _save(self, record):
        client_id = record["client_id"]
        plan._save(self.folder, {"active": client_id, "accounts": {client_id: record}})

    def test_dynamic_registration_loopback_pkce_jwt_and_encrypted_storage(self):
        authorization = {}
        callback_status = []
        callback_done = Event()

        def browser(url, new):
            parts = urlsplit(url)
            self.assertEqual(parts._replace(query="").geturl(), plan.AUTHORIZE)
            authorization.update({key: items[0] for key, items in parse_qs(parts.query).items()})
            self.assertEqual(authorization["client_id"], "dynamic_agent_client")
            self.assertEqual(authorization["agent_name_hint"], "Attorney Adventure Translator")
            self.assertEqual(authorization["resource"], plan.RESOURCE)
            self.assertEqual(set(authorization["scope"].split()), set(plan.SCOPE.split()))
            self.assertEqual(urlsplit(authorization["redirect_uri"]).path, "/auth/callback")

            def callback():
                opener = build_opener(ProxyHandler({}))
                for state in ("not-our-state", authorization["state"]):
                    query = urlencode({"state": state, "client_id": "oaiapp_demo", "code": "one-use-test-code"})
                    try:
                        with opener.open(authorization["redirect_uri"] + "?" + query, timeout=2) as response:
                            callback_status.append(response.status)
                            self.assertNotIn(b"one-use-test-code", response.read())
                    except HTTPError as error:
                        callback_status.append(error.code)
                        error.close()
                callback_done.set()

            Thread(target=callback, daemon=True).start()
            return True

        jwks = plan.ISSUER + "/test-jwks"

        def remote(url, timeout, cancel, **kwargs):
            if url == plan.DISCOVERY:
                return {"issuer": plan.ISSUER, "jwks_uri": jwks}
            if url == jwks:
                return {"keys": [self.jwk]}
            self.assertEqual(url, plan.TOKEN)
            form = kwargs["form"]
            self.assertEqual(form["client_id"], "oaiapp_demo")
            self.assertEqual(form["code"], "one-use-test-code")
            self.assertEqual(form["redirect_uri"], authorization["redirect_uri"])
            challenge = base64.urlsafe_b64encode(sha256(form["code_verifier"].encode()).digest()).rstrip(b"=").decode()
            self.assertEqual(challenge, authorization["code_challenge"])
            return {"id_token": self._jwt("oaiapp_demo", authorization["nonce"]), "token_type": "Bearer",
                    "access_token": "test-access-value", "refresh_token": "test-refresh-value",
                    "scope": plan.SCOPE, "expires_in": 3600}

        with patch.object(plan.webbrowser, "open", side_effect=browser), patch.object(plan, "_remote", side_effect=remote):
            self.assertEqual(engine.sign_in(self.config, self.cancel), "Example User")
        self.assertTrue(callback_done.wait(2))
        self.assertEqual(callback_status, [400, 200])
        self.assertEqual(engine.subscription_account(self.config), {"name": "Example User", "state": "connected"})
        protected = (self.folder / "accounts.bin").read_bytes()
        self.assertNotIn(b"test-access-value", protected)
        self.assertNotIn(b"test-refresh-value", protected)
        self.assertNotIn(b"Example User", protected)
        self.assertEqual((self.folder / "host-id").read_text(), authorization["ext_agent_host_id"])

    def test_validates_identity_signature_issuer_audience_nonce_and_expiry(self):
        with patch.object(plan, "_discovered", return_value=plan.ISSUER + "/test-jwks"), patch.object(plan, "_remote", return_value={"keys": [self.jwk]}):
            for fields in ({"iss": "https://other.example"}, {"aud": "other-client"},
                           {"nonce": "other-nonce"}, {"exp": int(time()) - 60}):
                token = self._jwt("oaiapp_demo", "nonce", **fields)
                with self.subTest(fields=fields), self.assertRaisesRegex(plan.PlanError, "验证"):
                    plan._identity(token, "oaiapp_demo", "nonce", self.cancel)
            token = self._jwt("oaiapp_demo", "nonce")
            prefix, tail = token.rsplit(".", 1)
            forged = prefix + "." + ("A" if tail[0] != "A" else "B") + tail[1:]
            with self.assertRaises(plan.PlanError):
                plan._identity(forged, "oaiapp_demo", "nonce", self.cancel)

    def test_refresh_is_serialized_and_replaces_tokens_atomically(self):
        self._save(self._record(expires_at=time() - 60))

        def rotate(url, timeout, cancel, *, form):
            self.assertEqual(url, plan.TOKEN)
            self.assertEqual(form, {"grant_type": "refresh_token", "client_id": "oaiapp_demo",
                                    "refresh_token": "test-refresh-value", "resource": plan.RESOURCE})
            sleep(0.12)
            return {"access_token": "new-access", "refresh_token": "new-refresh", "token_type": "Bearer", "expires_in": 3600}

        with patch.object(plan, "_http", side_effect=rotate) as http, ThreadPoolExecutor(max_workers=2) as pool:
            calls = [pool.submit(plan._access, self.config, self.cancel) for _ in range(2)]
            self.assertEqual([call.result(timeout=3)[1] for call in calls], ["new-access", "new-access"])
            self.assertEqual(http.call_count, 1)
        self.assertEqual(plan._active(plan._load(self.folder))["refresh_token"], "new-refresh")

    def test_transient_refresh_failure_preserves_auth_and_terminal_failure_clears_tokens(self):
        self._save(self._record(expires_at=time() - 60))
        with patch.object(plan, "_http", side_effect=plan.PlanError("offline", retry=True)):
            with self.assertRaises(plan.PlanError):
                plan._access(self.config, self.cancel)
        self.assertEqual(engine.subscription_account(self.config)["state"], "connected")
        with patch.object(plan, "_http", side_effect=plan._api_error(400, {"error": "invalid_grant"})):
            with self.assertRaises(plan.PlanError):
                plan._access(self.config, self.cancel)
        self.assertEqual(engine.subscription_account(self.config)["state"], "expired")
        self.assertEqual(plan._active(plan._load(self.folder))["refresh_token"], "")
        self.assertEqual(engine.subscription_accounts(self.config)[0]["client_id"], "oaiapp_demo")

    def test_identity_only_session_does_not_call_inference_and_logout_is_separate(self):
        primary = self._record(scopes=["openid", "offline_access"], access_token="")
        other = self._record(client_id="oaiapp_other", refresh_token="other-refresh")
        plan._save(self.folder, {"active": "oaiapp_demo", "accounts": {"oaiapp_demo": primary, "oaiapp_other": other}})
        self.assertEqual(engine.subscription_account(self.config)["state"], "needs_consent")
        with patch.object(plan, "_remote") as remote:
            with self.assertRaises(engine.TranslationError):
                engine.list_models(self.config)
            remote.assert_not_called()
        with patch.object(plan, "_discovered", return_value=plan.ISSUER + "/test-revoke"), patch.object(plan, "_http") as http:
            self.assertEqual(engine.sign_out(self.config), "已退出 ChatGPT 登录。")
            self.assertEqual(http.call_args.kwargs["form"], {"client_id": "oaiapp_demo", "token": "test-refresh-value",
                                                           "token_type_hint": "refresh_token"})
        self.assertEqual(engine.subscription_account(self.config)["state"], "signed_out")
        engine.subscription_select_account(self.config, "oaiapp_other")
        self.assertEqual(engine.subscription_account(self.config)["state"], "connected")
        self.assertEqual(plan._active(plan._load(self.folder))["refresh_token"], "other-refresh")

    def test_models_and_translation_use_only_the_plan_transport(self):
        self._save(self._record())
        model_data = {"models": [{"visibility": "hidden", "slug": "internal"},
                                 {"visibility": "list", "slug": "gpt-test", "display_name": "GPT Test"}]}
        completion = json.dumps({"translations": [{"id": "1", "translation": "证物"}]})
        entries = [{"id": "1", "source": "Exhibit"}]
        with patch.object(plan, "_remote", side_effect=[model_data, completion]) as remote, patch.object(engine, "_request_json") as billed:
            self.assertEqual(engine.subscription_models(self.config), [{"slug": "gpt-test", "display_name": "GPT Test"}])
            self.assertEqual(engine.translate(entries, "zh-CN", self.config, self.cancel), {"1": "证物"})
            billed.assert_not_called()
        self.assertEqual([call.args[0] for call in remote.call_args_list], [plan.RESOURCE + "/models", plan.RESOURCE + "/responses"])
        self.assertTrue(all(call.kwargs["token"] == "test-access-value" for call in remote.call_args_list))
        body = remote.call_args.kwargs["payload"]
        self.assertEqual(set(body), {"model", "input", "instructions", "store", "stream", "reasoning"})
        self.assertEqual(body["reasoning"], {"effort": "low"})
        self.assertEqual(body["input"][0]["role"], "user")
        self.assertTrue(body["stream"])
        self.assertFalse(body["store"])
        with patch.object(plan, "_remote") as request:
            with self.assertRaises(engine.TranslationError):
                engine.translate(entries, "zh-CN", dict(self.config, llm_params={"temperature": 0.2}), self.cancel)
            request.assert_not_called()

    def test_sse_deltas_require_completion_and_quota_never_retries(self):
        def sse(*events):
            result = io.BytesIO(b"".join(b"data: " + json.dumps(event).encode() + b"\r\n\r\n" for event in events))
            result.headers = {"x-request-id": "req_1234567890"}
            return result

        first = {"type": "response.output_text.delta", "delta": "ab"}
        last = {"type": "response.output_text.delta", "delta": "cd"}
        self.assertEqual(plan._read_sse(sse(first, last, {"type": "response.completed"}), self.cancel), "abcd")
        terminal = {"type": "response.completed", "response": {"output": [
            {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "complete"}]},
        ]}}
        self.assertEqual(plan._read_sse(sse(terminal), self.cancel), "complete")
        with self.assertRaises(plan.PlanError):
            plan._read_sse(sse(first, last), self.cancel)
        failed = {"type": "response.failed", "response": {"error": {"code": "subscription_sharing_usage_limit_exceeded",
                                                                   "message": "private remote details"}}}
        self._save(self._record())
        with patch.object(plan, "_remote", side_effect=lambda *a, **kw: plan._read_sse(sse(first, failed), self.cancel)) as remote:
            with self.assertRaises(engine.SubscriptionQuotaError) as captured:
                engine.translate([{"id": "1", "source": "Exhibit"}], "zh-CN", dict(self.config, retries=2), self.cancel)
            self.assertNotIn("private remote details", str(captured.exception))
            self.assertEqual(remote.call_count, 1)


if __name__ == "__main__":
    unittest.main()
