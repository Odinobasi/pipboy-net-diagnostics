"""Shared HTTPS opener.

Frozen Python builds the default TLS chain from the Windows certificate store.
On some PCs that store contains an expired intermediate or cross-signed root,
so verification fails even when the system clock is correct. ShelterLink tries
the bundled certifi CA file first, then the Windows store. Verification is
never disabled.
"""

from __future__ import annotations

import ssl
import urllib.error
import urllib.request
from typing import Any

LAST_CONTEXT_SOURCE = ""


def certifi_cafile() -> str:
    import certifi

    return certifi.where()


def certifi_context() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=certifi_cafile())


def system_context() -> ssl.SSLContext:
    try:
        import truststore

        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return ssl.create_default_context()


def websocket_sslopt(use_system: bool = False) -> dict[str, Any]:
    if use_system:
        return {"context": system_context(), "cert_reqs": ssl.CERT_REQUIRED}
    return {
        "ca_certs": certifi_cafile(),
        "cert_reqs": ssl.CERT_REQUIRED,
        "context": certifi_context(),
    }


def _is_verify_failure(exc: BaseException) -> bool:
    if isinstance(exc, ssl.SSLCertVerificationError):
        return True
    reason = getattr(exc, "reason", None)
    if isinstance(reason, ssl.SSLCertVerificationError):
        return True
    text = str(exc)
    return "CERTIFICATE_VERIFY_FAILED" in text or "certificate verify failed" in text


def urlopen(request: urllib.request.Request | str, timeout: float = 15.0):
    """Open a URL with certifi first, then the system trust store."""
    global LAST_CONTEXT_SOURCE
    try:
        LAST_CONTEXT_SOURCE = "certifi"
        return urllib.request.urlopen(request, timeout=timeout, context=certifi_context())
    except (ssl.SSLCertVerificationError, urllib.error.URLError, ssl.SSLError) as exc:
        if not _is_verify_failure(exc):
            raise
        LAST_CONTEXT_SOURCE = "system"
        return urllib.request.urlopen(request, timeout=timeout, context=system_context())
