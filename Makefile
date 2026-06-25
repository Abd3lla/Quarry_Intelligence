.PHONY: bootstrap up down logs test eval extract health clean

API_URL ?= http://localhost:8000/api
LAT ?= 38.9342
LON ?= -104.8886
RADIUS_KM ?= 1
MAX_USD_COST ?=

bootstrap:
	docker compose build

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f backend

health:
	curl -fsS $(API_URL)/health

test:
	docker compose run --rm backend pytest tests -vv

eval:
	docker compose up -d backend
	docker compose exec backend python eval/score.py

extract:
	curl -fsS -X POST $(API_URL)/jobs \
		-H "Content-Type: application/json" \
		-d '{"latitude":$(LAT),"longitude":$(LON),"radius_km":$(RADIUS_KM)}'

job-status:
	curl -fsS $(API_URL)/jobs/$(JOB_ID)

job-results:
	curl -fsS $(API_URL)/sites?job_id=$(JOB_ID)

clean:
	docker compose down -v

