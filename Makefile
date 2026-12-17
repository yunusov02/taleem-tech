# From the folder `backend`, where all of them run.
PYTHON = cd backend && venv/bin/python


run:
	$(PYTHON) -m uvicorn main:app --reload --host localhost --port 8000


# Creates the coming lessons every night.
worker:
	$(PYTHON) -m celery -A apps.worker worker --beat --schedule /tmp/tizm-beat --loglevel info


# The interface: http://localhost:5173, the API must be running.
web:
	cd frontend && npm run dev


# The TypeScript client of the API. Run it after every change of the API.
client:
	$(PYTHON) -m scripts.openapi ../frontend/openapi.json
	cd frontend && npm run client


migrate:
	$(PYTHON) -m alembic upgrade head


makemigrations:
	$(PYTHON) -m alembic revision --autogenerate -m "$(m)"


# Demo centres with three months of work. Only for an empty database.
demo:
	$(PYTHON) -m fake_data.main


shell:
	$(PYTHON) -i main.py


test:
	$(PYTHON) -m pytest


database:
	psql -U postgres -h localhost -p 5432 -d tizm

# .PHONY: run activate migrate makemigrations shell test