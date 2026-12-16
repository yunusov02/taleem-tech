# tizm.qtest.uz

O'quv markazlarini boshqarish tizimi. Backend: FastAPI, SQLModel, PostgreSQL, Redis, Celery.

Reja va bosqichlar: [docs/ROADMAP.md](docs/ROADMAP.md)

## Ishga tushirish

Python 3.12, PostgreSQL va Redis kerak.

```bash
python3.12 -m venv venv
venv/bin/pip install -r requirements-dev.txt
cp .env.example .env        # qiymatlarni to'ldiring
make migrate
make run                    # http://localhost:8000, API: /api/v1/docs
make worker                 # alohida terminalda: fon vazifalari
```

`make worker` har kecha 00:10 da (Toshkent vaqti) kelgusi 35 kunning darslarini yaratadi. U
to'xtab qolsa ham jadval o'zgarganda darslar darhol yaratiladi, lekin kalendar oldinga
surilmaydi. Serverda beat bitta nusxada ishlashi kerak.

Bo'sh bazani demo ma'lumot bilan to'ldirish (2 ta markaz, 90 kunlik ish, yarim daqiqa):

```bash
make demo                   # login: demo, parol: password
```

Haqiqiy markaz va uning direktori `/admin` da yaratiladi (`ADMIN_USERNAME`, `ADMIN_PASSWORD`).
Agar brauzer `http://localhost` da login'ni saqlamasa, `.env` ga `COOKIE_SECURE=false` yozing.

**Baza foydalanuvchisi.** Migratsiya `tizm_centre` rolini yaratadi, so'rovlar shu rol nomidan
ishlaydi. Shuning uchun `DB_USER` da `CREATEROLE` huquqi bo'lishi kerak. Bo'lmasa, rolni
administrator oldindan yaratadi:

```sql
CREATE ROLE tizm_centre NOLOGIN;
GRANT tizm_centre TO <DB_USER>;
```

## Testlar

Testlar alohida bazada ishlaydi, nomi doim `_test` bilan tugaydi. Redis kerak emas.

```bash
docker run -d --rm --name tizm-test-db -p 127.0.0.1:55432:5432 \
  -e POSTGRES_PASSWORD=postgres postgres:16-alpine
TEST_DB_PORT=55432 make test
```

Boshqa sozlamalar: `TEST_DB_HOST`, `TEST_DB_USER`, `TEST_DB_PASSWORD`, `TEST_DB_NAME`.

## Kod qoidalari

**Markazlarni ajratish**

- Har bir jadvalda `centre_id` va PostgreSQL Row Level Security bor. Login'dan keyin sessiya bitta markazga bog'lanadi (`apps/db/session.py`), filtr unutilsa ham boshqa markaz ma'lumoti chiqmaydi. `centre_id` ni qo'lda yozish shart emas.
- Yangi jadval qo'shilsa, migratsiyasida RLS siyosati ham yoziladi. Unutilsa, test yiqiladi.
- Bog'lanmagan sessiya (`AsyncSessionLocal()` o'zi) **hamma markazni ko'radi**. U faqat login, `/admin` va fon vazifalari uchun.

**Endpointlar**

- Hamma endpoint token talab qiladi. Ochiqlari faqat `public_api_router` da (`apps/routes.py`).
- Har bir endpointda huquq yoziladi: `can(Permission....)` yoki `EVERYBODY`. Unutilsa, test yiqiladi.
- Yo'ldagi `id`: `owned(Model, "model_id")`. So'rov ichidagi `id` lar: `tenant.check(...)`. Ro'yxatlar: `tenant.select(Model)`. Uchalasi filial va "faqat o'z guruhlari" chegarasini ham qo'llaydi.
- Huquqlar ro'yxati kodda (`apps/auth/permissions.py`), qaysi rolda qaysi huquq borligi bazada (`role.permissions`).

**Pul**

- Balans = `ledger_entry` yig'indisi, manfiy bo'lsa qarz. Alohida saqlanadigan balans yo'q.
- `ledger_entry`, `cash_entry` va `audit_log` ga faqat qator qo'shiladi. Xato teskari yozuv bilan tuzatiladi, o'zgartirish va o'chirishni baza rad etadi.
- Hisoblash `apps/payments/billing.py` da: davomat belgilanganda `settle` qilinishi kerak bo'lgan summa bilan ledger'dagi farqni yozadi. Takror chaqirish hech narsani o'zgartirmaydi.

**Xatolar**

- Hamma xato bitta ko'rinishda: `{code, message, details, fields}`. Frontend `code` ga qarab o'z tilida yozadi.
- `raise ApiError(ErrorCode.GROUP_FULL)`. Yangi xato `apps/errors.py` ga qo'shiladi, ishlatilmagan kod testni yiqitadi.

**Jadval**

- Darslarni `apps/lessons/planner.py` yaratadi. Takror ishga tushirish hech narsani o'zgartirmaydi: jadvaldagi har bir o'ringa bitta dars, buni baza tekshiradi.
- Xona, o'qituvchi va guruh bandligi `apps/group/conflicts.py` da. Tekshirishdan oldin `lock_schedule` chaqiriladi.

**Model va so'rovlar**

- So'rovlar soni `tests/test_queries.py` da tekshiriladi va qatorlar soniga qarab o'smasligi kerak.
- `choice(...)` enum'iga yangi qiymat qo'shilsa, migratsiyada CHECK qo'lda almashtiriladi: Alembic buni sezmaydi, test sezadi.

- "Bugun" va "hozir" faqat `apps/clock.py` dan olinadi (`Asia/Tashkent`).
- Bog'langan obyektlar avtomatik yuklanmaydi (`lazy="raise"`): kerakligini so'rovda `joinedload` yoki `selectinload` bilan yozing.
- O'chirilgan qatorlar (`deleted_at`) so'rovdan o'zi tushib qoladi, lekin `join` qilingan jadvalda shartni qo'lda yozish kerak.
- O'zgarishlar `audit_log` ga o'zi yoziladi. Bog'lovchi jadvallar uchun `apps.audit.recorder.record` chaqiriladi.
