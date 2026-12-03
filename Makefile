# Atajos operativos seguros sobre Docker Compose para NexoFlow
# Nota: No se incluye ningún comando destructivo sobre volúmenes (down -v).

.PHONY: up down ps logs migrate createsuperuser test-backend test-frontend lint build

up:
	docker compose up -d --build

down:
	docker compose down

ps:
	docker compose ps

logs:
	docker compose logs -f --tail=100

migrate:
	docker compose exec backend python manage.py migrate --noinput

createsuperuser:
	docker compose exec backend python manage.py createsuperuser

test-backend:
	docker compose exec -T backend pytest -v

test-frontend:
	docker compose exec -T frontend npm test

lint:
	docker compose exec -T backend ruff check .
	docker compose exec -T backend ruff format --check .
	docker compose exec -T backend bandit -r apps config -q
	docker compose exec -T frontend npm run lint
	docker compose exec -T frontend npm run format:check
	docker compose exec -T frontend npm run typecheck

build:
	docker compose build
