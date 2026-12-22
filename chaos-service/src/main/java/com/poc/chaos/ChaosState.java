package com.poc.chaos;

import io.micrometer.core.instrument.Gauge;
import io.micrometer.core.instrument.MeterRegistry;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Holds a simulated error rate (percent) per "service" and exposes each as a
 * poc.error_rate gauge tagged service:<name>. Micrometer ships these to Datadog.
 */
@Component
public class ChaosState {

    /** Values used by the "storm" preset. Anything not listed stays healthy. */
    public static final Map<String, Double> STORM = Map.of(
            "checkout-api", 40.0,
            "payments-service", 25.0,
            "orders-db", 90.0,
            "order-worker", 15.0);

    public static final double HEALTHY = 1.0;

    private final Map<String, Double> errorRates = new ConcurrentHashMap<>();
    private final List<String> services;

    public ChaosState(MeterRegistry registry,
                      @Value("#{'${poc.services}'.split(',')}") List<String> services) {
        this.services = services.stream().map(String::trim).toList();
        for (String svc : this.services) {
            errorRates.put(svc, HEALTHY);
            Gauge.builder("poc.error_rate", this, s -> s.get(svc))
                    .description("Simulated error rate (percent)")
                    .tag("service", svc)
                    .tag("team", "platform")
                    .register(registry);
        }
    }

    public double get(String service) {
        return errorRates.getOrDefault(service, HEALTHY);
    }

    public boolean set(String service, double value) {
        if (!services.contains(service)) return false;
        errorRates.put(service, value);
        return true;
    }

    public void storm() {
        services.forEach(s -> errorRates.put(s, STORM.getOrDefault(s, HEALTHY)));
    }

    public void recover() {
        services.forEach(s -> errorRates.put(s, HEALTHY));
    }

    public Map<String, Double> snapshot() {
        return new TreeMap<>(errorRates);
    }
}
