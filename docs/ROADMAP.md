# tizm.qtest.uz — Roadmap

Mahsulot nomi va manzili: **tizm.qtest.uz** (matnda qisqacha Tizm). Eski "Taleem Tech" va "talem CRM" nomlari ishlatilmaydi.

Sana: 2026-12-16. Asos: funksionallik spetsifikatsiyasi va `main` (a2b856f) kodining auditi.

Auditdagi faktlar alohida Docker muhitida, repo nusxasi va fake data ustida **ishga tushirib** olingan. "Tekshirilmagan" deb yozilgan joylar faqat kod o'qib aniqlangan.

## Holat (2026-12-16)

**0-bosqich kodi tayyor, ish shu yerda to'xtatildi.** Keyingi qadam: 1-bosqich.

- O'zgarishlar `feat/stage-0-hardening` branchida, **hali commit qilinmagan**.
- Testlar: eski kodda 525 tadan 373 tasi yiqilgan edi, hozir 522 tadan 522 tasi o'tadi.
- **Hali serverga qo'yib bo'lmaydi:** eski Jinja sahifalarida S3, S5, S6 va S7 ochiq. Ular 1-bosqichda Jinja bilan birga o'chadi.
- 1-bosqichdan oldin Q2 ga javob kerak: kirish qtest akkaunti orqalimi?

Quyidagi 1- va 3-bo'limlar tuzatishdan **oldingi** kodni (`main`) tasvirlaydi.

## 1. Qisqa xulosa

1. **API allaqachon bor, lekin frontend ulashga tayyor emas.** `/api/v1` da 117 ta endpoint yozilgan. Ularning ko'pi himoyasiz, 10 dan ortig'i 500 yoki 422 qaytaradi.
2. **Hozirgi holatda serverga qo'yib bo'lmaydi.** Login qilmasdan CEO akkaunt yaratib, u bilan tizimga kirish mumkin.
3. **Pul hisobi noto'g'ri.** O'quvchi qarzini to'liq to'lasa ham qarzdorlar ro'yxatida qoladi.
4. **ERD spetsifikatsiyani ko'tarmaydi.** Ko'p rollilik, darsbay to'lov, maosh va churn uchun kerakli ma'lumot saqlanmaydi.
5. **qtest'da tayyor qismlar bor:** onlayn testlar, guruh reytingi, Telegram orqali kirish. Ularni qayta yozmaymiz, ulaymiz.

Shuning uchun tartib: **xavfsizlik → ERD va pul → API → frontend → bot va pilot → qolgan modullar**. Frontendni buzuq API ustiga qursak, uni ikki marta yozamiz.

## 2. Arxitektura

| Qism | Qaror | Sabab |
| --- | --- | --- |
| Backend | FastAPI + SQLModel qoladi | Modul tuzilishi yaroqli, qayta yozish shart emas |
| Frontend | React + TypeScript + Vite, `frontend/` papkada | qtest ham React + React Router: komponentlar va dizayn umumiy bo'ladi |
| API mijozi | OpenAPI'dan avtomatik generatsiya | Backend o'zgarsa, frontend kompilyatsiyada xato beradi |
| Manzil | `tizm.qtest.uz` — SPA, `tizm.qtest.uz/api/v1` — FastAPI | Bitta domen: CORS kerak emas, cookie xavfsizroq |
| Sessiya | httpOnly + Secure cookie + CSRF token | Token JavaScript'dan o'qilmaydi |
| Fon vazifalari | Celery + Redis | Ikkalasi `requirements.txt` da bor, hozir ishlatilmaydi |
| Jinja | 1-bosqich boshida butunlay o'chiriladi | Yangi ERD uni baribir buzadi, tuzatish behuda ish. React chiqquncha API Swagger orqali sinaladi |
| Baza | Noldan, bitta toza migratsiya | Hozirgi ma'lumotlarning hammasi fake, ko'chiriladigan narsa yo'q |
| Mobil | Shu SPA Telegram Mini App va PWA bo'ladi | Spetsifikatsiya talabi: bitta kod bazasi |

**qtest bilan bog'lanish**

