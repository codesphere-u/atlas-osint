"""SSRF-safe, HMAC-SHA256-signed webhook notifications for monitored investigation changes."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from typing import Any

import httpx

from atlas_api.metrics import METRICS
from shared.config import Settings
from shared.ssrf import SSRFError, validate_url

log = logging.getLogger("atlas.webhooks")


def sign_payload(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def build_change_payload(
    *,
    investigation_id: str,
    title: str,
    subject_type: str,
    tlp: str,
    changes: dict[str, Any],
    posture_grade: str | None,
    risk_level: str | None,
    finished_at: str,
) -> dict[str, Any]:
    return {
        "event": "investigation.changes",
        "investigation_id": investigation_id,
        "title": title,
        "subject_type": subject_type,
        "tlp": tlp,
        "posture_grade": posture_grade,
        "risk_level": risk_level,
        "added_count": int(changes.get("added_count", 0)),
        "removed_count": int(changes.get("removed_count", 0)),
        "finished_at": finished_at,
    }


def dispatch_change_webhook(
    settings: Settings,
    payload: dict[str, Any],
    *,
    client: httpx.Client | None = None,
) -> bool:
    """Send a change-detection webhook if configured. Never raises; returns True on 2xx."""
    url = settings.change_webhook_url
    if not url:
        return False
    try:
        validate_url(url, allowed_ports=settings.http_allowed_ports)
    except SSRFError as exc:
        log.warning("change webhook blocked by SSRF guard: %s", exc)
        METRICS.observe_webhook("blocked")
        return False

    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": settings.user_agent,
        "X-Atlas-Event": str(payload.get("event", "investigation.changes")),
    }
    if settings.change_webhook_secret is not None:
        headers["X-Atlas-Signature"] = sign_payload(body, settings.change_webhook_secret.get_secret_value())

    try:
        if client is not None:
            resp = client.post(url, content=body, headers=headers, timeout=10.0)
        else:
            with httpx.Client(timeout=10.0, follow_redirects=False) as http:
                resp = http.post(url, content=body, headers=headers)
        ok = 200 <= resp.status_code < 300
        METRICS.observe_webhook("ok" if ok else f"http_{resp.status_code}")
        return ok
    except Exception as exc:
        log.warning("change webhook delivery failed: %s", exc)
        METRICS.observe_webhook("error")
        return False
