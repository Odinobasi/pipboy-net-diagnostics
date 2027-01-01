from __future__ import annotations

import ssl
import urllib.error

from shelterlink import https


class _FakeResponse:
    def __init__(self, source: str) -> None:
        self.source = source

    def read(self) -> bytes:
        return b"ok"


def test_certifi_context_is_used_first(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout=15.0, context=None):
        calls.append(context)
        return _FakeResponse("certifi")

    monkeypatch.setattr(https.urllib.request, "urlopen", fake_urlopen)
    https.urlopen("https://example.com", timeout=5)
    assert https.LAST_CONTEXT_SOURCE == "certifi"
    assert calls
    assert calls[0].verify_mode == ssl.CERT_REQUIRED


def test_fallback_on_certificate_verify_failure(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout=15.0, context=None):
        calls.append(https.LAST_CONTEXT_SOURCE)
        if len(calls) == 1:
            raise urllib.error.URLError(ssl.SSLCertVerificationError("certificate verify failed: certificate has expired"))
        return _FakeResponse("system")

    monkeypatch.setattr(https.urllib.request, "urlopen", fake_urlopen)
    response = https.urlopen("https://example.com", timeout=5)
    assert response.source == "system"
    assert calls == ["certifi", "system"]
    assert https.LAST_CONTEXT_SOURCE == "system"


def test_verification_is_never_disabled():
    ctx = https.certifi_context()
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True
