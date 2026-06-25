import logging
import datetime
import hashlib
import json
from typing import Dict, List, Any, Optional, TypedDict
from langgraph.graph import StateGraph, END
from llm_extractor import run_extraction, deterministic_extract, PROMPT_HASH, EXTRACTION_PROMPT
from scraper import safe_scrape, determine_trust_tier

from services import (
    find_quarries,
    get_city_from_coords,
    search_quarry_web,
    calculate_osm_confidence,
    Reconciler,
    deduplicate_final_records,
)

logger = logging.getLogger(__name__)

SCRAPER_VERSION = "1.0.0"
GEMINI_INPUT_COST_PER_M = 0.25
GEMINI_OUTPUT_COST_PER_M = 1.50


class PipelineState(TypedDict):
    job_id: str
    input_data: Dict[str, float]
    budget_usd: Optional[float]       # None = no limit
    budget_exhausted: bool            # flips True the moment limit is hit
    raw_sites: List[Dict]
    enriched_sites: List[Dict]
    final_records: List[Dict]
    errors: List[str]
    metrics: Dict[str, float]


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def _source_hash(payload: Any) -> str:
    return "sha256:" + hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _tag_evidence(source_id: str, key: str, value: str):
    quote = f"{key}={value}"
    return [{"source_id": source_id, "char_start": 0, "char_end": len(quote), "quote": quote}]


def _first_tag(tags: dict, keys: list[str]):
    for key in keys:
        value = tags.get(key)
        if value:
            return key, value
    return None, None


def _split_materials(raw_value: str | None) -> list[str]:
    if not raw_value:
        return []
    normalized = raw_value.replace(";", ",").replace("|", ",")
    return [part.strip() for part in normalized.split(",") if part.strip()]


def discovery_node(state: PipelineState) -> Dict:
    logger.info("Graph Node: discovery_node")
    lat = state["input_data"]["lat"]
    lon = state["input_data"]["lon"]
    radius = state["input_data"]["radius"]

    try:
        quarries = find_quarries(lat, lon, radius)
        for q in quarries:
            q["city"] = get_city_from_coords(q["lat"], q["lon"])
        return {"raw_sites": quarries}
    except Exception as e:
        logger.error(f"Discovery failed: {e}")
        return {"errors": [f"Discovery error: {e}"]}


def _osm_extraction(site: dict, source_id: str) -> dict:
    tags = site.get("tags", {})
    name = tags.get("name") or site.get("name")
    osm_conf = calculate_osm_confidence(site.get("version", 1), site.get("timestamp", ""))

    desc_key, desc = _first_tag(tags, ["description", "operator", "brand", "owner"])
    material_key, material = _first_tag(tags, ["resource", "product", "material", "substance"])
    lifecycle = tags.get("disused:landuse") or tags.get("abandoned:landuse") or tags.get("historic")

    status = {"value": None, "confidence": 0.0, "abstain_reason": "no_recent_evidence", "evidence": []}
    if lifecycle:
        status = {
            "value": "Inactive",
            "confidence": 0.62,
            "evidence": _tag_evidence(source_id, "lifecycle", lifecycle),
        }

    materials = []
    for item in _split_materials(material):
        materials.append({
            "value": item,
            "confidence": 0.76,
            "evidence": _tag_evidence(source_id, material_key, material),
        })

    return {
        "source_id": source_id,
        "official_name": {
            "value": name,
            "confidence": osm_conf,
            "evidence": _tag_evidence(source_id, "name", name),
        },
        "site_type": {
            "value": "Quarry",
            "confidence": osm_conf,
            "evidence": _tag_evidence(source_id, "landuse", "quarry"),
        },
        "description": {
            "value": desc,
            "confidence": 0.62 if desc else 0.0,
            "abstain_reason": None if desc else "not_in_osm_tags",
            "evidence": _tag_evidence(source_id, desc_key, desc) if desc else [],
        },
        "operational_status": status,
        "materials_produced": materials,
        "certifications": [],
    }