- Kirish: qtest akkaunti orqali (SSO). qtest'da telefon, kod va Telegram Mini App bilan kirish bor. qtest'ga qisqa muddatli imzolangan token beradigan endpoint qo'shish kerak bo'ladi.
- Testlar: Tizm guruhi qtest guruhiga bog'lanadi, natijalar o'quvchi profiliga tushadi.
- Server: `tizm.qtest.uz` DNS yozuvi hali yo'q. qtest HSTS'ni `includeSubDomains` bilan yuboradi, demak Tizm birinchi kundan HTTPS'da ishlashi shart.
- Nginx sarlavhalari qtest'dan ko'chirilmaydi. Undagi `X-Frame-Options: DENY` Telegram Web ichida Mini App'ni, `camera=()` va `geolocation=()` esa QR davomatni to'sadi.

## 3. Audit: hozirgi koddagi xatolar

### 3.1 Xavfsizlik (Bosqich 0)

S3, S5, S6 va S7 Jinja sahifalariga tegishli. Ular alohida tuzatilmaydi, Jinja bilan birga o'chadi. Yangi API va frontendda takrorlanmasligi testda tekshiriladi.

| # | Muammo | Isbot / joy |
| --- | --- | --- |
| S1 | Himoyasiz API: students, users, payments, groups, studentgroup, lessons, leads, finance, HR | Tokensiz CEO yaratildi (201) va u bilan login qilindi (200) |
| S2 | Markazlar ajratilmagan (API) | Boshqa markaz filialiga xona qo'shildi (201), uning lidlari (17 ta) va jadvali o'qildi |
| S3 | Markazlar ajratilmagan (Jinja) | Boshqa markaz o'qituvchisi o'quvchi profili va to'lovlarini ochdi |
| S4 | `GET /lessons/generate_day` ochiq va **tasodifiy davomat** yozadi | Bitta so'rov 436 ta soxta qator qo'shdi. `apps/lessons/service.py:180` |
| S5 | Jinja'da rol tekshiruvi ishlamaydi | `check_user()` natijasi 10 joyning hech birida qaytarilmaydi |
| S6 | Yangi xodim paroli doim `"password"` | `apps/frontend/views/users.py:123` |
| S7 | O'chirish va bekor qilish GET so'rov bilan (16 ta) | Havola bosilishi yoki CSRF bilan ma'lumot o'zgaradi |
| S8 | CORS `*` + credentials, cookie `secure=False` | `apps/middleware_setup.py:33`, `views/auth.py:71` |
| S9 | Logout tokenni bekor qilmaydi | Redis blocklist yozilgan, hech qayerda chaqirilmaydi |
| S10 | Buzilgan cookie va noma'lum login 500 beradi | Kod `jose` xatosini ushlaydi, token esa `PyJWT` bilan o'qiladi |

### 3.2 Pul mantig'i (Bosqich 1)

| # | Muammo | Isbot |
| --- | --- | --- |
| M1 | To'lov qarzni yopmaydi | 12 dars = 600 000 qarz. 600 000 to'landi: balans 600 000, qarz ham 600 000, o'quvchi qarzdorlar ro'yxatida |
| M2 | `DELETE /payments` balansni qaytarmaydi | O'chirilgach balans 0 o'rniga 600 000 bo'lib qoldi |
| M3 | Oylik narx doim 12 darsga bo'linadi | `apps/lessons/service.py:186,253,255`. Oyda 8 yoki 13 dars bo'lsa summa xato |
| M4 | Kelmagan o'quvchidan ham to'liq summa yechiladi | Bu markaz sozlamasi bo'lishi kerak |
| M5 | "Chegirma" aslida yangi narx | `discount.amount` guruh narxidan ayirilmaydi, uning o'rniga qo'yiladi |
| M6 | Pul turlari aralash: `integer` va aniqligi belgilanmagan `numeric` | Hammasi `NUMERIC(14,2)` bo'ladi |
| M7 | To'lov, kirim-chiqim, xarajat va maosh bir-biriga bog'lanmagan | Foyda-zarar (P&L) hisoblab bo'lmaydi |

### 3.3 ERD (Bosqich 1)

