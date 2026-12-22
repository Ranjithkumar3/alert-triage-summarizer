import hmac
import os
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request

import config
from normalize import normalize_datadog
from grouping import group_alerts
from summarizer import summarize, _heuristic
from teams import build_card, post_card

buffer: list[dict] = []
lock = threading.Lock()
first_at: float | None = None  # arrival of the oldest buffered alert
last_at: float | None = None   # arrival of the newest buffered alert


def _process(batch: list[dict]) -> dict:
    """Group, summarize and post one batch of alerts."""
    if not batch:
        return {"flushed": 0}
    groups = group_alerts(batch, config.MAX_GROUPS)
    try:
        summary = summarize(groups)
    except Exception as e:  # LLM down: still deliver something useful
        print(f"[llm] failed ({e}); falling back to heuristic")
        summary = _heuristic(groups)
    post_card(build_card(summary, groups, len(batch)))
    return {"flushed": len(batch), "groups": len(groups)}


def _safe_process(batch: list[dict]) -> None:
    try:
        _process(batch)
    except Exception as e:
        print(f"[flush] error: {e}")


def _take() -> list[dict]:
    """Swap the buffer out. Caller must hold the lock."""
    global first_at, last_at
    batch = list(buffer)
    buffer.clear()
    first_at = last_at = None
    return batch


def flush_now() -> dict:
    with lock:
        batch = _take()
    return _process(batch)


def _due(now: float) -> bool:
    """Caller holds the lock. True once the quiet period has passed with no new alert,
    or the oldest buffered alert has waited the maximum time."""
    if not buffer:
        return False
    return (now - last_at >= config.WINDOW_SECONDS
            or now - first_at >= config.MAX_WAIT_SECONDS)


def tick() -> dict | None:
    with lock:
        if not _due(time.time()):
            return None
        batch = _take()
    return _process(batch)


def _loop():
    while True:
        time.sleep(config.TICK_SECONDS)
        try:
            tick()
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
    print(f"[startup] quiet={config.WINDOW_SECONDS}s max_wait={config.MAX_WAIT_SECONDS}s "
          f"summarizer={mode} teams={'LIVE' if config.TEAMS_WEBHOOK_URL else 'DRY RUN'}")
    yield


app = FastAPI(lifespan=lifespan)


@app.post("/alerts")
async def receive(req: Request):
    global first_at, last_at
    if not hmac.compare_digest(req.headers.get("x-webhook-secret", ""),
                               config.DD_WEBHOOK_SECRET):
        raise HTTPException(status_code=401, detail="bad secret")
    alert = normalize_datadog(await req.json())
    now = time.time()
    stale: list[dict] = []
    with lock:
        if _due(now):  # leftovers the timer never flushed (e.g. the host was asleep)
            stale = _take()
        buffer.append(alert)
        if first_at is None:
            first_at = now
        last_at = now
        n = len(buffer)
    if stale:
        threading.Thread(target=_safe_process, args=(stale,), daemon=True).start()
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
