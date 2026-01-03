VENV_DIR = venv
PYTHON = $(VENV_DIR)/bin/python
UVICORN = $(VENV_DIR)/bin/uvicorn


run:
	$(UVICORN)  src.main:app --reload --host localhost --port 8000


initialize_alemic:
	alembic init -t async migrations

migrate:
	alembic upgrade head


makemigrations:
	alembic revision --autogenerate -m "$(m)"


shell:
	python3 -i main.py


test:
	pytest tests/ -v --cov=backend --cov-report=html


database:
	psql -U postgres -h localhost -p 5432 -d taleem


organize:
	isort src/*.py
	black src/*.py


# .PHONY: run activate migrate makemigrations shell test