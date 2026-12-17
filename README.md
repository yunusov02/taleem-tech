# tizm.qtest.uz

O'quv markazlarini boshqarish tizimi. Backend: FastAPI, SQLModel, PostgreSQL, Redis, Celery. Interfeys (`frontend/`): React, TypeScript, Vite.

| Papka | Nima bor |
| --- | --- |
| `backend/` | API, fon vazifalari, migratsiyalar, testlar, demo ma'lumot |
| `frontend/` | interfeys va brauzer testlari |
| `docs/` | reja, o'rnatish, ochiq API hujjati |
| `infra/` | nginx, systemd, zaxira nusxa, yangi versiyani chiqarish |

Quyida `apps/...`, `tests/...` kabi yo'llar `backend/` ichida. `make` buyruqlari ildizdan ishlaydi, `.env` ham ildizda turadi.

Reja va bosqichlar: [docs/ROADMAP.md](docs/ROADMAP.md). O'z telefoniyamiz (tugallanmagan): [docs/telephony.md](docs/telephony.md). Serverga o'rnatish: [docs/deploy.md](docs/deploy.md)

## Ishga tushirish

### Docker bilan

Faqat Docker kerak, `.env` shart emas: local uchun qiymatlar `compose.yaml` da yozilgan.

```bash
docker compose up -d --build
docker compose exec api python -m fake_data.main   # demo ma'lumot, faqat bo'sh bazaga
```

Sayt: http://localhost:5173 (demo'dan keyin login: `demo`, parol: `password`). API: http://localhost:8000/api/v1/docs,
platforma paneli: http://localhost:8000/admin (`admin` / `admin`).

- `backend/` va `frontend/src` dagi o'zgarish darrov ko'rinadi. Fon vazifalari uchun: `docker compose restart worker`.
- Paket qo'shilsa yoki `frontend/` ildizidagi fayl o'zgarsa: `docker compose up -d --build`.
- Telegram, Eskiz, Claude kalitlari `.env` ga yoziladi, keyin `docker compose up -d`.
- To'xtatish: `docker compose down`. `docker compose down -v` bazani ham **o'chiradi**.

Bu fayllar faqat local uchun, serverga [docs/deploy.md](docs/deploy.md) bo'yicha o'rnatiladi.

### Dockersiz

Python 3.12, Node 24, PostgreSQL va Redis kerak.

```bash
python3.12 -m venv backend/venv
backend/venv/bin/pip install -r backend/requirements-dev.txt
cp .env.example .env        # qiymatlarni to'ldiring
make migrate
make run                    # http://localhost:8000, API: /api/v1/docs
make worker                 # alohida terminalda: fon vazifalari
cd frontend && npm install && cd ..
make web                    # alohida terminalda: http://localhost:5173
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

Interfeys testlari `frontend/` ichida:

```bash
npm run check               # turlar va lint
npm test                    # unit testlar
npm run e2e                 # brauzerda: lid, o'quvchi, guruh, davomat, to'lov
```

`npm run e2e` uchun Chrome, demo ma'lumotli baza va ishlab turgan API (`make run`) kerak. API
boshqa manzilda bo'lsa: `API_URL=http://localhost:8765 npm run e2e`. Telegram testlari API'dagi
`TELEGRAM_BOT_TOKEN` (istalgan yozuv, masalan `1:pretend`) va `SECRET_KEY` ni ham so'raydi, bo'lmasa
o'tkazib yuboriladi.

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

**Kirish**

- Login telefon raqami. Kodni `apps/auth/codes.py` yaratadi, bot yuboradi. Redis'da kodning o'zi emas, izi turadi. Javob raqam bazada bor-yo'qligini aytmaydi.
- Bot odamni hali tanimasa, kod so'rovi 10 daqiqa eslab qolinadi va raqamini yuborishi bilan beriladi.
- Parol ixtiyoriy (`password_hash` bo'sh bo'lishi mumkin). Kod bilan kirgandan keyin 15 daqiqa ichida eskisini so'ramasdan almashtirsa bo'ladi.

**Pul**

