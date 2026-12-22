import hmac
import os
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request

import config
from normalize import normalize_datadog
from grouping import group_alerts
from summarizer import summarize
from teams import build_card, post_card

buffer: list[dict] = []
lock = threading.Lock()
first_at: float | None = None  # when the oldest buffered alert arrived


def flush_now() -> dict:
    global first_at
    with lock:
        batch = list(buffer)
        buffer.clear()
        first_at = None
    if not batch:
        return {"flushed": 0}
    groups = group_alerts(batch, config.MAX_GROUPS)
    try:
        summary = summarize(groups)
    except Exception as e:  # LLM down: still deliver something useful
        print(f"[llm] failed ({e}); falling back to heuristic")
        config.MOCK_LLM, prev = True, config.MOCK_LLM
        try:
            summary = summarize(groups)
        finally:
            config.MOCK_LLM = prev
    post_card(build_card(summary, groups, len(batch)))
    return {"flushed": len(batch), "groups": len(groups)}


def _loop():
    while True:
        time.sleep(config.WINDOW_SECONDS)
        try:
            flush_now()
        except Exception as e:
            print(f"[flush] error: {e}")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if config.DD_WEBHOOK_SECRET == "change-me":
        if os.getenv("RENDER"):  # hosted: refuse to run with the default secret
            raise RuntimeError("Set DD_WEBHOOK_SECRET to a long random value")
        print("[startup] WARNING: using default DD_WEBHOOK_SECRET")
    if config.TEAMS_WEBHOOK_URL and not config.TEAMS_WEBHOOK_URL.startswith("https://"):
        print("[startup] WARNING: TEAMS_WEBHOOK_URL does not start with https://")
    threading.Thread(target=_loop, daemon=True).start()
    mode = "heuristic (mock)" if config.MOCK_LLM else config.ANTHROPIC_MODEL
    print(f"[startup] window={config.WINDOW_SECONDS}s summarizer={mode} "
          f"teams={'LIVE' if config.TEAMS_WEBHOOK_URL else 'DRY RUN'}")
    yield


app = FastAPI(lifespan=lifespan)


@app.post("/alerts")
async def receive(req: Request):
    if not hmac.compare_digest(req.headers.get("x-webhook-secret", ""),
                               config.DD_WEBHOOK_SECRET):
        raise HTTPException(status_code=401, detail="bad secret")
    global first_at
    alert = normalize_datadog(await req.json())
    with lock:
        buffer.append(alert)
        if first_at is None:
            first_at = time.time()
        overdue = time.time() - first_at >= config.WINDOW_SECONDS
        n = len(buffer)
    if overdue:  # window already elapsed (e.g. timer thread was frozen): flush in background
        threading.Thread(target=flush_now, daemon=True).start()
    return {"ok": True, "buffered": n}


@app.post("/flush")
def flush(req: Request):
    """Demo helper: summarize and post whatever is buffered right now."""
    if not hmac.compare_digest(req.headers.get("x-webhook-secret", ""),
                               config.DD_WEBHOOK_SECRET):
        raise HTTPException(status_code=401, detail="bad secret")
    return flush_now()


@app.get("/health")
def health():
    return {"ok": True, "buffered": len(buffer)}
