"""Deterministic grouping. The LLM never counts; code does."""
from collections import OrderedDict

SEVERITY_RANK = {"P1": 0, "P2": 1, "P3": 2, "P4": 3, "P5": 4}


def _is_recovery(a: dict) -> bool:
    return a["transition"].lower() in {"recovered", "resolved", "ok"}


def group_alerts(alerts: list[dict], max_groups: int = 30) -> list[dict]:
    groups: "OrderedDict[tuple, dict]" = OrderedDict()
    for a in alerts:
        key = (a["service"], a["env"], a["title"])
        g = groups.setdefault(key, {
            "service": a["service"], "env": a["env"], "title": a["title"],
            "severity": a["severity"], "description": a["description"],
            "link": a["link"], "triggered": 0, "recovered": 0,
        })
        if _is_recovery(a):
            g["recovered"] += 1
        else:
            g["triggered"] += 1
            g["description"] = a["description"] or g["description"]
            g["severity"] = min(g["severity"], a["severity"],
                                key=lambda s: SEVERITY_RANK.get(s, 99))

    ordered = sorted(
        groups.values(),
        key=lambda g: (SEVERITY_RANK.get(g["severity"], 99), -g["triggered"]),
    )
    ordered = ordered[:max_groups]
    for i, g in enumerate(ordered, 1):
        g["id"] = f"g{i}"
    return ordered