| # | Hozir | Bo'lishi kerak |
| --- | --- | --- |
| E1 | 43 ta foreign key'ning **birortasida indeks yo'q** | Hammasiga indeks + ko'p ishlatiladigan composite indekslar |
| E2 | `studentgroup` unique cheklovi bazada yo'q (`model_config` ichida yozilgan, ishlamaydi) | `__table_args__`, faol yozuvlar uchun partial unique |
| E3 | `lessons` (guruh + vaqt) va `lessonstudents` (dars + o'quvchi) unique emas | Unique. Hozir `generate_day` ikkinchi chaqiruvda takroriy dars yaratadi |
| E4 | `centre_id` faqat `users`, `branch`, `course` da | Har bir jadvalda `centre_id` + PostgreSQL Row Level Security |
| E5 | `users`: bitta markaz, bitta lavozim | `membership` (user, markaz, filial) + `role` + `permission` |
| E6 | `studentgroup`: faqat `active` | `joined_at`, `left_at`, `left_reason`, `status`, kelishilgan narx |
| E7 | `group`: sig'im, holat va o'qituvchi tarixi yo'q | `max_students`, `status`, `group_teacher` (davrlar bilan), `waitlist` |
| E8 | Xona guruhga bog'langan | Xona dars vaqtiga (`grouptimes`) va darsga bog'lanadi |
| E9 | `lessons`: vaqt, xona va holat yo'q | `starts_at`, `ends_at`, `room_id`, `status`, `substitute_teacher_id` |
| E10 | `course`: narx, davomiylik va daraja yo'q | `price`, `price_type` (oylik / kurs / darsbay), `duration`, `level` |
| E11 | `curriculum`: tartib raqami yo'q, soft delete'siz | `position` qo'shiladi, umumiy bazaviy modelga o'tadi |
| E12 | Ota-ona `studentinfo` ichida ikkita matn maydoni | Alohida `guardian` + `student_guardian`. Ota-ona boti va aka-uka chegirmasi shunga tayanadi |
| E13 | `leads`: `lost` va `invalid` alohida bool, sabab va o'quvchiga bog'lanish yo'q | `lead_stage` (sozlanadi), `lost_reason`, `student_id`, `assigned_to`, `campaign_id`, `lead_task` |
| E14 | Xodim davomatida **sana yo'q**, faqat hafta kuni | `date`, `check_in`, `check_out` |
| E15 | `salary`: qaysi oy uchunligi noma'lum, formula filialga bitta | `salary_rule` (o'qituvchi yoki guruh, davr bilan), `payroll`, `payroll_line` |
| E16 | `expense` takrorlanuvchi xarajat shabloni, haqiqiy chiqim emas | `expense_template` va `expense` ajratiladi |
| E17 | Vaqtlar timezone'siz, server soatida | `timestamptz`, "bugun" doim `Asia/Tashkent` bo'yicha |
| E18 | Soft delete: `get_by_id` va qarzdorlar so'rovi o'chirilganlarni ham qaytaradi | Filtr bazaviy qatlamda majburiy |
| E19 | Audit log yo'q | `audit_log`: kim, qaysi rol bilan, eski va yangi qiymat |
| E20 | `AttendanceType` va `AttendanceTypes` takror, "sababli" yo'q | Bitta enum: keldi, kelmadi, kechikdi, sababli |

**Yangi ERD yadrosi**

```mermaid
erDiagram
    CENTRE ||--o{ BRANCH : has
    CENTRE ||--o{ MEMBERSHIP : has
    USER ||--o{ MEMBERSHIP : has
    MEMBERSHIP }o--o{ ROLE : has
    CENTRE ||--o{ COURSE : offers
    COURSE ||--o{ GROUP : has
    BRANCH ||--o{ GROUP : hosts
    GROUP ||--o{ GROUP_TIME : scheduled
    GROUP ||--o{ GROUP_TEACHER : taught_by
    GROUP ||--o{ ENROLLMENT : has
    STUDENT ||--o{ ENROLLMENT : joins
    STUDENT }o--o{ GUARDIAN : has
    GROUP ||--o{ LESSON : has
    LESSON ||--o{ LESSON_ATTENDANCE : has
    STUDENT ||--o{ LESSON_ATTENDANCE : has
    STUDENT ||--o{ LEDGER_ENTRY : owns
    PAYMENT ||--o{ LEDGER_ENTRY : creates
    LESSON_ATTENDANCE ||--o{ LEDGER_ENTRY : charges
    CASH_SHIFT ||--o{ PAYMENT : collects
    LEAD }o--o| STUDENT : becomes
```

