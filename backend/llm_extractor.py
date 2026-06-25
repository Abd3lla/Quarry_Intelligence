import os
import json
import time
import logging
import re
import hashlib
from typing import Any, Dict, List, Optional, Tuple
from thefuzz import fuzz

logger = logging.getLogger(__name__)

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "auto").lower()
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b-instruct-q4_K_M")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

EXTRACTION_PROMPT = """
You are extracting quarry records for a grounded geospatial data pipeline.
Expected Location/City: {expected_city}

Rules:
- Return JSON only.
- Use only facts explicitly supported by the Source Text.
- If the text is stale, vague, or conflicting, lower confidence or return null.
- operational_status must be Active, Inactive, or null. Active requires recent, current, or explicitly continuing operating evidence.
- site_type must be Quarry or null. Do not classify cement plants, concrete plants, or asphalt plants as quarries.
- Quote exact source text for every non-null field.
- location_verification is verified if the expected location ({expected_city}) match the location found in the source

Confidence scoring — be consistent and strict; the same evidence should always yield the same score:
- 0.90–1.00 : explicit, unambiguous, present-tense statement directly about this site
- 0.70–0.89 : clear but inferred or slightly indirect (e.g. past tense, nearby reference)
- 0.50–0.69 : weak signal, vague wording, or secondary mention
- 0.00–0.49 : contradicted, speculative, or stale — prefer null instead

Output exactly this structure:
{{
    "location_verification": {{"is_verified": true/false, "confidence_score": float (0.00 to 1.00), "reasoning": "short reason"}},
    "official_name": {{"value": "name or null", "quote": "exact quote or null", "confidence_score": float (0.00 to 1.00)}},
    "site_type": {{"value": "Quarry or null", "quote": "exact quote or null", "confidence_score": float (0.00 to 1.00)}},
    "description": {{"value": "short summary or null", "quote": "exact quote or null", "confidence_score": float (0.00 to 1.00)}},
    "operational_status": {{"value": "Active, Inactive, or null", "quote": "exact quote or null", "confidence_score": float (0.00 to 1.00)}},
    "materials_produced": [
        {{"value": "material1", "quote": "exact quote from text", "confidence_score": float (0.00 to 1.00)}},
        {{"value": "material2",   "quote": "exact quote from text", "confidence_score": float (0.00 to 1.00)}},
        ...
    ]
    "certifications": [
        {{"value": "certification1", "quote": "exact quote from text", "confidence_score": float (0.00 to 1.00)}},
        {{"value": "certification2",   "quote": "exact quote from text", "confidence_score": float (0.00 to 1.00)}},
        ...
    ]
}}

Source Text:
{text}
"""

PROMPT_HASH = hashlib.sha256(EXTRACTION_PROMPT.encode("utf-8")).hexdigest()

QUARRY_TERMS = [
    "quarry", "quarries", "carriere", "carrière", "carrieres", "carrières",
    "extraction de granulats", "exploitation de carrière", "graviere", "gravière",
    "sand and gravel", "aggregates quarry", "limestone quarry", "granite quarry",
    "working limestone quarry", "superquarry", "super quarry",
]
NON_QUARRY_TERMS = ["concrete plant", "asphalt plant", "cement plant", "centrale à béton", "centrale d'enrobage"]
MATERIAL_TERMS = [
    "limestone", "calcaire", "carboniferous limestone", "oolitic limestone", "granite", "basalt",
    "sand", "sable", "gravel", "gravier", "aggregates", "granulats", "gypsum", "gypse",
    "clay", "argile", "dolomite", "sandstone", "grès", "marble", "marbre", "greywacke",
    "chert", "shale", "tuff", "track ballast",
]
ACTIVE_PATTERNS = [
    r"\bworking\b", r"\boperat(?:es|ing|ional|ed)\b", r"\bactive\b", r"\ben activité\b",
    r"\bexploite\b", r"\bexploitation\b", r"\bcurrently\s+operat", r"\bproduction\b",
    r"\bproduces\b", r"\bhas been operating\b", r"\bactively worked\b", r"\bstill extracted\b",
]
INACTIVE_PATTERNS = [
    r"\bclosed\b", r"\binactive\b", r"\bformer\b", r"\babandoned\b", r"\bdisused\b",
    r"\bexhausted\b", r"\bferm[ée]e?\b", r"\bancienne carrière\b", r"\bcessation d.?activité\b",
]
CERT_PATTERNS = [r"ISO\s?\d{4,5}", r"CE\s+mark", r"NF\s+[A-Z0-9-]+", r"BES\s?6001"]


