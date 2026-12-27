import json
import http.client
import socket
import ssl
import uuid
from queue import Queue, Empty
from threading import Event, Lock, Thread
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, ProxyHandler, build_opener

import engine


def batch_base_url(config):
    """Return the validated Batch API root without changing the live endpoint."""
    provider = config.get('provider', 'OpenAI')
    if provider not in {'OpenAI', 'Custom'}:
        raise engine.TranslationError('批处理仅支持 OpenAI 或兼容的自定义服务。')
    base, _ = engine._llm_connection(provider, config)
    alternate = engine._setting(config, 'batch_base_url')
    if not alternate:
        return base
    if provider != 'Custom':
        raise engine.TranslationError('仅自定义服务可设置独立批处理地址。')
    base, _ = engine._llm_connection('Custom', dict(config, base_url=alternate))
    segments = urlsplit(base).path.strip('/').split('/')
    if any(segment.lower() in {'files', 'batches'} for segment in segments):
        raise engine.TranslationError('请填写批处理 API 根地址，不要包含文件或任务路径。')
    return base


class BatchAPI:
    """Transport for OpenAI-compatible Batch and Files APIs."""

    def __init__(self, config):
        provider = config.get("provider", "OpenAI")
        if provider not in {"OpenAI", "Custom"}:
            raise engine.TranslationError("批处理仅支持 OpenAI 或兼容的自定义服务。")
        self.base_url = batch_base_url(config)
        _, self.headers = engine._llm_connection(provider, config)
        self.timeout = engine._number(config, "timeout", 60, 0.1, 600, "超时秒数")

    def _request(self, path, data=None, content_type=None, cancel=None):
        if cancel is not None:
            engine._check_cancel(cancel)
        headers = {"Accept": "application/json", **self.headers}
        if content_type:
            headers["Content-Type"] = content_type
        request = Request(self.base_url + path, data=data, headers=headers)
        result = Queue(maxsize=1)
        stop = Event()
        response_ref = {"response": None}
        response_lock = Lock()

        def close_response():
            with response_lock:
                response = response_ref["response"]
                response_ref["response"] = None
            if response is None:
                return

            def cleanup():
                # Let the background reader wake up before closing the buffered
                # wrapper; closing it from the caller can deadlock on Python 3.14.
                try:
                    stream = getattr(response, "fp", None)
                    raw = getattr(stream, "raw", None)
                    for holder in (response, stream, raw):
                        sock = getattr(holder, "_sock", None)
                        if sock is not None:
                            try:
                                sock.shutdown(socket.SHUT_RDWR)
                            except OSError:
                                pass
                            break
                except Exception:
                    pass
                try:
                    response.close()
                except Exception:
                    pass

            Thread(target=cleanup, daemon=True, name="batch-http-close").start()

        def run():
            try:
                handlers = [engine._NoRedirect()]
                if engine._loopback(urlsplit(request.full_url).hostname):
                    handlers.append(ProxyHandler({}))
                with build_opener(*handlers).open(request, timeout=self.timeout) as response:
                    with response_lock:
                        response_ref["response"] = response
                    chunks = bytearray()
                    try:
                        while not stop.is_set():
                            chunk = response.read1(65536)
                            if not chunk:
                                break
                            chunks.extend(chunk)
                            if len(chunks) > 200_000_000:
                                raise engine.TranslationError("批处理文件或服务响应过大。")
                    finally:
                        with response_lock:
                            if response_ref["response"] is response:
                                response_ref["response"] = None
                    result.put((True, bytes(chunks)))
            except engine.TranslationError as error:
                result.put((False, str(error)))
            except HTTPError as error:
                status = error.code
                error.close()
                result.put((False, f"批处理请求失败：HTTP {status}。"))
            except (URLError, TimeoutError, ssl.SSLError, OSError, http.client.HTTPException):
                result.put((False, "批处理请求连接失败或超时。"))
            except Exception:
                result.put((False, "批处理请求失败，请检查服务设置。"))

        Thread(target=run, daemon=True, name="batch-http").start()
        deadline = monotonic() + self.timeout
        try:
            while True:
                if cancel is not None and cancel.is_set():
                    stop.set()
                    close_response()
                    raise engine.CancelledError("已取消翻译。") from None
                remaining = deadline - monotonic()
                if remaining <= 0:
                    stop.set()
                    close_response()
                    raise engine.TranslationError("批处理请求超时；创建任务的结果可能未知，请先查询服务。") from None
                try:
                    ok, value = result.get(timeout=min(0.05, remaining))
                except Empty:
                    continue
                if cancel is not None and cancel.is_set():
                    stop.set()
                    close_response()
                    raise engine.CancelledError("已取消翻译。") from None
                if not ok:
                    raise engine.TranslationError(value)
                return value
        finally:
            stop.set()
            close_response()

    def _json(self, path, payload=None, cancel=None):
        data = None if payload is None else json.dumps(payload, separators=(",", ":")).encode("utf-8")
        raw = self._request(path, data, "application/json" if data is not None else None, cancel=cancel)
        try:
            response = json.loads(raw)
            if not isinstance(response, dict):
                raise ValueError()
            return response
        except (ValueError, UnicodeError, RecursionError):
            raise engine.TranslationError("批处理服务返回的 JSON 格式无效。") from None

    @staticmethod
    def _id(value):
        if not isinstance(value, str) or not value or len(value) > 512 or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in value):
            raise engine.TranslationError("批处理文件或任务 ID 无效。")
        return quote(value, safe="")

    def upload(self, data, cancel=None):
        if not isinstance(data, bytes) or not data or len(data) > 200_000_000:
            raise engine.TranslationError("批处理输入文件无效或超过 200 MB。")
        boundary = "batch-" + uuid.uuid4().hex
        while boundary.encode() in data:
            boundary = "batch-" + uuid.uuid4().hex
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="purpose"\r\n\r\nbatch\r\n'
                f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="batch.jsonl"\r\n'
                f'Content-Type: application/jsonl\r\n\r\n').encode() + data + f"\r\n--{boundary}--\r\n".encode()
        raw = self._request("/files", body, f"multipart/form-data; boundary={boundary}", cancel=cancel)
        try:
            response = json.loads(raw)
            file_id = response["id"]
            self._id(file_id)
            return file_id
        except (ValueError, UnicodeError, TypeError, KeyError, RecursionError, engine.TranslationError):
            raise engine.TranslationError("批处理文件上传响应无效。") from None

    def create(self, file_id, cancel=None):
        self._id(file_id)
        response = self._json("/batches", {"input_file_id": file_id, "endpoint": "/v1/chat/completions", "completion_window": "24h"}, cancel=cancel)
        try:
            batch_id = response["id"]
            self._id(batch_id)
            return batch_id
        except (KeyError, engine.TranslationError):
            raise engine.TranslationError("批处理创建响应无效，任务可能已创建，请先查询服务。") from None

    def retrieve(self, batch_id, cancel=None):
        return self._json("/batches/" + self._id(batch_id), cancel=cancel)

    def download(self, file_id, cancel=None):
        return self._request("/files/" + self._id(file_id) + "/content", cancel=cancel)