**Pul uchun yagona qoida.** `ledger_entry` ga faqat yozuv qo'shiladi: hisoblash, to'lov, chegirma, qaytarish, bonus, tuzatish. O'chirish va tahrirlash yo'q, xato bo'lsa teskari yozuv qo'shiladi. Balans shu yozuvlar yig'indisi, qarzdor esa balansi manfiy o'quvchi. Spetsifikatsiyadagi "o'chirishni taqiqlash, faqat bekor qilish" talabi ham shu bilan bajariladi.

### 3.4 Noto'g'ri endpointlar (Bosqich 0 va 2)

| Endpoint | Natija | Sabab |
| --- | --- | --- |
| `GET /courses/childs/{id}` | 500 | `verify_course` id o'rniga obyekt qaytaradi. `PUT /courses/{id}` ham shuni ishlatadi (tekshirilmagan) |
| `DELETE /courses/{id}` | 422 | `Depends(verify_course)` o'rniga `Depends(UserTypes)` |
| `GET /students{id}/groups`, `/students{id}/attendances` | 500 | Yo'lda `/` tushib qolgan, javob sxemasi mos emas |
| `GET /branchs{id}/leads` | Boshqa markazga ochiq | Yo'lda `/` yo'q, `verify_branch` yo'q |
| `GET /branchs/{id}/timetable` | Boshqa markazga ochiq | `verify_branch` yo'q |
| `GET /groups/{id}/students` | 500 | `StudentGroup` ma'lumoti `GroupReadSchema` ga solinadi |
| `GET /groups/{id}/attendance` | "coming soon" | Yozilmagan |
| `PUT /groups/times/{id}` | 422 | `GroupUpdateSchema` so'raydi |
| `GET /lessons/{id}` | 500 | `lesson_date` berilmaydi |
| `GET /studentgroup/{id}` | 422 | Parametr nomida xato (`studengroup_id`), natija ham qaytarilmaydi |
| `POST /studentgroup/` | 422 | Yaratishda `id` talab qiladi |
| `GET /invoices/{id}` | 500 | Ortiqcha argument, `return` ham yo'q |
| `GET /salaries/{id}`, `GET /expenses/{id}` | 500 | `return` yo'q |
| `POST /employees/`, `POST /salaries/` | 400 | Sxemada `branch_id` yo'q |
| `POST /attendances/` | 400 | Sxema bo'sh |
| `DELETE /payments/{id}` | 204 | Balans qaytarilmaydi (M2) |
| UUID bo'lmagan `id` (`/students/abc`) | 500 | `id` turi `str`, `UUID` bo'lishi kerak |
| Mavjud bo'lmagan `/employees/{id}` | 500 | `raise` yo'q |
| `DELETE /invoices/{id}`, `/salaries/{id}`, `/expenses/{id}` | 404 | Shart teskari: aynan muvaffaqiyatli o'chirganda 404 qaytaradi |
| `DELETE /centres/{id}` | Boshqa markazga ochiq | Istalgan CEO istalgan markazni o'chira oladi |
| `POST /payments/`, `status: canceled` bilan | 201 | Bekor qilingan to'lov ham balansni oshiradi |

Umumiy kamchiliklar:

- `ResourceNotFound` 26 joyda `raise` qilinmaydi: 404 o'rniga 500 yoki bo'sh javob chiqadi.
- `PUT` yuborilmagan maydonlarni `null` qilib yozadi. `PATCH` + `exclude_unset` kerak.
- Ro'yxatlar umumiy sonni (`total`) qaytarmaydi, sahifalash qilib bo'lmaydi.
- Har qanday baza xatosi "violates unique constraint" deb chiqadi.
- Nomlar har xil: `/branchs`, `/studentgroup`, `childs`.
- Jadvalda faqat soat boshida (14:00) boshlanadigan guruhlar ko'rinadi, 14:30 dagisi tushib qoladi (`views/timetable.py:40`). O'qituvchi to'qnashuvi tekshirilmaydi.

### 3.5 N+1 va ortiqcha so'rovlar (Bosqich 2)

Ikki xil muammo bor, yechimi ham ikki xil.

**A. Haqiqiy N+1: davomatni saqlash.** Har bir o'quvchi uchun alohida so'rov va alohida commit ketadi.

