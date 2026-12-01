# technogo.uz — server va DNS

Holat: kod domen uchun tayyor. DNS va tashqi serverga joylashtirish alohida bajarilishi kerak.
Tekshiruvda domen NS yozuvlari `dns1.p01.nsone.net`–`dns4.p01.nsone.net` bo'ldi;
root A/AAAA va www yozuvlari topilmadi. Hech qanday DNS yozuvi o'zgartirilmadi.

## VPS varianti (Linux + Caddy)

1. Loyihani mavjud SQLite/JSON ma'lumotlari bilan `/srv/technogo` ga ko'chiring.
   Ishlayotgan SQLite bazani oddiy fayl nusxasi bilan ko'chirmang: avval servisni
   to'xtating yoki SQLite backup API ishlating. `.env` maxfiylarini xavfsiz ko'chiring.
2. Python 3.11+, venv, `requirements.txt` va Caddy o'rnating. Alohida `technogo`
   tizim foydalanuvchisi yarating; loyiha fayllari unga yozishga ruxsat bersin.
3. `.env.production.example` qiymatlarini server `.env` fayliga birlashtiring.
   Mavjud AUTH_SECRET_KEY qiymatini saqlang. Bu faylni ommaga ochmang.
4. DNS boshqaruvida `@` uchun **A = VPS ning haqiqiy ommaviy IPv4 manzili**,
   `www` uchun **CNAME = technogo.uz** kiriting. IPv6 xizmat qilmasa AAAA qo'shmang.
   Mavjud MX/TXT va boshqa yozuvlarni saqlang. Taxminiy IP ishlatmang.
5. `deploy/technogo.service` ni `/etc/systemd/system/technogo.service` ga,
   `deploy/Caddyfile` ni `/etc/caddy/Caddyfile` ga joylashtiring.
   Serverda TCP 80/443 ochiq bo'lsin; backend 8002 faqat loopbackda tinglaydi.
6. Serverda tekshiring va ishga tushiring:

```sh
caddy validate --config /etc/caddy/Caddyfile
sudo systemctl daemon-reload
sudo systemctl enable --now technogo
sudo systemctl reload caddy
curl --fail https://technogo.uz/api/health
curl --fail https://technogo.uz/robots.txt
curl --fail https://technogo.uz/sitemap.xml
```

Caddy DNS serverga kelgach HTTPS sertifikatini boshqaradi. Qo'llanmalar:
https://caddyserver.com/docs/automatic-https va
https://fastapi.tiangolo.com/advanced/behind-a-proxy/.
Sessiyalar hozir xotirada: bir worker ishlatiladi, restartda qayta kirish kerak.
SQLite va hisob fayllari doimiy diskda qolishi zarur. Oddiy statik hosting Python
backend va SQLite ni ishga tushirmaydi; tashqi Python hosting tanlansa uning
disk, domen va proxy sozlamalariga moslashtirish kerak.

## Bot orqali indekslash

Domen HTTPS orqali ochilgach, loyiha papkasida:

```sh
.venv/bin/python index_site.py
```

Bu buyruq faqat `public_site.PUBLIC_PATHS` dagi ochiq sahifalarni asl bot
fetch/parser/robots filtrlari bilan olib, mavjud lokal bazaga upsert qiladi.
Shaxsiy hisob, API va qidiruv URLlari bu buyruq tomonidan olinmaydi.
Hisobotda inserted/updated/unchanged va robots_blocked/errors chiqadi;
hech narsa indekslanmasa exit code 2 qaytadi. DNS ishlamaganda sahifalar
uydirilmaydi va localhost orqali cheklovlar chetlab o'tilmaydi.

Foydalanuvchi qidiruvi avvalgidek `/api/search` va `/api/search/live` orqali
TechnoGOBot → lokal indeks → mavjud TORA bilan ishlaydi. Sayt seedini
`.env.production.example` belgilaydi; tashqi pullik qidiruv API kaliti kerak emas.
Sitemap chiqarish boshqa qidiruv xizmatlari darhol indekslashini kafolatlamaydi.