def _provider_name() -> str:
    if LLM_PROVIDER in {"gemini", "google"}:
        return "gemini" if GEMINI_API_KEY else "ollama"
    if LLM_PROVIDER == "ollama":
        return "ollama"
    return "gemini" if GEMINI_API_KEY else "ollama"


def _call_gemini(prompt: str) -> tuple[str, int, int]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=GEMINI_API_KEY)
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.0,
            response_mime_type="application/json",
        ),
    )
    # usage_metadata is populated on every non-streaming response
    usage = response.usage_metadata
    tokens_in  = usage.prompt_token_count     if usage else 0
    tokens_out = usage.candidates_token_count if usage else 0
    return response.text or "{}", tokens_in, tokens_out


def _call_ollama(text: str, expected_city: Optional[str]) -> str:
    from langchain_ollama import ChatOllama
    from langchain_core.prompts import PromptTemplate
    
    llm = ChatOllama(
        model=OLLAMA_MODEL,
        base_url=OLLAMA_BASE_URL,
        temperature=0.0,
        format="json",
    )
    prompt = PromptTemplate.from_template(EXTRACTION_PROMPT)
    response = (prompt | llm).invoke({"text": text, "expected_city": expected_city or "Unknown"})
    return response.content


def active_model_name(llm_was_called: bool, provider: Optional[str] = None) -> str:
    if not llm_was_called:
        return "deterministic_fallback"
    provider = provider or _provider_name()
    if provider == "gemini":
        return f"gemini:{GEMINI_MODEL}"
    return f"ollama:{OLLAMA_MODEL}"


def find_exact_quote(raw_text: str, llm_quote: str, threshold: int = 82):
    if not llm_quote or str(llm_quote).lower() in ("null", "none", ""):
        return None, None, None

    start_idx = raw_text.find(llm_quote)
    if start_idx != -1:
        return start_idx, start_idx + len(llm_quote), llm_quote

    sentences = re.split(r"(?<=[.!?])\s+", raw_text.replace("\n", " "))
    best_ratio = 0
    best_match = None
    best_start = -1

    for sentence in sentences:
        if len(sentence) < 10:
            continue
        ratio = fuzz.partial_ratio(llm_quote.lower(), sentence.lower())
        if ratio > best_ratio:
            best_ratio = ratio
            best_match = sentence
            best_start = raw_text.find(sentence)

    if best_ratio >= threshold and best_start != -1:
        return best_start, best_start + len(best_match), best_match
    return None, None, None


def _sentence_with(text: str, pattern: str, regex: bool = False):
    # Find the keyword position first, then walk outward to sentence boundaries
    if regex:
        match = re.search(pattern, text, re.IGNORECASE)
    else:
        idx = text.lower().find(pattern.lower())
        match = type('M', (), {'start': lambda s: idx, 'end': lambda s: idx + len(pattern)})() if idx != -1 else None
    
    if not match:
        return None
    
    idx = match.start()
    # Walk backward to sentence start
    start = max(0, max(
        text.rfind('. ', 0, idx),
        text.rfind('.\n', 0, idx),
        text.rfind('\n', 0, idx),
    ) + 1)
    # Walk forward to sentence end — cap at 200 chars
    end_candidates = [p for p in [text.find('. ', idx), text.find('\n', idx)] if p != -1]
    end = (min(end_candidates) + 1) if end_candidates else min(len(text), idx + 200)
    end = min(end, start + 200)  # hard cap
    return start, end, text[start:end].strip()

def _evidence(source_id: str, match: Optional[Tuple[int, int, str]]) -> List[Dict[str, Any]]:
    if not match:
        return []
    start, end, quote = match
    return [{"source_id": source_id, "char_start": start, "char_end": end, "quote": quote}]