- Balans = `ledger_entry` yig'indisi, manfiy bo'lsa qarz. Alohida saqlanadigan balans yo'q.
- `ledger_entry`, `cash_entry` va `audit_log` ga faqat qator qo'shiladi. Xato teskari yozuv bilan tuzatiladi, o'zgartirish va o'chirishni baza rad etadi.
- Hisoblash `apps/payments/billing.py` da: davomat belgilanganda `settle` qilinishi kerak bo'lgan summa bilan ledger'dagi farqni yozadi. Takror chaqirish hech narsani o'zgartirmaydi.

**Onlayn to'lov**

- Har bir markazning o'z shartnomasi bor (`payment_provider`), pul to'g'ri uning hisobiga tushadi. Kalit hech qayerda ko'rsatilmaydi, audit jurnalida ham.
- `apps/online/gateway.py` bitta to'lovni bir marta yozadi: yaratish, tasdiqlash, bekor qilish. `payme.py`, `click.py`, `uzum.py` faqat o'z protokolini shu amallarga o'giradi. Ular javobni olmasa, so'rovni takrorlaydi, natija o'zgarmasligi kerak.
- O'quvchi `student.code` bilan topiladi. To'lov tizimi ulangan bo'lsa, kassir shu turdagi to'lovni qo'lda yoza olmaydi, aks holda pul ikki marta tushadi.
- To'langandan keyingi bekor qilish refund bo'lib yoziladi va balans manfiy bo'lishi mumkin: pul kartaga qaytib bo'lgan.

**Chegirma va muzlatish**

- Narxga faqat `Discount` qatori ta'sir qiladi. Qoidalar (`discount_rule`) shu qatorlarni yozadi: `apps/enrollment/discounts.py` (aka-uka, promokod), `apps/payments/prepayment.py` (oldindan to'lov).
- `give_siblings` guruhlarni qulflaydi va o'zi commit qiladi, shuning uchun u tranzaksiya oxirida, boshqa hech narsa qulflanmaganda chaqiriladi. Odam olib tashlagan chegirmani (`ended_by_id`) qoida qaytarmaydi.
- Muzlatish kunlari `enrollment_freeze` da, `Enrollment.status` faqat bugungi holat. Biror kunda o'quvchi darsda bo'lishi kerakmi, degan savolga `frozen_on(day)` javob beradi. Har kecha 00:30 da `refresh_places` holatlarni yangilaydi.

**Nasiya (bo'lib to'lash)**

- `apps/instalments/`: qarz kelishilgan kunlarga bo'linadi. Bu pul emas, va'da: `ledger_entry` ga hech narsa yozilmaydi, balans o'zgarmaydi. O'quvchida bitta ochiq kelishuv bo'ladi, yangisi eskisini yopadi.
- Nima to'langani saqlanmaydi, `state.py` uni har safar hisoblaydi: kelishuvdan keyin kelgan pul muddati eng birinchi kelgan narsaga ketadi. Bu kelishuvning qismi ham, oylik darslar ham bo'lishi mumkin. Shuning uchun yangi oyni vaqtida, eski qarzni qismlab to'layotgan oila kechikkan hisoblanmaydi.
- Hozir qancha so'ralishini `plan.asked(day)` aytadi. Oylik eslatma, qarz uchun muzlatish va xavf ro'yxati shunga qaraydi. Muzlatish muhlati har bir qism kunidan alohida sanaladi.
- To'liq to'langan kelishuvni tungi vazifa yopadi (`is_kept`): shu kunning o'zida to'lov bekor qilinishi mumkin.

**Referal**

- `settle_referral` (`apps/payments/referral.py`) har to'lov, qaytarish va bekor qilishdan keyin chaqiriladi. Bonus `ledger_entry.referral_id` bo'yicha topiladi, shuning uchun takror chaqirilsa ham bir marta beriladi.
- Havoladagi kod `r-` bilan boshlanadi va o'quvchi id'sidan yasaladi. Reklama kodlari bilan birga `find_by_code` da o'qiladi.

**Kirish ekrani (QR davomat)**

- `apps/door`: kod `branch id + vaqt + imzo` dan iborat, bazada saqlanmaydi (`code.py`). Bot uni `/start d-...` bo'lib oladi.
- `Arrival` faqat taklif: davomat formasi undan to'ldiriladi, hisob-kitobga ta'siri yo'q. Xodimniki darrov `staff_attendance` ga yoziladi.
- QR chizishda `segno.make_qr`: `segno.make` qisqa matndan micro QR yasaydi, uni ko'p kamera o'qimaydi.

