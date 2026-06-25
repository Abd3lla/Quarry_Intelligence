import os
import requests
import json
import datetime
import math
import time
import logging
from sqlalchemy.orm import Session
from models import Job, Site
from thefuzz import fuzz
from scraper import get_trust_modifier
import random

logger = logging.getLogger(__name__)

SERPER_API_KEY = os.getenv("SERPER_API_KEY")
USER_AGENT = "QuarryExtractionPipeline/2.0"

OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]


def haversine(lat1, lon1, lat2, lon2):
    """Calculate distance in km between two coordinates."""
    R = 6371.0
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def deduplicate_osm_results(elements):
    """Deduplicate raw OSM features by name and proximity."""
    deduped = []
    for el in elements:
        if not el.get("name"):
            continue

        matched = False
        for existing in deduped:
            dist = haversine(existing["lat"], existing["lon"], el["lat"], el["lon"])
            name_ratio = fuzz.ratio(existing["name"].lower(), el["name"].lower())
            if dist < 1.5 and name_ratio > 82:
                if el.get("version", 1) > existing.get("version", 1):
                    existing.update(el)
                matched = True
                break
        if not matched:
            deduped.append(el)

    logger.info(f"Deduplicated OSM results from {len(elements)} to {len(deduped)} quarries.")
    return deduped


def deduplicate_final_records(records):
    """Cross-reference and merge enriched records spatially before DB insertion."""
    deduped = []
    for rec in records:
        matched = False
        for existing in deduped:
            dist = haversine(existing["_internal_lat"], existing["_internal_lon"], rec["_internal_lat"], rec["_internal_lon"])
            name1 = existing["extraction"].get("official_name", {}).get("value") or ""
            name2 = rec["extraction"].get("official_name", {}).get("value") or ""

            if dist < 1.5 and fuzz.ratio(name1.lower(), name2.lower()) > 82:
                matched = True
                existing_source_ids = {s["source_id"] for s in existing["provenance"]["sources"]}
                for source in rec["provenance"]["sources"]:
                    if source["source_id"] not in existing_source_ids:
                        existing["provenance"]["sources"].append(source)
                existing["provenance"]["reconciliations"].extend(rec["provenance"].get("reconciliations", []))
                break

        if not matched:
            deduped.append(rec)
    return deduped


def calculate_osm_confidence(version: int, timestamp_str: str) -> float:
    base = 0.58
    version_bonus = min((version - 1) * 0.04, 0.18)
    base += version_bonus

    if timestamp_str:
        try:
            dt = datetime.datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
            age_years = (datetime.datetime.now(datetime.timezone.utc) - dt).days / 365.0
            if age_years > 5:
                base -= min((age_years - 5) * 0.06, 0.35)
            elif age_years < 1:
                base += 0.08
        except Exception:
            pass

    return round(max(0.1, min(base, 0.9)), 2)


