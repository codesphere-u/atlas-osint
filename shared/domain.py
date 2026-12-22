"""Registrable-domain helper with common multi-label public suffixes (PSL subset)."""

from __future__ import annotations

# Widely used multi-label public suffixes where the registrable domain has 3 labels
# (e.g. ``example.co.uk`` rather than ``co.uk``).
MULTI_LABEL_PUBLIC_SUFFIXES: frozenset[str] = frozenset(
    {
        "ac.jp",
        "ac.ke",
        "ac.nz",
        "ac.ug",
        "ac.uk",
        "ac.za",
        "co.id",
        "co.il",
        "co.in",
        "co.jp",
        "co.ke",
        "co.kr",
        "co.nz",
        "co.rw",
        "co.th",
        "co.tz",
        "co.ug",
        "co.uk",
        "co.za",
        "com.ar",
        "com.au",
        "com.br",
        "com.cn",
        "com.co",
        "com.eg",
        "com.gh",
        "com.hk",
        "com.mx",
        "com.my",
        "com.ng",
        "com.pe",
        "com.ph",
        "com.pk",
        "com.pl",
        "com.sa",
        "com.sg",
        "com.tr",
        "com.tw",
        "com.ua",
        "com.vn",
        "edu.au",
        "edu.cn",
        "edu.ng",
        "edu.sg",
        "go.jp",
        "go.ke",
        "go.tz",
        "go.ug",
        "gov.au",
        "gov.br",
        "gov.in",
        "gov.ng",
        "gov.sg",
        "gov.uk",
        "gov.za",
        "me.uk",
        "ne.jp",
        "net.au",
        "net.br",
        "net.cn",
        "net.nz",
        "net.uk",
        "or.jp",
        "or.ke",
        "or.tz",
        "or.ug",
        "org.au",
        "org.br",
        "org.cn",
        "org.il",
        "org.in",
        "org.nz",
        "org.uk",
        "org.za",
        "sch.uk",
    }
)


def registrable_domain(host: str) -> str:
    """Return the registrable (eTLD+1) domain for ``host`` using multi-label PSL rules."""
    clean = host.strip().lower().rstrip(".")
    labels = [p for p in clean.split(".") if p]
    if len(labels) <= 2:
        return ".".join(labels)
    last_two = f"{labels[-2]}.{labels[-1]}"
    if last_two in MULTI_LABEL_PUBLIC_SUFFIXES:
        return ".".join(labels[-3:])
    return last_two