**Direktor sahifasi**

- `apps/dashboard/overview.py`: o'tgan oy bilan faqat o'tgan kunlar soni bo'yicha solishtiriladi, aks holda oy boshida hammasi yomon ko'rinadi.

**Coinlar va do'kon**

- `apps/coins`: balans `coin_entry` qatorlarining yig'indisi, qator o'zgarmaydi va o'chmaydi (`ledger_entry` kabi trigger).
- Dars coini `settle_lesson` da yoziladi, uni `_settle` (darslar) chaqiradi. Berilgan son keyin sozlama o'zgarsa ham o'sha darsda qoladi.
- Rasm yuklash umumiy: serverda `apps/pictures.py`, brauzerda `ui/picture.ts`. SVG qabul qilinmaydi.

**O'qish: baho, vazifa, imtihon**

- `apps/study`. Baho `lesson_attendance.grade` da (1–5), faqat darsda bo'lgan o'quvchiga qo'yiladi.
- Uy vazifa keyingi darsda tekshiriladi va o'sha dars orqali topiladi (`_to_check`), shuning uchun o'rniga kelgan o'qituvchi ham belgilay oladi.
- Imtihon bali bo'limlardan serverda hisoblanadi: `apps/study/scores.py`. Yangi tur: `ExamKind`, `SCALES`, `HIGHEST`, migratsiyadagi CHECK va `examKind.*` matnlari.
- Natijalar bitta joyda yig'iladi (`progress.py`): karta, PDF va Mini App shundan oladi.
- Sertifikatda ism va kurs o'sha kundagidek qoladi. O'chirilgani tekshirish sahifasida "bekor qilingan" bo'lib chiqadi, raqami qayta ishlatilmaydi.

**PDF hujjatlar**

- Hammasi `apps/documents` da, PDF qanday chizilishini faqat `paper.py` biladi (fpdf2, shrift `fonts/` ichida). Yangi hujjat `Paper` ga yozadi va `answer(paper, nom)` qaytaradi.
- Shartnoma tuzilganda to'ldirilgan matn `contract.text` ga saqlanadi. PDF har safar shu matndan chiziladi, shuning uchun shablon yoki o'quvchi o'zgarsa ham imzolangan hujjat o'zgarmaydi.

**Foyda va zarar**

- `apps/finance/report.py` yagona joy. Daromad ledgerdan (darslar narxi), ish haqi varaqadan, qolgani kassa kitobidan olinadi. Oy `cash_entry.period` bo'yicha, u bo'sh bo'lsa, to'langan kuni bo'yicha.
- `transfer`, `owner_in`, `owner_out` kassada bor, foydaga kirmaydi (`NOT_PROFIT`). Yangi toifa qo'shilsa, u `INCOME`, `EXPENSES` yoki `NOT_PROFIT` dan biriga tushishi kerak.

**Ish haqi**

- `apps/finance/pay.py` faqat hisoblaydi, hech narsa yozmaydi: har formula o'tilgan va davomati belgilangan darslar yig'indisi. `payroll.py` qoralamaga yozadi, tasdiqlaydi va to'laydi.
- Qoralama qayta hisoblansa, faqat `is_counted` qatorlar almashadi, qo'lda yozilganlari va avanslar qoladi. Tasdiqlangan hisob o'zgarmaydi, farq keyingi oyga `correction` bo'lib tushadi.
- Yangi formula: `SalaryKind`, `_part` yoki `_add`, migratsiyadagi CHECK va `salaryRule.*` matnlari.

**Xatolar**

- Hamma xato bitta ko'rinishda: `{code, message, details, fields}`. Frontend `code` ga qarab o'z tilida yozadi.
- `raise ApiError(ErrorCode.GROUP_FULL)`. Yangi xato `apps/errors.py` ga qo'shiladi, ishlatilmagan kod testni yiqitadi.

**Jadval**

- Darslarni `apps/lessons/planner.py` yaratadi. Takror ishga tushirish hech narsani o'zgartirmaydi: jadvaldagi har bir o'ringa bitta dars, buni baza tekshiradi.
- Xona, o'qituvchi va guruh bandligi `apps/group/conflicts.py` da. Tekshirishdan oldin `lock_schedule` chaqiriladi.

**Excel import**

