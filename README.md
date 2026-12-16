# tizm.qtest.uz

O'quv markazlarini boshqarish tizimi. Backend: FastAPI, SQLModel, PostgreSQL, Redis.

Reja va bosqichlar: [docs/ROADMAP.md](docs/ROADMAP.md)

## Ishga tushirish

Python 3.12, PostgreSQL va Redis kerak.

```bash
python3.12 -m venv venv
venv/bin/pip install -r requirements-dev.txt
cp .env.example .env        # qiymatlarni to'ldiring
make migrate
make run                    # http://localhost:8000, API: /api/v1/docs
```

Birinchi markaz va uning direktori `/admin` da yaratiladi (`ADMIN_USERNAME`, `ADMIN_PASSWORD`).
Agar brauzer `http://localhost` da login'ni saqlamasa, `.env` ga `COOKIE_SECURE=false` yozing.

## Testlar

Testlar alohida bazada ishlaydi, nomi doim `_test` bilan tugaydi. Redis kerak emas.

```bash
docker run -d --rm --name tizm-test-db -p 127.0.0.1:55432:5432 \
  -e POSTGRES_PASSWORD=postgres postgres:16-alpine
TEST_DB_PORT=55432 make test
```

Boshqa sozlamalar: `TEST_DB_HOST`, `TEST_DB_USER`, `TEST_DB_PASSWORD`, `TEST_DB_NAME`.

## API qoidalari

- Barcha endpointlar token talab qiladi. Ochiqlari faqat `public_api_router` da (`apps/routes.py`).
- Yo'ldagi `id` `apps/auth/tenancy.py` dagi `Owned...` turlari orqali olinadi: boshqa markazniki 404 beradi.
- So'rov ichida kelgan `id` lar `tenant.check(...)` bilan tekshiriladi.
