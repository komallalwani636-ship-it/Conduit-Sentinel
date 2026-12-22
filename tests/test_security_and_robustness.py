"""Security and robustness tests: CORS, rate limiting, bad input, /simulate config, dual-gauge QC, zero-key offline mode."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from src.api import main as api_main
from src.api.schemas import AssistantRequest
from src.processing.qc import BronzeRecord, QCModule

client = TestClient(api_main.app)


def test_cors_restricts_to_allowed_origin(monkeypatch):
    monkeypatch.setenv("FRONTEND_ORIGIN", "https://sentinel-demo.example.com")
    ok_res = client.get("/health", headers={"Origin": "https://sentinel-demo.example.com"})
    assert ok_res.status_code == 200
    assert ok_res.headers.get("access-control-allow-origin") == "https://sentinel-demo.example.com"
    assert ok_res.headers.get("access-control-allow-credentials") == "true"

    bad_res = client.get("/health", headers={"Origin": "https://evil.example.org"})
    assert bad_res.status_code == 403
    assert bad_res.json()["error"] == "cors_denied"
    assert bad_res.headers.get("access-control-allow-origin") != "*"

    opt_bad = client.options("/health", headers={"Origin": "https://evil.example.org"})
    assert opt_bad.status_code == 403


def test_cors_never_allows_wildcard_with_credentials(monkeypatch):
    monkeypatch.setenv("FRONTEND_ORIGIN", "*")
    res = client.get("/health", headers={"Origin": "https://any.example.org"})
    assert res.status_code == 403
    assert res.headers.get("access-control-allow-origin") != "*"


def test_rate_limiting_returns_429_with_retry_after(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_LOCAL", "3")
    api_main._hits.clear()
    try:
        for _ in range(3):
            assert client.get("/health").status_code == 200
        blocked = client.get("/health")
        assert blocked.status_code == 429
        assert blocked.json()["error"] == "rate_limited"
        assert int(blocked.headers.get("Retry-After", "0")) >= 1
    finally:
        api_main._hits.clear()


def test_assistant_rejects_client_api_key_field():
    assert "api_key" not in AssistantRequest.model_fields


def test_assistant_bad_inputs():
    empty_res = client.post("/assistant", json={"question": ""})
    assert empty_res.status_code == 422

    ws_res = client.post("/assistant", json={"question": "    "})
    assert ws_res.status_code == 422

    long_res = client.post("/assistant", json={"question": "rain " * 300})
    assert long_res.status_code == 422


def test_simulate_uses_external_scenarios_and_labels_simulated():
    list_res = client.get("/simulate/scenarios")
    assert list_res.status_code == 200
    body = list_res.json()
    assert body["simulated"] is True
    for name in ("normal", "storm", "heatwave", "drought", "sensor_fault"):
        assert name in body["scenarios"]

    storm = client.post("/simulate", json={"scenario": "storm"})
    assert storm.status_code == 200
    s_body = storm.json()
    assert s_body["simulated"] is True
    assert s_body["data_source"] == "simulation"
    assert s_body["scenario"] == "storm"
    assert s_body["p_rain_3h"] > 0.70
    assert any(a["type"] == "rain_risk" and a["severity"] == "warning" for a in s_body["advisories"])

    unknown = client.post("/simulate", json={"scenario": "volcano"})
    assert unknown.status_code == 200
    assert unknown.json()["simulated"] is True
    assert unknown.json()["scenario"] == "normal"

    out_of_range = client.post("/simulate", json={"scenario": "normal", "temp_c": 99.0})
    assert out_of_range.status_code == 200
    assert out_of_range.json()["qc_flags"]["temp_sht_c"] == "RANGE_FAIL"


def test_dual_gauge_qc_logic():
    qc = QCModule()
    ts = datetime(2026, 12, 20, 6, 0, tzinfo=timezone.utc)

    ok_rec = BronzeRecord(timestamp_utc=ts, rain_gauge_1_mm=5.0, rain_gauge_2_mm=6.5, temp_sht_c=22.0)
    silver_ok = qc.process(ok_rec)
    assert silver_ok.qc_flags_per_sensor["rain_gauge_1_mm"] == "OK"
    assert silver_ok.qc_flags_per_sensor["rain_gauge_2_mm"] == "OK"

    bad_rec = BronzeRecord(timestamp_utc=ts, rain_gauge_1_mm=12.5, rain_gauge_2_mm=0.0, temp_sht_c=22.0)
    silver_bad = qc.process(bad_rec)
    assert silver_bad.qc_flags_per_sensor["rain_gauge_1_mm"] == "CROSS_FAIL"
    assert silver_bad.qc_flags_per_sensor["rain_gauge_2_mm"] == "CROSS_FAIL"

    sim_fault = client.post("/simulate", json={"scenario": "sensor_fault"})
    assert sim_fault.status_code == 200
    assert sim_fault.json()["qc_flags"]["rain_gauge_1_mm"] == "CROSS_FAIL"
    assert sim_fault.json()["qc_flags"]["rain_gauge_2_mm"] == "CROSS_FAIL"


def test_zero_key_offline_and_demo_mode(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    res = client.post(
        "/assistant",
        json={"question": "Should I irrigate my maize today?"},
        headers={"X-Demo-Mode": "1"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["response_type"] == "agent"
    assert body["grounded"] is True
    assert len(body["evidence"]) >= 3


def test_assistant_explains_active_storm_simulation():
    sim = client.post("/simulate", json={"scenario": "storm"}).json()
    res = client.post(
        "/assistant",
        json={
            "question": "Je, inafaa kupulizia dawa za mimea leo?",
            "simulation_context": {
                "simulated": True,
                "scenario": sim["scenario"],
                "observations": {
                    "timestamp_utc": sim["timestamp_utc"],
                    "data_source": "simulation",
                    "sensors": sim["sensors"],
                },
                "rain_risk": {"p_rain_3h": sim["p_rain_3h"], "p_rain_24h": sim["p_rain_24h"]},
                "irrigation": {
                    "et0_today_mm": sim["et0_today_mm"],
                    "water_balance_mm": sim["water_balance_mm"],
                    "irrigation_required": sim["irrigation_required"],
                    "irrigation_action": sim["irrigation_action"],
                },
                "advisories": sim["advisories"],
            },
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["response_type"] == "agent"
    assert "89%" in body["answer"]
    assert "SITISHA" in body["answer"]
    assert any(ev.get("data_source") == "simulation" for ev in body["evidence"])


def test_risk_rain_demo_mode_serves_deterministic_persistence_baseline():
    res = client.get("/risk/rain")
    assert res.status_code == 200
    body = res.json()
    if not api_main.store.using_real_gold:
        assert api_main.store.rain_model.trained is False
        assert body["model_label"] == "demo mode: persistence baseline"
