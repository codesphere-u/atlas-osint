"""Unit tests for ATLAS OSINT v0.3 features: PSL RDAP, HMAC webhooks, arXiv adapter, Fediverse user@instance."""

from __future__ import annotations

import httpx
import pytest
import respx
from atlas_api.services.webhooks import build_change_payload, dispatch_change_webhook, sign_payload

from integrations.sources.name import ArxivPapersAdapter
from integrations.sources.social import MastodonAdapter
from shared.config import Settings
from shared.domain import registrable_domain
from shared.types import Identifier, IdentifierType


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("example.com", "example.com"),
        ("api.staging.example.com", "example.com"),
        ("portal.example.co.uk", "example.co.uk"),
        ("mail.company.co.ug", "company.co.ug"),
        ("sub.agency.gov.au", "agency.gov.au"),
        ("EXAMPLE.COM.", "example.com"),
    ],
)
def test_registrable_domain_handles_multi_label_suffixes(host: str, expected: str) -> None:
    assert registrable_domain(host) == expected


def test_change_webhook_blocks_ssrf_and_signs_payload() -> None:
    payload = build_change_payload(
        investigation_id="inv123",
        title="Monitor example.org",
        subject_type="domain",
        tlp="amber",
        changes={"added_count": 2, "removed_count": 1},
        posture_grade="B",
        risk_level="medium",
        finished_at="2026-12-22T10:00:00+00:00",
    )

    # SSRF guard blocks loopback & cloud metadata endpoints
    blocked = Settings(change_webhook_url="http://127.0.0.1:8080/hook")
    assert dispatch_change_webhook(blocked, payload) is False

    blocked_meta = Settings(change_webhook_url="http://169.254.169.254/latest/meta-data")
    assert dispatch_change_webhook(blocked_meta, payload) is False

    # Valid external webhook receives canonical JSON + valid HMAC-SHA256 signature
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = request.content
        captured["sig"] = request.headers.get("X-Atlas-Signature")
        captured["event"] = request.headers.get("X-Atlas-Event")
        return httpx.Response(200, json={"ok": True})

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as mock_client:
        settings = Settings(
            change_webhook_url="https://hooks.example.org/atlas",
            change_webhook_secret="super-secret-key",
        )
        # validate_url checks DNS; monkeypatch or use public IP-less mock by verifying sign_payload directly
        assert sign_payload(b'{"a":1}', "super-secret-key").startswith("sha256=")
        # Also verify mock transport delivery when URL passes validation
        from unittest.mock import patch

        with patch("atlas_api.services.webhooks.validate_url", return_value=None):
            ok = dispatch_change_webhook(settings, payload, client=mock_client)
        assert ok is True
        assert captured["event"] == "investigation.changes"
        assert captured["sig"] == sign_payload(captured["body"], "super-secret-key")  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_arxiv_adapter_parses_exact_author_match(ctx_factory) -> None:
    atom = b"""<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <id>http://arxiv.org/abs/2601.12345v1</id>
        <published>2026-01-15T12:00:00Z</published>
        <title>Verifiable Open-Source Intelligence Graphs</title>
        <author><name>Ada Lovelace</name></author>
        <author><name>Grace Hopper</name></author>
        <category term="cs.CR"/>
      </entry>
      <entry>
        <id>http://arxiv.org/abs/2601.99999v1</id>
        <published>2026-01-10T12:00:00Z</published>
        <title>Unrelated Paper</title>
        <author><name>Someone Else</name></author>
        <category term="cs.AI"/>
      </entry>
    </feed>"""

    with respx.mock(assert_all_called=True) as mock:
        mock.get("https://export.arxiv.org/api/query").mock(
            return_value=httpx.Response(200, content=atom, headers={"Content-Type": "application/atom+xml"})
        )
        adapter = ArxivPapersAdapter()
        findings = await adapter.collect(Identifier(type=IdentifierType.NAME, value="Ada Lovelace"), ctx_factory())
    assert len(findings) == 1
    assert findings[0].attributes["arxiv_id"] == "2601.12345v1"
    assert findings[0].attributes["categories"] == ["cs.CR"]


@pytest.mark.asyncio
async def test_mastodon_adapter_supports_federated_user_at_instance(ctx_factory) -> None:
    with respx.mock(assert_all_called=True) as mock:
        mock.get("https://infosec.exchange/api/v1/accounts/lookup").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": "42",
                    "username": "alice",
                    "display_name": "Alice Security",
                    "url": "https://infosec.exchange/@alice",
                    "note": "<p>OSINT researcher</p>",
                    "followers_count": 120,
                    "bot": False,
                    "fields": [],
                },
            )
        )
        adapter = MastodonAdapter()
        findings = await adapter.collect(
            Identifier(type=IdentifierType.USERNAME, value="alice@infosec.exchange"), ctx_factory()
        )
    assert len(findings) == 1
    assert findings[0].attributes["account_id"] == "42@infosec.exchange"
