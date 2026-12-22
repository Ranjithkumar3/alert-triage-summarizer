"""LLM summarizer with a heuristic fallback so it runs without an API key."""
import json
import config

SYSTEM = """You are an on-call assistant. You receive grouped monitoring alerts from one \
time window. Counts are already computed; do not recompute them.

Rules:
- Use only information present in the alerts. Never invent causes, metrics or services.
- Order groups by what the on-call engineer should look at first (severity, blast radius).
- possible_common_cause: only if the alert text itself names a shared dependency or resource \
(for example the same database, queue or upstream service appearing in several descriptions). \
Coming from the same monitor, sharing a metric name or threshold, or firing at similar times is NOT \
evidence of a shared cause. If there is no such evidence, return null. When you do give one, state it \
as a plain sentence; do not start it with "Possibly" or "Possible".
- Do not mention metric names, monitor internals, event links or timestamps.
- Do not infer what a service does from its name; describe only what the alert text states (value, threshold, state).
- If every group has triggered == 0 (everything recovered): make the headline one short line saying so; keep each why_it_matters brief and do not start it with "Recovered"; and set suggested_first_step to say no action is needed and to watch for a re-trigger.
- Be concise. One sentence per group.
- Never mention group ids (g1, g2...) anywhere; refer to services by name.
- In why_it_matters do not repeat the severity or service name; they are shown separately."""

TOOL = {
    "name": "submit_summary",
    "description": "Submit the triage summary.",
    "input_schema": {
        "type": "object",
        "properties": {
            "headline": {"type": "string", "description": "One-line overview of the burst."},
            "priority_order": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "group_id": {"type": "string"},
                        "why_it_matters": {"type": "string"},
                    },
                    "required": ["group_id", "why_it_matters"],
                },
            },
            "possible_common_cause": {"type": ["string", "null"]},
            "suggested_first_step": {"type": "string"},
        },
        "required": ["headline", "priority_order", "possible_common_cause",
                     "suggested_first_step"],
    },
}


def _heuristic(groups: list[dict]) -> dict:
    top = groups[0]
    active = [g for g in groups if g["triggered"] > 0]
    return {
        "headline": f"{len(active)} active alert group(s); highest severity {top['severity']} on {top['service']}",
        "priority_order": [
            {"group_id": g["id"],
             "why_it_matters": (g["description"] or g["title"])[:140]}
            for g in groups
        ],
        "possible_common_cause": None,
        "suggested_first_step": f"Start with {top['service']}: {top['title']}",
        "_mock": True,
    }


def _extract_json(text: str):
    import re
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0)) if m else None


def _valid(d) -> bool:
    return (isinstance(d, dict)
            and {"headline", "priority_order", "suggested_first_step"} <= d.keys()
            and isinstance(d["priority_order"], list))


def _summarize_raw(groups: list[dict]) -> dict:
    if config.MOCK_LLM:
        return _heuristic(groups)

    import anthropic
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    payload = [{k: g[k] for k in ("id", "service", "env", "severity", "title",
                                  "description", "triggered", "recovered")}
               for g in groups]
    resp = client.messages.create(
        model=config.ANTHROPIC_MODEL,
        max_tokens=1500,
        system=SYSTEM + "\n\nRespond by calling the submit_summary tool exactly once.",
        tools=[TOOL],
        # Some models reject forced tool_choice; "auto" plus the instruction above works everywhere.
        tool_choice={"type": "auto"},
        messages=[{"role": "user", "content": json.dumps(payload, indent=2)}],
    )
    for block in resp.content:
        if block.type == "tool_use" and _valid(block.input):
            return block.input

    # Fallback: model answered in text. Try to pull JSON out of it.
    text = "".join(b.text for b in resp.content if b.type == "text")
    try:
        data = _extract_json(text)
    except json.JSONDecodeError:
        data = None
    if _valid(data):
        return data
    raise ValueError("model returned no usable summary")


def _clean(summary: dict, groups: list[dict]) -> dict:
    import re
    names = {g["id"]: g["service"] for g in groups}

    def fix(text):
        if not isinstance(text, str):
            return text
        return re.sub(r"\bg(\d+)\b", lambda m: names.get(m.group(0), m.group(0)), text)

    summary["headline"] = fix(summary.get("headline"))
    summary["possible_common_cause"] = fix(summary.get("possible_common_cause"))
    summary["suggested_first_step"] = fix(summary.get("suggested_first_step"))
    for item in summary.get("priority_order", []):
        t = fix(item.get("why_it_matters", ""))
        item["why_it_matters"] = re.sub(r"^\s*P\d\s*[:\-]\s*", "", t)
    return summary


def summarize(groups: list[dict]) -> dict:
    summary = _summarize_raw(groups)
    return summary if summary.get("_mock") else _clean(summary, groups)