def _grounded(value: Any, confidence: float, source_id: str, match: Optional[Tuple[int, int, str]], abstain_reason: str = "not_explicitly_found") -> Dict[str, Any]:
    ev = _evidence(source_id, match)
    if value is None or not ev:
        return {"value": None, "confidence": 0.0, "abstain_reason": abstain_reason, "evidence": []}
    return {"value": value, "confidence": round(max(0.0, min(confidence, 1.0)), 2), "evidence": ev}


def _first_match(patterns: list[str], text: str):
    for pattern in patterns:
        match = _sentence_with(text, pattern, regex=True)
        if match:
            return match
    return None


# Deterministic baseline confidences
_CONF_SITE_TYPE   = 0.60  # keyword hit → likely quarry, but unverified
_CONF_DESCRIPTION = 0.50  # first quarry sentence is a weak summary proxy
_CONF_STATUS_UNAMBIGUOUS = 0.65  # single clear signal (inactive only, or active only)
_CONF_STATUS_INACTIVE_WITH_CONFLICT = 0.50
_CONF_MATERIAL    = 0.60  # term present in text, no semantic grounding
_CONF_CERT        = 0.65  # cert pattern is specific, but context unknown
_CONF_CITY_MATCH  = 0.65  # string match — city name could be incidental


def deterministic_extract(text: str, source_id: str, expected_city: Optional[str] = None) -> Dict[str, Any]:
    lowered = text.lower()
    quarry_match = None
    for term in QUARRY_TERMS:
        quarry_match = _sentence_with(text, re.escape(term), regex=True)
        if quarry_match:
            break

    non_quarry_hit = any(term in lowered for term in NON_QUARRY_TERMS)
    site_type = "Quarry" if quarry_match and not non_quarry_hit else None

    active_match = _first_match(ACTIVE_PATTERNS, text)
    inactive_match = _first_match(INACTIVE_PATTERNS, text)
    if inactive_match and not active_match:
        status_value, status_match, status_conf = "Inactive", inactive_match, _CONF_STATUS_UNAMBIGUOUS
    elif active_match and not inactive_match:
        status_value, status_match, status_conf = "Active", active_match, _CONF_STATUS_UNAMBIGUOUS
    elif active_match and inactive_match:
        # Conflicting signals — prefer Inactive (safer), but lower confidence
        status_value, status_match, status_conf = "Inactive", inactive_match, _CONF_STATUS_INACTIVE_WITH_CONFLICT
    else:
        status_value, status_match, status_conf = None, None, 0.0

    materials = []
    seen_materials = set()
    for term in MATERIAL_TERMS:
        material_match = _sentence_with(text, re.escape(term), regex=True)
        normalized = term.lower()
        if material_match and normalized not in seen_materials:
            seen_materials.add(normalized)
            materials.append({
                "value": term,
                "confidence": _CONF_MATERIAL,
                "evidence": _evidence(source_id, material_match),
            })

    certifications = []
    for pat in CERT_PATTERNS:
        cert_match = _sentence_with(text, pat, regex=True)
        if cert_match:
            value_match = re.search(pat, cert_match[2], re.IGNORECASE)
            if value_match:
                certifications.append({
                    "value": value_match.group(0),
                    "confidence": _CONF_CERT,
                    "evidence": _evidence(source_id, cert_match),
                })

    city_verified = bool(expected_city and expected_city.lower() in lowered)
    return {
        "source_id": source_id,
        "location_verification": {
            "is_verified": city_verified,
            "extracted_city": expected_city,
            "method": "string_match" if city_verified else "none",
            "confidence": _CONF_CITY_MATCH if city_verified else 0.0,
        },
        "official_name": {"value": None, "confidence": 0.0, "abstain_reason": "requires_llm_or_structured_source", "evidence": []},
        "site_type": _grounded(site_type, _CONF_SITE_TYPE, source_id, quarry_match, "not_a_grounded_quarry"),
        "description": _grounded(quarry_match[2][:240] if quarry_match else None, _CONF_DESCRIPTION, source_id, quarry_match),
        "operational_status": _grounded(status_value, status_conf, source_id, status_match, "no_recent_evidence"),
        "materials_produced": materials[:10],
        "certifications": certifications[:5],
    }


