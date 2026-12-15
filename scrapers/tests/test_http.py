import http.server
import threading
import time
from collections import Counter
from typing import ClassVar

import pytest

from scrapers.core import http as core_http
from scrapers.core.http import BROWSER_PROFILES, HttpClient, HttpError


class Handler(http.server.BaseHTTPRequestHandler):
    hits: ClassVar[Counter] = Counter()

    def do_GET(self) -> None:
        Handler.hits[self.path] += 1
        n = Handler.hits[self.path]
        if self.path == "/flaky" and n <= 2:
            return self._send(503)
        if self.path == "/retry-after":
            return self._send(429, {"Retry-After": "7"}) if n == 1 else self._send(200)
        if self.path == "/always-503":
            return self._send(503)
        if self.path == "/404":
            return self._send(404)
        if self.path == "/slow":
            time.sleep(1.5)
        body = (self.headers.get("User-Agent", "") + "|" +
                self.headers.get("Accept-Language", "")).encode()
        self._send(200, body=body)

    def _send(self, code, headers=None, body=b"") -> None:
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:
        pass


@pytest.fixture(scope="module")
def base_url():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture
def sleeps(monkeypatch):
    Handler.hits.clear()
    calls: list[float] = []
    monkeypatch.setattr(core_http, "_sleep", calls.append)
    return calls


def client(**kw) -> HttpClient:
    return HttpClient(**{"min_interval": 0, **kw})


def test_sends_profile_user_agent_and_language(base_url, sleeps) -> None:
    with client() as c:
        ua, lang = c.get(f"{base_url}/ok").text.split("|")
        assert c.profile in BROWSER_PROFILES
        assert ua.startswith("Mozilla/5.0")
        assert lang.startswith("en-IN")


def test_profile_is_random(base_url) -> None:
    seen = {HttpClient(min_interval=0).profile for _ in range(60)}
    assert len(seen) > 1


def test_unknown_profile_rejected() -> None:
    with pytest.raises(ValueError):
        HttpClient(profiles=["netscape4"])


def test_retries_5xx_then_succeeds(base_url, sleeps) -> None:
    with client() as c:
        assert c.get(f"{base_url}/flaky").status_code == 200
    assert Handler.hits["/flaky"] == 3
    assert len(sleeps) == 2


def test_honours_retry_after(base_url, sleeps) -> None:
    with client() as c:
        assert c.get(f"{base_url}/retry-after").status_code == 200
    assert sleeps == [7.0]


def test_gives_up_after_max_retries(base_url, sleeps) -> None:
    with client(max_retries=2) as c, pytest.raises(HttpError) as err:
        c.get(f"{base_url}/always-503")
    assert err.value.status == 503
    assert Handler.hits["/always-503"] == 3


def test_404_not_retried(base_url, sleeps) -> None:
    with client() as c, pytest.raises(HttpError) as err:
        c.get(f"{base_url}/404")
    assert err.value.status == 404
    assert Handler.hits["/404"] == 1


def test_timeout_retried_then_raises(base_url, sleeps) -> None:
    with client(timeout=0.3, max_retries=1) as c, pytest.raises(HttpError) as err:
        c.get(f"{base_url}/slow")
    assert err.value.status is None
    assert Handler.hits["/slow"] == 2


def test_connection_refused_raises(sleeps) -> None:
    with client(max_retries=1) as c, pytest.raises(HttpError):
        c.get("http://127.0.0.1:1/")
    assert len(sleeps) == 1


def test_min_interval_spaces_requests(base_url, sleeps) -> None:
    with client(min_interval=5) as c:
        c.get(f"{base_url}/ok")
        c.get(f"{base_url}/ok")
    assert len(sleeps) == 1 and 4 < sleeps[0] <= 5


def test_backoff_grows_and_is_capped() -> None:
    c = client(backoff_base=1, backoff_max=10)
    assert 0.5 <= c._backoff(0) <= 1
    assert 4 <= c._backoff(3) <= 8
    assert 5 <= c._backoff(10) <= 10
