# O'z telefoniyamiz

**Holati (2026-12-17): kod yozilgan, haqiqiy qo'ng'iroq hali sinalmagan.** Serverga chiqarishga
tayyor emas. Branch: `feat/own-telephony`. Qolgan ishlar pastda, "Ertaga" bo'limida.

## Nima kerak edi

- Mijoz markaz raqamiga qo'ng'iroq qiladi, qo'ng'iroq Tizmda ham, telefonda ham jiringlaydi.
- Administrator Tizmning o'zida, brauzerda javob beradi.
- Suhbat **yozib olinmaydi**.
- Markazlar ko'p, SIP raqamlar ko'p, Asterisk **bitta**. Har qo'ng'iroq faqat o'z markaziga boradi.

## So'zlar

| So'z | Ma'nosi |
| --- | --- |
| SIP raqam | internet orqali ishlaydigan telefon raqami. Karta emas: operator manzil, login va parol beradi |
| Asterisk | bepul dastur, telefon stansiyasi: qo'ng'iroqni qabul qilib, kerakli odamga ulaydi |
| Ichki raqam | xodimning markaz ichidagi raqami, masalan 101 |
| Linphone | telefonga o'rnatiladigan bepul SIP dasturi |

## Qanday ishlaydi

```
mijoz → operator → Asterisk → brauzer (Tizm) va telefondagi SIP dastur
                      ↕
                    Tizm API
```

1. Direktor sozlamalarda operator bergan manzil, login va parolni kiritadi. Tizm ularni
   Asterisk'ka aytadi va operator qabul qilganini shu zahoti tekshiradi.
2. Qo'ng'iroq kelganda Asterisk Tizmdan kimlar javob bera olishini so'raydi
   (`GET /phone-hook/{kalit}/who`) va hammasini birdan jiringlatadi.
3. Boshlandi, javob berildi, tugadi degan xabarlar OnlinePBX bilan bir xil ko'rinishda keladi.
   Shuning uchun qo'ng'iroqlar ro'yxati, lidlar va javobsiz qo'ng'iroqlar eski kod bilan ishlaydi.
4. Tizm o'chiq bo'lsa, Asterisk oxirgi marta javob bergan ro'yxatni ishlatadi.

Markazlar qanday ajraladi: har bir nom markazning belgisi bilan boshlanadi (`<markaz>-line`,
`<markaz>-101-web`, `<markaz>-101-desk`), `accountcode` esa shu markazning kaliti.

Chiqish faqat O'zbekiston raqamlariga: parol o'g'irlansa ham chet elga qo'ng'iroq qilib bo'lmaydi.

## Qayerda nima bor

| Fayl | Vazifasi |
| --- | --- |
| `infra/asterisk/` | Asterisk: `Dockerfile`, `start.sh`, sozlamalar. Qo'ng'iroq yo'li `etc/extensions.conf` da |
| `infra/asterisk/operator/` | sinov uchun soxta operator: ikkita markaz raqami, ikkita mijoz |
| `compose.phone.yaml` | sinov muhiti, asosiysining yonida, o'z bazasi bilan |
| `backend/apps/calls/exchange.py` | Asterisk bilan gaplashadi: raqam, xodimlar, parollar, holat |
| `backend/apps/calls/service.py` | ulash, uzish, `who`, `seat` |
| `backend/migrations/versions/0008_own_exchange.py` | `phone_line` ga `service`, `login`, `phone_number` |
| `backend/tests/test_exchange.py` | testlar |
| `frontend/src/pages/calls/softphone.ts`, `ring.ts` | brauzerdagi telefon (JsSIP) va jiringlash |
| `frontend/src/pages/calls/live.tsx` | "Javob berish", "Rad etish", "Tugatish", mikrofon |
| `frontend/src/pages/settings/telephone.tsx` | raqamni ulash, holati, ichki raqamlar |
| `infra/site.conf`, `headers.conf`, `frontend/vite.config.ts` | `/phone-ws` va mikrofonga ruxsat |