def _merge_field(base: Dict[str, Any], llm_field: Dict[str, Any], key: str, text: str, source_id: str) -> None:
    data = llm_field or {}
    val = data.get("value")
    if val is None or str(val).lower() in {"null", "unknown", ""}:
        return
    if key == "site_type" and val != "Quarry":
        return
    if key == "operational_status" and val not in {"Active", "Inactive"}:
        return

    c_start, c_end, actual_quote = find_exact_quote(text, data.get("quote", ""))
    if c_start is None:
        return

    conf = float(data.get("confidence_score") or 0.0)
    existing = base.get(key, {})
    if conf >= existing.get("confidence", 0.0):
        base[key] = {
            "value": val,
            "confidence": round(max(0.0, min(conf, 1.0)), 2),
            "evidence": [{"source_id": source_id, "char_start": c_start, "char_end": c_end, "quote": actual_quote}],
        }


def _merge_array(base, parsed, key, text, source_id):
    items = parsed.get(key, []) or []
    if not isinstance(items, list):
        return
    
    existing_values = {str(item.get("value", "")).lower() for item in base.get(key, [])}
    for item in items:
        val = item.get("value")
        if not val or str(val).lower() in existing_values:
            continue
        c_start, c_end, actual_quote = find_exact_quote(text, item.get("quote", ""))
        if c_start is None:
            continue  # still drop ungrounded items
        conf = round(max(0.0, min(float(item.get("confidence_score") or 0.75), 1.0)), 2)
        base.setdefault(key, []).append({
            "value": val,
            "confidence": conf,
            "evidence": [{"source_id": source_id, "char_start": c_start, "char_end": c_end, "quote": actual_quote}],
        })


def run_extraction(text: str, source_id: str, expected_city: str = None):
    start_time = time.time()
    provider = _provider_name()
    
    max_retries = 3
    base_delay = 0.5
    
    parsed = None
    llm_success = False
    response_content = ""
    
    # Retry loop with Exponential Backoff
    for attempt in range(max_retries):
        try:
            if provider == "gemini":
                rendered_prompt = EXTRACTION_PROMPT.format(text=text, expected_city=expected_city or "Unknown")
                response_content, tokens_in, tokens_out = _call_gemini(rendered_prompt)
            else:
                response_content = _call_ollama(text, expected_city)
                rendered_prompt = EXTRACTION_PROMPT.format(text=text, expected_city=expected_city or "Unknown")
                tokens_in  = len(rendered_prompt) // 4
                tokens_out = len(response_content) // 4
            
            parsed = json.loads(response_content)
            llm_success = True
            break
        except Exception as e:
            logger.warning(f"LLM extraction failed using {provider} (Attempt {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                # 0.5s for the first retry, 1.0s for the second, 2.0s for the third
                sleep_time = base_delay * (2 ** attempt)
                time.sleep(sleep_time)
    
    if not llm_success:
        latency = int((time.time() - start_time) * 1000)
        return deterministic_extract(text, source_id, expected_city), 0, 0, latency, PROMPT_HASH, active_model_name(False, provider)

    result = {"source_id": source_id}

    loc = parsed.get("location_verification", {}) or {}
    is_verified = bool(loc.get("is_verified"))
    result["location_verification"] = {
        "is_verified": is_verified,
        "extracted_city": expected_city,
        "method": "llm_inference" if is_verified else "none",
        "confidence": round(max(0.0, min(float(loc.get("confidence_score") or 0.0), 1.0)), 2),
    }

    for key in ["official_name", "site_type", "description", "operational_status"]:
        result[key] = {"value": None, "confidence": 0.0, "abstain_reason": "llm_abstained", "evidence": []}
        _merge_field(result, parsed.get(key), key, text, source_id)

    for array_key in ["materials_produced", "certifications"]:
        result[array_key] = []
        _merge_array(result, parsed, array_key, text, source_id)

    latency = int((time.time() - start_time) * 1000)
    return result, tokens_in, tokens_out, latency, PROMPT_HASH, active_model_name(True, provider)