- Ustunlar va qatorni o'qish `apps/imports/importers.py` da, har tur uchun bitta klass. Katakchadagi yozuvni (telefon, sana, "600 000 so'm", "Du, Cho, Ju") `cells.py` o'qiydi.
- Obyektlarni formalar ishlatadigan servislar yaratadi (`create_student(..., commit=False)`), shuning uchun qoidalar bir xil. Tekshirish ham xuddi shu ishni qiladi va oxirida bekor qiladi.
- Fayl yo to'liq yuklanadi, yo umuman yuklanmaydi. `keys` va `known` bir narsani ikki marta yuklashdan saqlaydi.

**Xabarlar**

- Servislar xabar yubormaydi. Har daqiqada `apps/messaging/triggers.py` bazaga qarab nima aytish kerakligini o'zi topadi va navbatga (`message`) qo'yadi, `sender.py` yuboradi. Yangi xabar turi: `MessageKind`, `templates.py` dagi matn va `Collector` dagi bitta metod.
- `key` + telefon raqami takrorlanmaydi, shuning uchun bir gap bir odamga bir marta aytiladi. Xato 10 daqiqa ichida tuzatilsa, xabar ketmaydi. Kechasi (21:00–08:00) faqat ertalabgacha kutib bo'lmaydigan xabar ketadi.
- Avval Telegram (bepul), odam botni ochmagan bo'lsa va markaz ruxsat bergan bo'lsa SMS. Kanallar `channels.py` da, testlarda `_client` almashtiriladi.
- Kechki hisobot (`report.py`) 20:30 da direktor rolidagilarga boradi, faqat Telegram orqali. Raqamlar bosh sahifa bilan bitta joydan olinadi (`dashboard/service.py: read_numbers`). Hech narsa bo'lmagan kuni yuborilmaydi.

- Xodimga boradigan xabar turlari `FOR_STAFF` da. Ular brauzerga (push) yoki Telegram'ga boradi, SMS bo'lib ketmaydi. Shifrlash va imzo `webpush.py` da, manzil faqat ma'lum push xizmatlariniki bo'lishi mumkin.

**Internetsiz ishlash**

- `frontend/sw.js` faqat dastur fayllarini saqlaydi va bildirishnomani ko'rsatadi. Fayllar ro'yxatini `vite.config.ts` yozadi. Faqat build qilingan saytda ishlaydi, `npm run dev` da yo'q.
- Ma'lumot `src/offline/memory.ts` da: `KEPT` ro'yxatidagi GET javoblar 36 soat turadi, chiqishda o'chadi. CSRF token saqlanmaydi.
- Yuborilmagan davomat `src/offline/outbox.ts` da, uni faqat muallifi o'chiradi. Yuborishdan oldin dars qayta o'qiladi: u belgilangandan beri o'zgargan bo'lsa, hech narsa yozilmaydi.

**Telegram va oila**

- Botning ishi bitta: telefon raqamini bilish (`telegram_account`). Faqat odamning o'z raqami qabul qilinadi (`contact.user_id`), raqam oxirgi yuborgan odamniki bo'ladi. Javob webhook javobida qaytadi.
- Mini App shu SPA'ning o'zi, `/tg` dan ochiladi. Telegram imzolagan `initData` tekshiriladi va token `Authorization` sarlavhasida yuradi: Telegram'ning veb versiyasida cookie ishlamaydi. Telegram skripti ulanmagan.
- O'quvchi va ota-onaning akkaunti yo'q. `apps/family/access.py`: kartochkada shu raqam yozilgan o'quvchilar shu odamniki, hamma markazda. Ularning tokeni boshqa turda (`family`) va faqat `/family/...` ni ochadi. Yangi yo'l faqat `family.enter(student_id)` orqali ma'lumot olsin.
- Xodimning raqami boshqa odamga o'tsa, u Telegram orqali kira oladi. Ishdan ketgan xodim darhol o'chirilsin.

**Reklama va havolalar**

- Har bir `campaign` ning `code` i butun tizimda bitta: `/a/<code>` (ariza sahifasi) va `t.me/<bot>?start=<code>` qaysi markaz ekanini shundan biladi. Kod o'zgarmaydi, o'chirilgan reklamaning havolasi ishlamaydi.
- Begona odam qoldirgan raqam faqat `marketing/campaigns.py: receive` orqali lid bo'ladi: ochiq lidi bor raqam ikkinchi marta yozilmaydi, izohi qo'shiladi.
- O'z landingimiz uchun havola: `/?utm_campaign=<code>`, bunda `code` o'z markazimiz (`APPLICATIONS_CENTRE_ID`) reklamasiniki.