| O'quvchi soni | Birinchi saqlash | Qayta saqlash | Commit (qayta saqlash) |
| --- | --- | --- | --- |
| 1 | 89 so'rov | 169 | 3 |
| 10 | 116 | 763 | 12 |
| 20 | 146 | **1423** | 22 |

Xuddi shunday sikllar: lidlar kanbani (har bosqichga alohida), voronka, guruh xonasini almashtirish, guruhni o'chirish.

**B. `selectin` zanjiri.** Modellarda 44 ta `lazy="selectin"` bor. Har bir so'rov guruh → kurs → markaz → filial → menejer zanjirini to'liq tortadi. So'rovlar soni qatorlar soniga bog'liq emas (20 va 100 qatorda bir xil), lekin juda ko'p:

| Sahifa yoki endpoint | So'rov | Maqsad |
| --- | --- | --- |
| Davomatni tahrirlash sahifasi | 99 | ≤ 6 |
| Guruh sahifasi | 74 | ≤ 8 |
| Lidlar kanbani | 43 | ≤ 4 |
| `GET /lessons/` | 29 | ≤ 4 |
| `GET /studentgroup/` | 27 | ≤ 4 |
| `GET /groups/` | 17 | ≤ 4 |

Yechim: modelda `lazy="raise"`, kerakli bog'lanish har so'rovda aniq yoziladi (`joinedload` / `selectinload`). Davomat bitta tranzaksiyada, bulk upsert bilan saqlanadi. Testlar so'rovlar sonini tekshiradi, shunda muammo qaytib kelmaydi.

## 4. Spetsifikatsiya va hozirgi holat

| Modul | Holat | Bor | Yetishmaydi | Bosqich |
| --- | --- | --- | --- | --- |
| Rollar va huquqlar | Qisman | 8 ta lavozim | Ko'p rollilik, sozlanadigan ruxsatlar, bir nechta markaz | 1–3 |
| CRM | Qisman | Kanban, manba, bosqichlar tarixi, voronka | Vazifalar, takroriy lid, sinov darsi, rad sababi, menejer konversiyasi | 2–3 |
| O'quvchilar | Qisman | Profil, holat, qidiruv | Import, ko'chirish, filtrlar, maxsus maydonlar, shartnoma | 1–5 |
| Kurslar | Qisman | Nom, ichma-ich kurs | Narx, davomiylik, daraja, o'quv rejasi | 1–3 |
| Guruhlar | Qisman | Guruh, vaqtlar, muzlatish | Sig'im, kutish ro'yxati, yopish, tarix | 1–3 |
| Jadval | Qisman | Kunlik ko'rinish, xona to'qnashuvi | Hafta va oy, o'qituvchi to'qnashuvi, ko'chirish, bayramlar | 2–3 |
| Davomat | Qisman | Keldi, kelmadi, kechikdi | Sababli, muddat, jurnal, xabar, QR | 1–5 |
| To'lovlar | Xato ishlaydi | Yozish, shu kuni bekor qilish | To'g'ri balans, chegirma turlari, refund, onlayn to'lov | 1–5 |
| Markaz moliyasi | Qisman | Kirim-chiqim va xarajat yozuvlari | Kassa yopish, P&L, rentabellik, byudjet | 5 |
| Ish haqi | Deyarli yo'q | Fiks va foiz maydonlari | Hisoblashning o'zi, 7 ta formula, vedomost | 5 |
| Dashboard va hisobotlar | Deyarli yo'q | Lid voronkasi | Bosh sahifa bo'sh, barcha hisobotlar | 3–6 |
| SMS, Telegram, xabarlar | Yo'q | — | Hammasi | 4 |
| Click / Payme / Uzum | Yo'q | Bo'sh fayllar | Hammasi | 5 |
| Testlar | qtest'da | Test, audio test, lug'at, statistika | Tizm bilan bog'lash | 6 |
| Uy vazifa, sertifikat, progress | Yo'q | — | Hammasi | 6 |
| Brend, referal, coin, mini do'kon | Yo'q | — | Hammasi | 5 |
| HR, churn, ROI, joylashuv | Yo'q | Xodim va ish kunlari | Yollash, hujjatlar, ta'til, KPI, tahlil | 6 |
| AI / MCP, ochiq API, white-label | Yo'q | — | Hammasi | 7 |

## 5. Bosqichlar

