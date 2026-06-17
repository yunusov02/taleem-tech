# Taleem Tech Installation Guide

This project is a Python FastAPI application with SQLModel/SQLAlchemy,
Alembic migrations, PostgreSQL, Redis, server-rendered frontend templates,
SQLAdmin, and optional nginx/Docker deployment files.

## 1. Requirements

Install these tools before starting:

- Python 3.11 or newer
- PostgreSQL 15 or newer
- Redis 7 or newer
- Git
- `make` optional, but useful
- Docker and Docker Compose optional

On Ubuntu/Debian:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip postgresql postgresql-contrib redis-server git make
```

On macOS with Homebrew:

```bash
brew install python postgresql@15 redis git make
brew services start postgresql@15
brew services start redis
```

## 2. Clone the project

```bash
git clone <repository-url>
cd taleem-tech
```

If the project is already on your machine, enter the project directory:

```bash
cd /home/asilbek/Desktop/taleem-tech
```

## 3. Create the Python virtual environment

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Keep the virtual environment active while running project commands.

## 4. Create the environment file

Copy the example file:

```bash
cp .env.example .env
```

Edit `.env` and fill in real values:

```env
DB_USER=postgres
DB_PASSWORD=postgres
DB_NAME=taleem
DB_HOST=localhost
DB_PORT=5432

SECRET_KEY=replace_with_a_secure_secret_key

REDIS_HOST=localhost
REDIS_PORT=6379

ADMIN_USERNAME=admin
ADMIN_PASSWORD=admin123
```

Generate a secure `SECRET_KEY`:

```bash
openssl rand -hex 32
```

Important notes:

- The application reads `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`,
  `DB_NAME`, `REDIS_HOST`, `REDIS_PORT`, `ADMIN_USERNAME`,
  `ADMIN_PASSWORD`, and `SECRET_KEY` from `.env`.
- The database URL is built in `src/core/settings.py`.
- The `.env.example` uses `REDIS_PORT=6173`, but a normal local Redis
  installation usually listens on `6379`. Use the port your Redis service
  actually uses.

## 5. Install and configure PostgreSQL

Start PostgreSQL:

```bash
sudo systemctl enable postgresql
sudo systemctl start postgresql
```

Check that PostgreSQL is running:

```bash
sudo systemctl status postgresql
```

Create the database user and database.

If you want to use the default `postgres` user from the `.env` example:

```bash
sudo -u postgres psql
```

Inside the PostgreSQL shell:

```sql
ALTER USER postgres WITH PASSWORD 'postgres';
CREATE DATABASE taleem OWNER postgres;
\q
```

Or create a dedicated user:

```bash
sudo -u postgres psql
```

Inside the PostgreSQL shell:

```sql
CREATE USER taleem_user WITH PASSWORD 'strong_password_here';
CREATE DATABASE taleem OWNER taleem_user;
GRANT ALL PRIVILEGES ON DATABASE taleem TO taleem_user;
\q
```

Then update `.env`:

```env
DB_USER=taleem_user
DB_PASSWORD=strong_password_here
DB_NAME=taleem
DB_HOST=localhost
DB_PORT=5432
```

Test the database connection:

```bash
psql -U "$DB_USER" -h "$DB_HOST" -p "$DB_PORT" -d "$DB_NAME"
```

If your shell has not loaded `.env`, test with explicit values:

```bash
psql -U postgres -h localhost -p 5432 -d taleem
```

## 6. Install and configure Redis

Start Redis:

```bash
sudo systemctl enable redis-server
sudo systemctl start redis-server
```

Check Redis:

```bash
redis-cli ping
```

Expected output:

```text
PONG
```

Make sure `.env` matches your Redis host and port:

```env
REDIS_HOST=localhost
REDIS_PORT=6379
```

Redis is used by the authentication token blocklist in `src/db/redis.py`.

## 7. Run database migrations

Alembic is already configured in `alembic.ini` and `migrations/env.py`.
The migration connection is built from `.env`.

From the project root:

```bash
source venv/bin/activate
alembic upgrade head
```

To create a new migration after model changes:

```bash
alembic revision --autogenerate -m "describe_change"
```

Then apply it:

```bash
alembic upgrade head
```

The current migration files are stored in:

```text
migrations/versions/
```

## 8. Start the application

Run the FastAPI application from the project root:

```bash
source venv/bin/activate
uvicorn src.main:app --reload --host localhost --port 8000
```

Or use the Makefile:

```bash
make run
```

Open:

- Frontend: `http://localhost:8000/`
- API docs: `http://localhost:8000/api/v1/docs`
- ReDoc: `http://localhost:8000/api/v1/redoc`
- Admin panel: `http://localhost:8000/admin`

Admin login uses:

```env
ADMIN_USERNAME=admin
ADMIN_PASSWORD=admin123
```

Change these values in production.

## 9. Optional fake data

The repository includes fake data scripts under `src/fake_data/`.

