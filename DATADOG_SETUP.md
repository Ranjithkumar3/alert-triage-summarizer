# Real Datadog setup (trial account)

One multi-alert monitor + one webhook is enough. A single monitor grouped by `service`
fires one alert per bad service, which gives you a realistic alert storm.

## 0. Account
- Sign up for the 14-day trial and note your **site** (datadoghq.com, datadoghq.eu, us3/us5/ap1...).
  It's in the browser URL.
- Organization Settings -> API Keys -> New Key. Save it as DD_API_KEY.

## 1. Public URL for your receiver
    uvicorn main:app --port 8000
    ngrok http 8000          # or: cloudflared tunnel --url http://localhost:8000
Your webhook URL is https://<tunnel-host>/alerts

## 2. Webhook integration
Integrations -> search "Webhooks" -> Install -> Configuration -> New Webhook
- Name: alert-triage
- URL: https://<tunnel-host>/alerts
- Payload (leave "Encode as form" UNCHECKED):

    {
      "id": "$ID",
      "title": "$EVENT_TITLE",
      "transition": "$ALERT_TRANSITION",
      "priority": "$ALERT_PRIORITY",
      "scope": "$ALERT_SCOPE",
      "tags": "$TAGS",
      "link": "$LINK",
      "body": "$TEXT_ONLY_MSG",
      "last_updated": "$LAST_UPDATED"
    }

- Custom Headers: {"X-Webhook-Secret": "<same value as DD_WEBHOOK_SECRET in .env>"}

## 3. Create test data (so the metric exists before the monitor)
    cd chaos-service
    export DD_METRICS_ENABLED=true DD_API_KEY=... DD_URI=https://api.datadoghq.com
    mvn spring-boot:run
    # metric poc.error_rate appears in Datadog (Metrics Summary) after ~1-2 minutes

## 4. Monitor
Monitors -> New Monitor -> Metric
- Metric query: avg(last_5m):avg:poc.error_rate{env:prod} by {service} > 10
  (alert threshold 10, optional warning 5)
- Multi alert: group by service (set by the "by {service}" above)
- Priority: set to P1 (or P2). It's in "Configure notifications".
- Notification message:
    Error rate is high on {{service.name}}. @webhook-alert-triage
- Enable "Notify on recovery" (default).  Save.

## 5. Run the demo
    curl -X POST localhost:8081/chaos/storm       # services go bad -> monitor fires per service
    # wait for alerts (1-3 min), then a summary posts to Teams after WINDOW_SECONDS
    curl -X POST localhost:8081/chaos/recover     # recovery events flow in

## Troubleshooting
- Nothing arrives: Monitors -> your monitor -> Status tab shows evaluation state. Check ngrok's
  request inspector (http://127.0.0.1:4040) to see whether Datadog reached you.
- 401s: header secret mismatch.
- Wrong service/severity: print the raw body in main.py's /alerts and adjust normalize.py.
- Datadog's monitor editor has "Test Notifications" to send sample Triggered/Recovered events
  to the webhook without waiting for metrics.