Vaqtlar kodni Claude yozgan holat uchun taxmin: yozish, test va tuzatish kiradi. Sizning ko'rib chiqishingiz, pilot va tashqi shartnomalar kirmaydi.

| Bosqich | Natija | Taxmin |
| --- | --- | --- |
| 0. Teshiklarni yopish | Server xavfsiz, endpointlar ishlaydi | ~1 soat |
| 1. ERD va pul yadrosi | Balans va qarz to'g'ri | ~2 soat |
| 2. API v1 | Frontend uchun tayyor, tez API | ~2 soat |
| 3. Frontend MVP | tizm.qtest.uz ishlaydi | ~4–5 soat |
| 4. Bot, SMS, import, pilot | **MVP tayyor** | ~3 soat |
| 5. Pul va avtomatlashtirish | Onlayn to'lov, maosh, P&L | ~5–6 soat |
| 6. O'quv jarayoni, HR, tahlil | qtest integratsiyasi, churn, ROI | ~5–6 soat |
| 7. Farqlovchi funksiyalar | AI/MCP, ochiq API, white-label | Pilotdan keyin baholanadi |

### Bosqich 0 — Teshiklarni yopish (kod tayyor)

- [x] Nom: `main.py` (API sarlavhasi), README va `Makefile` da "Taleem" o'rniga tizm.qtest.uz. Jinja shablonlaridagi eski nom ular bilan birga o'chadi.
- [x] `pytest` va CI. Avval auditdagi har bir xato uchun yiqiladigan test yoziladi.
- [x] Barcha API standart holatda yopiq, ochiq endpointlar alohida ro'yxatda (S1).
- [x] `generate_day` va undagi tasodifiy davomat kodi o'chiriladi (S4).
- [x] Markaz tekshiruvi API'dagi barcha `id` li yo'llarda (S2).
- [x] CORS, cookie, logout, token xatolari (S8–S10).
- [x] 3.4 dagi 500 va 422 lar, unutilgan `raise` va `return` lar.
- [x] `DELETE /payments` o'rniga bekor qilish (M2).

**Tayyor mezoni:** tokensiz so'rov faqat login'da ishlaydi, boshqa markaz `id` si 404 beradi, endpoint testlarida 500 yo'q.

**Nima o'zgardi:**

- Ochiq endpoint bitta: `POST /auth/token`. Yangi qo'shilgan endpoint ham o'zi yopiq bo'ladi.
- Markaz tekshiruvi bitta joyda: `apps/auth/tenancy.py`. Begona `id` 404 beradi, so'rov ichidagi `id` lar ham tekshiriladi.
- `DELETE /payments/{id}` o'rniga `POST /payments/{id}/cancel`: yozuv qoladi, balans qaytariladi.
- `POST /centres/` olib tashlandi, markaz `/admin` da yaratiladi.
- `GET /lessons/generate_day` olib tashlandi. Darslar 2-bosqichdagi Celery vazifasigacha **avtomatik yaratilmaydi**.
- Redis endi majburiy: u ishlamasa API 503 qaytaradi, chunki logout qilingan tokenni ajratib bo'lmaydi.

