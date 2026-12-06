"""Zero-PII structured logging for HTTP 301 permanent redirects.

Emits one JSON log record per 301 response so monthly redirect-usage reports
can track legacy URL traffic (human vs bot, coarse browser/bot family, and
referrer host) without recording IP addresses, cookies, query strings, or
raw User-Agent strings.
"""

from __future__ import annotations

import logging
import re
from urllib.parse import urlsplit

logger = logging.getLogger("course_management.redirect_usage")

_MAX_PATH_LEN = 512
_MAX_HOST_LEN = 128

_BOT_PATTERNS = (
    (re.compile(r"googlebot|googleother|google-inspectiontool|adsbot-google"), "googlebot"),
    (re.compile(r"bingbot|bingpreview|msnbot"), "bingbot"),
    (re.compile(r"ahrefsbot|ahrefssiteaudit"), "ahrefsbot"),
    (re.compile(r"semrushbot"), "semrushbot"),
    (re.compile(r"mj12bot"), "mj12bot"),
    (re.compile(r"dotbot"), "dotbot"),
    (re.compile(r"petalbot"), "petalbot"),
    (re.compile(r"yandexbot|yandex"), "yandexbot"),
    (re.compile(r"baiduspider"), "baiduspider"),
    (re.compile(r"duckduckbot"), "duckduckbot"),
    (re.compile(r"applebot"), "applebot"),
    (re.compile(r"gptbot|oai-searchbot|chatgpt-user"), "gptbot"),
    (re.compile(r"claudebot|claude-web|anthropic-ai"), "claudebot"),
    (re.compile(r"perplexitybot|perplexity-user"), "perplexitybot"),
    (re.compile(r"bytespider"), "bytespider"),
    (re.compile(r"ccbot"), "ccbot"),
    (re.compile(r"meta-externalagent|facebookexternalhit|facebot"), "meta-bot"),
    (re.compile(r"linkedinbot"), "linkedinbot"),
    (re.compile(r"twitterbot"), "twitterbot"),
    (re.compile(r"slackbot"), "slackbot"),
    (re.compile(r"telegrambot"), "telegrambot"),
    (re.compile(r"discordbot"), "discordbot"),
    (re.compile(r"whatsapp"), "whatsapp"),
    (re.compile(r"amazonbot"), "amazonbot"),
    (re.compile(r"screaming frog"), "screaming-frog"),
    (re.compile(r"uptimerobot|pingdom|statuscake|datadog|betteruptime|blackbox"), "uptime-monitor"),
    (re.compile(r"headlesschrome|playwright|puppeteer|selenium|phantomjs"), "headless-browser"),
    (
        re.compile(
            r"\b(?:curl|wget|python-requests|python-urllib|httpx|aiohttp|go-http-client|"
            r"java/|okhttp|axios|node-fetch|undici|libwww-perl|ruby|php|scrapy)\b"
        ),
        "http-client",
    ),
    (
        re.compile(
            r"bot\b|crawler|spider|slurp|archiver|fetcher|monitor|checker|validator|"
            r"scanner|scraper|indexer|preview|linkchecker"
        ),
        "other-bot",
    ),
)

_BROWSER_PATTERNS = (
    (re.compile(r"\bedg(?:a|ios)?/"), "edge"),
    (re.compile(r"\bopr/|opera"), "opera"),
    (re.compile(r"\bfirefox/|fxios/"), "firefox"),
    (re.compile(r"\b(?:chrome|crios|chromium)/"), "chrome"),
    (re.compile(r"\bsafari/"), "safari"),
)


def classify_user_agent(user_agent: str | None) -> tuple[str, str]:
    """Classify a raw User-Agent into ``(ua_class, ua_family)`` without keeping the raw string."""
    ua = (user_agent or "").strip()
    if not ua:
        return ("unknown", "unknown")

    lowered = ua.lower()
    for pattern, family in _BOT_PATTERNS:
        if pattern.search(lowered):
            return ("bot", family)

    for pattern, family in _BROWSER_PATTERNS:
        if pattern.search(lowered):
            return ("human", family)

    if "mozilla/" in lowered:
        return ("human", "other-browser")

    return ("unknown", "other-client")


def extract_referrer_host(referer: str | None) -> str:
    """Return only the lowercase hostname of a Referer header, or ``'direct'``."""
    raw = (referer or "").strip()
    if not raw:
        return "direct"
    try:
        parsed = urlsplit(raw)
    except ValueError:
        return "direct"
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        return "direct"
    return host[:_MAX_HOST_LEN]


def sanitize_host(raw_host: str | None) -> str:
    """Return lowercase hostname without port."""
    value = (raw_host or "").strip().lower()
    if not value:
        return "unknown"
    if ":" in value and not value.startswith("["):
        value = value.split(":", 1)[0]
    return value.rstrip(".")[:_MAX_HOST_LEN] or "unknown"


def sanitize_path(path: str | None) -> str:
    """Return path component without query string or fragment."""
    raw = (path or "").strip()
    if not raw:
        return "/"
    return raw.split("?", 1)[0].split("#", 1)[0][:_MAX_PATH_LEN] or "/"


def sanitize_redirect_target(location: str | None) -> str:
    """Return redirect target without query string or fragment."""
    raw = (location or "").strip()
    if not raw:
        return ""
    try:
        parsed = urlsplit(raw)
    except ValueError:
        return raw.split("?", 1)[0].split("#", 1)[0][:_MAX_PATH_LEN]
    clean_path = parsed.path or "/"
    if parsed.scheme and parsed.hostname:
        host = parsed.hostname.lower().rstrip(".")
        return f"{parsed.scheme.lower()}://{host}{clean_path}"[:_MAX_PATH_LEN]
    return clean_path[:_MAX_PATH_LEN]


class RedirectUsageLoggingMiddleware:
    """Log aggregated, PII-free metadata for every HTTP 301 permanent redirect."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if response.status_code == 301:
            try:
                ua_class, ua_family = classify_user_agent(request.META.get("HTTP_USER_AGENT"))
                host = sanitize_host(request.META.get("HTTP_HOST"))
                source_path = sanitize_path(request.path)
                target_path = sanitize_redirect_target(response.headers.get("Location"))
                referrer_host = extract_referrer_host(request.META.get("HTTP_REFERER"))
                logger.info(
                    "redirect_301",
                    extra={
                        "event": "redirect_301",
                        "host": host,
                        "source_path": source_path,
                        "target_path": target_path,
                        "method": (request.method or "GET").upper()[:16],
                        "referrer_host": referrer_host,
                        "ua_class": ua_class,
                        "ua_family": ua_family,
                    },
                )
            except Exception:
                pass
        return response
