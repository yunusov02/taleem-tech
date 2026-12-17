# tizm.qtest.uz — Roadmap

Mahsulot nomi va manzili: **tizm.qtest.uz** (matnda qisqacha Tizm). Eski "Taleem Tech" va "talem CRM" nomlari ishlatilmaydi.

Sana: 2026-12-16. Asos: funksionallik spetsifikatsiyasi va `main` (a2b856f) kodining auditi.

Auditdagi faktlar alohida Docker muhitida, repo nusxasi va fake data ustida **ishga tushirib** olingan. "Tekshirilmagan" deb yozilgan joylar faqat kod o'qib aniqlangan.

## Holat (2026-12-17)

**Hamma bosqichlarning (0–7) kodi yozilgan, faqat qtest integratsiyasi ochiq** (kodi kerak, Q2). Keyingi qadam: serverga qo'yish ([deploy.md](deploy.md)), tashqi xizmatlarni haqiqiy akkauntlar bilan sinash, pilot.

- Har bosqich oldingisining ustida, oxirgisi `feat/stage-7-assistant`. Hech biri hali `main` ga qo'shilmagan.
- Testlar: backend 973, interfeys 54 ta unit va 29 ta brauzer ssenariysi, har biri kompyuter va telefon o'lchamida.
- **Haqiqiy xizmat bilan hali sinalmagan:** Telegram bot, Eskiz SMS, Click, Payme, Uzum, OnlinePBX, Claude kaliti, Let's Encrypt, push xabarlar. Ular o'rnida testlarda soxta javoblar turadi.
- Serverga hali qo'yilmagan: DNS yozuvi va server kirish huquqi kerak.

Quyidagi 1-, 3- va 4-bo'limlar tuzatishdan **oldingi** kodni (`main`) tasvirlaydi.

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
| Fon vazifalari | Celery + Redis | 2-bosqichdan beri har kecha darslarni yaratadi (`apps/worker.py`) |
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

| Sahifa yoki endpoint | So'rov | Maqsad | 2-bosqichdan keyin |
| --- | --- | --- | --- |
| Davomatni tahrirlash sahifasi (`GET /lessons/{id}`) | 99 | ≤ 6 | 6 |
| Guruh sahifasi | 74 | ≤ 8 | 6 |
| Lidlar kanbani (`GET /leads/board`) | 43 | ≤ 4 | 4 |
| `GET /lessons/` | 29 | ≤ 4 | 4 |
| `GET /studentgroup/` (endi `/enrollments`) | 27 | ≤ 4 | 4 |
| `GET /groups/` | 17 | ≤ 4 | 4 |
| Davomatni saqlash, 20 o'quvchi: birinchi / qayta | 146 / 1423 | soniga bog'liq emas | 23 / 22 |

Har bir so'rovning 2 tasi kirish uchun: kim so'rayapti va sessiyani markazga bog'lash.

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

**Rollar** (1-bosqichdan boshlab bazada sozlanadi, bu standart qiymatlar):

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

- ~~O'qituvchi markazdagi barcha guruhlarni ko'radi, filial bo'yicha cheklov yo'q.~~ 1-bosqichda tuzatildi.
- CI fayli (`.github/workflows/tests.yml`) yozildi, lekin GitHub'da hali ishlamagan: PR ochilganda yoki `main` ga push'da ishga tushadi.
- ~~To'lovni bir vaqtda ikki marta bekor qilishdan himoya yo'q.~~ 1-bosqichda tuzatildi.
- ~~3.4 dagi nomlar, `total` va jadval kamchiliklari.~~ 1- va 2-bosqichda tuzatildi.

### Bosqich 1 — ERD va pul yadrosi (kod tayyor)