**Vaqtinchalik rollar** (1-bosqichda bazadagi ruxsatlarga o'tadi):

| Bo'lim | Ko'radi | O'zgartiradi |
| --- | --- | --- |
| O'quvchi, guruh, dars | CEO, menejer, admin, o'qituvchi | CEO, menejer, admin |
| To'lov | CEO, menejer, admin, moliya | Qabul qilish: shularning hammasi. Tahrirlash va bekor qilish: CEO, menejer, moliya |
| Kirim-chiqim, xarajat | CEO, menejer, moliya | CEO, menejer, moliya |
| Maosh | CEO, moliya, HR | CEO, moliya |
| Lidlar | CEO, menejer, admin, marketing | CEO, menejer, admin, marketing |
| Xodimlar va ularning davomati | CEO, menejer, HR, moliya | CEO, menejer, HR |
| Akkauntlar | CEO, HR, moliya | CEO, HR (CEO akkauntini faqat o'zi) |

**Keyingi bosqichlarga qoldi:**

- O'qituvchi hozir markazdagi barcha guruhlarni ko'radi, faqat o'zinikini emas. Filial bo'yicha cheklov ham yo'q (1-bosqich).
- CI fayli (`.github/workflows/tests.yml`) yozildi, lekin GitHub'da hali ishlamagan: PR ochilganda yoki `main` ga push'da ishga tushadi.
- To'lovni bir vaqtda ikki marta bekor qilishdan himoya yo'q (1-bosqich, ledger bilan).
- 3.4 dagi nomlar, `total` va jadval kamchiliklari (2-bosqich).

### Bosqich 1 — ERD va pul yadrosi

- [ ] Jinja (`apps/frontend`) o'chiriladi. Landing matni va tuzilishi 3-bosqich uchun saqlab qo'yiladi.
- [ ] E1–E20 bo'yicha modellar. Eski 23 ta migratsiya o'rniga bitta toza migratsiya.
- [ ] `fake_data` yangi ERD'ga moslanadi: test va demo uchun kerak.
- [ ] `membership`, `role`, `permission`. Ruxsat kod emas, baza orqali sozlanadi.
- [ ] `ledger_entry`, `payment`, `cash_shift`.
- [ ] Hisoblash: oylik (oydagi haqiqiy darslar soni bo'yicha), kurs uchun, darsbay. Oy o'rtasida kelgan uchun proporsional.
- [ ] Sozlamalar: kelmagan dars yechiladimi, chegirma turi, to'lov kuni.
- [ ] `audit_log`, RLS, `timestamptz`.
- [ ] Maxsus maydonlar asosi: `custom_field` + `JSONB` qiymatlar.

**Tayyor mezoni:** 3.2 dagi ssenariy to'g'ri ishlaydi (to'lovdan keyin qarz 0). Istalgan o'quvchida balans = ledger yig'indisi.

### Bosqich 2 — API v1

- [ ] Yagona uslub: `/branches`, `/enrollments`, `PATCH`, `{items, total}`, bir xil xato formati, `UUID` tur.
- [ ] Markaz va filial tokendan olinadi, so'rov ichidan emas.
- [ ] N+1 va `selectin` zanjiri tuzatiladi, so'rovlar soni testda tekshiriladi (3.5).
- [ ] Dars generatsiyasi Celery'da: takrorlanmaydi, bayramlarni hisobga oladi.
- [ ] To'qnashuv: xona **va** o'qituvchi. Ko'chirish, bekor qilish, o'rinbosar, bo'sh vaqt qidirish.
- [ ] CRM: vazifalar, takroriy telefon, rad sababi, sinov darsi, lid → o'quvchi.
- [ ] Guruhdan guruhga o'tkazish, kutish ro'yxati, guruhni yopish, dashboard endpointi.

**Tayyor mezoni:** 3.5 dagi maqsadlar bajarilgan, OpenAPI'dan TypeScript mijoz xatosiz chiqadi.

### Bosqich 3 — Frontend MVP

- [ ] Asos: Vite, TypeScript, router, API mijozi, uz-lotin / uz-kirill / rus tillari, qtest ranglari va shriftlari. Interfeys va landingda nom: tizm.qtest.uz.
- [ ] Kirish, markaz va rol almashtirish, huquqqa qarab menyu.
- [ ] Ekranlar: dashboard, lidlar (kanban, ro'yxat, kartochka, vazifalar), o'quvchilar (ro'yxat, filtr, profil), kurslar, guruhlar, jadval (kun, hafta, oy), davomat, to'lovlar, qarzdorlar, xodimlar, filial va xonalar, sozlamalar.
- [ ] Telefonda ishlaydi: davomat va to'lov qabul qilish birinchi navbatda.
- [ ] Landing: o'zbekcha, qtest uslubida, ariza formasi → CRM'ga lid. Hozirgisidagi soxta raqamlar ("500+ Active Centers", "50K+ Students"), noto'g'ri valyuta belgisi (₸) va ishlamaydigan "Watch Demo" olib tashlanadi.
- [ ] Deploy: DNS, HTTPS, nginx, kunlik backup, xatolar monitoringi.

**Tayyor mezoni:** administrator lid → o'quvchi → guruh → davomat → to'lov yo'lini yangi interfeysda to'liq bajaradi.

### Bosqich 4 — Bot, SMS, import va pilot (MVP yakuni)

- [ ] Telegram Mini App: o'qituvchi uchun bugungi darslar va davomat; o'quvchi va ota-ona uchun jadval, davomat, balans.
- [ ] Xabarlar navbati, shablonlar, SMS provayder. Triggerlar: qarz, kelmagan dars, ko'chirilgan dars, sinov darsi.
- [ ] Excel import: o'quvchi, guruh, o'qituvchi, to'lov, lid. Yuklashdan oldin xatolar ko'rsatiladi.
- [ ] Lid manbasi: `?start=` va UTM havolalar.
- [ ] Direktorga kechki hisobot Telegram'da.
- [ ] 5–10 markazda bepul pilot.

**Tayyor mezoni:** pilot markaz Excel va daftarsiz bir oy ishlaydi, oy oxirida kassa mos keladi.

### Bosqich 5 — Pul va avtomatlashtirish

- [ ] Click, Payme, Uzum. Bir to'lov ikki marta yozilmaydi, kunlik solishtirish bor. Keyin fiskal chek.
- [ ] Kassa va smena yopish, haqiqiy va doimiy xarajatlar, byudjet, P&L, guruh rentabelligi.
- [ ] Ish haqi: 7 ta formula, guruh bo'yicha qoida, o'rinbosar, avans, bonus va jarima, vedomost. O'qituvchi hisobini dars va o'quvchi kesimida ko'radi.
- [ ] Chegirmalar (aka-uka, oldindan to'lov, promokod), refund, avtomatik muzlatish.
- [ ] Brend (logo, rang), PDF shablonlar (shartnoma, chek, vedomost), referal, QR davomat.
- [ ] Coin tizimi va mini do'kon. Coin ham ledger tamoyilida ishlaydi.
- [ ] Direktor ekranlari (Mini App) va ota-ona onlayn to'lovi.

### Bosqich 6 — O'quv jarayoni, HR, tahlil

- [ ] qtest integratsiyasi: guruh va natijalar sinxroni, mock imtihonlar (IELTS, CEFR, DTM).
- [ ] Baholar, uy vazifa, materiallar, progress hisoboti, QR-kodli sertifikat.
- [ ] PWA: push, o'rnatish, oflayn davomat.
- [ ] HR: vakansiya va nomzodlar, hujjat muddatlari, ta'til, dars kuzatuvi, KPI.
- [ ] Hisobotlar (Excel, PDF), reklama ROI, CAC va LTV, kogorta, qoidali churn, joylashuv xaritasi, prognozlar.
- [ ] Sayt konstruktori, IP-telefoniya.

### Bosqich 7 — Farqlovchi funksiyalar

- [ ] MCP server: OAuth, faqat o'qish, foydalanuvchi roli doirasida, har so'rov jurnalda. Ichki AI chat shu vositalardan foydalanadi.
- [ ] ML churn modeli va markazlar benchmarki (yetarli tarix yig'ilgach).
- [ ] Ochiq API va webhook, white-label, o'z domeni, nasiya.

## 6. Spetsifikatsiyadan farqlar

- **0–2-bosqichlar qo'shildi.** Spetsifikatsiya noldan boshlashni nazarda tutgan, bizda tuzatilishi kerak bo'lgan kod bor.
- **Test moduli yozilmaydi**, qtest ulanadi.
- **Ledger, ko'p rollilik, audit log va maxsus maydonlar 1-bosqichda.** Keyin qo'shilsa, butun baza qayta quriladi.
- **Shaxsiy ma'lumotlar** O'zbekistondagi serverda saqlanishi kerak. Server 3-bosqichgacha tanlanadi, yurist tasdig'i kerak.

## 7. Hal qilinishi kerak bo'lgan savollar

| # | Savol | Tavsiya | Qachongacha |
| --- | --- | --- | --- |
| ~~Q1~~ | Hozirgi bazada haqiqiy markaz ma'lumoti bormi? | **Hal qilindi (2026-12-16):** yo'q, hammasi fake. Baza noldan quriladi | — |
| Q2 | Kirish qtest akkaunti orqalimi yoki alohida? | qtest orqali. Buning uchun qtest kodi kerak, u bu kompyuterda topilmadi | Bosqich 1 |
| Q3 | Kelmagan dars uchun pul yechiladimi? | Markaz sozlamasi, standart: oylikda ha, darsbayda yo'q | Bosqich 1 |
| Q4 | Click, Payme va SMS shartnomalari kimning nomidan? | Arizani hoziroq boshlash: javob muddati bizga bog'liq emas | Bosqich 4–5 |
