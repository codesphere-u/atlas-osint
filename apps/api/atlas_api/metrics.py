"""Lightweight Prometheus text exposition metrics for ATLAS OSINT."""

from __future__ import annotations

import re
import threading
from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas_api import __version__
from atlas_api.models import Case, FindingRow, Investigation
from integrations.sources.registry import get_registry

_ID_SEGMENT = re.compile(r"/[0-9a-f]{16,32}(?=/|$)")


def _normalize_path(path: str) -> str:
    if not path.startswith("/api/"):
        return path if path in ("/healthz", "/readyz", "/metrics") else "/other"
    return _ID_SEGMENT.sub("/:id", path)


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._http_requests: dict[tuple[str, str, str], int] = defaultdict(int)
        self._http_duration_sum: dict[tuple[str, str], float] = defaultdict(float)
        self._http_duration_count: dict[tuple[str, str], int] = defaultdict(int)
        self._webhooks_sent: dict[str, int] = defaultdict(int)

    def observe_http(self, method: str, path: str, status_code: int, duration_seconds: float) -> None:
        norm = _normalize_path(path)
        with self._lock:
            self._http_requests[(method, norm, str(status_code))] += 1
            self._http_duration_sum[(method, norm)] += max(0.0, duration_seconds)
            self._http_duration_count[(method, norm)] += 1

    def observe_webhook(self, outcome: str) -> None:
        with self._lock:
            self._webhooks_sent[outcome] += 1

    def render(self, db: Session) -> str:
        lines: list[str] = [
            "# HELP atlas_build_info ATLAS OSINT build information.",
            "# TYPE atlas_build_info gauge",
            f'atlas_build_info{{version="{__version__}"}} 1',
            "# HELP atlas_adapters_registered_total Registered OSINT source adapters.",
            "# TYPE atlas_adapters_registered_total gauge",
            f"atlas_adapters_registered_total {len(get_registry().all())}",
            "# HELP atlas_investigations_total Investigations stored, grouped by status.",
            "# TYPE atlas_investigations_total gauge",
        ]
        inv_counts = db.execute(select(Investigation.status, func.count()).group_by(Investigation.status)).all()
        for status, count in sorted(inv_counts, key=lambda row: str(row[0])):
            lines.append(f'atlas_investigations_total{{status="{status}"}} {count}')

        findings_total = db.scalar(select(func.count(FindingRow.id))) or 0
        cases_total = db.scalar(select(func.count(Case.id))) or 0
        lines += [
            "# HELP atlas_findings_total Total persisted findings.",
            "# TYPE atlas_findings_total gauge",
            f"atlas_findings_total {findings_total}",
            "# HELP atlas_cases_total Total persisted cases.",
            "# TYPE atlas_cases_total gauge",
            f"atlas_cases_total {cases_total}",
            "# HELP atlas_http_requests_total HTTP requests served by ATLAS API.",
            "# TYPE atlas_http_requests_total counter",
        ]
        with self._lock:
            for (method, path, code), val in sorted(self._http_requests.items()):
                lines.append(f'atlas_http_requests_total{{method="{method}",path="{path}",status="{code}"}} {val}')
            lines += [
                "# HELP atlas_http_request_duration_seconds_sum Total HTTP request duration in seconds.",
                "# TYPE atlas_http_request_duration_seconds_sum counter",
            ]
            for (method, path), val in sorted(self._http_duration_sum.items()):
                lines.append(f'atlas_http_request_duration_seconds_sum{{method="{method}",path="{path}"}} {val:.6f}')
            lines += [
                "# HELP atlas_http_request_duration_seconds_count Total HTTP requests timed.",
                "# TYPE atlas_http_request_duration_seconds_count counter",
            ]
            for (method, path), val in sorted(self._http_duration_count.items()):
                lines.append(f'atlas_http_request_duration_seconds_count{{method="{method}",path="{path}"}} {val}')
            lines += [
                "# HELP atlas_change_webhooks_total Change-notification webhook dispatches by outcome.",
                "# TYPE atlas_change_webhooks_total counter",
            ]
            for outcome, val in sorted(self._webhooks_sent.items()):
                lines.append(f'atlas_change_webhooks_total{{outcome="{outcome}"}} {val}')
        return "\n".join(lines) + "\n"


METRICS = MetricsRegistry()
