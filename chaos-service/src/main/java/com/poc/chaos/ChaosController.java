package com.poc.chaos;

import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.Map;

@RestController
public class ChaosController {

    private final ChaosState state;
    private final AlertSimulator simulator;

    public ChaosController(ChaosState state, AlertSimulator simulator) {
        this.state = state;
        this.simulator = simulator;
    }

    // ---- Datadog mode: change what the metrics say --------------------------

    @GetMapping("/chaos")
    public Map<String, Double> current() {
        return state.snapshot();
    }

    /** Several services go bad at once (checkout-api, payments-service, orders-db, order-worker). */
    @PostMapping("/chaos/storm")
    public Map<String, Double> storm() {
        state.storm();
        return state.snapshot();
    }

    /** Everything healthy again; the monitor should recover. */
    @PostMapping("/chaos/recover")
    public Map<String, Double> recover() {
        state.recover();
        return state.snapshot();
    }

    /** Set one service, e.g. POST /chaos/checkout-api?errorRate=40 */
    @PostMapping("/chaos/{service}")
    public ResponseEntity<?> setOne(@PathVariable String service, @RequestParam double errorRate) {
        if (!state.set(service, errorRate)) {
            return ResponseEntity.badRequest().body(Map.of("error", "unknown service: " + service));
        }
        return ResponseEntity.ok(state.snapshot());
    }

    // ---- Offline mode: skip Datadog, post alerts to the receiver ------------

    /** POST /simulate/storm?flush=true  (scenarios: single, storm, recovery) */
    @PostMapping("/simulate/{scenario}")
    public ResponseEntity<?> simulate(@PathVariable String scenario,
                                      @RequestParam(defaultValue = "false") boolean flush) {
        try {
            int sent = simulator.run(scenario, flush);
            return ResponseEntity.ok(Map.of("scenario", scenario, "sent", sent, "flushed", flush));
        } catch (IllegalArgumentException e) {
            return ResponseEntity.badRequest().body(Map.of("error", e.getMessage()));
        } catch (Exception e) {
            return ResponseEntity.status(502)
                    .body(Map.of("error", "could not reach receiver: " + e.getMessage()));
        }
    }
}
