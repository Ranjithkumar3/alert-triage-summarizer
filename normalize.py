"""Turn a Datadog webhook payload into a flat alert dict."""
import re

_PREFIX = re.compile(r"^\s*(\[[^\]]*\]\s*)+")


def tag_value(tags: str, key: str, default: str = "unknown") -> str:
    for t in (tags or "").split(","):
        t = t.strip()
        if t.startswith(f"{key}:"):
            return t.split(":", 1)[1]
    return default


def _severity(p: str) -> str:
    p = (p or "").strip().upper()
    if p.isdigit():          # Datadog may send "1" instead of "P1"
        return f"P{p}"
    return p if p.startswith("P") else "UNKNOWN"


def normalize_datadog(raw: dict) -> dict:
    # Group tags of multi-alert monitors show up in scope; monitor tags in tags.
    tags = ",".join(filter(None, [raw.get("tags", ""), raw.get("scope", "")]))
    return {
        "id": raw.get("id", ""),
        "service": tag_value(tags, "service"),
        "env": tag_value(tags, "env"),
        "severity": _severity(raw.get("priority")),
        "title": _PREFIX.sub("", raw.get("title", "")).strip(),
        "transition": (raw.get("transition") or "Triggered").strip(),
        "description": (raw.get("body") or "")[:500],
        "link": raw.get("link", ""),
    }
