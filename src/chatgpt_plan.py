"""Public Sign in with ChatGPT and Responses transport for ChatGPT plan usage."""

from base64 import urlsafe_b64encode
from contextlib import contextmanager
from datetime import datetime
import errno
import hashlib
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import msvcrt
import os
from pathlib import Path
from queue import Empty, Full, Queue
import re
import secrets
import socket
import ssl
from tempfile import NamedTemporaryFile
from threading import Event, Thread
from time import monotonic, sleep, time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4
import webbrowser

PROVIDER = "ChatGPT Subscription"
ISSUER = "https://auth.openai.com"
AUTHORIZE = ISSUER + "/api/accounts/authorize"
TOKEN = ISSUER + "/api/accounts/oauth/token"
DISCOVERY = ISSUER + "/.well-known/openid-configuration"
RESOURCE = "https://api.openai.com/v1"
SCOPE = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
USAGE_URL = "https://chatgpt.com/settings/usage"
CALLBACK = "/auth/callback"
PLAN_SCOPES = {"chatgpt.tokens.use.direct", "resource.invoke"}
_MAX_BODY = 8 * 1024 * 1024
_REVOKED = {"invalid_grant", "invalid_refresh_token", "token_expired", "refresh_token_expired",
            "refresh_token_invalidated", "refresh_token_reused"}
_PLAN_LIMIT = "subscription_sharing_usage_limit_exceeded"
_PLAN_ERRORS = {
    "subscription_sharing_user_not_eligible": "所选 ChatGPT 账号或工作区无法使用订阅方案。",
    _PLAN_LIMIT: "已达到 ChatGPT 订阅用量上限。请在 ChatGPT 设置中查看用量。",
    "subscription_sharing_usage_unavailable": "暂时无法确认 ChatGPT 订阅用量。请稍后重试。",
    "subscription_sharing_unsupported_capability": "ChatGPT 订阅不支持所选模型或请求选项。",
    "subscription_sharing_route_not_supported": "ChatGPT 订阅暂不支持此服务请求。",
    "subscription_sharing_invalid_user": "无法确认 ChatGPT 订阅账号的授权。请检查登录状态。",
    "chatpass_v2_scope_not_authorized": "ChatGPT 账号未授权此次订阅调用。",
    "chatpass_v2_invalid_authorization_context": "ChatGPT 账号未授权此次订阅调用。",
    "subscription_sharing_user_unavailable": "暂时无法获取 ChatGPT 账号信息。请稍后重试。",
}


class PlanError(RuntimeError):
    def __init__(self, message, *, status=0, code="", retry=False, request_id=""):
        super().__init__(message)
        self.status = status
        self.code = code
        self.retry = retry
        self.request_id = request_id


class PlanCancelled(PlanError):
    pass


class _StoreCorrupt(PlanError):
    pass


class _LockTimeout(PlanError):
    pass


