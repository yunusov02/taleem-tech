# Serverga o'rnatish

Bitta server: nginx → FastAPI (127.0.0.1:8010), Celery, PostgreSQL 16, Redis. Hamma fayllar `infra/` da.

| Fayl | Vazifasi |
| --- | --- |
| `nginx.conf`, `site.conf`, `headers.conf`, `proxy.conf` | HTTPS, sayt fayllari, `/api`, markazlar sahifalari (`/c`) va `/admin` |
| `own-domain.conf`, `domains.sh`, `systemd/tizm-domains.*` | markazlarning o'z domenlari: sertifikat va nginx fayllari |
| `systemd/tizm-api.service` | API |
| `systemd/tizm-worker.service` | fon vazifalari, faqat bitta nusxada |
| `systemd/tizm-backup.*`, `backup.sh` | har kecha 02:30 da baza nusxasi |
| `systemd/tizm-alert@.service`, `alert.sh` | xizmat to'xtasa yoki backup chiqmasa, Telegram'ga xabar |
| `release.sh` | yangi versiyani chiqarish |

## 1. DNS

`tizm.qtest.uz` uchun server manziliga `A` yozuvi. `qtest.uz` HSTS'ni `includeSubDomains` bilan
yuborgani uchun sayt birinchi kundan HTTPS'da ochilishi shart.

## 2. Server

Ubuntu 24.04, Python 3.12, Node 24, PostgreSQL 16, Redis, nginx, certbot.

```bash
sudo apt install nginx certbot postgresql-16 redis-server python3.12-venv git
sudo useradd --system --create-home --home-dir /srv/tizm --shell /bin/bash tizm
sudo mkdir -p /srv/tizm/www /var/www/certbot
sudo chown -R tizm: /srv/tizm && sudo chmod 755 /srv/tizm
sudo -u tizm git clone <repo> /srv/tizm/app
sudo -u tizm python3.12 -m venv /srv/tizm/app/backend/venv
```

`release.sh` xizmatlarni qayta ishga tushira olishi uchun (`sudo visudo -f /etc/sudoers.d/tizm`):

```
tizm ALL=(root) NOPASSWD: /usr/bin/systemctl restart tizm-api tizm-worker
```

## 3. Baza

```sql
CREATE ROLE tizm LOGIN CREATEROLE PASSWORD '...';
CREATE DATABASE tizm OWNER tizm;
```

Ilova superuser bilan ulanmasin. `CREATEROLE` nima uchun kerakligi README'da.

## 4. Sozlamalar

`/srv/tizm/app/.env`, namunasi `.env.example`, huquqi `chmod 600`.

- `SECRET_KEY`: `openssl rand -hex 32`. Almashtirilsa, hamma qaytadan kiradi.
- `ADMIN_PASSWORD`: uzun va tasodifiy, `/admin` orqali hamma markaz ko'rinadi.
- `SENTRY_DSN`: kutilmagan xatolar shu yerga boradi. Sentry yoki o'z serverdagi GlitchTip.
  O'quvchi ma'lumotlari, so'rov matni va qidiruv so'zlari yuborilmaydi.
- `BACKUP_REMOTE`: nusxalarning boshqa joydagi manzili. **Bo'sh qolsa, nusxalar faqat shu
  serverda turadi va disk buzilsa, ular ham yo'qoladi.**
- `ALERT_TELEGRAM_TOKEN`, `ALERT_TELEGRAM_CHAT`: to'xtagan xizmat haqida xabar.

## 5. HTTPS va xizmatlar

Nginx sertifikatsiz ishga tushmaydi, shuning uchun avval sertifikat olinadi:

```bash
sudo systemctl stop nginx
sudo certbot certonly --standalone -d tizm.qtest.uz
sudo certbot reconfigure --cert-name tizm.qtest.uz --webroot -w /var/www/certbot \
  --deploy-hook "systemctl reload nginx"      # keyingi yangilanishlar nginx to'xtamasdan
sudo ln -s /srv/tizm/app/infra/nginx.conf /etc/nginx/sites-enabled/tizm.qtest.uz
sudo cp /srv/tizm/app/infra/systemd/* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable tizm-api tizm-worker
sudo systemctl enable --now tizm-backup.timer
sudo -u tizm /srv/tizm/app/infra/release.sh
sudo nginx -t && sudo systemctl start nginx
```

