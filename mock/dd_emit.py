"""Push test metric values to REAL Datadog so a multi-alert monitor fires per service.

    export DD_API_KEY=...  DD_SITE=datadoghq.com
    python -m mock.dd_emit storm          # several services go bad (monitor should fire per service)
    python -m mock.dd_emit recover        # all services go healthy (monitor should recover)

Runs for --minutes (default 6), submitting every 15s so the monitor's evaluation window has data.
Metric: poc.error_rate, tagged service:<name>, env:prod.
"""
import argparse
import os
import time
import requests

SERVICES = ["checkout-api", "payments-service", "orders-db", "order-worker", "log-archiver"]
BAD = {"checkout-api": 40, "payments-service": 25, "orders-db": 90, "order-worker": 15}


def submit(site: str, key: str, values: dict):
    now = int(time.time())
    series = [{
        "metric": "poc.error_rate", "type": 3,
        "points": [{"timestamp": now, "value": float(v)}],
        "tags": [f"service:{svc}", "env:prod", "team:platform"],
    } for svc, v in values.items()]
    r = requests.post(f"https://api.{site}/api/v2/series",
                      headers={"DD-API-KEY": key, "Content-Type": "application/json"},
                      json={"series": series}, timeout=10)
    r.raise_for_status()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["storm", "recover"])
    ap.add_argument("--minutes", type=float, default=6)
    a = ap.parse_args()
    key, site = os.environ["DD_API_KEY"], os.environ.get("DD_SITE", "datadoghq.com")
    vals = {s: (BAD.get(s, 1) if a.mode == "storm" else 1) for s in SERVICES}
    end = time.time() + a.minutes * 60
    while time.time() < end:
        submit(site, key, vals)
        print(f"submitted {a.mode}", time.strftime("%H:%M:%S"))
        time.sleep(15)