def _check(cancel):
    if cancel.is_set():
        raise PlanCancelled("已取消 ChatGPT 请求。")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _CallbackServer(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True
    block_on_close = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def _safe_request_id(headers):
    identifier = headers.get("x-request-id", "") or headers.get("openai-request-id", "")
    return identifier if re.fullmatch(r"req_[a-fA-F0-9-]{8,64}", identifier) else ""


def _api_error(status, value, request_id=""):
    detail = value.get("error") if isinstance(value, dict) else None
    code = detail.get("code", "") if isinstance(detail, dict) else detail
    code = code if isinstance(code, str) else ""
    if code in _PLAN_ERRORS:
        return PlanError(_PLAN_ERRORS[code], status=status, code=code,
                         retry=code in {"subscription_sharing_usage_unavailable", "subscription_sharing_user_unavailable"},
                         request_id=request_id)
    if code in _REVOKED:
        message = "ChatGPT 授权已失效，请重新登录。"
    elif code == "invalid_client":
        message = "ChatGPT 登录注册无效。请选择添加账号以重新注册。"
    elif status == 401:
        message = "无法确认 ChatGPT 订阅账号的授权。请检查登录状态。"
    elif status == 403:
        message = "ChatGPT 订阅请求受账号权限、工作区策略或地区限制。"
    elif status == 429:
        message = _PLAN_ERRORS[_PLAN_LIMIT]
        code = _PLAN_LIMIT
    elif status == 408 or status >= 500:
        message = "ChatGPT 订阅服务暂时不可用。请稍后重试。"
    else:
        message = "ChatGPT 拒绝了请求。请检查账号和模型设置。"
    return PlanError(message, status=status, code=code, retry=status == 408 or status >= 500, request_id=request_id)


def _http(url, timeout, cancel, *, form=None, token=None, payload=None, stream=False):
    """Single bounded request. Refresh callers finish storing any rotated token."""
    _check(cancel)
    headers = {"Accept": "text/event-stream" if stream else "application/json"}
    body = None
    if form is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        body = urlencode(form).encode("ascii")
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url, data=body, headers=headers)
    try:
        with build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
            if stream:
                return _read_sse(response, cancel)
            raw = response.read(_MAX_BODY + 1)
            if len(raw) > _MAX_BODY:
                raise PlanError("ChatGPT 返回的响应格式无效。")
            return json.loads(raw) if raw else {}
    except HTTPError as error:
        try:
            try:
                value = json.loads(error.read(65536))
            except (ValueError, OSError, HTTPException):
                value = None
            raise _api_error(error.code, value, _safe_request_id(error.headers)) from None
        finally:
            error.close()
    except (URLError, OSError, HTTPException) as error:
        if isinstance(error, ssl.SSLCertVerificationError) or isinstance(getattr(error, "reason", None), ssl.SSLCertVerificationError):
            raise PlanError("无法验证 ChatGPT 的 HTTPS 证书。") from None
        raise PlanError("暂时无法连接 ChatGPT。请稍后重试。", retry=True) from None
    except (ValueError, RecursionError):
        raise PlanError("ChatGPT 返回的响应格式无效。") from None


def _remote(url, timeout, cancel, **kwargs):
    """Allow model and sign-in requests to return promptly when canceled."""
    result = Queue(maxsize=1)
    stop = Event()

    def run():
        try:
            result.put((True, _http(url, timeout, stop, **kwargs)))
        except PlanError as error:
            result.put((False, error))
        except Exception:
            result.put((False, PlanError("ChatGPT 返回的响应格式无效。")))

    _check(cancel)
    deadline = monotonic() + timeout
    Thread(target=run, name="chatgpt-http", daemon=True).start()
    try:
        while True:
            _check(cancel)
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise PlanError("ChatGPT 请求超时。", retry=True)
            try:
                ok, value = result.get(timeout=min(remaining, 0.05))
            except Empty:
                continue
            _check(cancel)
            if ok:
                return value
            raise value from None
    finally:
        stop.set()


def _directory(config):
    if config.get("subscription_dir"):
        return Path(config["subscription_dir"])
    from backend import LEGACY_DATA
    return LEGACY_DATA / "chatgpt-session"


