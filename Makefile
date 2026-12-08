.PHONY: up down reset test lint audit queries demo postman idswyft-check logs

up:             ## Start everything, then open http://localhost:8088
	@./scripts/init-env.sh
	docker compose up --build --detach --wait

down:           ## Stop everything (the data stays)
	docker compose down

reset:          ## Stop everything and delete the data; the next "make up" starts from the sample data
	docker compose down --volumes

test:           ## Run every test on a throwaway database
	docker compose -f docker-compose.test.yml down --volumes
	docker compose -f docker-compose.test.yml run --build --rm api-tests
	docker compose -f docker-compose.test.yml run --build --rm wallet-tests
	docker compose -f docker-compose.test.yml run --build --rm backoffice-tests
	docker compose -f docker-compose.test.yml down --volumes

lint:           ## Check the Python code
	docker run --rm -v "$(CURDIR)":/src:ro -w /src ghcr.io/astral-sh/ruff:0.17.6 check --no-cache .

audit:          ## Look for committed secrets and for dependencies with known vulnerabilities
	docker run --rm -v "$(CURDIR)":/repo:ro ghcr.io/gitleaks/gitleaks:v8.30.1 git /repo --no-banner --redact
	docker run --rm -v "$(CURDIR)":/src:ro python:3.13-slim sh -c 'pip install -q --root-user-action=ignore pip-audit && for s in api wallet sandbox backoffice; do pip-audit -r /src/services/$$s/requirements.txt || exit 1; done'
	docker run --rm -v "$(CURDIR)/web":/src:ro -w /src node:22-alpine npm audit --audit-level=high

queries:        ## Run the three queries from Task 1
	@docker compose exec -T db sh -c 'psql -U postgres -d "$$POSTGRES_DB" -f /queries.sql'

demo:           ## Walk through the API: create, invalid, cancel, queries, rate limit
	@./scripts/demo.sh

postman:        ## Run the Postman collection against the running service
	@docker run --rm --network wiremit_edge -v "$(CURDIR)/web/public":/etc/newman:ro postman/newman:alpine run wiremit.postman_collection.json \
		--env-var baseUrl=http://nginx:8080 --env-var "password=$$(grep '^DEMO_PASSWORD=' .env | cut -d= -f2-)"

idswyft-check:  ## Are identity checks connected to a real Idswyft?
	@docker compose exec -T wallet python -m app.check_idswyft

logs:
	docker compose logs --follow --tail 50
