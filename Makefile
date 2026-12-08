.PHONY: up down reset test lint queries demo logs

up:             ## Start everything, then open http://localhost:8088
	@./scripts/init-env.sh
	docker compose up --build --detach --wait

down:           ## Stop everything (the data stays)
	docker compose down

reset:          ## Stop everything and delete the data; the next "make up" starts from the sample data
	docker compose down --volumes

test:           ## Run every test on a throwaway database
	docker compose -f docker-compose.test.yml run --build --rm api-tests
	docker compose -f docker-compose.test.yml run --build --rm backoffice-tests
	docker compose -f docker-compose.test.yml down --volumes

lint:           ## Check the Python code
	docker run --rm -v "$(CURDIR)":/src:ro -w /src ghcr.io/astral-sh/ruff:0.17.6 check --no-cache .

queries:        ## Run the three queries from Task 1
	@docker compose exec -T db sh -c 'psql -U postgres -d "$$POSTGRES_DB" -f /queries.sql'

demo:           ## Walk through the API: create, invalid, cancel, queries, rate limit
	@./scripts/demo.sh

logs:
	docker compose logs --follow --tail 50