def enrichment_node(state: PipelineState) -> Dict:
    if state.get("errors"):
        return {}
    logger.info("Graph Node: enrichment_node")

    enriched = []
    aggregate_metrics = {"tokens_in": 0, "tokens_out": 0, "latency_ms": 0, "model_calls": []}

    budget_usd: Optional[float] = state.get("budget_usd")  # None = unlimited
    spent_usd: float = 0.0
    budget_exhausted: bool = state.get("budget_exhausted", False)

    for idx, site in enumerate(state.get("raw_sites", [])):
        tags = site.get("tags", {})
        name = tags.get("name") or site.get("name")
        city = site.get("city")

        site_metrics = {"tokens_in": 0, "tokens_out": 0, "latency_ms": 0, "model_calls": []}
        site_data = {
            "base_info": site,
            "sources": [],
            "extractions": [],
            "prompt_hash": "no_llm_call_made",
            "metrics": site_metrics,
        }

        osm_source_id = f"src_osm_{site['type']}_{site['id']}"
        site_data["sources"].append({
            "source_id": osm_source_id,
            "url": f"https://www.openstreetmap.org/{site['type']}/{site['id']}",
            "fetched_at": _utc_now(),
            "content_hash": _source_hash(site),
            "trust_tier": "directory",
        })
        site_data["extractions"].append(_osm_extraction(site, osm_source_id))

        urls = search_quarry_web(name, city)
        successful = 0
        for url_idx, url in enumerate(urls):
            if successful >= 3:
                break
            
            scrape_result = safe_scrape(url)
            if not scrape_result.get("content"):
                continue

            source_id = f"src_web_{idx}_{url_idx}"
            site_data["sources"].append({
                "source_id": source_id,
                "url": scrape_result["url"],
                "fetched_at": scrape_result["fetched_at"],
                "content_hash": scrape_result["content_hash"],
                "trust_tier": determine_trust_tier(scrape_result["url"]),
            })

            if budget_exhausted:
                # Budget already gone — use deterministic fallback for all remaining URLs
                logger.info(
                    f"Budget exhausted (spent ${spent_usd:.4f} / limit ${budget_usd}). "
                    f"Using deterministic fallback for {source_id}."
                )
                extracted = deterministic_extract(
                    scrape_result["content"], source_id, city
                )
                site_data["prompt_hash"] = PROMPT_HASH
                site_data["extractions"].append(extracted)
                successful += 1
                continue

            # --- Estimate cost of the upcoming LLM call before making it ---
            if budget_usd is not None:
                # Rough token estimate: prompt chars / 4, output capped at ~512 tokens
                estimated_t_in = len(
                    EXTRACTION_PROMPT.format(
                        text=scrape_result["content"], expected_city=city or "Unknown"
                    )
                ) // 4
                estimated_t_out = 512
                estimated_cost = (
                    (estimated_t_in / 1_000_000.0) * GEMINI_INPUT_COST_PER_M
                    + (estimated_t_out / 1_000_000.0) * GEMINI_OUTPUT_COST_PER_M
                )
                if spent_usd + estimated_cost > budget_usd:
                    budget_exhausted = True
                    logger.warning(
                        f"Budget cap reached before LLM call for {source_id} "
                        f"(spent ${spent_usd:.4f}, estimated next call ${estimated_cost:.4f}, "
                        f"limit ${budget_usd}). Switching to deterministic fallback."
                    )
                    extracted = deterministic_extract(
                        scrape_result["content"], source_id, city
                    )
                    site_data["prompt_hash"] = PROMPT_HASH
                    site_data["extractions"].append(extracted)
                    successful += 1
                    continue

            extracted, t_in, t_out, lat_ms, p_hash, model_name = run_extraction(
                text=scrape_result["content"],
                source_id=source_id,
                expected_city=city,
            )
            site_data["prompt_hash"] = p_hash
            site_metrics["tokens_in"] += t_in
            site_metrics["tokens_out"] += t_out
            site_metrics["latency_ms"] += lat_ms

            if t_in > 0:
                usd_cost = 0.0
                if "gemini" in model_name.lower():
                    usd_cost = (
                        (t_in / 1_000_000.0) * GEMINI_INPUT_COST_PER_M
                        + (t_out / 1_000_000.0) * GEMINI_OUTPUT_COST_PER_M
                    )
                spent_usd += usd_cost

                site_metrics["model_calls"].append({
                    "model": model_name,
                    "purpose": "extraction",
                    "tokens_in": t_in,
                    "tokens_out": t_out,
                    "usd_cost": usd_cost,
                })

                # Check if this call pushed us over budget (post-call guard)
                if budget_usd is not None and spent_usd >= budget_usd:
                    budget_exhausted = True
                    logger.warning(
                        f"Budget cap reached after LLM call for {source_id} "
                        f"(total spent ${spent_usd:.4f} / limit ${budget_usd}). "
                        "All subsequent LLM calls will use deterministic fallback."
                    )

            if extracted:
                site_data["extractions"].append(extracted)
                successful += 1

        aggregate_metrics["tokens_in"] += site_metrics["tokens_in"]
        aggregate_metrics["tokens_out"] += site_metrics["tokens_out"]
        aggregate_metrics["latency_ms"] += site_metrics["latency_ms"]
        aggregate_metrics["model_calls"].extend(site_metrics["model_calls"])
        enriched.append(site_data)

    return {
        "enriched_sites": enriched,
        "metrics": aggregate_metrics,
        "budget_exhausted": budget_exhausted,
    }


