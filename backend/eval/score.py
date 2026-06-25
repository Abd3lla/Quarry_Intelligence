import json
import os
import sys
import time
from typing import Any, Dict, List, Optional

import requests
from thefuzz import fuzz

API_URL = os.getenv("API_URL", "http://localhost:8000/api")
POLL_SECONDS = int(os.getenv("EVAL_POLL_SECONDS", "5"))
TIMEOUT_SECONDS = int(os.getenv("EVAL_TIMEOUT_SECONDS", "900"))

REQUIRED_TOP_LEVEL = {"site_id", "schema_version", "input", "extraction", "provenance", "metrics", "run_metadata"}
REQUIRED_METRICS = {"llm_tokens_in", "llm_tokens_out", "usd_cost", "latency_ms", "model_calls"}
REQUIRED_RUN_METADATA = {"run_id", "prompt_hash", "scraper_version", "created_at"}


def load_ground_truth() -> Dict[str, Any]:
    with open("eval/ground_truth.json", "r", encoding="utf-8") as f:
        return json.load(f)


def wait_for_api() -> None:
    deadline = time.time() + 60
    while time.time() < deadline:
        try:
            response = requests.get(f"{API_URL}/health", timeout=5)
            if response.status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(2)
    raise RuntimeError(f"API did not become healthy at {API_URL}")


def submit_job(input_payload: Dict[str, Any]) -> str:
    response = requests.post(f"{API_URL}/jobs", json=input_payload, timeout=30)
    response.raise_for_status()
    return response.json()["job_id"]


def wait_for_job(job_id: str) -> Dict[str, Any]:
    deadline = time.time() + TIMEOUT_SECONDS
    last_info = {}
    while time.time() < deadline:
        response = requests.get(f"{API_URL}/jobs/{job_id}", timeout=30)
        response.raise_for_status()
        last_info = response.json()
        if last_info["status"] not in {"pending", "running"}:
            return last_info
        time.sleep(POLL_SECONDS)
    raise TimeoutError(f"Job {job_id} did not finish within {TIMEOUT_SECONDS}s. Last state: {last_info}")


def fetch_sites(job_id: str) -> List[Dict[str, Any]]:
    response = requests.get(f"{API_URL}/sites", params={"job_id": job_id, "limit": 100}, timeout=30)
    response.raise_for_status()
    return response.json()


def best_site_match(expected: Dict[str, Any], sites: List[Dict[str, Any]]):
    best = None
    best_score = 0
    expected_name = expected["expected_name"].lower()
    for site in sites:
        extracted_name = (site.get("extraction", {}).get("official_name", {}).get("value") or "").lower()
        score = fuzz.partial_ratio(expected_name, extracted_name)
        if score > best_score:
            best = site
            best_score = score
    return best, best_score


def has_grounded_value(field: Any) -> bool:
    return isinstance(field, dict) and field.get("value") is not None and bool(field.get("evidence"))


def validate_record_shape(site: Dict[str, Any]) -> List[str]:
    errors = []
    missing = REQUIRED_TOP_LEVEL - set(site.keys())
    if missing:
        errors.append(f"missing top-level keys: {sorted(missing)}")
    if site.get("schema_version") != "2.0.0":
        errors.append("schema_version must be 2.0.0")

    extraction = site.get("extraction", {})
    provenance = site.get("provenance", {})
    metrics = site.get("metrics", {})
    run_metadata = site.get("run_metadata", {})

    if not isinstance(provenance.get("sources"), list) or not provenance.get("sources"):
        errors.append("provenance.sources must be non-empty")
    if REQUIRED_METRICS - set(metrics.keys()):
        errors.append("metrics block is incomplete")
    if REQUIRED_RUN_METADATA - set(run_metadata.keys()):
        errors.append("run_metadata block is incomplete")

    for field in ["official_name", "site_type"]:
        if not has_grounded_value(extraction.get(field)):
            errors.append(f"{field} must have a value and evidence")

    location = extraction.get("location_verification", {})
    if not {"is_verified", "confidence", "method"}.issubset(location.keys()):
        errors.append("location_verification is incomplete")

    return errors


def material_hit(expected_materials: List[str], site: Dict[str, Any]) -> Dict[str, bool]:
    extracted = [str(item.get("value", "")).lower() for item in site.get("extraction", {}).get("materials_produced", [])]
    return {mat: any(mat.lower() in value or value in mat.lower() for value in extracted) for mat in expected_materials}


def status_matches(expected_status: Optional[str], site: Dict[str, Any]) -> bool:
    if expected_status is None:
        return True
    actual = site.get("extraction", {}).get("operational_status", {}).get("value")
    return actual == expected_status


def run_eval() -> int:
    wait_for_api()
    gt_data = load_ground_truth()
    summary = {"cases": [], "total_expected": 0, "matched": 0, "status_ok": 0, "materials_ok": 0, "shape_ok": 0}

    for case in gt_data["test_cases"]:
        print(f"\nRunning eval case {case['id']}: {case['input']}", flush=True)
        job_id = submit_job(case["input"])
        job_info = wait_for_job(job_id)
        if job_info["status"] == "failed":
            print(f"  FAIL job failed: {job_info.get('error_message')}", flush=True)
            summary["cases"].append({"id": case["id"], "job_id": job_id, "status": "failed", "error": job_info.get("error_message")})
            continue

        sites = fetch_sites(job_id)
        print(f"  Found {len(sites)} site record(s).", flush=True)
        case_result = {"id": case["id"], "job_id": job_id, "sites_found": len(sites), "expectations": []}

        for expected in case["expected_sites"]:
            summary["total_expected"] += 1
            best, score = best_site_match(expected, sites)
            min_score = expected.get("min_name_score", 80)
            matched = best is not None and score >= min_score
            shape_errors = validate_record_shape(best) if matched else ["no matched site"]
            status_ok = bool(matched and status_matches(expected.get("expected_status"), best))
            material_checks = material_hit(expected.get("expected_materials", []), best or {})
            materials_ok = bool(matched and all(material_checks.values()))
            shape_ok = matched and not shape_errors

            summary["matched"] += int(matched)
            summary["status_ok"] += int(status_ok)
            summary["materials_ok"] += int(materials_ok)
            summary["shape_ok"] += int(shape_ok)

            expectation_result = {
                "expected_name": expected["expected_name"],
                "best_name_score": score,
                "matched": matched,
                "status_ok": status_ok,
                "materials": material_checks,
                "shape_errors": shape_errors,
            }
            case_result["expectations"].append(expectation_result)
            print(f"  {'PASS' if matched else 'FAIL'} name match {expected['expected_name']} score={score}", flush=True)
            print(f"  {'PASS' if status_ok else 'FAIL'} status", flush=True)
            print(f"  {'PASS' if materials_ok else 'FAIL'} materials {material_checks}", flush=True)
            print(f"  {'PASS' if shape_ok else 'FAIL'} schema/grounding {shape_errors}", flush=True)

        summary["cases"].append(case_result)

    total = max(summary["total_expected"], 1)
    summary["scores"] = {
        "site_recall": summary["matched"] / total,
        "status_accuracy": summary["status_ok"] / total,
        "materials_accuracy": summary["materials_ok"] / total,
        "shape_accuracy": summary["shape_ok"] / total,
    }
    print("\nEvaluation summary:")
    print(json.dumps(summary["scores"], indent=2))

    os.makedirs("eval", exist_ok=True)
    with open("eval/latest_report.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    required = all(value >= 0.8 for value in summary["scores"].values())
    return 0 if required else 1


if __name__ == "__main__":
    sys.exit(run_eval())
