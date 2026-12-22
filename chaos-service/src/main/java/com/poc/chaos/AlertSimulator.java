package com.poc.chaos;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ThreadLocalRandom;

/**
 * Offline mode: posts Datadog-webhook-shaped alerts straight to the receiver,
 * so the pipeline can be exercised without a Datadog account.
 */
@Service
public class AlertSimulator {

    private final RestClient client;
    private final String secret;

    public AlertSimulator(@Value("${poc.receiver-base-url}") String baseUrl,
                          @Value("${poc.webhook-secret}") String secret) {
        this.client = RestClient.builder().baseUrl(baseUrl).build();
        this.secret = secret;
    }

    public int run(String scenario, boolean flush) {
        List<Map<String, String>> alerts = switch (scenario) {
            case "single" -> single();
            case "storm" -> storm();
            case "recovery" -> recovery();
            default -> throw new IllegalArgumentException("unknown scenario: " + scenario);
        };
        for (Map<String, String> a : alerts) {
            client.post().uri("/alerts")
                    .header("X-Webhook-Secret", secret)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(a).retrieve().toBodilessEntity();
        }
        if (flush) {
            client.post().uri("/flush").header("X-Webhook-Secret", secret).retrieve().toBodilessEntity();
        }
        return alerts.size();
    }

    // ---- scenarios -------------------------------------------------------

    private List<Map<String, String>> single() {
        return List.of(alert("High p95 latency on checkout-api", "checkout-api", "P3",
                "p95 latency above 800ms for 10 minutes.", "Triggered", ""));
    }

    private List<Map<String, String>> storm() {
        List<Map<String, String>> a = new ArrayList<>();
        for (int i = 1; i <= 3; i++)
            a.add(alert("Postgres connection pool exhausted", "orders-db", "P1",
                    "Active connections at 100% of max_connections (500) for 5 minutes.",
                    "Triggered", ",host:orders-db-" + i));
        for (int i = 1; i <= 8; i++)
            a.add(alert("High error rate on checkout-api", "checkout-api", "P1",
                    "5xx rate 38% over 5 minutes. Errors mention 'timeout acquiring connection'.",
                    "Triggered", ",pod:checkout-" + i));
        for (int i = 1; i <= 5; i++)
            a.add(alert("Elevated latency on payments-service", "payments-service", "P2",
                    "p99 latency 6.2s, upstream calls to orders-db timing out.",
                    "Triggered", ",pod:pay-" + i));
        for (int i = 1; i <= 4; i++)
            a.add(alert("Queue depth growing on order-events", "order-worker", "P2",
                    "Consumer lag above 50k messages and rising.", "Triggered", ""));
        for (int i = 1; i <= 2; i++)
            a.add(alert("Disk usage above 80%", "log-archiver", "P4",
                    "/var/log at 83%.", "Triggered", ",host:arch-" + i));
        a.add(alert("Certificate expires in 14 days", "cdn-edge", "P5",
                "TLS certificate for static.example.com expires soon.", "Triggered", ""));
        java.util.Collections.shuffle(a);
        return a;
    }

    private List<Map<String, String>> recovery() {
        List<Map<String, String>> a = storm();
        for (int i = 1; i <= 5; i++)
            a.add(alert("High error rate on checkout-api", "checkout-api", "P1",
                    "Error rate back below threshold.", "Recovered", ",pod:checkout-" + i));
        for (int i = 1; i <= 3; i++)
            a.add(alert("Elevated latency on payments-service", "payments-service", "P2",
                    "Latency recovered.", "Recovered", ",pod:pay-" + i));
        return a;
    }

    private Map<String, String> alert(String title, String service, String priority,
                                      String body, String transition, String extraTags) {
        Map<String, String> m = new LinkedHashMap<>();
        m.put("id", UUID.randomUUID().toString().substring(0, 8));
        m.put("title", "[" + transition + "] " + title);
        m.put("transition", transition);
        m.put("priority", priority);
        m.put("scope", "service:" + service + ",env:prod");
        m.put("tags", "service:" + service + ",env:prod,team:platform" + extraTags);
        m.put("link", "https://app.datadoghq.example/monitors/"
                + ThreadLocalRandom.current().nextInt(1000, 9999));
        m.put("body", body);
        m.put("last_updated", String.valueOf(System.currentTimeMillis() / 1000));
        return m;
    }
}