def find_quarries(lat: float, lon: float, radius_km: float):
    radius_m = int(radius_km * 1000)
    query = f"""
    [out:json][timeout:90];
    (
        nwr["landuse"="quarry"](around:{radius_m},{lat},{lon});
        nwr["industrial"="quarry"](around:{radius_m},{lat},{lon});
    );
    out center tags meta;
    """
    headers = {"User-Agent": USER_AGENT}
    last_error = None
    MAX_RETRIES = 3

    for url in OVERPASS_URLS:
        for attempt in range(MAX_RETRIES):
            jitter = random.uniform(0.5, 2.0) * (attempt + 1)  # grows with each retry
            if attempt > 0:
                logger.info(f"Retry {attempt}/{MAX_RETRIES - 1} for {url}, waiting {jitter:.1f}s...")
                time.sleep(jitter)
            try:
                logger.info(f"Querying Overpass mirror: {url} (attempt {attempt + 1})")
                response = requests.post(url, data=query, headers=headers, timeout=60)
                response.raise_for_status()
                elements = response.json().get("elements", [])

                results = []
                for element in elements:
                    qlat = element.get("lat") or element.get("center", {}).get("lat")
                    qlon = element.get("lon") or element.get("center", {}).get("lon")
                    tags = element.get("tags", {})
                    name = tags.get("name") or tags.get("operator")
                    if qlat is None or qlon is None or not name:
                        continue

                    distance_km = haversine(lat, lon, qlat, qlon)
                    if distance_km > radius_km + 0.25:
                        continue

                    results.append({
                        "id": element.get("id"),
                        "type": element.get("type"),
                        "name": name,
                        "timestamp": element.get("timestamp"),
                        "version": element.get("version", 1),
                        "lat": qlat,
                        "lon": qlon,
                        "distance_km": round(distance_km, 3),
                        "tags": tags,
                    })

                return deduplicate_osm_results(results)

            except requests.exceptions.Timeout as e:
                logger.warning(f"Timeout on {url} (attempt {attempt + 1}/{MAX_RETRIES})")
                last_error = e
            except requests.exceptions.RequestException as e:
                logger.warning(f"Request error on {url} (attempt {attempt + 1}/{MAX_RETRIES}): {e}")
                last_error = e
            except Exception as e:
                logger.warning(f"Unexpected error on {url} (attempt {attempt + 1}/{MAX_RETRIES}): {e}")
                last_error = e

        logger.warning(f"All {MAX_RETRIES} attempts failed for {url}, trying next mirror...")

    raise Exception(f"All Overpass mirrors exhausted. Technical reason: {last_error}")

def get_city_from_coords(lat: float, lon: float):
    try:
        time.sleep(1)
        url = f"https://nominatim.openstreetmap.org/reverse?format=json&lat={lat}&lon={lon}"
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=5)
        if resp.status_code == 200:
            addr = resp.json().get("address", {})
            return addr.get("city") or addr.get("town") or addr.get("village") or addr.get("municipality") or addr.get("county")
    except Exception:
        pass
    return None

def search_quarry_web(name: str, city: str):
    if not SERPER_API_KEY:
        return []
    query = f"{name} \"{city}\""
    for attempt in range(3):
        try:
            response = requests.post(
                "https://google.serper.dev/search",
                headers={'X-API-KEY': SERPER_API_KEY, 'Content-Type': 'application/json'},
                data=json.dumps({"q": query}),
                timeout=10
            )
            response.raise_for_status()
            links = [r['link'] for r in response.json().get('organic', []) if 'link' in r]
            logger.debug(f"Serper query={query!r} attempt={attempt+1} → {len(links)} results ({len(response.content)}B)")
            if links:
                return links
        except Exception as e:
            logger.warning(f"Serper attempt {attempt+1}/3 failed for {name!r}: {e}")
        if attempt < 2:
            sleep = 0.5 * (2 ** attempt) + random.uniform(0.1, 0.5)
            logger.info(f"Serper retrying in {sleep:.1f}s (attempt {attempt+1}/3)")
            time.sleep(sleep)
    return []