@contextmanager
def _locked(directory, cancel, *, timeout=25):
    """Coordinate token rotation and persistence across desktop processes."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        lock = (directory / "session.lock").open("a+b")
    except OSError:
        raise PlanError("无法访问 Windows 中的 ChatGPT 登录记录。") from None
    with lock:
        # Windows can lock bytes beyond EOF. Writing a seed byte here races
        # another process that has already locked the same byte.
        deadline = monotonic() + timeout
        while True:
            _check(cancel)
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError as error:
                if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise PlanError("无法访问 Windows 中的 ChatGPT 登录记录。") from None
                if monotonic() >= deadline:
                    raise _LockTimeout("另一个窗口正在更新 ChatGPT 登录。请稍后重试。") from None
                cancel.wait(0.05)
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def _atomic(path, data):
    temp = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False, suffix=".tmp") as file:
            temp = Path(file.name)
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        for attempt in range(5):
            try:
                os.replace(temp, path)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                sleep(0.02 * 2 ** attempt)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def _load(directory):
    from backend import _protect

    try:
        raw = (directory / "accounts.bin").read_bytes()
    except FileNotFoundError:
        return {"active": "", "accounts": {}}
    except OSError:
        raise PlanError("无法访问 Windows 中的 ChatGPT 登录记录。") from None
    try:
        store = json.loads(_protect(raw, True))
        if isinstance(store, dict) and isinstance(store.get("active"), str) and isinstance(store.get("accounts"), dict):
            return store
    except (OSError, ValueError, RecursionError):
        pass
    raise _StoreCorrupt("无法解密 Windows 中的 ChatGPT 登录记录。")


def _save(directory, store):
    from backend import _protect

    try:
        _atomic(directory / "accounts.bin", _protect(json.dumps(store, ensure_ascii=False).encode("utf-8")))
    except OSError:
        raise PlanError("无法保存 Windows 中的 ChatGPT 登录记录。") from None


def _load_for_update(directory):
    try:
        return _load(directory), False
    except _StoreCorrupt:
        source = directory / "accounts.bin"
        backup = directory / "accounts.bin.corrupt"
        if source.exists() and not backup.exists():
            try:
                _atomic(backup, source.read_bytes())
            except OSError:
                raise PlanError("无法保存 Windows 中的 ChatGPT 登录记录。") from None
        return {"active": "", "accounts": {}}, True


def _host_id(directory):
    file = directory / "host-id"
    try:
        if file.exists():
            host = file.read_text(encoding="ascii").strip()
            if re.fullmatch(r"urn:uuid:[a-f0-9-]{36}", host):
                return host
        host = uuid4().urn
        _atomic(file, host.encode("ascii"))
        return host
    except (OSError, ValueError):
        raise PlanError("无法保存 ChatGPT 登录所需的设备标识。") from None


def _active(store):
    return store["accounts"].get(store["active"], {})


def _state(record):
    if not record.get("id_token"):
        return "expired" if record.get("expired") else "signed_out"
    if not PLAN_SCOPES.issubset(record.get("scopes", [])):
        return "needs_consent"
    if (record.get("access_token") and record.get("expires_at", 0) > time()) or record.get("refresh_token"):
        return "connected"
    return "expired"


def _load_read_only(directory):
    try:
        with _locked(directory, Event(), timeout=0.3):
            return _load(directory)
    except _LockTimeout:
        return _load(directory)


def account(config):
    directory = _directory(config)
    if not (directory / "accounts.bin").exists():
        return {"name": "", "state": "signed_out"}
    record = _active(_load_read_only(directory))
    return {"name": record.get("name", ""), "state": _state(record)}


def accounts(config):
    directory = _directory(config)
    if not (directory / "accounts.bin").exists():
        return []
    store = _load_read_only(directory)
    return [{"client_id": key, "name": value["name"], "state": _state(value), "active": key == store["active"]}
            for key, value in store["accounts"].items()]


def select_account(config, client_id, cancel):
    directory = _directory(config)
    with _locked(directory, cancel):
        store = _load(directory)
        if client_id not in store["accounts"]:
            raise PlanError("找不到所选的 ChatGPT 登录记录。")
        store["active"] = client_id
        _save(directory, store)


def _login_attempt(client_id, prior, host, config, cancel):
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    challenge = urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    received = Queue(maxsize=1)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def setup(self):
            self.request.settimeout(2)
            super().setup()

        def do_GET(self):
            try:
                parsed = urlsplit(self.path)
                values = parse_qs(parsed.query, strict_parsing=True, keep_blank_values=True, max_num_fields=20)
                returned = values.get("state", [""])[0]
                valid = (not parsed.scheme and not parsed.netloc and parsed.path == CALLBACK
                         and self.headers.get("Host") == f"127.0.0.1:{server.server_port}"
                         and all(len(items) == 1 for items in values.values()) and returned.isascii()
                         and secrets.compare_digest(state, returned))
            except ValueError:
                valid = False
            payload = {key: items[0] for key, items in values.items()} if valid else None
            text = ("返回应用完成 ChatGPT 登录。<br>Return to the app to finish signing in."
                    if valid else "无效的登录回调。<br>Invalid sign-in callback.")
            body = ("<!doctype html><meta charset=utf-8><title>ChatGPT</title><p>" + text + "</p>").encode("utf-8")
            self.send_response(200 if valid else 400)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'")
            try:
                self.end_headers()
                self.wfile.write(body)
                self.wfile.flush()
            except OSError:
                pass
            if valid:
                try:
                    received.put_nowait(payload)
                except Full:
                    pass

    try:
        server = _CallbackServer(("127.0.0.1", 0), Handler)
    except OSError:
        raise PlanError("无法启动 ChatGPT 登录回调。请重试。") from None
    with server:
        server.timeout = 0.15
        redirect = f"http://127.0.0.1:{server.server_port}{CALLBACK}"
        query = {"client_id": client_id, "ext_agent_host_id": host, "response_type": "code",
                 "redirect_uri": redirect, "scope": SCOPE, "resource": RESOURCE, "state": state,
                 "nonce": nonce, "code_challenge_method": "S256", "code_challenge": challenge}
        if client_id == "dynamic_agent_client":
            query["agent_name_hint"] = "Attorney Adventure Translator"
        else:
            if prior.get("id_token"):
                query["id_token_hint"] = prior["id_token"]
            if config.get("reauthorize"):
                query["prompt"] = "consent"
        _check(cancel)
        try:
            opened = webbrowser.open(AUTHORIZE + "?" + urlencode(query), new=1)
        except (OSError, webbrowser.Error):
            opened = False
        if not opened:
            raise PlanError("无法打开浏览器进行 ChatGPT 登录。")
        deadline = monotonic() + 240
        while monotonic() < deadline:
            _check(cancel)
            try:
                return received.get_nowait(), verifier, nonce, redirect
            except Empty:
                server.handle_request()
        raise PlanError("等待 ChatGPT 登录超时。请重新登录。")


def _callback_client(client_id, result):
    if result.get("error") == "access_denied":
        raise PlanError("ChatGPT 登录或订阅授权已被拒绝。")
    if result.get("error") or not result.get("code"):
        raise PlanError("ChatGPT 未返回有效的登录授权。")
    issued = result.get("client_id")
    if client_id == "dynamic_agent_client":
        if not isinstance(issued, str) or not re.fullmatch(r"oaiapp_[A-Za-z0-9_-]{1,200}", issued):
            raise PlanError("ChatGPT 未返回有效的应用注册。")
        return issued
    if issued is not None and issued != client_id:
        raise PlanError("ChatGPT 返回的应用注册与所选账号不匹配。")
    return client_id


def _discovered(name, cancel):
    data = _remote(DISCOVERY, 12, cancel)
    value = data.get(name) if isinstance(data, dict) else None
    try:
        url = urlsplit(value or "")
        if (data.get("issuer") == ISSUER and url.scheme == "https" and url.netloc == "auth.openai.com"
                and url.path.startswith("/") and not url.query and not url.fragment):
            return value
    except (ValueError, TypeError, AttributeError):
        pass
    raise PlanError("ChatGPT 登录服务配置无效。")


def _identity(token, client_id, nonce, cancel):
    try:
        import jwt
    except ImportError:
        raise PlanError("缺少验证 ChatGPT 登录所需的组件。") from None

    jwks_url = _discovered("jwks_uri", cancel)
    keys = _remote(jwks_url, 12, cancel)
    try:
        header = jwt.get_unverified_header(token)
        algorithm = header.get("alg")
        key_id = header.get("kid")
        if algorithm not in ("RS256", "ES256") or not isinstance(key_id, str) or not key_id:
            raise ValueError
        matched = [key for key in jwt.PyJWKSet.from_dict(keys).keys if key.key_id == key_id and key.public_key_use in (None, "sig")]
        if len(matched) != 1:
            raise ValueError
        claims = jwt.decode(token, matched[0], algorithms=[algorithm], issuer=ISSUER, audience=client_id,
                            options={"require": ["iss", "sub", "aud", "exp", "iat", "nonce"],
                                     "enforce_minimum_key_length": True}, leeway=20)
        if claims.get("nonce") != nonce or not claims["sub"]:
            raise ValueError
        audience = claims["aud"]
        if ("azp" in claims or isinstance(audience, list) and len(audience) > 1) and claims.get("azp") != client_id:
            raise ValueError
        return claims
    except (jwt.PyJWTError, ValueError, TypeError, KeyError, AttributeError):
        raise PlanError("无法验证 ChatGPT 登录身份。请重新登录。") from None


def _token_value(value):
    if isinstance(value, str) and 0 < len(value) <= 32000 and all(33 <= ord(char) <= 126 for char in value):
        return value
    return ""


def _token_set(data, saved_scopes=()):
    if not isinstance(data, dict):
        raise PlanError("ChatGPT 返回的登录凭证无效。")
    scope = data.get("scope")
    if scope is not None and not isinstance(scope, str):
        raise PlanError("ChatGPT 返回的登录凭证无效。")
    scopes = scope.split() if scope is not None else list(saved_scopes)
    access = _token_value(data.get("access_token"))
    refresh = _token_value(data.get("refresh_token"))
    if not PLAN_SCOPES.issubset(scopes):
        access = ""
    expires = data.get("expires_in", 0)
    token_type = data.get("token_type", "")
    if PLAN_SCOPES.issubset(scopes) and (not access or type(expires) not in (int, float)
            or not 0 < expires <= 86400 or not isinstance(token_type, str) or token_type.lower() != "bearer"):
        raise PlanError("ChatGPT 返回的登录凭证无效。")
    earliest = data.get("earliest_refresh_at")
    if isinstance(earliest, str):
        try:
            earliest = datetime.fromisoformat(earliest).timestamp()
        except ValueError:
            earliest = None
    if type(earliest) not in (int, float) or not math.isfinite(earliest):
        earliest = 0
    return {"access_token": access, "refresh_token": refresh, "scopes": scopes,
            "expires_at": time() + expires if access else 0, "earliest_refresh_at": earliest, "expired": False}


def _display_name(claims):
    for field in ("name", "email"):
        value = claims.get(field)
        if isinstance(value, str):
            cleaned = " ".join("".join(char for char in value if char.isprintable()).split())[:150]
            if cleaned:
                return cleaned
    return "ChatGPT"


def sign_in(config, cancel):
    directory = _directory(config)
    with _locked(directory, cancel):
        store, _ = _load_for_update(directory)
        prior = {} if config.get("new_account") else _active(store)
        host = _host_id(directory)
    client_id = prior.get("client_id", "dynamic_agent_client")
    for attempt in range(2):
        result, verifier, nonce, redirect = _login_attempt(client_id, prior, host, config, cancel)
        issued = _callback_client(client_id, result)
        form = {"grant_type": "authorization_code", "client_id": issued, "code": result["code"],
                "code_verifier": verifier, "redirect_uri": redirect, "resource": RESOURCE}
        try:
            data = _remote(TOKEN, 15, cancel, form=form)
            break
        except PlanError as error:
            if error.code != "invalid_grant" or attempt:
                raise
            client_id = issued
    token = _token_value(data.get("id_token")) if isinstance(data, dict) else ""
    if not token:
        raise PlanError("ChatGPT 未返回可验证的登录身份。")
    claims = _identity(token, issued, nonce, cancel)
    if prior and prior["subject"] != claims["sub"]:
        raise PlanError("ChatGPT 返回的身份与所选账号不匹配。")
    record = {"client_id": issued, "subject": claims["sub"], "name": _display_name(claims),
              "id_token": token, **_token_set(data)}
    with _locked(directory, cancel):
        store, _ = _load_for_update(directory)
        existing = store["accounts"].get(issued)
        if existing and existing["subject"] != record["subject"]:
            raise PlanError("ChatGPT 返回的身份与所选账号不匹配。")
        store["accounts"][issued] = record
        store["active"] = issued
        _save(directory, store)
    return record["name"]


def _drop(record, *, expired):
    record.update({"access_token": "", "refresh_token": "", "id_token": "", "scopes": [],
                   "expires_at": 0, "earliest_refresh_at": 0, "expired": expired})


def sign_out(config):
    directory = _directory(config)
    cancel = Event()
    unconfirmed = False
    unconfirmed_message = "已退出本机 ChatGPT 登录，但未确认远程撤销。可在 ChatGPT 设置中断开应用。"
    with _locked(directory, cancel):
        store, recovered = _load_for_update(directory)
        if recovered:
            _save(directory, store)
            return unconfirmed_message
        record = _active(store)
        if not record:
            return "已退出 ChatGPT 登录。"
        refresh = record.get("refresh_token")
        if refresh:
            try:
                endpoint = _discovered("revocation_endpoint", cancel)
                form = {"token": refresh, "token_type_hint": "refresh_token", "client_id": record["client_id"]}
                for attempt in range(2):
                    try:
                        _http(endpoint, 8, cancel, form=form)
                        break
                    except PlanError as error:
                        if not error.retry or attempt:
                            raise
                        cancel.wait(0.35)
            except PlanError:
                unconfirmed = True
        _drop(record, expired=False)
        _save(directory, store)
    if unconfirmed:
        return unconfirmed_message
    return "已退出 ChatGPT 登录。"


def _access(config, cancel, *, rejected=None, expected=None):
    directory = _directory(config)
    with _locked(directory, cancel):
        store = _load(directory)
        record = _active(store)
        if expected is not None and expected != record.get("client_id"):
            raise PlanError("当前 ChatGPT 账号已变化。请重新开始请求。")
        state = _state(record)
        if state == "signed_out":
            raise PlanError("请先登录 ChatGPT。")
        if state == "expired":
            raise PlanError("ChatGPT 授权已失效，请重新登录。")
        if state == "needs_consent":
            raise PlanError("ChatGPT 登录成功，但尚未授权使用订阅方案。")
        access = record["access_token"]
        now = time()
        current = (record["client_id"], access)
        if rejected is not None and rejected[0] != record["client_id"]:
            raise PlanError("当前 ChatGPT 账号已变化。请重新开始请求。")
        if access and record["expires_at"] > now and current != rejected and (
                record["expires_at"] > now + 90 or record["earliest_refresh_at"] > now or not record["refresh_token"]):
            return current
        if not record["refresh_token"]:
            raise PlanError("ChatGPT 授权已失效，请重新登录。")
        form = {"grant_type": "refresh_token", "client_id": record["client_id"],
                "refresh_token": record["refresh_token"], "resource": RESOURCE}
        try:
            # Await a rotating response even if the job is canceled, so it can be saved.
            data = _http(TOKEN, 12, Event(), form=form)
        except PlanError as error:
            if error.code in _REVOKED:
                _drop(record, expired=True)
                _save(directory, store)
            raise
        updated = _token_set(data, record["scopes"])
        if PLAN_SCOPES.issubset(updated["scopes"]) and not updated["refresh_token"]:
            raise PlanError("ChatGPT 返回的登录凭证无效。")
        record.update(updated)
        _save(directory, store)
        _check(cancel)
        if _state(record) != "connected":
            raise PlanError("ChatGPT 登录成功，但尚未授权使用订阅方案。")
        return record["client_id"], record["access_token"]


def _account_request(config, cancel, endpoint, *, options=None, payload=None):
    timeout = options[0] if options else 25
    retries = options[1] if options else 1
    credential = _access(config, cancel)
    client_id = credential[0]
    attempted_refresh = False
    attempt = 0
    while True:
        try:
            return _remote(endpoint, timeout, cancel, token=credential[1], payload=payload, stream=payload is not None)
        except PlanError as error:
            if error.status == 401 and not attempted_refresh:
                credential = _access(config, cancel, rejected=credential)
                attempted_refresh = True
                continue
            if not error.retry or attempt >= retries:
                raise
            if cancel.wait(min(4.0, 0.5 * 2 ** attempt)):
                _check(cancel)
            credential = _access(config, cancel, expected=client_id)
            attempt += 1


def models(config, cancel):
    response = _account_request(config, cancel, RESOURCE + "/models")
    entries = response.get("models") if isinstance(response, dict) else None
    if not isinstance(entries, list):
        raise PlanError("ChatGPT 返回的模型列表格式无效。")
    result = []
    seen = set()
    for item in entries:
        if not isinstance(item, dict) or item.get("visibility") != "list":
            continue
        slug, name = item.get("slug"), item.get("display_name")
        if not isinstance(slug, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,150}", slug) or slug in seen:
            continue
        seen.add(slug)
        result.append({"slug": slug, "display_name": _display_name({"name": name or slug})})
    return result


def _events(response, cancel):
    data = []
    total = 0
    while True:
        _check(cancel)
        line = response.readline(_MAX_BODY + 1)
        if not line:
            return
        total += len(line)
        if total > _MAX_BODY:
            raise PlanError("ChatGPT 返回的响应格式无效。")
        line = line.rstrip(b"\r\n")
        if line.startswith(b"data:"):
            data.append(line[5:].removeprefix(b" "))
        elif not line and data:
            raw = b"\n".join(data)
            data.clear()
            if raw != b"[DONE]":
                event = json.loads(raw)
                if not isinstance(event, dict):
                    raise PlanError("ChatGPT 返回的响应格式无效。")
                yield event


def _completed_text(result):
    output = result.get("output")
    if not isinstance(output, list):
        return ""
    parts = []
    for message in output:
        if not isinstance(message, dict) or message.get("type") != "message" or message.get("role") != "assistant":
            continue
        content = message.get("content")
        if isinstance(content, list):
            parts.extend(item["text"] for item in content if isinstance(item, dict)
                         and item.get("type") == "output_text" and isinstance(item.get("text"), str))
    return "".join(parts)


def _read_sse(response, cancel):
    chunks = []
    request_id = _safe_request_id(response.headers)
    for event in _events(response, cancel):
        kind = event.get("type")
        result = event.get("response")
        result = result if isinstance(result, dict) else {}
        if kind == "response.output_text.delta":
            delta = event.get("delta")
            if isinstance(delta, str):
                chunks.append(delta)
        elif kind == "response.completed":
            text = _completed_text(result) or "".join(chunks)
            if not text.strip():
                raise PlanError("ChatGPT 未返回可用的文本。", request_id=request_id)
            return text
        elif kind in ("response.failed", "error"):
            if kind == "response.failed":
                detail = result.get("error")
            else:
                detail = event["error"] if isinstance(event.get("error"), dict) else event
            raise _api_error(0, {"error": detail}, request_id)
        elif kind == "response.incomplete":
            raise PlanError("ChatGPT 未完成此次响应。请减小批次后重试。", request_id=request_id)
    raise PlanError("ChatGPT 响应在完成前中断。", request_id=request_id)


def complete(config, cancel, *, model, system_prompt, user_prompt, reasoning, timeout, retries):
    payload = {"model": model, "input": [{"role": "user", "content": user_prompt}],
               "instructions": system_prompt, "store": False, "stream": True}
    if reasoning:
        payload["reasoning"] = {"effort": reasoning}
    return _account_request(config, cancel, RESOURCE + "/responses", options=(timeout, retries), payload=payload)
