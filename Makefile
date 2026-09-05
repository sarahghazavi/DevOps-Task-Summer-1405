.PHONY: up down logs test unit ps

up:
	docker compose up -d --build

down:
	docker compose down -v

logs:
	docker compose logs -f --tail=100

ps:
	docker compose ps

unit:
	python tests/test_log_format.py -v

test: unit
	python tests/test_all.py -v