class Reconciler:
    def __init__(self, sources_meta):
        self.fields = {}
        self.sources_meta = {s["source_id"]: s.get("trust_tier", "unknown") for s in sources_meta}

    def add_candidate(self, field, value, source_id, score, evidence=None, abstain_reason=None):
        self.fields.setdefault(field, []).append({
            "value": value,
            "source_id": source_id,
            "score": float(score or 0.0),
            "evidence": evidence or [],
            "abstain_reason": abstain_reason,
        })

    def add_array_candidates(self, field, array_data, source_id):
        self.fields.setdefault(field, [])
        for item in array_data:
            self.fields[field].append({
                "value": item.get("value"),
                "source_id": source_id,
                "score": float(item.get("confidence", 0.0) or 0.0),
                "evidence": item.get("evidence", []),
                "abstain_reason": item.get("abstain_reason"),
            })

    def _calculate_consensus(self, candidates):
        if not candidates:
            return None

        groups = []
        for cand in candidates:
            if not cand["value"] or str(cand["value"]).lower() in {"null", "unknown"}:
                continue

            matched = False
            for group in groups:
                if fuzz.ratio(str(group["value"]).lower(), str(cand["value"]).lower()) > 85:
                    group["sources"].append(cand)
                    group["evidence"].extend(cand["evidence"])
                    matched = True
                    break
            if not matched:
                groups.append({"value": cand["value"], "sources": [cand], "evidence": list(cand["evidence"])})

        if not groups:
            return None

        for group in groups:
            evidenced_sources = [s for s in group["sources"] if s.get("evidence")]
            if not evidenced_sources:
                group["final_score"] = 0.0
                continue

            base_score = max(s["score"] for s in evidenced_sources)
            agreement_boost = (len({s["source_id"] for s in evidenced_sources}) - 1) * 0.08
            trust_boost = sum(get_trust_modifier(self.sources_meta.get(s["source_id"])) for s in evidenced_sources)
            group["final_score"] = round(max(0.0, min(base_score + agreement_boost + trust_boost, 1.0)), 2)

        return max(groups, key=lambda x: x["final_score"])

    def _reconciliation(self, field, winner_group):
        candidates = self.fields.get(field, [])
        if len(candidates) <= 1 or not winner_group:
            return None
        return {
            "field": field,
            "candidates": [{"value": c["value"], "source_id": c["source_id"], "score": c["score"]} for c in candidates],
            "winner_source_id": winner_group["sources"][0]["source_id"],
            "reason": f"Selected highest grounded consensus score {winner_group['final_score']:.2f} across {len(winner_group['sources'])} candidate(s).",
        }

    def resolve(self):
        extraction = {}
        reconciliations = []

        for field in ["official_name", "site_type", "description", "operational_status"]:
            winner_group = self._calculate_consensus(self.fields.get(field, []))
            if not winner_group or winner_group.get("final_score", 0.0) <= 0:
                reason = "no_recent_evidence" if field == "operational_status" else "no_data"
                extraction[field] = {"value": None, "confidence": 0.0, "abstain_reason": reason, "evidence": []}
                continue

            extraction[field] = {
                "value": winner_group["value"],
                "confidence": winner_group["final_score"],
                "evidence": winner_group["evidence"],
            }
            reconciliation = self._reconciliation(field, winner_group)
            if reconciliation:
                reconciliations.append(reconciliation)

        for field in ["materials_produced", "certifications"]:
            groups = []
            remaining = list(self.fields.get(field, []))
            while remaining:
                winner = self._calculate_consensus(remaining)
                if not winner or winner.get("final_score", 0.0) <= 0:
                    break
                groups.append({
                    "value": winner["value"],
                    "confidence": winner["final_score"],
                    "evidence": winner["evidence"],
                })
                remaining = [c for c in remaining if fuzz.ratio(str(c.get("value", "")).lower(), str(winner["value"]).lower()) <= 85]
            extraction[field] = groups[:10]

        return extraction, reconciliations


def process_job_task(job_id: str, db: Session):
    logger.info(f"--- Started LangGraph Engine for job: {job_id} ---")
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        return

    try:
        from graph import build_quarry_graph

        job.status = "running"
        db.commit()

        initial_state = {
            "job_id": job_id,
            "input_data": {"lat": job.latitude, "lon": job.longitude, "radius": job.radius_km},
            "budget_usd": job.max_usd_cost,   # None = no limit
            "budget_exhausted": False,
            "raw_sites": [],
            "enriched_sites": [],
            "final_records": [],
            "errors": [],
            "metrics": {"tokens_in": 0, "tokens_out": 0, "latency_ms": 0, "model_calls": []},
        }

        workflow = build_quarry_graph()
        final_state = workflow.invoke(initial_state)

        if final_state.get("errors"):
            raise Exception(f"Graph Execution Failure: {final_state['errors'][0]}")

        records = final_state.get("final_records", [])
        logger.info(f"Writing {len(records)} reconciled records to database.")

        for record in records:
            status_val = record["extraction"].get("operational_status", {}).get("value") or "Unknown"
            name_val = record["extraction"].get("official_name", {}).get("value") or "Unknown"

            db_site = Site(
                site_id=record["site_id"],
                job_id=job.id,
                name=name_val,
                status=status_val,
                record_data=record,
            )
            db.add(db_site)

        job.status = "completed"
        db.commit()

    except Exception as e:
        logger.exception(f"Job {job_id} failed gracefully:")
        job.status = "failed"
        job.error_message = str(e)
        db.commit()