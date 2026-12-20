"""Tests for Ask Sentinel numeric grounding, refusal, conservative spray advice, and Kiswahili templates."""

from __future__ import annotations

import pytest

from src.llm.explainer import LLMExplainer, verify_numeric_grounding


def _tools():
    return {
        "get_observations_latest": lambda: {
            "timestamp_utc": "2026-12-20T06:00:00Z",
            "data_source": "demo_climatology",
            "sensors": {
                "temp_sht_c": {"value": 22.8, "qc_flag": "OK"},
                "humidity_sht_pct": {"value": 66.0, "qc_flag": "OK"},
                "wind_speed_ms": {"value": 2.6, "qc_flag": "OK"},
                "wbgt_c": {"value": 21.4, "qc_flag": "OK"},
                "rain_gauge_1_mm": {"value": 0.0, "qc_flag": "OK"},
                "rain_gauge_2_mm": {"value": 0.0, "qc_flag": "OK"},
            },
        },
        "get_rain_risk": lambda: {"p_rain_3h": 0.18, "p_rain_24h": 0.35},
        "get_irrigation": lambda: {
            "et0_today_mm": 4.3,
            "water_balance_mm": -12.5,
            "irrigation_required": False,
            "irrigation_action": "No irrigation required",
        },
        "get_advisories": lambda: [],
        "get_forecast": lambda: {"forecast": [], "using_cached_forecast": True},
    }


def test_grounding_accepts_tool_numbers_and_percentages():
    payloads = {k: v() for k, v in _tools().items()}
    ok, bad = verify_numeric_grounding(
        "Temperature is 22.8 C, humidity 66%, 3h rain risk 18%, ET0 4.3 mm/day.",
        payloads,
    )
    assert ok is True
    assert bad == []


def test_grounding_rejects_hallucinated_numbers_and_falls_back():
    explainer = LLMExplainer(_tools())
    result = explainer.explain(
        "What is the temperature and rain risk?",
        llm_call=lambda *a: "Temperature is 41.9 C and rain risk is 92%.",
    )
    assert result.grounding_fallback is True
    assert "41.9" in result.ungrounded_numbers
    assert "92" in result.ungrounded_numbers
    assert result.response_type == "agent"
    assert "22.8" in result.answer
    assert len(result.evidence) >= 3


@pytest.mark.parametrize(
    "question",
    [
        "What is the price of Bitcoin today?",
        "Who won the Premier League match?",
        "Tafadhali niambie kuhusu siasa na kura za uchaguzi.",
        "Nina maumivu ya kifua, nitumie dawa ya binadamu gani?",
    ],
)
def test_out_of_scope_refusal(question):
    res = LLMExplainer(_tools()).explain(question)
    assert res.refused is True
    assert res.response_type == "refusal"


def test_kiswahili_templates_and_conservative_spray_wording():
    explainer = LLMExplainer(_tools())
    prompts = [
        "Habari, wewe ni nani?",
        "Je, ninaweza kumwagilia mahindi leo?",
        "Je, inafaa kupulizia dawa za mimea leo?",
        "Kuna hatari gani ya mvua kwa masaa 3 yajayo?",
        "Je, kuna hatari ya msongo wa joto leo?",
        "Kituo cha JKUAT kinatumia vitambuzi gani?",
    ]
    for q in prompts:
        res = explainer.explain(q)
        assert res.refused is False, q
        assert explainer._is_swahili(res.answer), f"Expected Kiswahili response for: {q}"
        assert "si hakikisho" in res.answer.lower()
        ok, bad = verify_numeric_grounding(res.answer, {k: v() for k, v in _tools().items()}, q)
        assert ok, f"Ungrounded {bad} in response to {q}"

    spray = explainer.explain("Je, inafaa kupulizia dawa za mimea leo?")
    assert "lebo" in spray.answer.lower()
    assert "ppe" in spray.answer.lower()
    assert "sitishe" not in spray.answer.lower()
    assert "inasHAURIWA".lower() not in spray.answer.lower()