After migrations are applied, run:

```bash
source venv/bin/activate
python -m src.fake_data.main
```

There is also a helper script:

```bash
bash scripts/init_fake_data.sh
```

## 10. Useful local commands

Run the app:

```bash
make run
```

Run migrations:

```bash
make migrate
```

Create a migration:

```bash
make makemigrations m="migration_message"
```

Open the database shell:

```bash
psql -U postgres -h localhost -p 5432 -d taleem
```

Format source files:

```bash
make organize
```

## 11. Docker installation

The repository includes Docker files in:

```text
docker/Dockerfile
docker/docker-compose.yml
docker/docker-compose.prod.yml
nginx/
```

Before using Docker, create `.env` in the repository root. For Docker, use
service names for internal hosts:

```env
DB_USER=postgres
DB_PASSWORD=postgres
DB_NAME=taleem_db
DB_HOST=db
DB_PORT=5432

SECRET_KEY=replace_with_a_secure_secret_key

REDIS_HOST=redis
REDIS_PORT=6379

ADMIN_USERNAME=admin
ADMIN_PASSWORD=admin123

POSTGRES_DB=taleem_db
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
REDIS_PASSWORD=redis_password
```

Important Docker notes:

- The Python settings do not use `DATABASE_URL`; they use the individual
  `DB_*` variables from `.env`.
- `docker/docker-compose.yml` currently comments out the Redis service, but
  the application imports Redis settings and token blocklist code. Enable
  Redis in Compose or run Redis separately.
- The Compose file is inside `docker/`, while the Dockerfile copies
  `requirements.txt` and project source files. If running Compose from the
  repository root, use a command that points at the Compose file:

```bash
docker compose -f docker/docker-compose.yml up --build
```

If the build cannot find `requirements.txt`, adjust the Compose build context
to the repository root:

```yaml
app:
  build:
    context: ..
    dockerfile: docker/Dockerfile
```

Then run:

```bash
docker compose -f docker/docker-compose.yml up --build
```

To run in the background:

```bash
docker compose -f docker/docker-compose.yml up -d --build
```

To apply migrations manually inside the app container:

```bash
docker compose -f docker/docker-compose.yml exec app alembic upgrade head
```

To stop containers:

```bash
docker compose -f docker/docker-compose.yml down
```

To remove database volumes as well:

```bash
docker compose -f docker/docker-compose.yml down -v
```

## 12. Production notes

For production:

- Use a strong `SECRET_KEY`.
- Use strong database and admin passwords.
- Do not expose PostgreSQL or Redis ports publicly.
- Set `DB_HOST` to the real database host.
- Set `REDIS_HOST` to the real Redis host.
- Put the app behind nginx or another reverse proxy.
- Configure TLS certificates for HTTPS.
- Update `TrustedHostMiddleware` in `src/middleware_setup.py`; it currently
  allows only `localhost` and `127.0.0.1`.
- Run with workers instead of reload:

```bash
uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 4
```

The nginx config is located at:

```text
nginx/conf.d/app.conf
```

## 13. Troubleshooting

### Missing environment variables

If you see a Pydantic settings validation error, check that `.env` exists and
contains all required values:

```env
DB_USER=
DB_PASSWORD=
DB_NAME=
DB_HOST=
DB_PORT=
SECRET_KEY=
REDIS_HOST=
REDIS_PORT=
ADMIN_USERNAME=
ADMIN_PASSWORD=
```

### Database connection failed

Check PostgreSQL status:

```bash
sudo systemctl status postgresql
```

Check that the database exists:

```bash
sudo -u postgres psql -l
```

Check credentials:

```bash
psql -U postgres -h localhost -p 5432 -d taleem
```

### Redis connection failed

Check Redis status:

```bash
sudo systemctl status redis-server
redis-cli ping
```

Update `REDIS_PORT` in `.env` if your Redis server is not on port `6379`.

### Alembic cannot connect

Alembic uses `src/core/settings.py`, so check the `DB_*` values in `.env`.
Then rerun:

```bash
alembic upgrade head
```

### Static files not loading

Static files are mounted from:

```text
src/frontend/static
```

Start the app from the repository root so the relative static path resolves
correctly.

### 400 errors on non-localhost domains

`TrustedHostMiddleware` currently allows only:

```python
["localhost", "127.0.0.1"]
```

For production domains, update `src/middleware_setup.py` with your real host.

## 14. Fresh local install checklist

```bash
cd /home/asilbek/Desktop/taleem-tech
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env`, then create the PostgreSQL database:

```bash
sudo -u postgres psql
```

```sql
ALTER USER postgres WITH PASSWORD 'postgres';
CREATE DATABASE taleem OWNER postgres;
\q
```

Run migrations and start the app:

```bash
alembic upgrade head
uvicorn src.main:app --reload --host localhost --port 8000
```

Open `http://localhost:8000/api/v1/docs` to confirm the application is
running.