## 6. Birinchi markaz

1. `https://tizm.qtest.uz/admin` da markaz va direktorini yarating.
2. Jamoamizning o'z markazini ham yarating va uning `id` sini `.env` dagi `APPLICATIONS_CENTRE_ID`
   ga yozing: landingdagi arizalar shu markazga lid bo'lib tushadi. Bo'sh qolsa, forma ishlamaydi.
3. `sudo systemctl restart tizm-api`.

## 7. Telegram bot va SMS

1. @BotFather'da `/newbot` bilan bot oching. Tokenni va bot nomini `.env` ga yozing:
   `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_NAME` (`@` belgisisiz). Token parol bilan teng.
2. `cd /srv/tizm/app/backend && sudo -u tizm venv/bin/python -m scripts.telegram` botni saytga ulaydi.
   Token, `PUBLIC_URL` yoki `SECRET_KEY` almashsa, yana bir marta ishga tushiring.
3. `sudo systemctl restart tizm-api tizm-worker`.
4. SMS kerak bo'lsa: `ESKIZ_EMAIL`, `ESKIZ_PASSWORD`, `ESKIZ_SENDER`. Xabar matnlarini Eskiz
   kabinetida oldindan tasdiqlatish kerak bo'lishi mumkin. Markaz SMS'ni o'zi yoqadi.

**Brauzer bildirishnomalari** uchun kalit bir marta yaratiladi va `.env` ga yoziladi:
`sudo -u tizm venv/bin/python -m scripts.push_key`, keyin ikkala xizmat qayta ishga tushiriladi.
Kalit almashsa, har bir xodim bildirishnomani qaytadan yoqadi, shuning uchun uni zaxiraga ham saqlang.

Bot xodimlarga kirish kodini ham yuboradi. `TELEGRAM_BOT_TOKEN` va `TELEGRAM_BOT_NAME` bo'lmasa,
kirish sahifasida faqat parol so'raladi.

Bot ham, SMS ham sozlanmagan bo'lsa, xabar navbatga qo'yilmaydi, qolgan hamma narsa ishlaydi.

## 8. Onlayn to'lov

Kod o'zgarmaydi, hammasi markaz sozlamalarida: Sozlamalar, "Onlayn to'lov".

1. Markaz Payme, Click yoki Uzum bilan shartnoma tuzadi va kabinetdan ID hamda maxfiy kalitni oladi.
2. Ularni shu sahifada kiritadi. Sahifa har biri uchun alohida manzil ko'rsatadi.
3. Manzil to'lov tizimi kabinetiga kiritiladi. Click'da bitta manzil "prepare" uchun ham, "complete" uchun ham yoziladi. Uzum manzil oxiriga `/check`, `/create` va boshqalarni o'zi qo'shadi.
4. Payme kassasida hisob turi "to'planadigan" (bir hisobga ko'p to'lov), hisob maydonining nomi `student`.
5. Avval to'lov tizimining sinov muhitida tekshiriladi, keyin kichik summa bilan haqiqiy to'lov qilinadi.

## 9. Telefoniya

Kod o'zgarmaydi, hammasi markaz sozlamalarida: Sozlamalar, "Telefoniya".

1. Markaz OnlinePBX'da ro'yxatdan o'tadi va o'z raqamini ulaydi. Mavjud raqamni o'tkazish mumkinligini operatordan so'rang.
2. OnlinePBX kabinetidan manzil (`pbx12345.onpbx.ru`) va API kalit olinadi (Servislar, Integratsiya, API), Tizmga kiritiladi. Kalit shu zahoti tekshiriladi.
3. Tizm bergan havola kabinetga qo'yiladi (Servislar, Integratsiya, Webhooks), olti hodisaning hammasi belgilanadi.
4. Xodimlarga ichki raqam beriladi. Raqamsiz xodim kim qo'ng'iroq qilayotganini ko'rmaydi.
5. Markaz raqamiga qo'ng'iroq qilib ko'riladi: sozlamada oxirgi qo'ng'iroq vaqti chiqishi kerak.
6. Suhbat yozilsa, salomlashuvga "suhbat yoziladi" degan ogohlantirish qo'shiladi.

## 10. AI yordamchi

Har bir markaz uni o'zi yoqadi: Sozlamalar, "AI yordamchi". Yoqilmaguncha hech qanday ma'lumot chiqmaydi.

