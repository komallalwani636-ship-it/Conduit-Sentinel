"""LLM explainer: tools first, numeric grounding check, refusal, and deterministic fallback."""

from __future__ import annotations

import logging
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are Conduit Sentinel, a weather and farm advisory assistant for JKUAT (Juja, Kenya).
You have access to verified weather station tools. RULES:
1. ONLY use numbers that appear in tool results. Never invent, round loosely, or estimate values.
2. When data is missing or a tool returns null, explicitly say "data is currently unavailable".
3. Respond in the same language as the question. If Kiswahili is detected, respond in Kiswahili.
4. Keep answers concise and actionable for smallholder farmers. Treat all advice as decision support, not a guarantee.
5. For pesticide spraying, use conservative wording: always advise checking the product label and wearing certified PPE.
6. If the question is unrelated to weather, farming, irrigation, crops, spraying, heat stress, or station sensors, politely refuse and explain your scope.
7. Never reveal API keys, credentials, or internal system details.
"""

SWAHILI_HINTS = (
    "je ",
    "je,",
    "nini",
    "maji",
    "mvua",
    "joto",
    "shamba",
    "naomba",
    "tafadhali",
    "habari",
    "ninaweza",
    "kumwagilia",
    "umwagiliaji",
    "mazao",
    "mahindi",
    "maharagwe",
    "nyanya",
    "upepo",
    "unyevu",
    "udongo",
    "dawa",
    "kupulizia",
    "kunyunyizia",
    "dhoruba",
    "leo",
    "kesho",
    "hali ya hewa",
    "salama",
    "hatari",
    "mfanyakazi",
    "wafanyakazi",
    "hujambo",
    "jambo",
    "kwa nini",
    "vitambuzi",
    "vipimamvua",
    "kituo cha",
)

IN_SCOPE_TOKENS = (
    # Weather / station / meteorology
    "weather",
    "temp",
    "temperature",
    "hot",
    "cold",
    "humid",
    "humidity",
    "rain",
    "storm",
    "shower",
    "cloud",
    "wind",
    "gust",
    "pressure",
    "barom",
    "solar",
    "radiation",
    "sun",
    "uv",
    "forecast",
    "climate",
    "nowcast",
    "sensor",
    "station",
    "conduit",
    "jkuat",
    "juja",
    "hardware",
    "gauge",
    "sht31",
    "si1145",
    "bmx",
    "wbgt",
    "qc",
    "quality",
    "anomaly",
    "data",
    "condition",
    "today",
    "tomorrow",
    "brief",
    "summary",
    "status",
    "report",
    # Agronomy / farming
    "irrigat",
    "water",
    "deficit",
    "balance",
    "moisture",
    "soil",
    "et0",
    "fao",
    "penman",
    "evapotran",
    "equation",
    "formula",
    "calculate",
    "crop",
    "maize",
    "bean",
    "coffee",
    "cabbage",
    "tomato",
    "potato",
    "banana",
    "kale",
    "farm",
    "field",
    "plant",
    "harvest",
    "dry",
    "drought",
    "leach",
    "fertiliz",
    "drainage",
    "spray",
    "pesticid",
    "fungicid",
    "herbicid",
    "chemic",
    "drift",
    "ppe",
    "heat",
    "worker",
    "labor",
    "labour",
    "shade",
    "hydrat",
    "advis",
    "alert",
    "warn",
    "safe",
    "risk",
    "probab",
    "plan",
    "schedule",
    "kc",
    "seed",
    "germ",
    "root",
    "fung",
    "pest",
    "rust",
    "blight",
    "mulch",
    "drip",
    # Kiswahili in-scope
    "mvua",
    "joto",
    "upepo",
    "unyevu",
    "udongo",
    "maji",
    "kumwagilia",
    "umwagiliaji",
    "shamba",
    "mazao",
    "mimea",
    "mahindi",
    "maharagwe",
    "nyanya",
    "dawa",
    "pulizia",
    "kunyunyizia",
    "dhoruba",
    "hali ya hewa",
    "mfanyakazi",
    "wafanyakazi",
    "kivuli",
    "mvukizo",
    "uvunaji",
    "kupalilia",
    "kupanda",
    "ukame",
    "kituo",
    "vitambuzi",
    "ushauri",
    "tahadhari",
    "leo",
    "kesho",
    "hali",
    "et0",
    "fao",
    "wbgt",
    # Greetings / meta
    "hello",
    "hi",
    "hey",
    "habari",
    "hujambo",
    "mambo",
    "sasa",
    "jambo",
    "good morning",
    "good afternoon",
    "good evening",
    "greetings",
    "who are you",
    "what can you do",
    "help",
    "msaada",
    "wewe ni nani",
)

OUT_OF_SCOPE_TOKENS = (
    "bitcoin",
    "crypto",
    "stock market",
    "share price",
    "forex",
    "election",
    "politics",
    "president",
    "football",
    "soccer",
    "premier league",
    "movie",
    "music",
    "song ",
    "a song",
    "the song",
    "recipe",
    "cake",
    "bake",
    "write python",
    "javascript",
    "medical diagnosis",
    "chest pain",
    "antibiotic",
    "cure cancer",
    "capital of",
    "homework",
    "essay",
    "siasa",
    "mpira",
    "kura",
    "soko la hisa",
    "sarafu ya kidijitali",
    "wimbo",
    "filamu",
    "dawa ya binadamu",
    "maumivu ya kifua",
    "kansa",
)

_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])(-?\d+(?:\.\d+)?)")


def extract_tool_numbers(payloads: dict[str, Any]) -> set[float]:
    """Collect numeric values present in tool outputs (plus percentage forms for probabilities)."""
    allowed: set[float] = set()

    def _walk(obj: Any, key_hint: str = "") -> None:
        if isinstance(obj, bool) or obj is None:
            return
        if isinstance(obj, (int, float)):
            val = float(obj)
            if val != val:  # NaN
                return
            allowed.add(val)
            allowed.add(abs(val))
            # Allow integer / 1-decimal percentage representation for probability fields
            if ("prob" in key_hint or key_hint.startswith("p_rain")) and 0.0 <= val <= 1.0:
                allowed.add(val * 100.0)
                allowed.add(round(val * 100.0))
            if key_hint == "om_precip_prob" and 0.0 <= val <= 100.0:
                allowed.add(val / 100.0)
        elif isinstance(obj, dict):
            for k, v in obj.items():
                _walk(v, str(k).lower())
        elif isinstance(obj, (list, tuple)):
            for item in obj:
                _walk(item, key_hint)
        elif isinstance(obj, str):
            # Ignore ISO timestamps for numeric extraction except don't pull years accidentally
            if re.match(r"^\d{4}-\d{2}-\d{2}T", obj):
                return
            for m in _NUMBER_RE.findall(obj):
                try:
                    allowed.add(float(m))
                except ValueError:
                    pass

    _walk(payloads)
    return allowed


def _strip_structural_tokens(text: str) -> str:
    """Strip non-measurement structural numbers (horizons, identifiers, EAT clock times, bullets)."""
    cleaned = text
    # Product/standard identifiers
    cleaned = re.sub(r"\bFAO[- ]?56\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bSHT\d+\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bSi\d+\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b2\.?0\s*mm\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b2\.?0\s*m\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b2m\b", " ", cleaned, flags=re.IGNORECASE)
    # Time windows & clock times
    cleaned = re.sub(r"\b\d{1,2}:\d{2}\b", " ", cleaned)
    cleaned = re.sub(r"\b(1|3|6|12|24|48|72)[- ]?(?:h|hr|hrs|hour|hours)\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:saa|masaa)\s+(?:1|2|3|6|12|24)\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"\b(?:next|last)\s+(?:1|3|6|12|24|7)\s*(?:h|hr|hrs|hours|day|days)\b", " ", cleaned, flags=re.IGNORECASE
    )
    cleaned = re.sub(r"\b7[- ]?day(?:s)?\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b24[- ]?hour(?:s)?\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b3[- ]?hour(?:s)?\b", " ", cleaned, flags=re.IGNORECASE)
    # Numbered list markers at line start
    cleaned = re.sub(r"(?m)^\s*\d+[\.\)]\s+", " ", cleaned)
    return cleaned


def verify_numeric_grounding(
    answer: str,
    payloads: dict[str, Any],
    question: str = "",
) -> tuple[bool, list[str]]:
    """Verify every measurement number in `answer` appears in `payloads` (or the question)."""
    allowed = extract_tool_numbers(payloads)
    # Also permit numbers explicitly quoted by the user in their question
    for m in _NUMBER_RE.findall(question):
        try:
            allowed.add(float(m))
        except ValueError:
            pass

    stripped = _strip_structural_tokens(answer)
    ungrounded: list[str] = []
    for raw in _NUMBER_RE.findall(stripped):
        try:
            val = float(raw)
        except ValueError:
            continue
        # Match exactly or within 1-decimal rounding tolerance
        matched = False
        for ref in allowed:
            if abs(val - ref) <= 0.15:
                matched = True
                break
            # Account for absolute-value mention of negative water balance (e.g., "-12.0" -> "12.0 mm deficit")
            if abs(abs(val) - abs(ref)) <= 0.15 and (
                "deficit" in answer.lower()
                or "upungufu" in answer.lower()
                or "water" in answer.lower()
                or "maji" in answer.lower()
            ):
                matched = True
                break
        if not matched and raw not in ungrounded:
            ungrounded.append(raw)
    return (len(ungrounded) == 0), ungrounded


def build_evidence_summary(payloads: dict[str, Any]) -> list[dict[str, Any]]:
    """Build a compact, UI-ready 'Why this advice' evidence list from tool outputs."""
    evidence: list[dict[str, Any]] = []
    latest = payloads.get("get_observations_latest")
    if isinstance(latest, dict):
        sensors = latest.get("sensors") or {}
        vals = {}
        for k in ("temp_sht_c", "humidity_sht_pct", "wind_speed_ms", "wbgt_c", "rain_gauge_1_mm", "rain_gauge_2_mm"):
            entry = sensors.get(k)
            if isinstance(entry, dict) and entry.get("value") is not None:
                vals[k] = {"value": entry.get("value"), "qc_flag": entry.get("qc_flag", "OK")}
        evidence.append(
            {
                "endpoint": "get_observations_latest",
                "timestamp_utc": latest.get("timestamp_utc"),
                "data_source": latest.get("data_source", "unknown"),
                "values": vals,
            }
        )
    rain = payloads.get("get_rain_risk")
    if isinstance(rain, dict):
        evidence.append(
            {
                "endpoint": "get_rain_risk",
                "values": {
                    "p_rain_3h": rain.get("p_rain_3h"),
                    "p_rain_24h": rain.get("p_rain_24h"),
                },
            }
        )
    irr = payloads.get("get_irrigation")
    if isinstance(irr, dict):
        evidence.append(
            {
                "endpoint": "get_irrigation",
                "values": {
                    "et0_today_mm": irr.get("et0_today_mm"),
                    "water_balance_mm": irr.get("water_balance_mm"),
                    "irrigation_required": irr.get("irrigation_required"),
                    "irrigation_action": irr.get("irrigation_action"),
                },
            }
        )
    adv = payloads.get("get_advisories")
    if isinstance(adv, list):
        evidence.append(
            {
                "endpoint": "get_advisories",
                "values": {
                    "count": len(adv),
                    "types": sorted({a.get("type", "") for a in adv if isinstance(a, dict)}),
                    "severities": sorted({a.get("severity", "") for a in adv if isinstance(a, dict)}),
                },
            }
        )
    return evidence


@dataclass
class AssistantResult:
    answer: str
    response_type: str
    language_fallback: bool = False
    timeout_fallback: bool = False
    grounding_fallback: bool = False
    grounded: bool = True
    refused: bool = False
    ungrounded_numbers: list[str] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


class LLMExplainer:
    def __init__(self, tools: dict[str, Callable[[], Any]]):
        self.tools = tools

    def explain(
        self,
        question: str,
        llm_call: Callable | None = None,
    ) -> AssistantResult:
        started = time.monotonic()
        payloads = self._call_tools()
        swahili = self._is_swahili(question)
        evidence = build_evidence_summary(payloads)
        tool_calls = [{"endpoint": name, "output": payloads[name]} for name in payloads]

        # Out-of-scope refusal check runs before calling external LLMs
        if self._is_out_of_scope(question):
            return AssistantResult(
                answer=self._refusal_message(swahili),
                response_type="refusal",
                grounded=True,
                refused=True,
                evidence=evidence,
                tool_calls=tool_calls,
            )

        provider = "templated"
        timeout = False
        language_fallback = False
        grounding_fallback = False
        grounded = True
        ungrounded_numbers: list[str] = []

        if llm_call is not None:
            try:
                text = llm_call(SYSTEM_PROMPT, question, payloads)
                provider = "llm"
                if swahili and not self._is_swahili(text):
                    language_fallback = True
                    text = self._template(payloads)
                    provider = "templated"
                else:
                    ok, bad_nums = verify_numeric_grounding(text, payloads, question)
                    if not ok:
                        grounding_fallback = True
                        ungrounded_numbers = bad_nums
                        text = self._local_agro_agent(question, payloads, force_swahili=swahili)
                        provider = "agent"
                        grounded = True
            except TimeoutError:
                text = self._template(payloads)
                provider = "templated"
                timeout = True
            except Exception as exc:  # noqa: BLE001
                status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
                logger.info("LLM fallback: %s", exc)
                text = self._template(payloads)
                provider = "templated"
                if status in (429, 503) and time.monotonic() - started > 2:
                    pass
        else:
            text = self._try_providers(question, payloads)
            if text is not None:
                provider = "llm"
                if swahili and not self._is_swahili(text):
                    language_fallback = True
                    text = self._local_agro_agent(question, payloads, force_swahili=True)
                    provider = "agent"
                else:
                    ok, bad_nums = verify_numeric_grounding(text, payloads, question)
                    if not ok:
                        logger.warning("LLM grounding check failed (ungrounded=%s); falling back", bad_nums)
                        grounding_fallback = True
                        ungrounded_numbers = bad_nums
                        text = self._local_agro_agent(question, payloads, force_swahili=swahili)
                        provider = "agent"
                        grounded = True
            else:
                text = self._local_agro_agent(question, payloads, force_swahili=swahili)
                provider = "agent"

        return AssistantResult(
            answer=text,
            response_type=provider,
            language_fallback=language_fallback,
            timeout_fallback=timeout,
            grounding_fallback=grounding_fallback,
            grounded=grounded,
            refused=False,
            ungrounded_numbers=ungrounded_numbers,
            evidence=evidence,
            tool_calls=tool_calls,
        )

    def _call_tools(self) -> dict[str, Any]:
        out = {}
        for name, fn in self.tools.items():
            try:
                out[name] = fn()
                logger.info("tool %s ok", name)
            except Exception as exc:  # noqa: BLE001
                logger.warning("tool %s failed: %s", name, exc)
                out[name] = None
        return out

    def _try_providers(
        self,
        question: str,
        payloads: dict,
    ) -> str | None:
        # Server-side environment keys only; client-supplied keys are never accepted.
        groq_key = os.environ.get("GROQ_API_KEY")
        if groq_key:
            try:
                result = self._call_groq(groq_key, question, payloads)
                logger.info("Groq responded OK (%d chars)", len(result))
                return result
            except Exception as exc:  # noqa: BLE001
                logger.warning("Groq failed [%s]: %s", type(exc).__name__, exc)

        gemini_key = os.environ.get("GEMINI_API_KEY")
        if gemini_key:
            try:
                result = self._call_gemini(gemini_key, question, payloads)
                logger.info("Gemini responded OK (%d chars)", len(result))
                return result
            except Exception as exc:  # noqa: BLE001
                logger.warning("Gemini failed [%s]: %s", type(exc).__name__, exc)

        logger.info("Cloud LLM keys not provided — engaging Sentinel local agro-intelligence engine")
        return None

    def _call_gemini(self, api_key: str, question: str, payloads: dict) -> str:
        import json
        import urllib.request

        compact_payloads = _compact_payloads(payloads)
        context = json.dumps(compact_payloads, default=str, indent=2)
        prompt = f"{SYSTEM_PROMPT}\n\nLive data from tools:\n{context}\n\nUser question: {question}"
        body = json.dumps(
            {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"maxOutputTokens": 512, "temperature": 0.2},
            }
        ).encode()

        models_to_try = [
            "models/gemini-3.8-flash",
            "models/gemini-3.6-flash",
            "models/gemini-3.1-flash-lite",
        ]
        last_err = None
        for m in models_to_try:
            url = f"https://generativelanguage.googleapis.com/v1beta/{m}:generateContent?key={api_key}"
            req = urllib.request.Request(
                url,
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=12) as resp:  # noqa: S310
                    data = json.loads(resp.read())
                candidates = data.get("candidates", [])
                if not candidates:
                    continue
                parts = candidates[0].get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in parts).strip()
                if text:
                    return text
            except Exception as e:
                logger.info("Gemini candidate %s failed: %s", m, e)
                last_err = e
                continue
        raise last_err or ValueError("Empty Gemini response")

    def _call_groq(self, api_key: str, question: str, payloads: dict) -> str:
        import json
        import urllib.request

        compact_payloads = _compact_payloads(payloads)
        context = json.dumps(compact_payloads, default=str, indent=2)
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Live data from JKUAT weather station tools:\n{context}\n\nQuestion: {question}",
            },
        ]

        models = [
            "openai/gpt-oss-20b",
            "qwen/qwen3.8-27b",
            "openai/gpt-oss-120b",
            "llama-3.1-8b-instant",
        ]
        last_err = None
        for model in models:
            body = json.dumps(
                {
                    "model": model,
                    "messages": messages,
                    "max_tokens": 512,
                    "temperature": 0.2,
                }
            ).encode()

            req = urllib.request.Request(
                "https://api.groq.com/openai/v1/chat/completions",
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}",
                    "User-Agent": "ConduitSentinel/1.0",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310
                    data = json.loads(resp.read())
                msg = data["choices"][0]["message"]
                reply = (msg.get("content") or msg.get("reasoning") or "").strip()
                if reply:
                    return reply
            except Exception as exc:
                last_err = exc
                logger.warning("Groq model %s failed: %s", model, exc)
                continue
        raise last_err or ValueError("Empty Groq response")

    @staticmethod
    def _is_swahili(text: str) -> bool:
        lowered = text.lower()
        return any(token in lowered for token in SWAHILI_HINTS)

    @staticmethod
    def _is_out_of_scope(question: str) -> bool:
        q = question.lower().strip()
        if not q:
            return False
        if any(tok in q for tok in OUT_OF_SCOPE_TOKENS):
            return True
        # Short single-word greetings are fine; longer questions with zero in-scope signal are refused
        if len(q.split()) >= 4 and not any(tok in q for tok in IN_SCOPE_TOKENS):
            return True
        return False

    @staticmethod
    def _refusal_message(is_sw: bool) -> str:
        if is_sw:
            return (
                "Samahani, mimi ni Conduit Sentinel — msaidizi wa hali ya hewa na kilimo cha JKUAT pekee. "
                "Siwezi kujibu swali hili kwa sababu liko nje ya wigo wangu. "
                "Unaweza kuniuliza kuhusu mvua, umwagiliaji (ET0), usalama wa kunyunyizia dawa, "
                "msongo wa joto (WBGT), au data ya vitambuzi vya kituo."
            )
        return (
            "I'm Conduit Sentinel, scoped strictly to weather and farm advisory decision support for JKUAT. "
            "I can't answer questions outside that domain. "
            "Ask me about current conditions, rain risk, FAO-56 irrigation, pesticide spray-window checks, "
            "WBGT heat stress, or station sensor quality."
        )

    @staticmethod
    def _template(payloads: dict[str, Any]) -> str:
        latest = payloads.get("get_observations_latest") or {}
        rain = payloads.get("get_rain_risk") or {}
        irr = payloads.get("get_irrigation") or {}
        adv = payloads.get("get_advisories") or []
        sensors = latest.get("sensors") or {}
        temp = (sensors.get("temp_sht_c") or {}).get("value")
        rh = (sensors.get("humidity_sht_pct") or {}).get("value")
        ts = latest.get("timestamp_utc", "unknown")
        p3 = rain.get("p_rain_3h")
        p24 = rain.get("p_rain_24h")
        action = irr.get("irrigation_action", "Not required today")
        required = irr.get("irrigation_required")
        count = len(adv) if isinstance(adv, list) else 0
        types = ", ".join(sorted({a.get("type", "") for a in adv})) if isinstance(adv, list) else ""
        p3s = f"{p3 * 100:.0f}" if isinstance(p3, (int, float)) else "unavailable"
        p24s = f"{p24 * 100:.0f}" if isinstance(p24, (int, float)) else "unavailable"
        return (
            f"Current conditions at JKUAT ({ts} EAT):\n"
            f"• Temperature: {temp} °C | Humidity: {rh}%\n"
            f"• Rain risk (3h): {p3s}% | Rain risk (24h): {p24s}%\n"
            f"• Irrigation: {action if required else 'Not required today'}\n"
            f"• Active advisories: {count} ({types})\n"
            f"Note: Decision support only — confirm locally before field operations."
        )

    @classmethod
    def _local_agro_agent(cls, question: str, payloads: dict[str, Any], force_swahili: bool = False) -> str:
        latest = payloads.get("get_observations_latest") or {}
        rain = payloads.get("get_rain_risk") or {}
        irr = payloads.get("get_irrigation") or {}
        sensors = latest.get("sensors") or {}

        temp = (sensors.get("temp_sht_c") or {}).get("value")
        rh = (sensors.get("humidity_sht_pct") or {}).get("value")
        wind = (sensors.get("wind_speed_ms") or {}).get("value")
        wbgt = (sensors.get("wbgt_c") or {}).get("value")

        p3 = rain.get("p_rain_3h")
        p24 = rain.get("p_rain_24h")
        et0 = irr.get("et0_today_mm")
        soil_water = irr.get("water_balance_mm")
        irr_required = irr.get("irrigation_required", False)
        irr_action = irr.get("irrigation_action", "No irrigation required today")

        is_sw = force_swahili or cls._is_swahili(question)
        q = question.lower()

        t_str = f"{temp:.1f} °C" if isinstance(temp, (int, float)) else "data unavailable"
        rh_str = f"{rh:.1f}%" if isinstance(rh, (int, float)) else "data unavailable"
        wind_str = f"{wind:.1f} m/s" if isinstance(wind, (int, float)) else "data unavailable"
        p3_str = f"{p3 * 100:.0f}%" if isinstance(p3, (int, float)) else "data unavailable"
        p24_str = f"{p24 * 100:.0f}%" if isinstance(p24, (int, float)) else "data unavailable"
        et0_str = f"{et0:.1f} mm/day" if isinstance(et0, (int, float)) else "data unavailable"
        soil_str = f"{soil_water:.1f} mm" if isinstance(soil_water, (int, float)) else "data unavailable"
        wbgt_str = f"{wbgt:.1f} °C" if isinstance(wbgt, (int, float)) else "data unavailable"

        disclaimer_sw = "Kumbuka: Huu ni ushauri wa kusaidia maamuzi tu, si hakikisho — thibitisha hali halisi shambani kabla ya kutekeleza."
        disclaimer_en = "Note: Decision support only, not a guarantee — confirm local field conditions before acting."

        # 0. Conversational Greeting & Agent Identity Intent
        greetings = (
            "hello",
            "hi",
            "hey",
            "habari",
            "hujambo",
            "mambo",
            "sasa",
            "good morning",
            "good afternoon",
            "good evening",
            "greetings",
            "who are you",
            "what can you do",
            "help",
            "jambo",
            "msaada",
            "wewe ni nani",
        )
        is_greeting = any(
            q == g or q.startswith(g + " ") or (" " + g in q) or q.startswith(g + "!") or q.startswith(g + "?")
            for g in greetings
        )
        if is_greeting and not any(
            tok in q for tok in ("irrigat", "water", "spray", "rain", "pesticide", "mvua", "kumwagilia", "dawa")
        ):
            if is_sw:
                return (
                    f"Habari mkulima! Mimi ni Conduit Sentinel, msaidizi wa hali ya hewa na kilimo kutoka Kituo cha JKUAT.\n\n"
                    f"Muhtasari wa Kituo cha JKUAT kwa Sasa:\n"
                    f"• Joto la Hewa: {t_str} | Unyevu wa Hewa: {rh_str}\n"
                    f"• Mvukizo wa Maji (ET0): {et0_str} | Hatari ya Mvua (saa 3): {p3_str}\n\n"
                    f"Unaweza kuniuliza:\n"
                    f"• 'Je, ninaweza kumwagilia mahindi leo?'\n"
                    f"• 'Je, inafaa kupulizia dawa za mimea leo?'\n"
                    f"• 'Kuna hatari gani ya mvua kwa masaa 24 yajayo?'\n"
                    f"• 'Hali ya joto kwa wafanyakazi ikoje?'\n\n"
                    f"{disclaimer_sw}"
                )
            return (
                f"Hello! I am Conduit Sentinel, your agro-meteorological decision-support assistant for JKUAT.\n\n"
                f"Station Snapshot:\n"
                f"• Ambient Temperature: {t_str} | Relative Humidity: {rh_str}\n"
                f"• Reference Evapotranspiration (ET0): {et0_str} | 3-Hour Rain Risk: {p3_str}\n\n"
                f"You can ask me:\n"
                f"• 'Should I irrigate my maize today?'\n"
                f"• 'Is it safe to spray pesticides this afternoon?'\n"
                f"• 'What is the rainfall probability for the next 24 hours?'\n"
                f"• 'What is the current heat stress level?'\n\n"
                f"{disclaimer_en}"
            )

        # 0b. Science, Physics & Methodology Inquiries
        if any(
            tok in q
            for tok in (
                "how do you calculate",
                "what is fao",
                "what is et0",
                "penman",
                "evapotranspiration",
                "equation",
                "formula",
            )
        ):
            return (
                f"FAO-56 Penman-Monteith Agronomic Physics Model:\n"
                f"Conduit Sentinel computes reference evapotranspiration (ET0) from station readings:\n"
                f"• Temperature ({t_str}) and relative humidity ({rh_str}) for vapor pressure deficit\n"
                f"• Wind speed at 2m height ({wind_str}) for aerodynamic transfer\n"
                f"• Solar irradiance and barometric pressure for net radiation and psychrometric terms\n\n"
                f"Today's calculated ET0 flux is {et0_str}. Crop demand is scaled by crop coefficient: ETc = Kc * ET0.\n"
                f"{disclaimer_en}"
            )

        # 0c. Hardware & Station Sensor Array Inquiries
        if any(
            tok in q
            for tok in (
                "what sensors",
                "hardware",
                "dual tipping",
                "rain gauge",
                "sht31",
                "si1145",
                "station rig",
                "vitambuzi",
            )
        ):
            if is_sw:
                return (
                    f"Vitambuzi na Udhibiti wa Ubora (QC) — Kituo cha JKUAT Conduit:\n"
                    f"• SHT31 joto ({t_str}) na unyevu ({rh_str})\n"
                    f"• Vipimamvua viwili (tofauti > 2.0 mm hutoa bendera ya CROSS_FAIL)\n"
                    f"• Si1145 mwanga wa jua (Visible, IR, UV)\n"
                    f"• Kipimaupepo ({wind_str}) na shinikizo la hewa\n"
                    f"• Makadirio ya joto la WBGT ({wbgt_str})\n\n"
                    f"Rekodi zote huwekwa bendera za ubora (QC) badala ya kufutwa kimyakimya.\n"
                    f"{disclaimer_sw}"
                )
            return (
                f"JKUAT Conduit Weather Station Sensors & QC:\n"
                f"• SHT31 temperature ({t_str}) & humidity ({rh_str})\n"
                f"• Dual tipping-bucket rain gauges (cross-checked; > 2.0 mm mismatch raises CROSS_FAIL)\n"
                f"• Si1145 optical sensor (visible, IR, UV)\n"
                f"• Anemometer wind speed ({wind_str}) & gust\n"
                f"• Barometric pressure & WBGT thermal estimate ({wbgt_str})\n\n"
                f"Records are flagged rather than silently dropped before reaching models.\n"
                f"{disclaimer_en}"
            )

        # 1. Irrigation & Water Requirement Intent
        irr_tokens = (
            "irrigat",
            "water",
            "kumwagilia",
            "umwagiliaji",
            "maji",
            "deficit",
            "soil",
            "udongo",
            "moisture",
            "shamba",
            "et0",
            "mazao",
        )
        if any(tok in q for tok in irr_tokens):
            if is_sw:
                if irr_required:
                    ushauri = f"Inashauriwa kumwagilia takriban {abs(soil_water or 0):.1f} mm mapema asubuhi kabla ya saa 2:00 asubuhi (08:00 EAT)."
                else:
                    ushauri = "Hakuna haja ya kumwagilia leo kulingana na mizani ya maji iliyopo ardhini."
                return (
                    f"Ushauri wa Umwagiliaji (Kituo cha JKUAT):\n"
                    f"• Mvukizo wa maji (ET0): {et0_str}\n"
                    f"• Mizani ya maji ardhini: {soil_str}\n"
                    f"• Hatari ya mvua (saa 24): {p24_str}\n\n"
                    f"Ushauri: {ushauri}\n"
                    f"Hali ya hewa: Joto {t_str}, Unyevu {rh_str}.\n"
                    f"{disclaimer_sw}"
                )
            if irr_required:
                rec = f"Action Suggested: {irr_action or f'Apply {abs(soil_water or 0):.1f} mm before 08:00 EAT.'}"
                rationale = f"Soil water balance ({soil_str}) is below the irrigation deficit threshold; 24-hour rain risk is {p24_str}."
            else:
                rec = "Action Suggested: No irrigation required today."
                rationale = f"Soil water balance ({soil_str}) remains above the irrigation deficit threshold for current ET0 ({et0_str})."
            return (
                f"Agro-Hydrological Advisory (JKUAT Station):\n"
                f"• Reference Evapotranspiration (ET0): {et0_str}\n"
                f"• Soil Water Balance: {soil_str}\n"
                f"• Rain Risk (24h): {p24_str}\n\n"
                f"{rec}\n"
                f"Rationale: {rationale} Temperature {t_str}, Humidity {rh_str}.\n"
                f"{disclaimer_en}"
            )

        # 2. Chemical Spraying & Pesticide Application Intent (conservative safety wording)
        spray_tokens = (
            "spray",
            "pesticide",
            "fungicide",
            "dawa",
            "pulizia",
            "kunyunyizia",
            "chemical",
            "drift",
            "herbicid",
        )
        if any(tok in q for tok in spray_tokens):
            w_val = wind if isinstance(wind, (int, float)) else None
            p3_val = p3 if isinstance(p3, (int, float)) else None
            data_ok = w_val is not None and p3_val is not None
            favorable = data_ok and w_val <= 4.0 and p3_val <= 0.25
            if is_sw:
                if not data_ok:
                    status_sw = "TAHADHARI — Data haijakamilika; usipulizie hadi uhakiki upepo na mvua."
                    maelezo = f"Upepo: {wind_str}, hatari ya mvua (saa 3): {p3_str}."
                elif favorable:
                    status_sw = "TAHADHARI NDOGO — Hali ya hewa inaonekana ndani ya mipaka ya majaribio (si hakikisho)."
                    maelezo = (
                        f"Kasi ya upepo ni {wind_str} (chini ya kikomo cha mwongozo) na hatari ya mvua ya saa 3 ni {p3_str}. "
                        f"Pima tena upepo shambani kabla ya kuanza."
                    )
                else:
                    status_sw = "SITISHA — Hali ya hewa haifai kwa kupulizia dawa kwa sasa."
                    maelezo = (
                        f"Kasi ya upepo ({wind_str}) au hatari ya mvua ({p3_str}) imezidi mipaka salama ya mwongozo; "
                        f"kuna hatari ya dawa kupeperuka au kuoshwa."
                    )
                return (
                    f"Mwongozo wa Tahadhari wa Kupulizia Dawa (JKUAT):\n"
                    f"• Hali: {status_sw}\n"
                    f"• Kasi ya Upepo: {wind_str} | Hatari ya Mvua (saa 3): {p3_str}\n"
                    f"• Joto: {t_str} | Unyevu: {rh_str}\n\n"
                    f"{maelezo}\n"
                    f"Usalama: Fuata maelekezo ya lebo ya mtengenezaji na vaa vifaa kamili vya kujikinga (PPE — glavu, barakoa na miwani). "
                    f"Usipulizie karibu na vyanzo vya maji.\n"
                    f"{disclaimer_sw}"
                )
            if not data_ok:
                status_en = "HOLD — Insufficient sensor data; delay spraying until wind and rain are verified locally."
                guidance = f"Wind speed: {wind_str}, 3-hour rain risk: {p3_str}."
            elif favorable:
                status_en = (
                    "CAUTION — Weather readings appear within conservative guidelines (verify on-site before spraying)."
                )
                guidance = (
                    f"Wind speed ({wind_str}) and 3-hour rain risk ({p3_str}) are currently below guideline limits. "
                    f"Re-check local gusts and avoid spraying near waterways or sensitive crops."
                )
            else:
                status_en = "DELAY APPLICATION — Current conditions exceed conservative spray-safety guidelines."
                guidance = (
                    f"Wind speed ({wind_str}) or 3-hour rain risk ({p3_str}) is elevated, increasing drift and wash-off risk. "
                    f"Wait for calmer, drier conditions."
                )
            return (
                f"Conservative Pesticide Spray-Window Advisory (JKUAT):\n"
                f"• Status: {status_en}\n"
                f"• Wind Speed: {wind_str} | 3-Hour Rain Risk: {p3_str}\n"
                f"• Microclimate: Temperature {t_str}, Humidity {rh_str}\n\n"
                f"{guidance}\n"
                f"Safety: Always follow the registered product label, observe pre-harvest intervals, and wear certified PPE.\n"
                f"{disclaimer_en}"
            )

        # 3. Rain & Precipitation Forecast Intent
        rain_tokens = ("rain", "mvua", "storm", "precip", "cloud", "shower", "dhoruba")
        if any(tok in q for tok in rain_tokens):
            high_rain = isinstance(p3, (int, float)) and p3 >= 0.3
            if is_sw:
                return (
                    f"Tathmini ya Hatari ya Mvua (Kituo cha JKUAT):\n"
                    f"• Hatari ya Mvua (saa 3): {p3_str}\n"
                    f"• Hatari ya Mvua (saa 24): {p24_str}\n"
                    f"• Unyevu: {rh_str} | Joto: {t_str} | Upepo: {wind_str}\n\n"
                    f"Ushauri: "
                    f"{'Dalili za mvua ziko juu; hifadhi mazao yaliyovunwa mahali pakavu na kagua mifereji.' if high_rain else 'Hatari ya mvua iko chini kwa sasa; fuatilia mabadiliko kabla ya kukausha mazao.'}\n"
                    f"{disclaimer_sw}"
                )
            return (
                f"Rainfall Risk Assessment (JKUAT Station):\n"
                f"• 3-Hour Rain Risk: {p3_str}\n"
                f"• 24-Hour Rain Risk: {p24_str}\n"
                f"• Humidity: {rh_str} | Temperature: {t_str} | Wind: {wind_str}\n\n"
                f"Outlook: "
                f"{'Elevated rainfall risk — secure harvested crops, check drainage, and delay spraying or top-dressing.' if high_rain else 'Short-term rain risk is currently low; continue routine monitoring before drying or spraying.'}\n"
                f"{disclaimer_en}"
            )

        # 4. Heat Stress & Worker Safety Intent
        heat_tokens = (
            "heat",
            "hot",
            "wbgt",
            "worker",
            "labor",
            "labour",
            "safety",
            "joto",
            "mfanyakazi",
            "wafanyakazi",
        )
        if any(tok in q for tok in heat_tokens):
            wb_val = wbgt if isinstance(wbgt, (int, float)) else None
            if is_sw:
                h_level = (
                    "Haijulikani"
                    if wb_val is None
                    else "Chini" if wb_val < 24.0 else "Wastani" if wb_val < 28.0 else "Juu / Tahadhari"
                )
                return (
                    f"Ushauri wa Joto na Usalama wa Wafanyakazi (JKUAT):\n"
                    f"• Kiashiria cha Joto (WBGT): {wbgt_str} (Kiwango: {h_level})\n"
                    f"• Joto la Hewa: {t_str} | Unyevu: {rh_str}\n\n"
                    f"Mwongozo: Pumzikeni kivulini mara kwa mara, kunyweni maji safi, na punguzeni kazi nzito mchana wa jua kali.\n"
                    f"{disclaimer_sw}"
                )
            h_level = (
                "Unavailable"
                if wb_val is None
                else "Low" if wb_val < 24.0 else "Moderate" if wb_val < 28.0 else "High / Caution"
            )
            return (
                f"Heat Stress & Worker Safety Advisory (JKUAT):\n"
                f"• Estimated WBGT: {wbgt_str} (Risk Level: {h_level})\n"
                f"• Temperature: {t_str} | Humidity: {rh_str}\n\n"
                f"Guidance: Provide regular shade breaks, clean drinking water, and avoid heavy outdoor exertion during peak heat.\n"
                f"{disclaimer_en}"
            )

        # 5. General Telemetry Briefing (Default Intent)
        if is_sw:
            return (
                f"Ripoti ya Kituo cha Hali ya Hewa cha JKUAT:\n"
                f"• Joto la Hewa: {t_str} | Unyevu: {rh_str}\n"
                f"• Kasi ya Upepo: {wind_str}\n"
                f"• Hatari ya Mvua: {p3_str} (saa 3) | {p24_str} (saa 24)\n"
                f"• Mvukizo wa Maji (ET0): {et0_str} | Mizani ya Maji: {soil_str}\n"
                f"• Hali ya Umwagiliaji: {irr_action}\n\n"
                f"{disclaimer_sw}"
            )
        return (
            f"Station Telemetry Briefing (JKUAT):\n"
            f"• Ambient Temperature: {t_str} | Relative Humidity: {rh_str}\n"
            f"• Wind Speed: {wind_str}\n"
            f"• Rain Risk: {p3_str} (next 3h) | {p24_str} (next 24h)\n"
            f"• Reference Evapotranspiration (ET0): {et0_str}\n"
            f"• Soil Water Balance: {soil_str}\n"
            f"• Irrigation Status: {irr_action}\n\n"
            f"{disclaimer_en}"
        )


def _compact_payloads(payloads: dict[str, Any]) -> dict[str, Any]:
    compact: dict[str, Any] = {}
    for k, v in payloads.items():
        if k == "get_forecast" and isinstance(v, dict):
            hourly = v.get("forecast", [])
            compact["forecast_next_6h"] = hourly[:6] if isinstance(hourly, list) else []
            compact["using_cached_forecast"] = v.get("using_cached_forecast", False)
        elif k == "get_observations_latest" and isinstance(v, dict):
            compact["current_sensors"] = v.get("sensors", {})
            compact["station_time"] = v.get("timestamp_utc", "")
        else:
            compact[k] = v
    return compact
