.PHONY: up down logs ps build test backup restore

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f

ps:
	docker compose ps

build:
	docker compose build

test:
	cd server && python -m ruff check app tests && python -m pytest -q
	cd client && npm run lint && npm run test && npm run build

backup:
	sh infrastructure/scripts/backup.sh

restore:
	sh infrastructure/scripts/restore.sh
