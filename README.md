# Alert Triage Summarizer (POC, fully mocked)

Mock Datadog alerts -> receiver -> buffer -> group/dedupe -> LLM summary -> Microsoft Teams card.

No Datadog account needed. A fake Datadog (`mock/datadog_mock.py`) sends payloads shaped like
a Datadog webhook. Teams is real if you set `TEAMS_WEBHOOK_URL`; otherwise the card JSON is printed.

## Run

    pip install -r requirements.txt
    cp .env.example .env        # fill in TEAMS_WEBHOOK_URL (and ANTHROPIC_API_KEY if you want the LLM)
    uvicorn main:app --port 8000

In a second terminal:

    python -m mock.datadog_mock storm --flush      # alert storm with a shared root cause
    python -m mock.datadog_mock recovery --flush   # storm plus recoveries
    python -m mock.datadog_mock noisy --flush      # repetitive low-severity noise
    python -m mock.datadog_mock single --flush     # one alert

`--flush` summarizes immediately. Without it, the summary posts when the window
(`WINDOW_SECONDS`, default 20s) expires.

## Modes

| Setting | Behavior |
|---|---|
| `TEAMS_WEBHOOK_URL` empty | Dry run: prints the card JSON |
| `ANTHROPIC_API_KEY` empty or `MOCK_LLM=1` | Heuristic summarizer (no LLM, no root-cause inference) |
| Both set | Real LLM summary posted to Teams |

The heuristic summarizer exists so the pipeline runs without a key. The `storm` scenario is
designed so a real LLM should link orders-db, checkout-api, payments-service and order-worker
to one cause and mark log-archiver and cdn-edge as unrelated. That's the behavior to evaluate.

## Design notes

- Code does the counting and grouping; the LLM only orders groups and explains them, so counts
  can't be hallucinated.
- The LLM returns a structured tool call (no JSON parsing), referencing groups by id.
- If the LLM call fails, it falls back to the heuristic summary so a card still posts.
- Recovery events fold into their group ("x8, 5 recovered").
- `X-Webhook-Secret` header is checked on `/alerts`.

## Swapping in real Datadog later

Only `normalize.py` should need to change. Create a Datadog webhook whose payload template
emits the fields the mock sends (id, title, transition, priority, tags, link, body),
point it at your public receiver URL, and compare real payloads against the mock.

## Not in scope (ideas)

P1 bypass of the window, persistence across restarts (Redis/SQLite), Teams action buttons,
an eval script that scores LLM summaries against known-good answers.

## Using real Datadog

See DATADOG_SETUP.md. `mock/dd_emit.py` pushes a custom metric to real Datadog so a multi-alert
monitor fires per service. `mock/datadog_mock.py` remains useful for offline testing.

## Spring Boot mock service

`chaos-service/` is the Spring Boot stand-in for a monitored microservice. It can post
Datadog-shaped alerts to the receiver (offline) or publish real metrics to Datadog.
See chaos-service/README.md. `mock/dd_emit.py` and `mock/datadog_mock.py` are optional alternatives.
