# Ochiq API va webhook

Markazning o'z sayti, Telegram boti yoki buxgalteriya dasturi Tizm bilan shu orqali ishlaydi. Bu hujjat dasturchi uchun.

## Kalit

Direktor kalitni «Sozlamalar», «Ochiq API» bo'limida yaratadi va nimalar mumkinligini belgilaydi. Kalit bir marta ko'rinadi. Har so'rovda yuboriladi:

```
GET https://tizm.qtest.uz/api/open/v1/students?limit=100
Authorization: Bearer tizm_...
```

- Kalit bitta markazni, uning barcha filiallarini ko'radi.
- Bir daqiqada ko'pi bilan 120 so'rov. Ortig'iga `429` va `Retry-After` qaytadi.
- Kalitni brauzerdagi sahifaga yoki ilovaga yozmang: uni har kim o'qiy oladi. So'rovni o'z serveringizdan yuboring.

Hamma manzillar va maydonlar: `https://tizm.qtest.uz/api/open/v1/docs`.

| Manzil | Ruxsat |
|---|---|
| `GET /me` | istalgan kalit |
| `GET /branches`, `/courses`, `/groups`, `/lessons` | `groups.read` |
| `GET /students`, `/students/{id}`, `/enrollments` | `students.read` |
| `GET /payments` | `payments.read` |
| `GET /leads` | `leads.read` |
| `POST /leads` | `leads.manage` |

Davomat `/lessons` ichida, faqat kalitda `students.read` ham bo'lsa. Balans `/students` ichida, faqat `payments.read` ham bo'lsa.

Ro'yxatlar bo'lib o'qiladi: `?skip=100&limit=100`, javobda `items` va `total`. Nusxa yuritsangiz, `?updated_since=2026-12-01T00:00:00+05:00` faqat yangi va o'zgarganlarini beradi.

Saytdagi ariza:

```bash
curl -X POST https://tizm.qtest.uz/api/open/v1/leads \
  -H "Authorization: Bearer $TIZM_KEY" -H "Content-Type: application/json" \
  -d '{"name": "Olim", "phone_number": "901234567", "notes": "Kechki guruh"}'
```

Bu raqam bilan ochiq lid bo'lsa, yangisi ochilmaydi: izoh o'shanga qo'shiladi va o'sha lid qaytadi.

Xatolar bir xil ko'rinishda: `{"code": "key_not_allowed", "message": "...", "details": {}, "fields": []}`. `code` o'zgarmaydi, dasturda shunga qarang.

1-versiyada maydonlar olib tashlanmaydi va ma'nosi o'zgarmaydi, faqat yangilari qo'shiladi. Noma'lum maydonlarga e'tibor bermang.

## Webhook

Markazda biror narsa o'zgarsa, Tizm bir daqiqa ichida siz ko'rsatgan `https` manzilga `POST` yuboradi:

```json
{
  "id": "39cd831f-6cdd-44f3-b17d-426f46cd2aa0",
  "event": "payment.created",
  "created_at": "2026-12-17T10:34:43+00:00",
  "centre_id": "e3c3f8ae-b57c-4d1a-aeb5-d1fe0e57f12d",
  "data": { "amount": "450000.00", "kind": "payment", "student": { "id": "...", "name": "..." } }
}
```

`data` ochiq API'dagi bilan bir xil. Hodisalar: `student.created`, `student.updated`, `enrollment.created`, `enrollment.ended`, `lesson.held`, `payment.created` (qaytarish ham, `kind` ga qarang), `payment.cancelled`, `lead.created`, `lead.updated` va sinov uchun `ping`.

- 10 soniya ichida `2xx` qaytaring. Ishni keyinroq bajaring, avval javob bering.
- Boshqa javob yoki jimlik bo'lsa, 1 daqiqadan, keyin 5 daqiqa, 30 daqiqa, 2, 6, 12 va 24 soatdan so'ng qayta yuboriladi, jami 8 marta.
- 3 kun davomida hech narsa qabul qilinmasa yoki `410` qaytsa, webhook o'chadi. Uni sozlamalarda qayta yoqish mumkin.
- Bitta xabar ikki marta kelishi mumkin: `id` ni eslab qoling. Tartib kafolatlanmaydi: `data` yuborilgan paytdagi holatni ko'rsatadi.
- Boshqa manzilga yo'naltirish (`301`, `302`) bajarilmaydi, ichki tarmoq manzillariga yuborilmaydi.

### Imzo

Xabar haqiqatan Tizmdan ekanini `Tizm-Signature: t=1766000000,v1=...` sarlavhasi isbotlaydi. `v1` bu `t`, nuqta va so'rov matnining HMAC-SHA256 izi. Kaliti webhook yaratilganda bir marta ko'rinadi.

```python
import hashlib, hmac, time

def is_from_tizm(secret: str, header: str, body: bytes) -> bool:
    parts = dict(part.split("=", 1) for part in header.split(","))
    expected = hmac.new(
        secret.encode(), parts["t"].encode() + b"." + body, hashlib.sha256
    ).hexdigest()
    is_fresh = abs(time.time() - int(parts["t"])) < 300
    return is_fresh and hmac.compare_digest(expected, parts["v1"])
```

```js
import { createHmac, timingSafeEqual } from 'node:crypto';

export function isFromTizm(secret, header, body) {
  const { t, v1 } = Object.fromEntries(header.split(',').map((part) => part.split('=')));
  const expected = createHmac('sha256', secret).update(`${t}.${body}`).digest('hex');
  const isFresh = Math.abs(Date.now() / 1000 - Number(t)) < 300;
  return isFresh && v1.length === expected.length && timingSafeEqual(Buffer.from(v1), Buffer.from(expected));
}
```

Imzoni o'qilgan JSON'dan emas, kelgan matnning o'zidan hisoblang.
