# TechnoGOBOT

## Ishga tushirish

Web ilovani terminalda quyidagi buyruqlardan biri bilan ishga tushiring:

```powershell
python api.py
```

yoki:

```powershell
python main.py
```

Server `http://127.0.0.1:8002` manzilida ishga tushadi. Port band bo'lsa, bo'sh keyingi portni tanlaydi.

`main.py` dagi interaktiv qidiruv rejimi uchun:

```powershell
python main.py cli
```

## Jonli internet qidiruvi (API kalitisiz)

Bosh sahifa lokal qidiruvni va `/api/search/live` so‘rovini parallel boshlaydi.
Lokal natijalar kutmasdan ko‘rsatiladi; jonli yuklash tugagach, mavjud TORA
algoritmi natijalarni qayta saralaydi. Oddiy `/api/search` mosligi saqlangan;
integratsiyalar `/api/search?q=...&live=true&lang=uz` orqali ham foydalanishi mumkin.

Yangi manzillar TechnoBot’ning mavjud crawler bazasi, sozlangan seed saytlar,
ularning sayt xaritalari/havolalari va kalit talab qilmaydigan rasmiy MediaWiki
qidiruvi orqali aniqlanadi. Bu Google/Bing’ning butun veb indeksiga kirish emas:
ochiq qidiruv manbasi Wikipedia bilan cheklangan, boshqa domenlar TechnoBot’ning
o‘z URL navbati va havola kashfiyoti orqali kengayadi. Qidiruv natijasining API
parchasi ko‘chirib indekslanmaydi — TechnoBot sahifaning o‘zini yuklaydi.

`technogo_crawler.py`, `filters.json`, xavfsizlik filtrlari va `tora/`dagi
algoritm o‘zgartirilmagan. Jonli adapter shu crawler’ning fetch/parser/worker
oqimini qayta ishlatadi; robots.txt, Crawl-delay, 429/Retry-After, bloklangan
URL va kontent filtrlari, noindex/nofollow hamda yo‘naltirishlar tekshiriladi.
Faqat crawl qilishga ruxsatingiz bor saytlarni seed sifatida sozlang.

Natijalar shu `technogo_search.db` bazasining `documents` jadvaliga mavjud
UPSERT/FTS triggerlari bilan yoziladi. Yangi `live_documents` jadvali indekslash
va tekshirish vaqtini saqlaydi. Bir xil URL yangilanadi, aynan bir xil kontent
yangidan ko‘paytirilmaydi. Jarayon robots yoki tarmoq sabab ishlamasa, lokal
natijalar saqlanadi va interfeys jonli qidiruv holatini ko‘rsatadi.
Jonli yangilangan URL’lar uchun eski sanali crawler/JSON nusxasi yangi kontentni
orqaga qaytarmasligi uchun faqat shu URL’larga tegishli himoya triggeri qo‘shilgan.

Sozlash ixtiyoriy: `.env.live.example` qatorlarini lokal `.env`ga qo‘shing.
`TECHNOGO_LIVE_SEEDS`ga vergul bilan sayt manzillarini kiriting. Jonli qidiruv
standart holatda yoqilgan; `TECHNOGO_LIVE_ENABLED=false` uni o‘chiradi.
O‘zbek, rus, ingliz, turk va arab so‘rovlari qo‘llanadi; TORA til signallari
o‘zgartirilmagan, arabcha matn mavjud Unicode/lexical qidiruvdan o‘tadi.

Tekshirish:

```powershell
python3 -m pytest -q -p no:cacheprovider
python3 tests/smoke_live_internet.py
```

Ikkinchi buyruq haqiqiy Internetga chiqadi va alohida `.qa/live-internet/`
bazasiga yozadi. Asosiy indeksga sinov ma’lumoti qo‘shmaydi.

Ochiq manba hujjatlari: [MediaWiki Search API](https://www.mediawiki.org/wiki/API:Search),
[Wikimedia so‘rov cheklovlari](https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits).
"# technogo1" 