1. Suhbat uchun platform.claude.com da tashkilot ochiladi, to'lov limiti qo'yiladi va API kalit olinadi. Kalit `.env` dagi `ANTHROPIC_API_KEY` ga yoziladi, `tizm-api` qayta ishga tushiriladi. Kalitsiz ham Claude, ChatGPT yoki Cursor'ni ulash ishlaydi.
2. `ASSISTANT_QUESTIONS` bitta markazning oylik savollar chegarasi. Haqiqiy narxni birinchi haftadan keyin `assistant_turn` jadvalidagi tokenlardan hisoblang.
3. Tekshirish: "AI yordamchi" sahifasida savol bering, keyin Claude'ga `https://tizm.qtest.uz/mcp` manzilini konnektor qilib qo'shing.
4. O'quvchilarning ismi va to'lovlari chet eldagi serverga boradi. Markaz bilan shartnoma va ota-onalar roziligini yurist ko'rib chiqsin.

## 11. O'z domenlar

Markaz Sozlamalarda o'z domenini yozadi va DNS yozuvlarini kiritadi. Yozuvlar joyida bo'lgach, server har 5 daqiqada o'zi sertifikat oladi va nginx faylini yozadi. Bir marta yoqiladi:

```bash
sudo certbot register --agree-tos -m <texnik aloqa pochtasi>   # 5-qadamda kiritilgan bo'lsa, shart emas
sudo install -D -m 755 /srv/tizm/app/infra/domains.sh /usr/local/lib/tizm/domains.sh
sudo install -D -m 644 /srv/tizm/app/infra/own-domain.conf /usr/local/lib/tizm/own-domain.conf
sudo systemctl enable --now tizm-domains.timer
```

- Skript root bo'lib ishlaydi, shuning uchun nusxasi `tizm` foydalanuvchisi o'zgartira olmaydigan joyda turadi. Bu ikki fayl yangi versiyada o'zgarsa, `release.sh` aytadi: `install` qatorlarini qayta bajaring.
- Tekshirish: `sudo systemctl start tizm-domains`, keyin `journalctl -u tizm-domains`. Holatlar: `cd /srv/tizm/app/backend && sudo -u tizm venv/bin/python -m scripts.domains list`.
- Let's Encrypt rad etsa, 6 soatdan keyin yana uriniladi. Markaz buni sozlamada ko'radi.
- Server manzili (IP) almashsa, o'z domeni bor markazlar `A` yozuvini o'zi o'zgartirishi kerak. Oldindan xabar bering.
- `www` o'zi qo'shilmaydi: markaz bitta nomni tanlaydi, qolganini domen kabinetida shunga yo'naltiradi.
- Telegram bot, ota-onalar kabineti, sertifikatlar, MCP va webhook manzillari `tizm.qtest.uz` da qoladi.

## Yangi versiya

```bash
sudo -u tizm /srv/tizm/app/infra/release.sh
```

Skript API javob berganini tekshiradi, shundan keyin sahifani almashtiradi. Ochiq turgan eski
sahifalar ishlayveradi: eski fayllar bir oy saqlanadi.

## Kuzatuv

- Tashqi monitor (UptimeRobot yoki shunga o'xshash) har daqiqada
  `https://tizm.qtest.uz/api/v1/health` ni tekshirsin: baza va Redis ham javob bersa, `200`.
- Jurnal: `journalctl -u tizm-api -f`, `journalctl -u tizm-worker -f`.

## Nusxadan tiklash

Nusxalar `/var/lib/tizm/backups` da, 14 kun saqlanadi. Qo'lda olish:
`sudo systemctl start tizm-backup`. Oyda bir marta bo'sh bazaga tiklab ko'ring:

```bash
sudo -u postgres createdb --owner tizm tizm_restored
pg_restore --host localhost --username tizm --no-owner --exit-on-error \
  --dbname tizm_restored /var/lib/tizm/backups/tizm-....dump
psql --host localhost --username tizm tizm_restored \
  -c "SELECT count(*), sum(amount) FROM ledger_entry"
```

Yangi serverda avval `CREATE ROLE tizm_centre NOLOGIN; GRANT tizm_centre TO tizm;` kerak:
nusxada rollar bo'lmaydi. `pg_dump` va `pg_restore` versiyasi bazaniki bilan bir xil bo'lsin.
