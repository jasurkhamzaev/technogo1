# technogo.uz — server va DNS

## Tanlangan joylashtirish: Vercel DNS + alohida server

Vercel bu yerda DNS boshqaradi; Python backend, doimiy SQLite indeksi va bot
alohida Linux serverda ishlaydi. Vercel Functions vaqtinchalik fayl tizimi
uzluksiz crawler va ushbu lokal baza uchun doimiy saqlash o'rnini bosmaydi.
Rasmiy manbalar: [DNS yozuvlari](https://vercel.com/docs/domains/managing-dns-records),
[runtime fayl tizimi](https://vercel.com/docs/functions/runtimes).

1. Vercel Domains bo'limida `technogo.uz` DNS zonasi ochiladi. Registratordagi
   nameserverlar Vercel aynan shu domen uchun ko'rsatgan qiymatlarga mos bo'lsin.
2. `@` uchun A yozuvi alohida serverning **haqiqiy ommaviy IPv4** manziliga,
   `www` uchun CNAME yozuvi `technogo.uz` ga yo'naltiriladi.
3. Shu nomdagi eski A/AAAA/CNAME yozuvlar bilan ziddiyat bo'lmasin. MX/TXT
   yozuvlarini saqlang. Server IP manzili berilmagan; taxminiy qiymat qo'yilmagan.
4. Pastdagi Caddy va systemd sozlamalari shu serverga o'rnatiladi; so'rovlar
   technogo.uz -> server -> FastAPI ga boradi. Login va API bir domen ostida qoladi.

Foydalanuvchi bergan Vercel qiymatlari:

| Turi | Nomi | Qiymat |
| --- | --- | --- |
| NS (registratorda) | domen delegatsiyasi | `ns1.vercel-dns.com`, `ns2.vercel-dns.com` |
| A (Vercel loyihasiga yo'naltirish) | `@` | `216.198.79.1` |
| CNAME (Vercel panelidagi domen ko'rsatmasiga muvofiq) | odatda `www` | `206b6577bb9e9543.vercel-dns-017.com.` |

Bu qiymatlar Vercel'ga yo'naltirish uchun berilgan. Ular alohida VPS manzili emas.
ARIN RDAP tekshiruvida `216.198.79.1` nomi `VERCEL-05` bo'ldi.
DNS-only + VPS rejasida root A yozuviga **VPS IP** qo'yiladi; yuqoridagi Vercel
yo'naltirishlarini VPS o'rniga qo'ymang. Vercel'dagi frontend variantida backend
va bot uchun alohida server hamda unga HTTPS yo'naltirish kerak bo'ladi; bu
server manzili hali berilmagan. Hech qanday DNS yozuvi avtomatik o'zgartirilmadi.

Bu repo Vercel hisobiga ulanmagan. DNS ko'chirilgani yoki ommaviy serverga
joylashtirilgani hali tasdiqlanmagan. Quyidagi nsone.net natijasi avvalgi
tekshiruv holati bo'lib, tanlangan Vercel rejasining bajarilgani degani emas.

## Uzluksiz internet yig'ish

Mahalliy web server odatda ichki fon botini ham ishga tushiradi. O'chirish:
`TECHNOGO_COLLECTOR_ENABLED=false`. Ishlab turgan asosiy bot va filtrlarga
tegmasdan alohida yig'uvchi ishga tushirish:

```sh
python main.py collect --seed https://www.python.org/about/
python main.py collect --once --seed https://www.python.org/about/
```

`--once` bir navbatni bajaradi. Oddiy `collect` restartgacha ishlaydi.
Bot mavjud crawler manzillari, lokal indeksdagi URLlar, sozlangan seedlar va
jonli qidiruv topgan manbalardan boshlaydi. Sahifalardagi ruxsat etilgan havolalar
diskdagi navbatga tushadi; keyingi navbatlar ularni oladi. Natija to'g'ridan-to'g'ri
mavjud lokal indeksga yoziladi va keyingi qidiruvda TORA orqali tartiblanadi.
Bu to'liq global veb indeksini kafolatlamaydi; qamrov seed/havola/tarmoq bilan cheklanadi.

Navbat `<search DB>.frontier.db` da saqlanadi. Lease, retry va qayta tekshirish
vaqtlari restartdan keyin saqlanadi. Standart cheklovlar: 4 sahifa/navbat,
25 soniya/navbat, navbatlar oralig'i 30 soniya, qayta ko'rish 24 soat,
100000 URL sig'im. `.env.live.example` orqali boshqariladi. Sig'imga yetganda
yangi URL qo'shilmaydi; mavjudlari qayta tekshirilishda davom etadi.
Robots, noindex, nofollow, mavjud bloklar va SSRF himoyasi saqlanadi.
Web va alohida bot bir xil frontier yo'lidan foydalansa, host bo'yicha kutish
hamda Retry-After ham ikkala jarayon o'rtasida muvofiqlashtiriladi.

Production serverda `.env.production.example` dagi kabi ichki botni o'chirib,
`deploy/technogo-collector.service` ni `/etc/systemd/system/` ga ko'chiring:

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now technogo technogo-collector
sudo journalctl -u technogo-collector -f
```

API va bot bir `/srv/technogo/.env` hamda bir doimiy diskdan foydalanishi kerak.
Frontier bazasi ham, asosiy indeks ham ommaviy static fayl sifatida berilmaydi.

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
