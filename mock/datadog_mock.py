"""Fake Datadog. Emits payloads shaped like the Datadog webhook template."""
import argparse
import random
import sys
import time
import uuid
import requests

sys.path.insert(0, ".")
import config  # noqa: E402

URL = "http://localhost:8000"


def alert(title, service, priority, body, transition="Triggered", env="prod", extra_tags=""):
    return {
        "id": str(uuid.uuid4())[:8],
        "title": f"[{transition}] {title}",
        "transition": transition,
        "priority": priority,
        "scope": f"service:{service},env:{env}",
        "tags": f"service:{service},env:{env},team:platform{extra_tags}",
        "link": f"https://app.datadoghq.example/monitors/{random.randint(1000, 9999)}",
        "body": body,
        "last_updated": str(int(time.time())),
    }


def single():
    return [alert("High p95 latency on checkout-api", "checkout-api", "P3",
                  "p95 latency above 800ms for 10 minutes.")]


def storm():
    a = []
    # root cause: DB connection pool exhaustion, downstream fan-out
    a += [alert("Postgres connection pool exhausted", "orders-db", "P1",
                "Active connections at 100% of max_connections (500) for 5 minutes.",
                extra_tags=f",host:orders-db-{i}") for i in range(1, 4)]
    a += [alert("High error rate on checkout-api", "checkout-api", "P1",
                "5xx rate 38% over 5 minutes. Errors mention 'timeout acquiring connection'.",
                extra_tags=f",pod:checkout-{i}") for i in range(1, 9)]
    a += [alert("Elevated latency on payments-service", "payments-service", "P2",
                "p99 latency 6.2s, upstream calls to orders-db timing out.",
                extra_tags=f",pod:pay-{i}") for i in range(1, 6)]
    a += [alert("Queue depth growing on order-events", "order-worker", "P2",
                "Consumer lag above 50k messages and rising.") for _ in range(4)]
    # unrelated noise
    a += [alert("Disk usage above 80%", "log-archiver", "P4",
                "/var/log at 83%.", extra_tags=f",host:arch-{i}") for i in range(1, 3)]
    a += [alert("Certificate expires in 14 days", "cdn-edge", "P5",
                "TLS certificate for static.example.com expires soon.")]
    random.shuffle(a)
    return a


def recovery():
    a = storm()
    rec = [alert("High error rate on checkout-api", "checkout-api", "P1",
                 "Error rate back below threshold.", transition="Recovered",
                 extra_tags=f",pod:checkout-{i}") for i in range(1, 6)]
    rec += [alert("Elevated latency on payments-service", "payments-service", "P2",
                  "Latency recovered.", transition="Recovered",
                  extra_tags=f",pod:pay-{i}") for i in range(1, 4)]
    return a + rec


def noisy():
    return [alert("CPU above 85%", "batch-runner", "P4",
                  "CPU sustained above 85% for 5 minutes.",
                  extra_tags=f",host:batch-{random.randint(1, 4)}") for _ in range(12)] + \
           [alert("Slow query detected", "reporting-db", "P3",
                  "Query exceeded 30s.") for _ in range(6)]


SCENARIOS = {"single": single, "storm": storm, "recovery": recovery, "noisy": noisy}

if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Send mock Datadog alerts to the receiver")
    p.add_argument("scenario", choices=SCENARIOS)
    p.add_argument("--flush", action="store_true", help="summarize immediately after sending")
    p.add_argument("--url", default=URL)
    args = p.parse_args()

    payloads = SCENARIOS[args.scenario]()
    headers = {"X-Webhook-Secret": config.DD_WEBHOOK_SECRET}
    for p_ in payloads:
        r = requests.post(f"{args.url}/alerts", json=p_, headers=headers, timeout=5)
        r.raise_for_status()
        time.sleep(0.02)
    print(f"sent {len(payloads)} alerts ({args.scenario})")
    if args.flush:
        print(requests.post(f"{args.url}/flush", timeout=60).json())