**Xodimlar: yollash, ta'til, natijalar**

- `apps/hiring`: vakansiya va nomzod. Vakansiyaning `code` i ham butun tizimda bitta, `/v/<code>` begona odam uchun ochiq sahifa. Uning arizasi faqat `hiring/service.py: receive` orqali yoziladi.
- `apps/work`: hujjat muddati, ta'til, dars kuzatuvi va oy natijalari. Bular xodim haqidagi qatorlar: kim ko'rishi `tenancy.py` dagi `OF_STAFF` orqali, xodimni ko'ra oladigan odamga ochiq. O'zi haqidagilarni har kim `/my-work` dan oladi.
- Oy natijalari saqlanmaydi, `work/kpi.py` har safar ma'lumotdan hisoblaydi. Hisoblash uchun hech narsa bo'lmasa, ko'rsatkich nol emas, yo'q bo'ladi. Yangi ko'rsatkich: `KpiMetric`, `_Month` dagi hisob, `kpi.*` va `kpiHint.*` matnlari.
- Xodimlarga yangi xabar `messaging/staff_news.py` ga, ota-onalarga `triggers.py` ga qo'shiladi.

**Tahlil va hisobotlar**

- `apps/analytics` deyarli hech narsa saqlamaydi (faqat o'quvchi bilan suhbat yozuvi, ro'yxat tekshiruvi va markazlarning umumiy o'rtachasi), hammasi har safar ma'lumotdan hisoblanadi. Pul moliya sahifasi bilan bir joydan olinadi: `finance/report.py`.
- `students.py`: "o'qiyapti" degani shu kuni biror guruhda joyi bor degani, muzlatilgan bo'lsa ham. Guruh almashtirish ketish emas.
- `forecast.py`: markaz boshlangan (yoki Excel'dan ko'chirilgan) oy odatiy oy hisoblanmaydi, qolganlarining medianasi olinadi.
- `risk.py`: qoida, uning balli (`POINTS`) va matni (`risk.*`). 25 balldan boshlab ro'yxatga tushadi, 50 dan yuqori ehtimol. Qarz faqat `payments.read` huquqi borga ko'rinadi.
- Yangi Excel ro'yxati: `ListKind`, `lists.py` dagi ustunlar, so'rov va huquq, `list_*` so'zi, `files.*` matnlari.
- PDF shriftida yo'q belgi jimgina tushib qoladi (masalan `−`). Yangi so'zlar `documents/words.py` ga yoziladi, test har bir belgini shriftdan qidiradi.

**Ro'yxatni tekshirish va taqqoslash**

- O'quvchi haqidagi faktlar `apps/analytics/facts.py` da hisoblanadi: hozirgi kun uchun ham, o'tgan istalgan kun uchun ham bir xil so'rovlar bilan. Yangi belgi qo'shilsa, u o'tgan kunga ham to'g'ri ishlashi kerak, aks holda tekshiruv kelajakni ko'rib qo'yadi.
- `backtest.py` har dushanba ishlaydi (`worker.check_the_risks`). Qoidalar o'tgan oylarga qo'yiladi va kim ketgani bilan solishtiriladi. Model faqat sinovdan oldingi oylarda o'rganadi, ro'yxati qoidalarniki bilan bir xil uzunlikda bo'ladi.
- Model qarzdorlikni ham biladi, shuning uchun uning natijasi faqat `payments.read` bor odamga ko'rinadi. Sabablar har doim qoidalardan yoziladi.
- `benchmark` jadvali hech bir markazga tegishli emas: unda `centre_id` yo'q, uni faqat qatnashayotgan markaz o'qiy oladi (RLS qoidasi), yozadigan esa faqat fon vazifasi. Bitta markazning raqami hech qayerda saqlanmaydi, 5 tadan kam markaz bo'lsa natija chiqmaydi (`compare.py`).

**Joylashuv xaritasi**

- Bu o'quvchining uyi, hozir qayerda ekani emas. Nuqta `student_home` da va faqat rozilik bilan turadi: baza roziliksiz nuqtani qabul qilmaydi (`ck_student_home_agreed`).
- 18 yoshga to'lmagan o'quvchi uchun ota-onasi rozilik beradi. Tug'ilgan kuni yozilmagan bo'lsa, kartasida ota-onasi borlar bola hisoblanadi.
- Rozilik qaytarib olinsa yoki o'quvchi ketsa (har kecha, `forget_former`), koordinata o'chadi, kim va qachon rozilik bergani qoladi. O'zgarishlar jurnaliga koordinata hech qachon yozilmaydi: `audit/recorder.py` dagi `HIDDEN`.
- Aniq nuqtani faqat `locations.read` huquqi borlar ko'radi. `students.manage` borlar ikki kilometrlik kvadratlarni ko'radi, uchtadan kam o'quvchi bo'lgan joy ko'rsatilmaydi.
- Xarita rasmlari OpenStreetMap serveridan keladi. U faqat xaritaning qaysi qismi ochilganini biladi, o'quvchilar haqida hech narsa yuborilmaydi. Serverni almashtirsangiz: `ui/map.tsx` dagi `TILES` va `nginx.conf` dagi `img-src`.
- Xaritadagi ismlar `element()` orqali matn bo'lib qo'yiladi: Leaflet oddiy qatorni HTML deb o'qiydi.

**Markazning sayti**

- Manzili `/c/<slug>`, HTML'ni server tayyorlaydi (`apps/site`, Jinja): tez ochiladi, Google va Telegram o'qiy oladi. Interfeysdan alohida, birorta ham skript yo'q, `Content-Security-Policy` ham skriptga ruxsat bermaydi.
- Sahifa bo'limlari `site.blocks` da (JSON). Har `SiteBlockKind` bir marta turadi, tartibi sahifadagi tartib. Yangi bo'lim: enum, `page.html`, `_WORDS`, `kinds.ts`, `siteBlock.*` va `siteHint.*` matnlari; eski sahifalarga migratsiyada qo'shiladi.
- Kurslar, filiallar, telefon va logo sozlamalardan olinadi, qayta yozilmaydi.
- Ijtimoiy tarmoqning havolasi emas, nomi saqlanadi: havola istalgan joyga olib borishi mumkin edi.
- Muharrirdagi ko'rinish ham shu serverdan (`/site/preview`), hech narsa saqlanmaydi. Ramka `sandbox` ichida: havola va forma u yerda ishlamaydi.
- Suratlar `site_picture` da. Saqlangan sahifada ishlatilmaganlari bir kundan keyin o'chadi.
- Ariza `marketing.campaigns.receive` orqali lid bo'ladi. `?from=<kampaniya kodi>` bilan kelganlar o'sha reklamaga yoziladi.

**Telefoniya**

- Provayder so'zlari faqat `apps/calls/onlinepbx.py` da: kelgan xabar `Event` ga aylanadi, chiqadigan so'rovlar `call` va `record`. Boshqa provayder qo'shilsa, shu fayl yoniga yana bittasi yoziladi.
- Webhook manzili `/api/v1/phone-hook/<hook_key>`. OnlinePBX xabarni imzolamaydi, shuning uchun manzildagi kalit maxfiy, o'zgarishlar jurnalida ham yashiriladi.
- Bitta qo'ng'iroq haqida bir nechta xabar keladi, takror va tartibsiz kelishi mumkin. Har biri faqat bilganini qo'shadi, tugagan qo'ng'iroq qayta ochilmaydi (`service.hear`).
- Kim qo'ng'iroq qilgani saqlanmaydi: raqam har safar o'quvchi, ota-ona, lid va xodimlar orasidan qidiriladi (`people.recognise`). Har kim faqat o'zi ko'ra oladigan odamning ismini ko'radi.
- Notanish kiruvchi raqam lid bo'ladi (`LeadSource.PHONE_CALL`). Chiquvchi qo'ng'iroq, yashirin va qisqa raqamlar, xodim va nomzodlar bo'lmaydi.
- `needs_call_back` har raqamda bittada turadi. Shu raqam bilan gaplashilsa, o'zi o'chadi.
- Suhbat yozuvi OnlinePBX'da qoladi, bizda saqlanmaydi. Eshitish uchun alohida ruxsat: `calls.listen`.
- Jonli oyna `/calls/live` ni har 4 soniyada so'raydi, faqat ichki raqami bor xodimda (`membership.extension`).

**AI yordamchi**

- Ikki eshik, bitta vositalar to'plami: Tizm ichidagi suhbat (`apps/assistant/chat.py`, Claude API) va boshqa dasturlar uchun `/mcp` (`mcp.py`, kirish `oauth.py`). Vositalar `tools.py` da, hammasi faqat o'qiydi.
- Yangi vosita `@tool(Permission.X)` bilan yoziladi: nomi, izohi va argumentlari funksiyaning o'zidan olinadi. Sahifadagi servis chaqiriladi, hisob qayta yozilmaydi. Nomi `tool.<nomi>` matniga ham qo'shiladi.
- Telefon, manzil, hujjat va izoh AI'ga aytilmaydi. Yangi vosita qo'shilsa, buni `test_telephones_and_addresses_are_not_told` tekshiradi.
- Markaz yoqmaguncha (`uses_assistant`) ikkala eshik ham yopiq. Har bir chaqiruv `assistant_call` jurnaliga yoziladi.
- Suhbat matni faqat egasiga ko'rinadi, direktorga ham emas. O'chirilgan suhbatdan bo'sh qatorlar qoladi: oylik chegara shulardan sanaladi.
- AI javobi HTML sifatida chiqarilmaydi (`frontend/src/pages/assistant/markdown.ts`). Faqat Tizm sahifalari havola bo'ladi, rasm va tashqi manzil bo'lmaydi: o'quvchi ismiga yozilgan buyruq ma'lumotni tashqariga chiqara olmasin.
- Dastur parolni bilmaydi. Parol almashtirilsa yoki "Uzish" bosilsa, keyingi so'rovi rad etiladi.

**Ochiq API va webhook**

- `apps/open/app.py` alohida ilova: manzili `/api/open/v1`, hujjati `/api/open/v1/docs`. Maydonlari `apps/open/schemas.py` da va sahifalarimiznikiga bog'liq emas. **1-versiyadagi maydon olib tashlanmaydi va ma'nosi o'zgarmaydi**: uni birovning dasturi o'qiydi. Dasturchilar uchun `docs/api.md`.
- Kalit markazniki, odamniki emas: uni yaratgan xodim ketsa ham ishlayveradi. Bazada faqat izi turadi. Kalitga berish mumkin bo'lgan huquqlar `FOR_KEYS` da. Yangi endpoint `may(Permission....)` bilan yoziladi va `tests/test_open.py` dagi `NEEDED` ga qo'shiladi.
- Yangiliklarni hech kim qo'lda yozmaydi: `apps/open/events.py` sessiya saqlayotgan qatorlarni kuzatadi va `webhook_delivery` ga o'sha tranzaksiyaning o'zida yozadi. Yangi hodisa: `WebhookEvent`, `events.py`, `delivery.py` dagi `SHOWS` va `NEEDS`, `openApi.event.*` matnlari. `update(...)` bilan to'g'ridan-to'g'ri o'zgartirilgan qatorlar ko'rinmaydi.
- `worker.deliver_webhooks` har daqiqada yuboradi. Jurnal 30 kun saqlanadi.
- Boshqa odam tanlagan manzilga so'rov faqat `apps/outside.py` orqali: u ichki tarmoqqa kirmaydi va yo'naltirishga ergashmaydi.

**Xodimlar chati**

- `apps/chat/`: ikki kishi suhbati (`pair` to'la) yoki guruh (`name` to'la). Suhbatni faqat a'zolari ko'radi: `tenant.visible(Chat)` direktorga ham istisno qilmaydi, o'zgarishlar jurnali va AI vositalari uni bilmaydi. Platforma egasi bazaga kirsa, matnni o'qiy oladi: xabarlar shifrlanmagan.
- Xabarlar `Chat.last_number` bo'yicha, suhbat qatori qulflangan holda raqamlanadi. O'qilmaganlar soni shu raqamlarning ayirmasi, hech narsa sanalmaydi.
- Guruhga keyin qo'shilgan odam `since_number` dan oldingi xabarlarni ko'rmaydi. Chiqib ketgan odam hech narsani ko'rmaydi.
- Sahifa ochiq suhbatni 3 soniyada, ro'yxatni 8 soniyada, menyudagi sonni 20 soniyada bir so'raydi. Brauzer oynasi yopiq bo'lsa, so'ramaydi.
- Bir daqiqa o'qilmagan xabar haqida bitta bildirishnoma boradi (`MessageKind.CHAT`), o'qimaguncha ikkinchisi bormaydi. Unda xabar matni yo'q, «Xabarlar» sahifasida ham ko'rinmaydi.

**O'z domeni va rang**

- `apps/brand/`: markaz Sozlamalarda domen yozadi, `_tizm.<domen>` TXT yozuvi uning egasi ekanini, `A` yozuvi bizga olib kelishini ko'rsatadi. Keyin `infra/domains.sh` sertifikat oladi va manzil ishga tushadi (`Centre.domain`). Isboti yo'qolgan domenni boshqa markaz olishi mumkin.
- `apps/brand/hosts.py` har so'rovda manzilga qaraydi. Markaz manzilida faqat `/api/`, `/c/`, `/` va ikonkalar ochiq: `/admin`, `/mcp`, `/oauth` yo'q. Notanish nomga 400 qaytadi.
- O'sha manzilda kirgan sessiya faqat shu markazga tegishli (`within` tokenda), boshqa markazga o'tkazib bo'lmaydi.
- Reklama, vakansiya va sayt havolalari `centre.public_url` dan olinadi. Bot, sertifikat, webhook, MCP va onlayn to'lov havolalari doim `PUBLIC_URL` da.
- Sahifada `brand()` (`frontend/src/api/brand.ts`) markaz nomi, logosi va rangini beradi, Tizm manzilida u `null`. Rang `:root[data-colour]` orqali `--blue` ni almashtiradi, qolgan tuslar undan hisoblanadi. Yangi uslubda ko'kni raqam bilan yozmang, `--blue`, `--blue-tint`, `--wash` dan oling.

**Model va so'rovlar**

- So'rovlar soni `tests/test_queries.py` da tekshiriladi va qatorlar soniga qarab o'smasligi kerak.
- `choice(...)` enum'iga yangi qiymat qo'shilsa, migratsiyada CHECK qo'lda almashtiriladi: Alembic buni sezmaydi, test sezadi.

- "Bugun" va "hozir" faqat `apps/clock.py` dan olinadi (`Asia/Tashkent`).
- Bog'langan obyektlar avtomatik yuklanmaydi (`lazy="raise"`): kerakligini so'rovda `joinedload` yoki `selectinload` bilan yozing.
- O'chirilgan qatorlar (`deleted_at`) so'rovdan o'zi tushib qoladi, lekin `join` qilingan jadvalda shartni qo'lda yozish kerak.
- O'zgarishlar `audit_log` ga o'zi yoziladi. Bog'lovchi jadvallar uchun `apps.audit.recorder.record` chaqiriladi.

**Interfeys**

- Yangi sahifa `frontend/src/pages/layout/menu.ts` dagi guruhlardan biriga qo'shiladi. Guruh sarlavhalari 10 tadan ko'p band ko'radigan odamga chiqadi, bitta bandli guruh sarlavhasiz tepada turadi.
- API o'zgarsa, `make client`: TypeScript mijoz OpenAPI'dan qayta yaratiladi, mos kelmagan joy `npm run check` da chiqadi. `schema.d.ts` qo'lda tahrirlanmaydi.
- Yozish so'rovlari `send(api.POST(...))` orqali: xatoni tashlaydi va ochiq ro'yxatlarni yangilaydi. Xato matni `code` bo'yicha `error.<code>` dan olinadi.
- Matnlar faqat `src/i18n/uz.ts` da, ruschasi `ru.ts` da. Kalit bittasida bo'lmasa, kompilyatsiya o'tmaydi. Kirillcha lotinchadan o'zi yasaladi.
- "Bugun" va sana hisobi `src/i18n/format.ts` dan: brauzer soati emas, Toshkent vaqti.
- Forma `useForm` + `FormBody`, ro'yxat `Table` (telefonda kartochka bo'ladi), filtrlar `useFilters` (manzil satrida turadi), sahifa `router.tsx` da huquqi bilan ro'yxatdan o'tadi.
- `.display` yozuvi faqat landing va kirish sahifasida, ish ekranlarida emas.