def reconciliation_node(state: PipelineState) -> Dict:
    if state.get("errors"):
        return {}
    logger.info("Graph Node: reconciliation_node")
    final_records = []

    for site in state.get("enriched_sites", []):
        reconciler = Reconciler(site["sources"])

        for ext in site["extractions"]:
            source_id = ext.get("source_id")
            for key in ["official_name", "site_type", "description", "operational_status"]:
                if key in ext:
                    reconciler.add_candidate(
                        field=key,
                        value=ext[key].get("value"),
                        source_id=source_id,
                        score=ext[key].get("confidence", 0),
                        evidence=ext[key].get("evidence", []),
                        abstain_reason=ext[key].get("abstain_reason"),
                    )

            reconciler.add_array_candidates("materials_produced", ext.get("materials_produced", []), source_id)
            reconciler.add_array_candidates("certifications", ext.get("certifications", []), source_id)

        final_extraction, final_reconciliations = reconciler.resolve()

        site_type_data = final_extraction.get("site_type", {})
        if site_type_data.get("value") != "Quarry" or site_type_data.get("confidence", 0) < 0.4:
            continue

        # Pick the highest-confidence LLM location_verification across web extractions
        best_llm_loc = None
        for ext in site["extractions"]:
            loc = ext.get("location_verification")
            if not loc or ext.get("source_id", "").startswith("src_osm_"):
                continue
            if loc.get("is_verified") and loc.get("confidence", 0.0) > (best_llm_loc or {}).get("confidence", 0.0):
                best_llm_loc = loc

        if best_llm_loc:
            final_extraction["location_verification"] = {
                "is_verified": True,
                "confidence": best_llm_loc["confidence"],
                "extracted_city": best_llm_loc.get("extracted_city") or site["base_info"].get("city"),
                "method": best_llm_loc.get("method"),
            }
        else:
            final_extraction["location_verification"] = {
                "is_verified": False,
                "confidence": 0.0,
                "extracted_city": site["base_info"].get("city"),
                "method": "none",
            }

        used_source_ids = set()
        for field_data in final_extraction.values():
            if isinstance(field_data, dict):
                for ev in field_data.get("evidence", []):
                    used_source_ids.add(ev["source_id"])
            elif isinstance(field_data, list):
                for item in field_data:
                    if isinstance(item, dict):
                        for ev in item.get("evidence", []):
                            used_source_ids.add(ev["source_id"])

        used_source_ids.add(f"src_osm_{site['base_info']['type']}_{site['base_info']['id']}")
        pruned_sources = [s for s in site["sources"] if s["source_id"] in used_source_ids]

        site_id_payload = {
            "latitude": site["base_info"]["lat"],
            "longitude": site["base_info"]["lon"],
            "radius_km": state["input_data"]["radius"],
            "run_id": state["job_id"],
        }
        site_id = hashlib.sha256(json.dumps(site_id_payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]

        record = {
            "site_id": site_id,
            "schema_version": "2.0.0",
            "input": {
                "latitude": state["input_data"]["lat"],
                "longitude": state["input_data"]["lon"],
                "radius_km": state["input_data"]["radius"],
            },
            "extraction": final_extraction,
            "provenance": {
                "sources": pruned_sources,
                "reconciliations": final_reconciliations,
            },
            "metrics": {
                "llm_tokens_in": site["metrics"].get("tokens_in", 0),
                "llm_tokens_out": site["metrics"].get("tokens_out", 0),
                "usd_cost": sum(call.get("usd_cost", 0.0) for call in site["metrics"].get("model_calls", [])),
                "latency_ms": site["metrics"].get("latency_ms", 0),
                "model_calls": site["metrics"].get("model_calls", []),
            },
            "run_metadata": {
                "run_id": state["job_id"],
                "prompt_hash": site.get("prompt_hash", "unknown"),
                "scraper_version": SCRAPER_VERSION,
                "created_at": _utc_now(),
            },
            "_internal_lat": site["base_info"]["lat"],
            "_internal_lon": site["base_info"]["lon"],
        }
        final_records.append(record)

    return {"final_records": final_records}


def deduplication_node(state: PipelineState) -> Dict:
    if state.get("errors"):
        return {}
    logger.info("Graph Node: deduplication_node")

    deduped = deduplicate_final_records(state.get("final_records", []))
    for record in deduped:
        record.pop("_internal_lat", None)
        record.pop("_internal_lon", None)
    return {"final_records": deduped}


def build_quarry_graph():
    workflow = StateGraph(PipelineState)
    workflow.add_node("discover", discovery_node)
    workflow.add_node("enrich", enrichment_node)
    workflow.add_node("reconcile", reconciliation_node)
    workflow.add_node("deduplicate", deduplication_node)

    workflow.set_entry_point("discover")
    workflow.add_edge("discover", "enrich")
    workflow.add_edge("enrich", "reconcile")
    workflow.add_edge("reconcile", "deduplicate")
    workflow.add_edge("deduplicate", END)

    return workflow.compile()