Muhit o'zgaruvchilari: `PHONE_URL` (Asterisk'ning ichki manzili), `PHONE_PASSWORD`,
`PHONE_ADDRESS` (telefonlar uni qaysi manzildan topadi), `PHONE_INNER_OPERATORS` (faqat sinov uchun).
`PHONE_URL` bo'sh bo'lsa, o'z raqamini ulash ko'rinmaydi, OnlinePBX avvalgidek ishlaydi.

## Tekshirilgan

- Asterisk'ning o'zi: raqamlar qayta ishga tushirmasdan qo'shiladi, ikkita raqam soxta operatorga
  ulandi, qayta yoqilganda sozlamalar saqlanib qoldi.
- Migratsiya oldinga va orqaga o'tadi.
- `test_exchange.py` va `test_calls.py`. Ularda Asterisk o'rnida soxtasi turadi.
- Frontend: tiplar, lint, unit testlar, build.

## Tekshirilmagan

- Bitta ham haqiqiy qo'ng'iroq: jiringlashi, javob berish, ovoz, tugashi.
- `extensions.conf` ning oxirgi ko'rinishi (`SEAT` o'rniga `accountcode` va nomlar).
- Brauzer ekranlari ko'z bilan ko'rilmagan, e2e test yo'q.
- Haqiqiy operator va haqiqiy server (NAT, firewall).

## Ertaga

Sinov muhitini yoqish (asosiy sayt va uning bazasiga tegmaydi):

```bash
docker compose -f compose.yaml -f compose.phone.yaml up -d --build
docker compose -f compose.yaml -f compose.phone.yaml exec api python -m fake_data.main
```

Sayt: http://localhost:5174. O'chirish: shu buyruq `down` bilan.

1. Ikki markazga bittadan raqam ulash. Sozlamalar → Telefoniya → "O'z raqamimiz (SIP)",
   operator manzili `operator:5070`:

   | Markaz | Raqam va login | Parol |
   | --- | --- | --- |
   | birinchi | `998712000001` | `sinov-raqam-1` |
   | ikkinchi | `998712000002` | `sinov-raqam-2` |

2. Soxta mijozdan qo'ng'iroq: Tizmda jiringlaydimi, javob berilganda ovoz ikki tomonga o'tadimi,
   suhbat uzunligi to'g'ri yozildimi, ikkinchi markazda hech narsa ko'rinmadimi.
3. Boshqa holatlar: mijoz javobgacha go'shakni qo'yadi, administrator rad etadi, hech kim javob
   bermaydi, bir necha oyna ochiq, mikrofonga ruxsat yo'q, Tizm o'chiq.
4. Tizmdan chiquvchi qo'ng'iroq. `998900000000` aytilgan gapni qaytaradi.
5. Haqiqiy telefondan, o'sha Wi-Fi'da. Muhit `PHONE_ADDRESS=<kompyuterning Wi-Fi manzili>` bilan
   yoqiladi. Linphone'da: server `<o'sha manzil>:5070`, login `mijoz1`, parol `sinov-mijoz-1`.
6. Topilgan xatolarni tuzatish, e2e test, brauzer ekranlarini ko'rib chiqish (telefon o'lchamida ham).
7. Serverga o'rnatish bo'limini yozish (`docs/deploy.md`, `.env.example`): Asterisk xizmati,
   firewall'da 5060 va 10000–10099 UDP, parol tanlashga urinishlardan himoya (fail2ban).

Sizdan keyinroq kerak bo'ladigani: operatordan SIP raqam. So'raladigan gaplar: SIP-trunk bormi,
bir vaqtda nechta qo'ng'iroq, oylik va daqiqa narxi, internet uzilsa mobil raqamga yo'naltirish.
Qidirish uchun: `SIP номер Ташкент подключить`, `SIP-транк Узтелеком для бизнеса`.
Sinov uchun raqam sotib olish shart emas.
