VENV_DIR = venv
PYTHON = $(VENV_DIR)/bin/python
UVICORN = $(VENV_DIR)/bin/uvicorn


run:
	$(UVICORN) main:app --reload --host localhost --port 8000


migrate:
	$(PYTHON) -m alembic upgrade head


makemigrations:
	$(PYTHON) -m alembic revision --autogenerate -m "$(m)"


# Demo centres with three months of work. Only for an empty database.
demo:
	$(PYTHON) -m fake_data.main


shell:
	python3 -i main.py


test:
	$(PYTHON) -m pytest


database:
	psql -U postgres -h localhost -p 5432 -d tizm

# .PHONY: run activate migrate makemigrations shell test