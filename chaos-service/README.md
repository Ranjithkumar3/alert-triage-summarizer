# chaos-service (Spring Boot mock)

A stand-in for your monitored microservice. Requires Java 17+ and Maven.

    mvn spring-boot:run            # listens on :8081

## Offline mode (no Datadog)
Start the Python receiver first (port 8000), then:

    curl -X POST "localhost:8081/simulate/storm?flush=true"
    curl -X POST "localhost:8081/simulate/recovery?flush=true"
    curl -X POST "localhost:8081/simulate/single?flush=true"

## Datadog mode
Publishes the `poc.error_rate` gauge (tags: service, env, team) to Datadog every 15s via
Micrometer. No agent needed.

    export DD_METRICS_ENABLED=true
    export DD_API_KEY=<your key>
    export DD_URI=https://api.datadoghq.com     # match your site, e.g. https://api.datadoghq.eu
    mvn spring-boot:run

Control it:

    curl localhost:8081/chaos                       # current values
    curl -X POST localhost:8081/chaos/storm         # 4 services go bad
    curl -X POST localhost:8081/chaos/recover       # all healthy
    curl -X POST "localhost:8081/chaos/checkout-api?errorRate=40"

Datadog will also receive the standard JVM/HTTP metrics Spring publishes. That's expected.
