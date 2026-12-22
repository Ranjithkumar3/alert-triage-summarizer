"""Build and post an Adaptive Card to a Teams Workflows webhook."""
import json
import requests
import config


def build_card(summary: dict, groups: list[dict], total_alerts: int) -> dict:
    by_id = {g["id"]: g for g in groups}
    body = [
        {"type": "TextBlock", "size": "Medium", "weight": "Bolder", "wrap": True,
         "text": summary["headline"]},
        {"type": "TextBlock", "isSubtle": True, "spacing": "None", "wrap": True,
         "text": f"{total_alerts} alerts in window, {len(groups)} groups"
                 + ("  (mock summarizer)" if summary.get("_mock") else "")},
    ]
    for item in summary["priority_order"]:
        g = by_id.get(item["group_id"])
        if not g:
            continue
        if g["triggered"] == 0:
            counts = "recovered" + (f" x{g['recovered']}" if g["recovered"] > 1 else "")
            icon = "\u2705 "
        else:
            counts = f"x{g['triggered']}"
            icon = ""
            if g["recovered"]:
                counts += f", {g['recovered']} recovered"
        line = f"{icon}**[{g['severity']}] {g['service']}** ({g['env']}) {counts}: {item['why_it_matters']}"
        if g["link"]:
            line += f" [open]({g['link']})"
        body.append({"type": "TextBlock", "wrap": True, "spacing": "Small", "text": line})

    body.append({"type": "TextBlock", "wrap": True, "isSubtle": True, "spacing": "Medium",
                 "text": "Possible common cause: "
                         + (summary.get("possible_common_cause") or "unknown")})
    body.append({"type": "TextBlock", "wrap": True, "weight": "Bolder",
                 "text": "First step: " + summary["suggested_first_step"]})

    return {
        "type": "message",
        "attachments": [{
            "contentType": "application/vnd.microsoft.card.adaptive",
            "contentUrl": None,
            "content": {
                "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                "type": "AdaptiveCard", "version": "1.4", "body": body,
            },
        }],
    }


def post_card(card: dict) -> None:
    if not config.TEAMS_WEBHOOK_URL:
        print("[teams] DRY RUN (no TEAMS_WEBHOOK_URL). Card:")
        print(json.dumps(card, indent=2))
        return
    try:
        r = requests.post(config.TEAMS_WEBHOOK_URL, json=card, timeout=10)
        r.raise_for_status()
    except requests.RequestException as e:
        # Do not include str(e): it contains the full webhook URL (and its signature).
        status = getattr(getattr(e, "response", None), "status_code", None)
        raise RuntimeError(f"Teams post failed ({type(e).__name__}, status={status})") from None
    print(f"[teams] posted, status {r.status_code}")
