# Quarry Extraction Pipeline

A Docker Compose application that, given a coordinate and radius, discovers quarry sites and returns grounded, schema-shaped records with per-field evidence and source provenance.

---

## API Keys
 
### Gemini (LLM extraction)
 
- Go to [https://aistudio.google.com/apikey](https://aistudio.google.com/apikey) and create an API key.

### Serper (web search)
 
- Sign up at [https://serper.dev](https://serper.dev). The free tier includes **2 500 searches**.

## Quick Start

Create a `.env` file at the repository root (see `.env.example`):

```sh
GEMINI_API_KEY=your_google_gemini_api_key
SERPER_API_KEY=your_serper_key
LOG_LEVEL=INFO   # set to DEBUG for full scraper and LLM traces
```

Then:

```sh
make bootstrap   # build Docker images
make up          # start API + UI
```

- **UI**: `http://localhost:3000`
- **API + Swagger**: `http://localhost:8000/docs`

---

## Make Targets

```sh
make bootstrap                              # Build Docker images
make up                                     # Start API and UI
make down                                   # Stop services
make health                                 # Check API health endpoint
make extract LAT="..." LON="..." RADIUS_KM="..."   # Submit a job from the CLI
make job-status JOB_ID="..."                # Poll job status
make job-results JOB_ID="..."               # Fetch completed site records
make test                                   # Run backend regression tests in Docker
make eval                                   # Run the real-quarry eval suite (requires make up)
make logs                                   # Follow backend logs
make clean                                  # Stop services and remove persisted DB volume
```

---

## Architecture

### Component and Data Flow

```mermaid
flowchart LR
    subgraph UI ["Frontend (Next.js · port 3000)"]
        P1[Job submission]
        P2[Job detail]
        P3[Site directory]
    end
 
    subgraph API ["Backend (FastAPI · port 8000)"]
        R[Routes]
        BG[Background task]
        DB[(SQLite)]
    end
 
    subgraph Pipeline ["LangGraph Pipeline"]
        G[graph.py]
    end
 
    P1 -->|POST /api/jobs| R
    P2 -->|GET /api/jobs/:id| R
    P3 -->|GET /api/sites| R
    R --> DB
    R --> BG
    BG --> G
    G -->|write records| DB
```
 
### LangGraph Pipeline
 
```mermaid
flowchart TD
    IN([lat · lon · radius]) --> N1
 
    subgraph N1 ["① Discovery"]
        D1[Overpass QL query\n3 mirrors with retry]
        D2[Reverse geocode\nNominatim]
        D3[OSM deduplication\ndist + name similarity]
        D1 --> D2 --> D3
    end
 
    subgraph N2 ["② Enrichment"]
        E1[Serper web search]
        E2[Safe scrape\nHTML + PDF]
        E3{Budget\nremaining?}
        E4[Gemini Flash Lite\nextraction]
        E5[Deterministic\nregex fallback]
        E1 --> E2 --> E3
        E3 -->|yes| E4
        E3 -->|no| E5
    end
 
    subgraph N3 ["③ Reconciliation"]
        R1[Group candidates\nby field]
        R2[Score by evidence\n+ trust tier + consensus]
        R3[Abstain if no\ngrounded evidence]
        R1 --> R2 --> R3
    end
 
    subgraph N4 ["④ Deduplication"]
        DD[Cross-record merge\ndist + name similarity]
    end
 
    N1 --> N2 --> N3 --> N4
    N4 --> OUT([Grounded site records])
```
### Pipeline Stages

**1 — Discovery**
Queries three Overpass API mirrors with a composite QL query covering `landuse=quarry` and `industrial=quarry`. Results are normalised and deduplicated by name similarity (fuzzy match > 82) and geographic proximity (< 1.5 km). Each site is reverse-geocoded with Nominatim to retrieve a city name for downstream search queries.

**2 — Enrichment**
For each discovered site, the enrichment node:
- Records the OSM feature as a provenance source with a content hash.
- Runs a Serper web search (`{name} "{city}"`) and collects up to 3 scrapeable URLs.
- Safely fetches each URL (see Crawling Practices below), handling HTML and PDF equally.
- Calls the LLM extractor on the page text, or falls back to deterministic regex if the LLM is unavailable or the per-job budget cap is reached.

**3 — Extraction**
Two layers:
- **Gemini Flash Lite** (when `GEMINI_API_KEY` is set): structured extraction with a typed prompt. Returns per-field values with character-level evidence spans.
- **Deterministic fallback**: regex-based extraction of quarry names, materials, and operational status signals. Always available; always grounded (returns `null` with `abstain_reason` rather than guessing).

The budget gate (`max_usd_cost`) is enforced before each LLM call using a token estimate. Once the cumulative spend would exceed the limit, all remaining calls switch permanently to the deterministic fallback for that job.

**4 — Reconciliation**
Groups field candidates across all sources. Requires evidence for any non-null value. Scores by:
- Base confidence from the source (OSM version/age formula, LLM-reported confidence).
- Agreement boost (+0.08 per additional agreeing source).
- Trust tier modifier: `official` (+0.15) → `directory` (+0.03) → `news` (0) → `unknown` (−0.05).

Abstains (returns `value: null`) when no evidenced candidate clears the threshold.

**5 — Deduplication**
Cross-references enriched records spatially (< 1.5 km + name similarity > 82) before DB insertion. Merges provenance sources from duplicate records so no evidence is lost.

---

## API Surface

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/api/jobs` | Submit `{ latitude, longitude, radius_km, max_usd_cost? }` → `{ job_id }` |
| `GET` | `/api/jobs` | Paginated job list ordered by creation time |
| `GET` | `/api/jobs/{id}` | Job status, aggregate LLM metrics, and result count |
| `GET` | `/api/sites` | Site list with `q` (name substring), `status`, `job_id`, and `skip`/`limit` pagination |
| `GET` | `/api/sites/{site_id}` | Full grounded site record with provenance |
| `GET` | `/api/health` | Queue depth, worker count, recent error rate |

Full schema at `http://localhost:8000/docs` once running.

---

## Output Schema

Every site record is a single JSON object. Fields either carry grounded evidence or explicitly abstain — a top-level `sources` list without co-located evidence does not count as grounding.

```json
{
  "site_id": "a3f8c1d2e4b5f6a7",
  "schema_version": "2.0.0",
  "input": { "latitude": 51.229, "longitude": -2.397, "radius_km": 10 },
  "extraction": {
    "official_name": {
      "value": "Whatley Quarry",
      "confidence": 0.91,
      "evidence": [{ "source_id": "src_web_0_1", "char_start": 128, "char_end": 142, "quote": "Whatley Quarry" }]
    },
    "operational_status": {
      "value": "Active",
      "confidence": 0.84,
      "evidence": [{ "source_id": "src_web_0_2", "char_start": 44, "char_end": 89, "quote": "currently operating limestone quarry" }]
    },
    "materials_produced": [
      { "value": "Limestone", "confidence": 0.88, "evidence": [...] }
    ],
    "operational_status_abstained": null,
    "site_type": { "value": "Quarry", "confidence": 0.76, "evidence": [...] },
    "description": { "value": null, "confidence": 0.0, "abstain_reason": "not_in_osm_tags", "evidence": [] }
  },
  "provenance": {
    "sources": [
      { "source_id": "src_osm_way_35206694", "url": "https://www.openstreetmap.org/way/35206694", "trust_tier": "directory", "fetched_at": "..." }
    ],
    "reconciliations": [...]
  },
  "metrics": {
    "llm_tokens_in": 1840,
    "llm_tokens_out": 312,
    "usd_cost": 0.00051,
    "latency_ms": 1240,
    "model_calls": [{ "model": "gemini-3.1-flash-lite", "purpose": "extraction", "tokens_in": 1840, "tokens_out": 312, "usd_cost": 0.00051 }]
  },
  "run_metadata": { "run_id": "...", "prompt_hash": "sha256:...", "scraper_version": "1.0.0", "created_at": "..." }
}
```

Abstaining on a field is valid and expected. `value: null` with an `abstain_reason` is not a failure — it means the system looked and chose not to guess.

---

## LLM Provider

| Variable | Default | Effect |
|----------|---------|--------|
| `LLM_PROVIDER` | `auto` | `auto` picks Gemini when a key is present, Ollama otherwise |
| `GEMINI_API_KEY` | — | Enables Gemini |
| `GEMINI_MODEL` | `gemini-3.1-flash-lite` | Model name passed to the SDK |

**Why Flash Lite?** It's fast, cheap (inputs at $0.25/M tokens), and extraction-quality tasks don't require a frontier model. The deterministic fallback means the system remains functional even without any LLM key.

**Budget cap**: pass `max_usd_cost` in the job request to set a per-job spending limit. The enrichment node estimates token cost before each call. Once cumulative spend would exceed the cap, the node switches to the deterministic fallback for all remaining URLs in that job — no LLM call is ever made that would breach the limit.

---

## Crawling Practices

The scraper is deliberately conservative:

- **HTTPS only.** Any non-HTTPS URL is rejected before a connection is made.
- **Private network rejection.** Loopback, RFC-1918, link-local, and reserved addresses are blocked (SSRF prevention).
- **`robots.txt` compliance.** Fetched with a 5-second timeout via `requests` (not `urllib`, which has no timeout). `401`/`403` on robots.txt is treated as disallow-all per RFC 9309. Redirects from the robots fetch are validated with the same safety check and must stay on the same host.
- **Redirect safety.** Redirects are followed but the final URL is re-validated with `is_safe_url`. Cross-host redirects are blocked.
- **`Retry-After` respect.** Honoured with a capped wait (max 60 s) plus jitter.
- **Jitter.** A random 0.5–2.0 s delay is added before every fetch.
- **Size cap.** Downloads stop at 3 MB. PDF extraction is capped at 25 pages.
- **Content cleaning.** `script`, `style`, `nav`, `footer`, `header`, `aside`, and `noscript` tags are stripped before text extraction.
- **Real `User-Agent`.** `QuarryExtractionPipeline/2.0` is sent on every request.

---

## Evaluation

```sh
make up
make eval
```

The eval suite (`backend/eval/ground_truth.json`) tests five real quarry cases against live pipeline output:

| Case | Coordinates | Expected signal | Source |
|------|-------------|-----------------|--------|
| Whatley Quarry | `51.2294, -2.3977` | Active limestone | [Wikipedia](https://en.wikipedia.org/wiki/Whatley_Quarry) |
| Tytherington Quarry | `51.5962, -2.4932` | Active limestone | [Wikipedia](https://en.wikipedia.org/wiki/Tytherington_Quarry) |
| Horton Quarry | `54.1439, -2.3132` | Active limestone | [Wikipedia](https://en.wikipedia.org/wiki/Horton_Quarry) |
| Pikeview Quarry | `38.9342, -104.8886` | Disused limestone | [Wikipedia](https://en.wikipedia.org/wiki/Pikeview,_Colorado) |
| Glensanda Superquarry | `56.563, -5.543` | Active granite aggregates | [Wikipedia](https://en.wikipedia.org/wiki/Glensanda) |

**Metrics scored:**

- **Site recall** — was the expected quarry found in the output (fuzzy name match)?
- **Status accuracy** — does `operational_status.value` match the expected signal, where one is specified?
- **Materials accuracy** — does `materials_produced` contain the expected material?
- **Schema validity** — does every returned record carry the required fields?
- **Grounding** — does every non-null value have at least one non-empty `evidence` entry?

Results are written to `backend/eval/latest_report.json` after each run.

---

## Regression Tests

```sh
make test
```

Covers:
- Health endpoint response shape.
- Job submission and status transitions (`pending` → `running` → `completed`/`failed`).
- Reconciler consensus logic: agreement boost, trust tier weighting, abstention on weak evidence.
- Deduplication: spatial + name-similarity merge, provenance source union.

---

## Trade-offs

| Decision | Rationale | Cost |
|----------|-----------|------|
| OSM via Overpass for discovery | Free, global, structured geospatial data with quarry-specific tags | Uneven tagging — some real quarries are unnamed or missing |
| Serper + open web for enrichment | Reaches operator sites, planning docs, and regional directories that OSM doesn't cover | Pages can be stale; anti-bot controls block some useful sources |
| Gemini Flash Lite for extraction | Better than pure regex on messy HTML; fast and cheap enough for per-page calls | Requires an API key; adds latency per page |
| Deterministic regex fallback | System remains useful with no LLM key and gracefully degrades when budget is exhausted | Lower recall than LLM on ambiguous phrasing |
| Abstention over confident extraction | Stale or weak evidence produces `null` + `abstain_reason`, not a fabricated value | Some fields will be null on sparse sources |
| SQLite | Zero-dependency persistence, easy to run in Docker Compose | Not suitable for concurrent workers or large result sets |
| FastAPI background tasks | Simple, no extra infrastructure | No retry on crash; a durable queue (RQ, Celery, Dramatiq) would be better in production |
| Per-field grounding | Evidence is co-located with each value, not in a separate top-level sources list | Slightly more verbose schema |

---

## Known Limitations

- **Scanned PDFs.** Planning documents and environmental permits are often image scans. OCR is not implemented; those pages yield no text.
- **Anti-bot controls.** JavaScript-rendered pages and aggressive rate limiting can silently block enrichment from otherwise high-quality sources.
- **Conservative status extraction.** The pipeline prefers `null` + `abstain_reason: no_recent_evidence` over a confident but stale status claim. Some active quarries will show no status if evidence is ambiguous.
- **Single background worker.** Jobs run sequentially in a FastAPI background task. Submitting multiple large-radius jobs simultaneously will queue them, not parallelise them.
---

## What I Would Do Next

- **Add additional sources** — integrate Google Maps Places API and national quarry registries.
- **OCR for scanned PDFs** — integrate Tesseract or a vision model call for image-only documents.
- **Bounded parallel scraping** — per-host rate limiting with `asyncio` or a worker pool, so enrichment of many sites doesn't bottleneck on sequential fetches.
- **Richer source classifier** — expand trust tiers using known operator domain patterns, national geological survey registries, and planning authority URLs.
- **Durable job queue** — replace FastAPI background tasks with Redis/RQ or Dramatiq for retry, visibility, and concurrency.
- **JSON Schema CI gate** — validate every output record against the schema in the regression test suite, not just spot-check structure.
- **Raw content audit log** — store the fetched page content separately (keyed by `content_hash`) to enable extraction replay without re-scraping.
- **PostgreSQL for production** — replace SQLite with a proper database for concurrent writes and richer geospatial queries.