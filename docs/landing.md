# Landing: eski matn va tuzilish

Eski Jinja sahifasidan (`apps/frontend/templates/landing.html`) olindi, 3-bosqichda yangi landing uchun asos bo'ladi. Dizayni va kodi git tarixida: `6d06fde`.

## Olinmagan narsalar

- Soxta raqamlar: "500+ Active Centers", "50K+ Students", "99.9% Uptime", "Join hundreds of education centers".
- Noto'g'ri valyuta belgisi (₸) bilan yozilgan daromad namunasi. So'm ishlatiladi.
- Ishlamaydigan "Watch Demo" tugmasi va bo'sh havolalar (Pricing, Careers, Help Center va boshqalar).
- Eski "talem CRM" nomi.

## Tuzilish

1. **Sarlavha**: logo, "Kirish" tugmasi.
2. **Birinchi ekran**: kim uchun ekani, va'da, izoh, asosiy tugma, dashboard namunasi.
3. **Imkoniyatlar**: 6 ta kartochka.
4. **Chaqiriq**: ariza formasi. Yangi: ariza CRM'ga lid bo'lib tushadi.
5. **Pastki qism**: aloqa.

## Matn

| Joy | Eski matn | O'zbekcha loyiha |
| --- | --- | --- |
| Yorliq | CRM for Education Centers in Uzbekistan | O'zbekistondagi o'quv markazlari uchun CRM |
| Sarlavha | Manage Your Education Center With Ease | O'quv markazingizni oson boshqaring |
| Izoh | Complete CRM solution for managing students, courses, payments, attendance, and staff. Streamline your education center operations in one powerful platform. | O'quvchilar, kurslar, to'lovlar, davomat va xodimlar bitta tizimda. |
| Tugma | Get Started / Start Free Trial | Ariza qoldirish |
| Bo'lim | Everything You Need to Run Your Center | Markaz ishi uchun kerakli hamma narsa |
| 1 | Student Management: Track student information, enrollment, progress, and performance all in one place. | O'quvchilar: ma'lumotlari, guruhlari va davomati bitta kartochkada. |
| 2 | Attendance Tracking: Mark attendance quickly and generate detailed reports for students and parents. | Davomat: bir necha bosishda belgilanadi. |
| 3 | Payment Management: Process payments, track outstanding balances, and generate financial reports. | To'lovlar: kim qancha to'lagani va qarzi aniq ko'rinadi. |
| 4 | Group & Course Management: Create and manage courses, groups, schedules, and assign teachers effortlessly. | Guruh va kurslar: jadval, xona va o'qituvchi. |
| 5 | HR Management: Manage staff, track performance, handle payroll, and maintain employee records. | Xodimlar: ish vaqti va ish haqi. |
| 6 | Analytics & Reports: Get insights with powerful analytics and export detailed reports instantly. | Hisobotlar. *Faqat tayyor bo'lgach yoziladi.* |
| Chaqiriq | Ready to Transform Your Education Center? | Markazingizni Tizm'da sinab ko'ring |

Landingda faqat ishlayotgan imkoniyatlar va'da qilinadi.

**Holat (3-bosqich):** yangi landing `frontend/src/pages/landing/` da. Dashboard rasmi o'rniga bosib ko'riladigan davomat jurnali turadi. 6-kartochka hisobotlar emas, "Telefonda va uch tilda": hisobotlar hali yo'q. Davomat jurnalning o'zida ko'rsatilgani uchun, uning kartochkasi o'rnida "Lidlar".