- [x] Jinja (`apps/frontend`) o'chirildi. Landing matni va tuzilishi: [landing.md](landing.md).
- [x] E1–E20 bo'yicha modellar (39 ta jadval). Eski 23 ta migratsiya o'rniga bitta toza migratsiya.
- [x] `fake_data` yangi ERD'da: `make demo` 2 ta markaz va 90 kunlik ish yaratadi. Testlar uchun alohida kichik markaz bor.
- [x] `membership`, `role`, ruxsatlar. Ruxsat baza orqali sozlanadi.
- [x] `ledger_entry`, `payment`, `cash_shift`.
- [x] Hisoblash: oylik (oydagi haqiqiy darslar soni bo'yicha), kurs uchun, darsbay. Oy o'rtasida kelgan uchun proporsional.
- [x] Sozlamalar: kelmagan dars yechiladimi, chegirma turi, to'lov kuni. To'lov kuni hozircha faqat saqlanadi, undan eslatmalar (4-bosqich) foydalanadi.
- [x] `audit_log`, RLS, `timestamptz`.
- [x] Maxsus maydonlar asosi: `custom_field` + `JSONB` qiymatlar.

**Tayyor mezoni:** 3.2 dagi ssenariy to'g'ri ishlaydi (to'lovdan keyin qarz 0). Istalgan o'quvchida balans = ledger yig'indisi. **Bajarildi.**

**Qanday ishlaydi:**

- **Oylik to'lov davomat bilan birga yechiladi:** har bir belgilangan dars uchun `narx / oydagi darslar soni`. Oyda 8, 12 yoki 13 dars bo'lsa ham jami oylik narxga teng. Oldindan to'lagan o'quvchining balansi musbat bo'lib turadi va darsma-dars kamayadi.
- **Davomat belgilanmagan dars uchun pul yechilmaydi.** Shuning uchun belgilanmay qolgan darslarni ko'rsatish 2-bosqichdagi dashboardga kiradi.
- **Bekor qilingan darsga hech kim to'lamaydi,** lekin oyning qolgan darslari to'liq oylik narxni beradi. Bonus dars bepul.
- **Narx o'zgarsa,** faqat keyin belgilangan darslarga ta'sir qiladi. Chegirma esa boshlanish sanasidan qayta hisoblanadi.
- **To'lov faqat shu kuni va kassa smenasi yopilmagan bo'lsa bekor qilinadi,** keyin refund. Refund balansdan oshmaydi.
- **O'qituvchi faqat o'z guruhlarini ko'radi** (o'rinbosar bo'lgan darsini ham), balansni ko'rmaydi. Xodimni filiallar bilan cheklash mumkin.
- **Bir kishi bir nechta markaz va rolda** ishlaydi: `POST /auth/switch`.

**Rejadan farqlar:**

- `permission` jadvali yo'q: huquqlar ro'yxati kodda, chunki har birini endpoint tekshiradi. Qaysi rolda qaysi huquq borligi bazada (`role.permissions`).
- `expense` o'rniga bitta kassa kitobi: `cash_entry`. To'lov, refund, xarajat va ish haqi shu yerda, P&L (M7) undan hisoblanadi. Takrorlanuvchi xarajat alohida: `expense_template`.
- 2-bosqichning bir qismi oldinroq tayyor bo'ldi: yangi yo'llar (`/branches`, `/enrollments`), `PATCH`, `{items, total}`, `UUID`. ERD o'zgargani uchun endpointlar baribir qayta yozildi.

**Keyingi bosqichlarga qoldi:**

- ~~Darslar hali avtomatik yaratilmaydi.~~ 2-bosqichda tuzatildi.
- ~~`waitlist`, `lead_task` va o'quv rejasi (`curriculum`) jadvallarining endpointlari yo'q.~~ 2-bosqichda qo'shildi.
- ~~Bir martalik dars xona va o'qituvchi to'qnashuviga tekshirilmaydi.~~ 2-bosqichda tuzatildi.
- ~~Parolni foydalanuvchi o'zi almashtira olmaydi, faqat `/admin` orqali.~~ 3-bosqichda tuzatildi.
- Ish haqi qoidalari va vedomost saqlanadi, summani tizim hisoblamaydi (5-bosqich).
- qtest bilan kirish: `users.qtest_user_id` ustuni tayyor, ulash Q2 ga bog'liq.

### Bosqich 2 — API v1 (kod tayyor)

- [x] Yagona uslub: `/branches`, `/enrollments`, `PATCH`, `{items, total}`, `UUID` tur (1-bosqichda tayyor), bir xil xato formati.
- [x] Markaz va filial tokendan olinadi, so'rov ichidan emas (1-bosqichda tayyor).
- [x] N+1 va `selectin` zanjiri tuzatildi (1-bosqichda: avtomatik yuklash taqiqlangan), so'rovlar soni testda tekshiriladi (3.5).
- [x] Dars generatsiyasi Celery'da: takrorlanmaydi, bayramlarni hisobga oladi.
- [x] To'qnashuv: xona **va** o'qituvchi. Ko'chirish, bekor qilish, o'rinbosar, bo'sh vaqt qidirish.
- [x] CRM: vazifalar, takroriy telefon, rad sababi, sinov darsi, lid → o'quvchi. Kanban bitta so'rovda.
- [x] Guruhdan guruhga o'tkazish, kutish ro'yxati, guruhni yopish, dashboard endpointi (belgilanmagan darslar bilan).
- [x] O'quv rejasi (`/courses/{id}/topics`), kalendar (kun, hafta, oy), bayramlar.

**Tayyor mezoni:** 3.5 dagi maqsadlar bajarilgan, OpenAPI'dan TypeScript mijoz xatosiz chiqadi. **Bajarildi:** `openapi-typescript` bilan 143 ta amal uchun mijoz chiqdi va `tsc --strict` dan xatosiz o'tdi.

**Qanday ishlaydi:**

- **Darslar 35 kun oldinga yaratiladi:** har kecha 00:10 da va jadval o'zgarganda darhol. Worker bir hafta ishlamay qolsa, o'tgan darslar ham tiklanadi. O'tilgan, ko'chirilgan va bekor qilingan darslarga tegilmaydi.
- **Bayramda dars bekor bo'ladi, oylik narx o'zgarmaydi:** qolgan darslar shuncha qimmatlashadi (12 o'rniga 10 dars bo'lsa, har biri 600 000 / 10). Bayram o'chirilsa, darslar qaytadi.
- **Ko'chirilgan dars o'z oyida hisoblanadi.** Fevral darsi martda o'tilsa ham, puli fevralga yoziladi.
- **Bitta telefon raqamida bitta ochiq lid.** Ikkinchisi 409 va mavjud lidning `id` si bilan qaytadi. Ikkinchi farzand uchun `allow_duplicate` yuboriladi.
- **Sinov darsi haqiqiy darsga bog'lanadi:** dars ko'chsa, vazifa vaqti ham ko'chadi. O'qituvchi davomat sahifasida mehmonning faqat ismini ko'radi.
- **Guruhdan o'tkazishda** kelishilgan narx va chegirma o'quvchi bilan birga ketadi. Holati `left` emas, `transferred`: ketganlar soni buzilmaydi.
- **Guruh faqat `/close` orqali yopiladi.** O'tib ketgan, lekin belgilanmagan darslar qoladi: ularni keyin ham belgilash mumkin.

**Rejadan farqlar:**

- Celery natijalarni saqlamaydi va Redis'ning 1-bazasida ishlaydi. Chiqarilgan tokenlar 0-bazada.
- Dars sahifasi `GET /lessons/{id}` endi sinov darsiga keladiganlarni ham qaytaradi.

**Keyingi bosqichlarga qoldi:**

- ~~Lid bosqichlarini markaz o'zi sozlaydigan endpoint yo'q.~~ 3-bosqichda qo'shildi.
- Lid sinov darsiga yozilganda bosqichi o'zi o'zgarmaydi, uni xodim suradi.
- Joy bo'shaganda yoki dars ko'chganda xabar yuborilmaydi (4-bosqich).
- Marketing roli darslarni ko'rmaydi, shuning uchun sinov darsini administrator yoki menejer belgilaydi. Kerak bo'lsa, rolga `groups.read` qo'shiladi.

### Bosqich 3 — Frontend MVP (kod tayyor)

- [x] Asos: Vite, TypeScript, router, API mijozi, uz-lotin / uz-kirill / rus tillari, qtest ranglari va shriftlari. Interfeys va landingda nom: tizm.qtest.uz.
- [x] Kirish, parolni almashtirish, markaz va rol almashtirish, huquqqa qarab menyu.
- [x] Ekranlar: dashboard, lidlar (kanban, ro'yxat, kartochka, vazifalar), o'quvchilar (ro'yxat, filtr, profil), kurslar, guruhlar, jadval (kun, hafta, oy), davomat, to'lovlar, qarzdorlar, xodimlar, filial va xonalar, sozlamalar.
- [x] Telefonda ishlaydi: davomat va to'lov qabul qilish birinchi navbatda.
- [x] Landing: o'zbekcha, qtest uslubida, ariza formasi → CRM'ga lid. Matn va tuzilish: [landing.md](landing.md).
- [ ] Deploy: DNS, HTTPS, nginx, kunlik backup, xatolar monitoringi. **Fayllar tayyor va sinalgan** (`infra/`, [deploy.md](deploy.md)), serverga qo'yish qoldi.

**Tayyor mezoni:** administrator lid → o'quvchi → guruh → davomat → to'lov yo'lini yangi interfeysda to'liq bajaradi. **Bajarildi:** `frontend/e2e/office.spec.ts`, kompyuter va telefon o'lchamida.

**Qanday ishlaydi:**

- **Sessiya httpOnly cookie'da, 14 kun.** Yozish so'rovlari CSRF token talab qiladi. Parol almashsa, boshqa qurilmalardagi kirish tugaydi. Noto'g'ri parol 15 daqiqada 10 martadan oshsa, urinish to'xtatiladi.
- **Parolni unutgan xodimga** direktor yoki HR yangisini qo'yadi.
- **Darsning narxi butun so'mga yaxlitlanadi.** Alohida dars emas, oy boshidan yig'ilgan summa yaxlitlanadi, shuning uchun to'liq oy aynan oylik narxga teng chiqadi.
- **To'lov menyuda tanlangan filialga yoziladi:** pul o'sha kassada turadi. "Barcha filiallar" tanlangan bo'lsa, o'quvchining filialiga.
- **Lid bosqichlarini markaz o'zi sozlaydi.** Ichida lid bor bosqich o'chmaydi.
- **Landingdagi ariza** jamoaning o'z markaziga lid bo'lib tushadi (`APPLICATIONS_CENTRE_ID`). Bir manzildan soatiga 5 ta.
- **Xatolar monitoringi** (`SENTRY_DSN`): faqat kod joyi yuboriladi, o'quvchi ma'lumoti, so'rov matni va qidiruv so'zi emas. `/api/v1/health` baza va Redis'ni tekshiradi.

**Rejadan farqlar:**

- Landingda "Hisobotlar" o'rniga "Lidlar" va "Telefonda va uch tilda": hisobotlar 6-bosqichda.
- Sozlamalarda to'lov kuni va standart chegirma turi ko'rinmaydi: ularni hali hech narsa ishlatmaydi (4- va 5-bosqich).

**Keyingi bosqichlarga qoldi:**

- Kirish login va parol bilan, qtest akkaunti orqali emas (Q2).
- Dars mavzusini faqat `groups.manage` huquqi bor xodim belgilaydi, o'qituvchi emas.
- Landingda aloqa telefoni va Telegram yo'q: haqiqiysi berilgach qo'shiladi.

### Bosqich 4 — Bot, SMS, import va pilot (kod tayyor, pilot qoldi)

- [x] Telegram bot va Mini App: o'qituvchi uchun bugungi darslar va davomat; o'quvchi va ota-ona uchun jadval, davomat, balans. Kirish parolsiz: bot raqamni biladi, Telegram imzosi tekshiriladi. Haqiqiy bot bilan hali sinalmagan (token kerak).
- [x] Xabarlar navbati, shablonlar, SMS provayder. Triggerlar: qarz, kelmagan dars, ko'chirilgan va bekor qilingan dars, sinov darsi. Avval Telegram, keyin (markaz ruxsat bersa) SMS. SMS uchun Eskiz kodi yozilgan, haqiqiy akkaunt bilan hali sinalmagan (Q4).
- [x] Excel import: o'quvchi, guruh, o'qituvchi, to'lov, lid. Yuklashdan oldin xatolar ko'rsatiladi. Shablon markazning o'z ro'yxatlari bilan beriladi, fayl yo to'liq yuklanadi, yo umuman yuklanmaydi.
- [x] Lid manbasi: har bir reklamaga alohida havola (ariza sahifasi `/a/<kod>`, botda `?start=<kod>`, landingda `utm_campaign`), nechta lid va o'quvchi kelgani, bitta lid narxi.
- [x] Direktorga kechki hisobot Telegram'da: har kuni 20:30, darslar, davomat, tushum, qarzdorlar, yangi lidlar. Sozlamalarda o'chiriladi.
- [ ] 5–10 markazda bepul pilot.

**Tayyor mezoni:** pilot markaz Excel va daftarsiz bir oy ishlaydi, oy oxirida kassa mos keladi.

**Pilotdan oldin kerak:** server va DNS, Telegram bot tokeni, SMS akkaunti. Haqiqiy bot va haqiqiy SMS bilan bir marta sinab ko'rish.

**Keyingi bosqichlarga qoldi:**

- Jadvaldan tashqari qo'shilgan dars (`scheduled_for` bo'sh) ko'chirilsa, xabar ketmaydi.
- Excel shabloni Telegram ichida yuklab olinmaydi, brauzerda kirish kerak.
- Bot, Mini App va ariza sahifasi ikki tilda, xabar matnlari va kechki hisobot esa o'zbekcha.

### Bosqich 5 — Pul va avtomatlashtirish (kod tayyor)

- [x] Click, Payme, Uzum. Bir to'lov ikki marta yozilmaydi. Kunlik jami va kabinetdan olingan Excel ro'yxati bilan solishtirish bor. Payme fiskal cheki: IKPU yuboriladi, chek havolasi saqlanadi. Rasmiy hujjatlar bo'yicha yozilgan va testdan o'tgan, haqiqiy shartnoma bilan hali sinalmagan (Q4).
- [x] Moliya sahifasi: foyda va zarar (pul qaysi oyga tegishli bo'lsa, o'sha oyda), oy rejasi (markaz yoki filial bo'yicha), guruhlar rentabelligi (umumiy xarajat dars soatlariga qarab bo'linadi), kassa kitobi, kassadan bankka ko'chirish, egasining puli, doimiy xarajatlar va ularni to'lash vaqti. Kassa smenasini yopish avvaldan bor edi.
- [x] Ish haqi: 7 ta formula (fiks, dars narxidan foiz, to'langan puldan foiz, har dars, har soat, o'quvchi boshiga, har kelgan uchun), guruh bo'yicha qoida, o'rinbosar, avans, bonus va jarima, oylik varaqasi. Tasdiqlangan oydagi dars keyin tuzatilsa, farqi keyingi oyga alohida qator bo'lib tushadi (3 oygacha). O'qituvchi hisobini dars va o'quvchi kesimida ko'radi.
- [x] Chegirma qoidalari: aka-uka (bir ota-onaning bolalariga tizim o'zi beradi va to'xtatadi), oldindan to'lov (kassir tanlaydi, tizim summani hisoblaydi), promokod. Pul qaytarishda oldindan to'lov chegirmasi bekor qilinsa, o'tgan darslar to'liq narxda qayta hisoblanadi. Muzlatish sanali: boshlanishi, tugashi, sababi. Qarzdorni avtomatik muzlatish markaz sozlamasida, to'lasa shu zahoti ochiladi.
- [x] O'zgarishlar jurnali ekrani: kim, qachon, nimani o'zgartirgan, eski va yangi qiymati, filtrlar.
- [x] Telegram orqali kirish: login telefon raqami, bir martalik kodni bot yuboradi (5 daqiqa, bir marta, 5 ta xato urinish). Doimiy parol ixtiyoriy, kod bilan kirgan odam uni 15 daqiqa ichida eskisini bilmasdan almashtiradi. Haqiqiy bot bilan hali sinalmagan.
- [x] Markaz logosi: direktor yuklaydi, chap menyuda Tizm logosi o'rnida logo va yonida markaz nomi turadi. Logo bo'lmasa, nom yonida Tizm belgisi. Bosh sahifa, kirish sahifasi va ranglar o'zgarmaydi.
- [x] PDF hujjatlar: shartnoma (markaz matnini o'zi yozadi, tizim raqam beradi va ma'lumotni qo'yadi, tuzilgan shartnoma matni keyin o'zgarmaydi), to'lov cheki (80 mm printer uchun, Payme fiskal chekining QR kodi bilan), ish haqi vedomosti. Odatiy shartnoma matnini huquqshunos ko'rib chiqishi kerak. O'zimizdagi chek fiskal chek emas.
- [x] Referal: do'stini olib kelgan o'quvchiga va yangi kelganga bonus (summalar sozlamada). Yangi o'quvchi birinchi to'laganda hisobga tushadi, puli to'liq qaytsa bonus ham qaytadi. Har bir o'quvchining o'z havolasi bor: ota-ona uni Mini App'dan do'stiga yuboradi, bot yoki ariza sahifasi orqali kelgan odam lid bo'ladi va kim olib kelgani yozilib turadi.
- [x] QR davomat. Har filialning kirish ekrani bor: planshetda login qilmasdan maxfiy havola bilan ochiladi, QR kod 20 soniyada almashadi, shuning uchun uning surati ish bermaydi. Kelgan odam kodni telefonda skanerlaydi va bot orqali belgilanadi: o'quvchi yoki ota-ona darsga, xodim ishga keldi (yarim soatdan keyin skanerlasa, ketdi). Telefoni yo'qlar uchun QR kodli kartalar chop etiladi, ekran ularni kamera, skaner yoki qo'lda yozilgan kod orqali o'qiydi. O'quvchining kelgani o'qituvchiga tayyor belgi bo'lib chiqadi, pul esa faqat o'qituvchi saqlagach yechiladi. Ota-onaga «darsga keldi» xabari boradi. Haqiqiy bot va planshetda hali sinalmagan.
- [x] Coin tizimi va mini do'kon. Sozlamada yoqiladi. Coin darsga o'z vaqtida kelgani uchun o'zi yoziladi (davomat tuzatilsa, coin ham tuzatiladi), yaxshi natija uchun qo'lda beriladi: o'qituvchi faqat o'z guruhiga beradi, ayirishni faqat o'quvchilarni boshqaradigan xodim qiladi. Balans pul kabi qatorlar yig'indisi, bazada qator o'zgarmaydi. Do'konda sovg'a, rasmi, narxi va soni bor; buyurtmani ofis yoki Mini App'dan ota-ona beradi, coin shu zahoti yechiladi, bekor bo'lsa qaytadi. Guruhda shu oyning reytingi: coin sarflagan orqaga tushmaydi. Pulga aloqasi yo'q.
- [x] Direktor ekranlari (Mini App) va ota-ona onlayn to'lovi. «Umumiy» sahifasi telefonda bir ekranda: oy tushumi o'tgan oyning shu kuni bilan (grafik), bugungi tushum, qarz, davomat, o'quvchilar, filiallar solishtiruvi va e'tibor kerak bo'lgan ishlar: belgilanmagan darslar, kechikkan vazifalar, hech kim qo'ng'iroq rejalashtirmagan lidlar, ketma-ket 3 darsga kelmagan o'quvchilar, yarmi ham to'lmagan guruhlar. `finance.read` huquqi borlar uchun, Mini App ularda shu sahifadan boshlanadi.

### Bosqich 6 — O'quv jarayoni, HR, tahlil (kod tayyor, qtest qoldi)

- [x] Mock imtihonlar. Guruhda imtihon ochiladi, natijani o'qituvchi yoki ofis kiritadi, ball o'zi hisoblanadi: IELTS (to'rt bo'lim o'rtachasi, yarim ballgacha yaxlitlanadi), CEFR (75 ball, B1 38 dan, B2 51 dan, C1 65 dan), DTM (to'g'ri javoblar: 1,1, 3,1 va 2,1 balldan, jami 189) va markazning o'z testi (eng yuqori ballni o'zi belgilaydi).
- [ ] qtest integratsiyasi: guruh va natijalar sinxroni. qtest kodi kerak (Q2), busiz boshlab bo'lmaydi.
- [x] Baholar, uy vazifa, materiallar, progress hisoboti, QR-kodli sertifikat. O'qituvchi dars sahifasida 1–5 baho qo'yadi, mavzuni tanlaydi (navbatdagisi taklif qilinadi), vazifa beradi va keyingi darsda tekshiradi (o'rniga kelgan o'qituvchi ham). Materiallar havola: kurs uchun ofis, o'z guruhi uchun o'qituvchi qo'shadi, "faqat o'qituvchilarga" deb belgilasa bo'ladi. Natijalar o'quvchi kartasida va PDF'da, Mini App'da ota-onaga ham ko'rinadi. Sertifikat bitta o'quvchiga yoki butun guruhga beriladi, QR-kodi ochiq sahifani ochadi: haqiqiy yoki bekor qilingan.
- [x] PWA: push, o'rnatish, oflayn davomat. Tizm telefon va kompyuterga ilova bo'lib o'rnatiladi, internetsiz ochiladi. O'qituvchining bugungi darslari oldindan yuklanadi; internet yo'qligida belgilangan davomat qurilmada saqlanadi va aloqa tiklanganda o'zi yuboriladi. Shu orada darsni boshqa odam belgilagan bo'lsa, ustidan yozilmaydi, o'qituvchidan so'raladi. Xodim brauzer bildirishnomasini yoqishi mumkin. Yangi xabarlar: 30 daqiqada belgilanmagan davomat (o'qituvchiga) va yangi ariza (lidlar bilan ishlaydiganlarga), push yoki Telegram orqali. Push'ning haqiqiy yetkazilishi (Google, Apple) va iPhone hali sinalmagan.
- [x] HR: vakansiya va nomzodlar, hujjat muddatlari, ta'til, dars kuzatuvi, KPI. Vakansiyaning ochiq havolasi bor: nomzod arizani o'zi to'ldiradi, ishga olinsa, xodim kartasi uning ma'lumotlari bilan ochiladi. Hujjatning nomi, raqami va muddati saqlanadi (nusxasi emas), tugashiga 14 kun qolganda eslatiladi. Ta'tilni xodim "Mening ishim" sahifasidan so'raydi, boshqaruvchi tasdiqlaydi va shu kunlardagi darslarga bitta tugma bilan o'rinbosar qo'yadi: band bo'lgan vaqtlari o'tkazib yuboriladi. Darsni kuzatgan odam olti band bo'yicha 1–5 baho qo'yadi, o'qituvchi buni o'qiydi. Oy natijalari o'zi hisoblanadi: o'tilgan darslar, davomat, ketmagan o'quvchilar, imtihon bali, uy vazifasi, o'z kunida belgilangan davomat, kuzatuv bahosi, lidlar va vazifalar. Markaz ularga maqsad qo'yadi, mukofot esa ish haqiga qo'lda qo'shiladi.
- [x] Hisobotlar (Excel, PDF), reklama ROI, CAC va LTV, kogorta, qoidali churn, prognozlar. «Tahlil» sahifasi. Ketishi mumkin bo'lgan o'quvchilar davomat, qarz, baho, uy vazifasi va uzoq tanaffus bo'yicha topiladi, sababi yonida yoziladi; qo'ng'iroq qilgan odam nima deyishganini yozadi va o'quvchi bir necha hafta ro'yxatdan chiqadi. Har oyda kelgan va ketganlar, kelgan oyi bo'yicha nechtasi qolgani, bitta o'quvchidan oyiga va butun davrda qancha tushishi (LTV). Har bir reklama bo'yicha lid, o'quvchi, ulardan tushgan pul va ROI; kassadagi reklama xarajati bo'yicha bitta yangi o'quvchi narxi (CAC). Bu va keyingi oy prognozi jadval, narx, chegirma va oxirgi uch oydagi odatiy kelish-ketish bo'yicha hisoblanadi. Yettita ro'yxat Excelda, oylik hisobot PDF'da. Qoidalar ballari taxminiy, ularning qanchalik to'g'ri chiqqani 7-bosqichdagi tekshiruvda ko'rinadi.
- [x] Joylashuv xaritasi. O'quvchining uy manzili (doimiy kuzatuv emas) xaritada nuqta bo'lib turadi. Uni ota-onasi yoki katta yoshli o'quvchining o'zi Mini App'dan yuboradi (sozlamada yoqiladi) yoki ofis kiritadi. Kim va qachon rozilik bergani saqlanadi; 18 yoshgacha bo'lganlar uchun faqat ota-ona rozilik beradi. Rozilik istalgan payt qaytarib olinadi, shunda koordinata butunlay o'chadi, ketgan o'quvchiniki ham. «Xarita» sahifasida filiallar va uylar, guruh va filial filtri, filialgacha masofa, eng uzoqda yashaydiganlar va boshqa filial yaqinroq bo'lganlar. Aniq nuqta faqat alohida ruxsati bor xodimga (standart: direktor va menejer), qolgan ofisga ikki kilometrlik hududlarda nechta o'quvchi borligi ko'rinadi. Telefonning joylashuvni aniqlashi haqiqiy Telegram ichida hali sinalmagan, xaritani bosib belgilash har doim ishlaydi.
- [x] Sayt konstruktori. Har markazning `tizm.qtest.uz/c/<nomi>` manzilida ochiq sahifasi bo'ladi. «Sayt» bo'limida marketing yoki direktor sarlavha, surat, rang va bo'limlarni tanlaydi: kurslar, biz haqimizda, raqamlar, o'qituvchilar, natijalar, fikrlar, suratlar, savollar, manzillar, ariza. Yonida sahifa telefonda va kompyuterda qanday ko'rinishi darrov chiqadi. Kurslar, narxlar, filiallar va telefon Tizmdan o'zi olinadi. Ariza lidlarga tushadi, reklama havolasi bilan kelgan bo'lsa, o'sha reklamaga yoziladi. O'z domeni 7-bosqichda.
- [x] IP-telefoniya (OnlinePBX). Markaz raqamiga qo'ng'iroq bo'lsa, xodim ekranida kim ekani chiqadi: ota-ona, farzandi, guruhi, balansi yoki lid va bosqichi. Notanish raqam lid bo'ladi. Javob berilmagan qo'ng'iroq «Qayta qo'ng'iroq kerak» ro'yxatida turadi, xodimlarga xabar boradi, gaplashilgach o'zi yopiladi. Raqam ustiga bosilsa, xodimning telefoni jiringlab, o'sha raqamni teradi. Suhbat yozuvi va izoh qo'ng'iroq kartochkasida, o'quvchi va lid sahifasida tarix bor. Soxta OnlinePBX bilan tekshirilgan, haqiqiy shartnoma bilan hali sinalmagan.

### Bosqich 7 — Farqlovchi funksiyalar (kod tayyor)

- [x] MCP server: OAuth, faqat o'qish, foydalanuvchi roli doirasida, har so'rov jurnalda. Ichki AI chat shu vositalardan foydalanadi. Chat haqiqiy Claude kaliti bilan hali sinalmagan.
- [x] Churn modeli va markazlar benchmarki. Har hafta qoidalar o'tgan oylarga qo'yib ko'riladi: o'sha kuni ro'yxatda kim bo'lardi va bir oy ichida kim ketdi. Natija «Tahlil» sahifasida yoziladi. Kamida 40 ta ketgan o'quvchi yig'ilsa, markazning o'z modeli o'rganadi va u ko'rmagan oylarda qoidalardan kamida 15% ko'p ketganni topsagina ishlatiladi. Benchmark ixtiyoriy: qatnashgan markaz davomat, to'lov, ketish, guruh to'lishi, lid konversiyasi va bitta o'quvchidan tushumni boshqalarniki bilan solishtiradi, kamida 5 markaz bo'lgandagina. Haqiqiy markazlar ma'lumotida hali sinalmagan.
- [x] Ochiq API va webhook. Direktor «Sozlamalar» da kalit yaratadi va nimalar mumkinligini belgilaydi: guruhlar, o'quvchilar, to'lovlar, lidlar. Yangi o'quvchi, to'lov, lid yoki o'tilgan dars haqida imzolangan xabar boradi, javob bo'lmasa qayta yuboriladi, jurnali va sinov tugmasi bor. Dasturchilar uchun hujjat: `docs/api.md`.
- [x] Xodimlar chati: ikki kishi orasida va guruh bo'lib yozishish, rasm yuborish, o'qilganini ko'rish, bildirishnoma. Suhbatni faqat a'zolari o'qiydi.
- [x] White-label va o'z domeni. Markaz Sozlamalarda o'z domenini yozadi va ikkita DNS yozuvini kiritadi, server sertifikatni o'zi oladi. O'sha manzilda markazning ochiq sahifasi, logosi, nomi va rangi turadi, reklama va vakansiya havolalari ham unga o'tadi. Rang domensiz ham tanlanadi. Haqiqiy domen va Let's Encrypt bilan serverda sinash qoldi. Ota-onalar kabineti, bot va sertifikatlar Tizm manzilida qoladi.
- [x] Nasiya: qarzni kelishilgan kunlarga bo'lib to'lash. Moliyachi yoki menejer o'quvchi kartasida qarzni qismlarga bo'ladi. Bir kun oldin va kechiksa ertasiga ota-onaga eslatma boradi, kelishuvga amal qilayotgan o'quvchi muzlatilmaydi va oylik eslatmada ortiqcha bezovta qilinmaydi. Ota-ona qismlarni kabinetida ko'radi. Bank nasiyasi (Uzum Nasiya va boshqalar) ulanmagan: u alohida shartnoma talab qiladi.

### Oxirgi qadam — papkalar joylashuvi

Foydalanuvchi qarori (2026-12-17): hamma bosqichlar tugagach, repozitoriy ildizida faqat shular qoladi.

- [x] `backend/`: `apps`, `migrations`, `tests`, `scripts`, `fake_data`, `main.py`, `alembic.ini`, `pytest.ini`, `requirements*.txt`.
- [x] `frontend/`: hozirgidek.
- [x] `docs/`: hozirgidek.
- [x] `infra/`: avvalgi `deploy/` (nginx, systemd, zaxira nusxa).
- [x] `README.md`, `LICENSE`, `Makefile`, `.env.example`, `.github` ildizda qoladi. CI, Docker, Makefile va hujjatlardagi yo'llar yangilanadi, fayllar `git mv` bilan ko'chiriladi, to'liq testlar qayta o'tkaziladi.

## 6. Spetsifikatsiyadan farqlar

- **0–2-bosqichlar qo'shildi.** Spetsifikatsiya noldan boshlashni nazarda tutgan, bizda tuzatilishi kerak bo'lgan kod bor.
- **Test moduli yozilmaydi**, qtest ulanadi.
- **Ledger, ko'p rollilik, audit log va maxsus maydonlar 1-bosqichda.** Keyin qo'shilsa, butun baza qayta quriladi.
- **Shaxsiy ma'lumotlar** O'zbekistondagi serverda saqlanishi kerak. Server 3-bosqichgacha tanlanadi, yurist tasdig'i kerak.

## 7. Hal qilinishi kerak bo'lgan savollar

| # | Savol | Tavsiya | Qachongacha |
| --- | --- | --- | --- |
| ~~Q1~~ | Hozirgi bazada haqiqiy markaz ma'lumoti bormi? | **Hal qilindi (2026-12-16):** yo'q, hammasi fake. Baza noldan quriladi | — |
| Q2 | Kirish qtest akkaunti orqalimi yoki alohida? | qtest orqali. Buning uchun qtest kodi kerak, u bu kompyuterda topilmadi. Hozir telefon raqami va Telegram kodi yoki parol ishlaydi (foydalanuvchi qarori, 2026-12-17), qtest keyin qo'shilishi mumkin | Bosqich 3 |
| Q3 | Kelmagan dars uchun pul yechiladimi? | Markaz sozlamasi. Tavsiya qilingan standart qo'yildi: oylikda ha, darsbayda yo'q, sababli kelmagan uchun yo'q. Boshqacha kerak bo'lsa, ayting | Pilotgacha |
| Q4 | Click, Payme va SMS shartnomalari kimning nomidan? | Arizani hoziroq boshlash: javob muddati bizga bog'liq emas | Bosqich 4–5 |
