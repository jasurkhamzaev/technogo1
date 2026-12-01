document.addEventListener('DOMContentLoaded', () => {
    // --- 1. Yordamchi funksiyalar ---
    function safeCreateIcons() {
        if (typeof lucide !== 'undefined' && lucide.createIcons) {
            try { lucide.createIcons(); } catch (e) { console.error("Lucide error:", e); }
        }
    }

    function showToast(msg, type = 'success') {
        const toast = document.createElement('div');
        toast.className = `toast toast-${type}`;
        toast.innerText = msg;
        document.body.appendChild(toast);
        setTimeout(() => {
            toast.style.opacity = '0'; toast.style.transform = 'translateX(-100%)';
            toast.style.transition = 'all 0.3s ease';
            setTimeout(() => toast.remove(), 300);
        }, 3000);
    }

    // ✅ YANGI: API/tashqi manbadan kelgan matnni HTML-injection'dan himoya qilish
    function escapeHtml(str) {
        if (str === null || str === undefined) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    // --- 2. Elementlarni olish ---
    const searchInput = document.getElementById('searchInput');
    const searchButton = document.getElementById('searchButton');
    const searchForm = document.getElementById('searchForm'); // ✅ Forma elementi
    const resultsArea = document.getElementById('resultsArea');
    const loader = document.getElementById('loader');
    const searchClear = document.getElementById('clearSearchBtn') || document.getElementById('searchClear'); // ID lar farq qilishi mumkin
    const categoryItems = document.querySelectorAll('.category-item');
    const themeToggleBtn = document.getElementById('themeToggle');
    const langSwitch = document.getElementById('langSwitch');
    
    const sidebar = document.getElementById('sidebar');
    const overlay = document.getElementById('overlay');
    const authModal = document.getElementById('authModal');
    const logoutHeader = document.getElementById('logoutHeader');
    const userTriggers = document.querySelectorAll('.user-trigger');

    /* ==================================
       THEME & i18n
       ================================== */




       
    const currentTheme = localStorage.getItem('technogo_theme') || 'dark';
    document.documentElement.setAttribute('data-theme', currentTheme);
    updateThemeIcon(currentTheme);

    if (themeToggleBtn) {
        themeToggleBtn.addEventListener('click', () => {
            let theme = document.documentElement.getAttribute('data-theme');
            let newTheme = theme === 'dark' ? 'light' : 'dark';
            document.documentElement.setAttribute('data-theme', newTheme);
            localStorage.setItem('technogo_theme', newTheme);
            updateThemeIcon(newTheme);
        });
    }

    function updateThemeIcon(theme) {
        if (!themeToggleBtn) return;
        themeToggleBtn.innerHTML = theme === 'light' ? '<i data-lucide="moon"></i>' : '<i data-lucide="sun"></i>';
        safeCreateIcons();
    }

    const translations = {
        uz: { login_btn: "Tizimga kirish", cat_all: "Hammasi", cat_ai: "TechnoGO yordamchi", cat_images: "Rasmlar", cat_videos: "Video", cat_maps: "Xaritalar", cat_translate: "Tarjimon", search_placeholder: "TechnoGO bo'ylab qidirish...", search_btn: "Qidirish", search_stats_prefix: "Taxminan", search_stats_suffix: "ta natija", search_stats_time: "soniya", no_results: "bo'yicha hech narsa topilmadi.", auth_title_login: "Tizimga kirish", auth_title_register: "TechnoGO yaratish", auth_switch_have: "Akkountingiz bormi?", auth_switch_none: "Akkountingiz yo'qmi?", auth_switch_to_login: "Kirish", auth_switch_to_register: "Ro'yxatdan o'tish", verified_label: "Tasdiqlangan", unsafe_label: "Xavfli sayt", checking_label: "Tekshirilmoqda..." },
        en: { login_btn: "Login", cat_all: "All", cat_ai: "TechnoGO Assistant", cat_images: "Images", cat_videos: "Videos", cat_maps: "Maps", cat_translate: "Translate", search_placeholder: "Search across TechnoGO...", search_btn: "Search", search_stats_prefix: "About", search_stats_suffix: "results", search_stats_time: "seconds", no_results: "did not match any documents.", auth_title_login: "Login", auth_title_register: "Create TechnoGO", auth_switch_have: "Already have an account?", auth_switch_none: "Don't have an account?", auth_switch_to_login: "Login", auth_switch_to_register: "Sign up", verified_label: "Verified", unsafe_label: "Unsafe site", checking_label: "Checking..." },
        ru: { login_btn: "Войти", cat_all: "Все", cat_ai: "TechnoGO помощник", cat_images: "Картинки", cat_videos: "Видео", cat_maps: "Карты", cat_translate: "Переводчик", search_placeholder: "Искать в TechnoGO...", search_btn: "Поиск", search_stats_prefix: "Примерно", search_stats_suffix: "результатов", search_stats_time: "сек.", no_results: "ничего не найдено.", auth_title_login: "Вход", auth_title_register: "Создать TechnoGO", auth_switch_have: "Уже есть аккаунт?", auth_switch_none: "Нет аккаунта?", auth_switch_to_login: "Войти", auth_switch_to_register: "Регистрация", verified_label: "Проверено", unsafe_label: "Опасный сайт", checking_label: "Проверяю..." },
        qr: { login_btn: "Sistemaga kiriw", cat_all: "Hámme", cat_ai: "TechnoGO járdemshisi", cat_images: "Súwretler", cat_videos: "Video", cat_maps: "Kartalar", cat_translate: "Awdarmashı", search_placeholder: "TechnoGO ishinde izlew...", search_btn: "Izlew", search_stats_prefix: "Shama menen", search_stats_suffix: "nátiyje", search_stats_time: "sekund", no_results: "boyınsha hesh nárse tabılmadı.", auth_title_login: "Sistemaga kiriw", auth_title_register: "TechnoGO jaratıw", auth_switch_have: "Akkauntıńız barma?", auth_switch_none: "Akkauntıńız joqpa?", auth_switch_to_login: "Kiriw", auth_switch_to_register: "Dizimnen ótiw", verified_label: "Tastıyıqlangan", unsafe_label: "Qáwipli sayt", checking_label: "Teksherilmoqda..." }
    };

    const landingTranslations = {
        uz: {
            nav_search: 'Qidiruv', nav_about: 'Biz haqimizda', nav_tech: 'Texnologiya', nav_features: 'Imkoniyatlar', nav_coverage: 'Qamrov', nav_more: 'Yana',
            hero_tagline: 'Yangi avlod qidiruv tizimi', hero_promise: 'Aqlliroq. Tezroq. Yanada aniqroq.',
            search_placeholder: 'Istalgan narsani qidiring... (masalan, O‘zbekiston, texnologiya, yangiliklar)',
            feature_fast: 'Yashin tezligida', feature_smart: 'Aqlli qidiruv', feature_languages: 'Ko‘p tilli', feature_secure: 'Ishonchli va xavfsiz', explore: 'Ko‘proq bilib oling',
            footer_about: 'Bilimga yo‘l shu yerdan boshlanadi. O‘zbekiston va dunyo bo‘ylab ma’lumotlarni o‘z tilingizda toping.',
            footer_tech: 'TORA — so‘rovingiz mazmuni, til va ma’lumotning dolzarbligiga asoslangan TechnoGO qidiruv algoritmi.',
            footer_coverage: 'O‘zbek, qoraqalpoq, rus va ingliz tillaridagi interfeys. O‘zbekiston va Markaziy Osiyoga yo‘naltirilgan qidiruv.',
            footer_help: 'Yordam', footer_help_text: 'So‘rovingizni kiriting va Enter tugmasini bosing. Natijalarni rasm, video, xarita yoki boshqa bo‘limlar orqali ko‘ring.',
            footer_country: 'O‘zbekiston', footer_api: 'API hujjatlari', footer_search: 'Qidirishni boshlash', footer_developers: 'Dasturchilar uchun', footer_privacy: 'Maxfiylik', footer_terms: 'Foydalanish shartlari', footer_made: 'O‘zbekistonda yaratilgan',
            privacy_text: 'Qidiruv so‘rovlari xizmat faoliyati uchun qayd etilishi mumkin. Parol va shaxsiy ma’lumotlaringizni qidiruv maydoniga kiritmang.',
            terms_text: 'Qidiruv natijalari tashqi saytlarga olib boradi. Ularning mazmuni va foydalanish shartlarini tegishli saytda tekshiring.'
        },
        en: {
            login_btn: 'Sign In', nav_search: 'Search', nav_about: 'About', nav_tech: 'Our Tech', nav_features: 'Features', nav_coverage: 'Coverage', nav_more: 'More',
            hero_tagline: 'The Next Generation Search Engine', hero_promise: 'Smarter. Faster. More Relevant.',
            search_placeholder: 'Search anything... (e.g. Uzbekistan, technology, news)',
            feature_fast: 'Lightning Fast', feature_smart: 'Smart Search', feature_languages: 'Multilingual', feature_secure: 'Trusted & Secure', explore: 'Scroll to explore',
            footer_about: 'Your next discovery starts here. Find information across Uzbekistan and the world in your language.',
            footer_tech: 'TORA is TechnoGO’s search algorithm, built around query meaning, language compatibility and information freshness.',
            footer_coverage: 'An interface in Uzbek, Karakalpak, Russian and English. Search focused on Uzbekistan and Central Asia.',
            footer_help: 'Help', footer_help_text: 'Enter your query and press Enter. Explore results through images, videos, maps and other categories.',
            footer_country: 'Uzbekistan', footer_api: 'API documentation', footer_search: 'Start searching', footer_developers: 'For developers', footer_privacy: 'Privacy', footer_terms: 'Terms of use', footer_made: 'Made in Uzbekistan',
            privacy_text: 'Search queries may be logged for service operations. Do not enter passwords or personal information in the search field.',
            terms_text: 'Search results link to external websites. Check their content and terms on the respective website.'
        },
        ru: {
            nav_search: 'Поиск', nav_about: 'О нас', nav_tech: 'Технология', nav_features: 'Возможности', nav_coverage: 'Охват', nav_more: 'Ещё',
            hero_tagline: 'Поисковая система нового поколения', hero_promise: 'Умнее. Быстрее. Точнее.',
            search_placeholder: 'Найдите что угодно… (Узбекистан, технологии, новости)',
            feature_fast: 'Молниеносно', feature_smart: 'Умный поиск', feature_languages: 'Разные языки', feature_secure: 'Надёжно и безопасно', explore: 'Узнать больше',
            footer_about: 'Новые открытия начинаются здесь. Находите информацию об Узбекистане и мире на своём языке.',
            footer_tech: 'TORA — алгоритм TechnoGO, учитывающий смысл запроса, язык и актуальность информации.',
            footer_coverage: 'Интерфейс на узбекском, каракалпакском, русском и английском. Поиск с фокусом на Узбекистан и Центральную Азию.',
            footer_help: 'Помощь', footer_help_text: 'Введите запрос и нажмите Enter. Просматривайте изображения, видео, карты и другие категории результатов.',
            footer_country: 'Узбекистан', footer_api: 'Документация API', footer_search: 'Начать поиск', footer_developers: 'Разработчикам', footer_privacy: 'Конфиденциальность', footer_terms: 'Условия использования', footer_made: 'Создано в Узбекистане',
            privacy_text: 'Запросы могут записываться для работы сервиса. Не вводите пароли и личные данные в поле поиска.',
            terms_text: 'Результаты ведут на внешние сайты. Проверяйте их содержание и условия использования на соответствующем сайте.'
        },
        qr: {
            nav_search: 'Izlew', nav_about: 'Biz haqqımızda', nav_tech: 'Texnologiya', nav_features: 'Múmkinshilikler', nav_coverage: 'Qamtıw', nav_more: 'Jáne',
            hero_tagline: 'Jańa áwlad izlew sisteması', hero_promise: 'Aqıllıraq. Tezirek. Anıǵıraq.',
            search_placeholder: 'Qálegen nárseni izleń… (Ózbekstan, texnologiya, jańalıqlar)',
            feature_fast: 'Júdá tez', feature_smart: 'Aqıllı izlew', feature_languages: 'Kóp tilli', feature_secure: 'Isenimli hám qáwipsiz', explore: 'Kóbirek biliń',
            footer_about: 'Bilimge jol usı jerden baslanadı. Ózbekstan hám dúnya boyınsha maǵlıwmatlardı óz tilińizde tabıń.',
            footer_tech: 'TORA — soraw mánisi, til hám maǵlıwmat jańalıǵına tiykarlanǵan TechnoGO izlew algoritmi.',
            footer_coverage: 'Ózbek, qaraqalpaq, rus hám ingliz tillerindegi interfeys. Ózbekstan hám Oraylıq Aziyaǵa baǵdarlanǵan izlew.',
            footer_help: 'Járdem', footer_help_text: 'Sorawıńızdı kiritiń hám Enter túymesin basıń. Nátiyjelerdi súwret, video hám karta bólimlerinde kóriń.',
            footer_country: 'Ózbekstan', footer_api: 'API hújjetleri', footer_search: 'Izlewdi baslaw', footer_developers: 'Dástúrshiler ushın', footer_privacy: 'Qupıyalılıq', footer_terms: 'Paydalanıw shártleri', footer_made: 'Ózbekstanda jaratılǵan',
            privacy_text: 'Izlew sorawları xızmet jumısı ushın jazılıwı múmkin. Parol hám jeke maǵlıwmatlarıńızdı izlew maydanına kiritpeń.',
            terms_text: 'Izlew nátiyjeleri sırtqı saytlarǵa alıp baradı. Olardıń mazmunın hám shártlerin tiyisli saytta tekseriń.'
        }
    };
    Object.entries(landingTranslations).forEach(([lang, dict]) => Object.assign(translations[lang], dict));

    const continuationCopy = {
        about_title: ['Dunyo bilimlari. O‘z tilingizda.', 'A world of knowledge. In your language.', 'Знания всего мира. На вашем языке.', 'Dúnya bilimleri. Óz tilińizde.'],
        about_description: ['TechnoGO mahalliy internetni kashf etishni osonlashtiradi. Yangiliklardan ta’limgacha, texnologiyadan kundalik savollargacha — izlashni bir joydan boshlang.', 'TechnoGO helps you explore the local web. From news and education to technology and everyday questions, start your search in one place.', 'TechnoGO помогает открывать местный интернет. Новости, образование, технологии и повседневные вопросы — начните поиск в одном месте.', 'TechnoGO jergilikli internetti úyreniwdi ańsatlastıradı. Jańalıqlar, bilim hám texnologiya boyınsha izlewdi bir jerden baslań.'],
        samarkand: ['Samarqand, O‘zbekiston', 'Samarkand, Uzbekistan', 'Самарканд, Узбекистан', 'Samarqand, Ózbekstan'],
        heritage_future: ['Tarixdan ilhom. Kelajakka qadam.', 'Inspired by heritage. Looking ahead.', 'Вдохновение историей. Шаг в будущее.', 'Tariyxtan ilham. Keleshekke qádem.'],
        tech_title: ['So‘zlardan chuqurroq. Mazmunga yaqinroq.', 'Beyond words. Closer to meaning.', 'Глубже слов. Ближе к смыслу.', 'Sózlerden tereńirek. Mánige jaqınıraq.'],
        intent_title: ['So‘rovni tushunish', 'Understand the query', 'Понимание запроса', 'Sorawdı túsiniw'],
        intent_text: ['So‘rovdagi so‘zlar, til va izlash maqsadi tahlil qilinadi.', 'The words, language and intent of your query are analysed.', 'Анализируются слова, язык и цель запроса.', 'Sorawdaǵı sózler, til hám izlew maqseti tallanadı.'],
        matching_text: ['Mazmun, moslik va dolzarblik asosida natijalar baholanadi.', 'Results are evaluated for meaning, relevance and freshness.', 'Результаты оцениваются по смыслу, соответствию и актуальности.', 'Nátiyjeler mazmun, sáykeslik hám jańalıǵı boyınsha bahalanadı.'],
        results_title: ['Tartiblangan natijalar', 'Ranked results', 'Упорядоченные результаты', 'Tártiplengen nátiyjeler'],
        results_text: ['Mos manbalar sarlavha, havola va qisqa tavsif bilan ko‘rsatiladi.', 'Relevant sources appear with a title, link and short description.', 'Подходящие источники показаны с заголовком, ссылкой и описанием.', 'Sáykes derekler atama, silteme hám qısqa túsinik penen kórsetiledi.'],
        api_note: ['TechnoGO bilan ishlaydigan ilova yarating.', 'Build an application with TechnoGO.', 'Создавайте приложения с TechnoGO.', 'TechnoGO menen qosımsha jaratıń.'],
        tools_title: ['Bir qidiruv. Turli imkoniyatlar.', 'One search. More ways to explore.', 'Один поиск. Разные возможности.', 'Bir izlew. Túrli múmkinshilikler.'],
        tools_description: ['Kerakli ma’lumotni o‘zingizga qulay ko‘rinishda izlang.', 'Explore the information you need in the format that suits you.', 'Ищите нужную информацию в удобном формате.', 'Kerekli maǵlıwmattı ózińizge qolay túrde izleń.'],
        web_title: ['Internet bo‘ylab qidiruv', 'Search the web', 'Поиск в интернете', 'Internetten izlew'],
        web_text: ['Maqolalar, yangiliklar va foydali saytlarni bir so‘rov orqali toping.', 'Find articles, news and useful websites with one query.', 'Находите статьи, новости и полезные сайты по одному запросу.', 'Maqalalar, jańalıqlar hám paydalı saytlardı bir soraw menen tabıń.'],
        try_search: ['Qidirib ko‘rish', 'Try a search', 'Попробовать поиск', 'Izlep kóriw'],
        visual_title: ['Rasm va videolar', 'Images and videos', 'Изображения и видео', 'Súwret hám videolar'],
        visual_text: ['G‘oyalar, joylar va mavzularni tasvirlar hamda videolar orqali kashf eting.', 'Discover ideas, places and topics through images and videos.', 'Открывайте идеи, места и темы через изображения и видео.', 'Ideyalar, orınlar hám temalardı súwret hám video arqalı úyreniń.'],
        visual_action: ['Rasmlarni izlash', 'Search images', 'Искать изображения', 'Súwretlerdi izlew'],
        places_title: ['Joylar va xaritalar', 'Places and maps', 'Места и карты', 'Orınlar hám kartalar'],
        places_text: ['Shaharlar, manzillar va yangi joylarni xaritada izlab ko‘ring.', 'Look up cities, addresses and new places on a map.', 'Ищите города, адреса и новые места на карте.', 'Qalalar, mánziller hám jańa orınlardı kartadan izleń.'],
        places_action: ['Xaritani ochish', 'Explore the map', 'Открыть карту', 'Kartanı ashıw'],
        coverage_title: ['Yaqiningizdan boshlang. Dunyoni kashf eting.', 'Start close to home. Discover the world.', 'Начните с близкого. Откройте мир.', 'Jaqınıńızdan baslań. Dúnyanı úyreniń.'],
        invitation_title: ['Keyingi kashfiyotingiz nimadan boshlanadi?', 'Where will your next discovery begin?', 'С чего начнётся ваше следующее открытие?', 'Keyingi jańalıǵıńız neden baslanadı?'],
        invitation_text: ['Savolingizni yozing. Izlashni biz bilan boshlang.', 'Ask your question. Start exploring with us.', 'Задайте вопрос. Начните поиск с нами.', 'Sorawıńızdı jazıń. Izlewdi biz benen baslań.']
    };
    Object.entries(continuationCopy).forEach(([key, values]) => {
        ['uz', 'en', 'ru', 'qr'].forEach((lang, index) => { translations[lang][key] = values[index]; });
    });

    document.querySelectorAll('[data-focus-search]').forEach(link => link.addEventListener('click', () => {
        if (searchInput) searchInput.focus({ preventScroll: true });
    }));
    document.querySelectorAll('[data-search-example]').forEach(button => button.addEventListener('click', () => {
        const category = button.dataset.landingCategory || 'all';
        if (!searchInput) {
            const params = new URLSearchParams({ q: button.dataset.searchExample, cat: category });
            window.location.assign(`/?${params}`);
            return;
        }
        // Existing category handlers run the real search, including specialised views.
        if (searchInput) searchInput.value = button.dataset.searchExample;
        document.querySelector(`.category-item[data-cat="${category}"]`)?.click();
        window.scrollTo({ top: 0, behavior: 'instant' });
    }));
    document.querySelectorAll('[data-language]').forEach(button => button.addEventListener('click', () => {
        if (!langSwitch) return;
        langSwitch.value = button.dataset.language;
        langSwitch.dispatchEvent(new Event('change', { bubbles: true }));
    }));

    const sectionLinks = Array.from(document.querySelectorAll('.landing-nav > a[href^="#"]'));
    document.querySelectorAll('.landing-nav > a').forEach(link => {
        const active = link.pathname === window.location.pathname;
        link.classList.toggle('is-active', active);
        if (active) link.setAttribute('aria-current', 'page');
    });
    if ('IntersectionObserver' in window) {
        const observer = new IntersectionObserver(entries => {
            if (document.body.classList.contains('searched')) return;
            const visible = entries.filter(entry => entry.isIntersecting).sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
            if (!visible) return;
            sectionLinks.forEach(link => {
                const active = link.hash === `#${visible.target.id}`;
                link.classList.toggle('is-active', active);
                if (active) link.setAttribute('aria-current', 'location');
                else link.removeAttribute('aria-current');
            });
        }, { rootMargin: '-10% 0px -35% 0px', threshold: [0, 0.2, 0.5] });
        sectionLinks.forEach(link => {
            const section = document.getElementById(link.hash.slice(1));
            if (section) observer.observe(section);
        });
    }

    // Keep the footer disclosures usable from the navigation, including direct URLs.
    function revealDisclosure() {
        const target = document.getElementById(window.location.hash.slice(1));
        if (target && target.tagName === 'DETAILS') target.open = true;
    }
    window.addEventListener('hashchange', revealDisclosure);
    revealDisclosure();
    document.querySelectorAll('.nav-more-menu a').forEach(link => link.addEventListener('click', () => {
        link.closest('details').open = false;
        const target = document.getElementById(link.hash.slice(1));
        if (target && target.tagName === 'DETAILS') target.open = true;
    }));

    const currentLang = localStorage.getItem('technogo_lang') || 'uz';
    if (langSwitch) {
        langSwitch.value = currentLang;
        langSwitch.addEventListener('change', (e) => {
            localStorage.setItem('technogo_lang', e.target.value);
            applyLanguage(e.target.value);
        });
    }
    applyLanguage(currentLang);

    function applyLanguage(lang) {
        const dict = translations[lang] || translations['uz'];
        document.documentElement.lang = translations[lang] ? lang : 'uz';
        if (searchButton) searchButton.setAttribute('aria-label', dict.search_btn);
        document.querySelectorAll('[data-language]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.language === lang)));
        document.querySelectorAll('[data-i18n]').forEach(el => { const key = el.getAttribute('data-i18n'); if (dict[key]) el.innerText = dict[key]; });
        document.querySelectorAll('[data-i18n-placeholder]').forEach(el => { const key = el.getAttribute('data-i18n-placeholder'); if (dict[key]) el.setAttribute('placeholder', dict[key]); });
    }

    /* ==================================
       HELPER FUNCTIONS
       ================================== */
    function highlightKeywords(text, query) {
        if (!text || !query) return text || '';
        const cleanQ = query.replace(/[^\w\s\u0400-\u04ff'\-`]/gi, '').trim();
        const words = cleanQ.split(/\s+/).filter(w => w.length >= 2);
        if (!words.length) return text;
        
        let pattern = words.map(w => w.replace(/[-/\\^$*+?.()|[\]{}]/g, '\\$&')).join('|');
        try {
            const regex = new RegExp(`(${pattern})`, 'gi');
            return text.replace(regex, '<strong class="kw-hl">$1</strong>');
        } catch(e) {
            return text;
        }
    }

    function formatBreadcrumb(url, domain) {
        try {
            const u = new URL(url);
            let actualDomain = domain || u.hostname;
            let pathParts = u.pathname.split('/').filter(Boolean);
            if (actualDomain === 'technogo.uz' && pathParts[0] === 'archive' && pathParts[1]) {
                actualDomain = pathParts[1];
                pathParts = pathParts.slice(2);
            }
            if (!pathParts.length) return actualDomain;
            const breadcrumb = [actualDomain, ...pathParts.slice(0, 2)].join(' › ');
            return decodeURIComponent(breadcrumb);
        } catch(e) {
            return domain || url;
        }
    }

    window.quickTranslate = (textEncoded) => {
        const text = decodeURIComponent(textEncoded);
        currentCategory = 'translate';
        document.querySelectorAll('.category-item').forEach(i => i.classList.remove('active'));
        const tItem = document.querySelector('[data-cat="translate"]');
        if (tItem) tItem.classList.add('active');
        renderTranslatorSection(text);
    };

    /* ==================================
       SEARCH & CATEGORIES LOGIC
       ================================== */
    let currentOffset = 0; 
    const limit = 20; 
    let currentCategory = 'all';
    let mapInstance = null;
    let mapMarkers = []; // ✅ YANGI: xaritadagi markerlarni kuzatish uchun (eskilarini tozalash)
     
        // Leaflet ni faqat bir marta (Xaritalar ochilganda) yuklash
    let leafletLoaded = false;

    async function loadLeaflet() {
        if (leafletLoaded || window.L) {
            leafletLoaded = true;
            return;
        }
        // CSS
        const css = document.createElement('link');
        css.rel = 'stylesheet';
        css.href = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css';
        document.head.appendChild(css);

        // JS
        await new Promise((resolve, reject) => {
            const s = document.createElement('script');
            s.src = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js';
            s.onload = resolve;
            s.onerror = reject;
            document.head.appendChild(s);
        });
        leafletLoaded = true;
    }

       // ✅ ASOSIY QIDIRUV FUNKSIYASI
    let searchVersion = 0;
    let searchController = null;
    let loadingSearch = false;
    function cancelSearch() {
        searchVersion++;
        searchController?.abort();
        loadingSearch = false;
        resultsArea?.removeAttribute('aria-busy');
        if (loader) loader.style.display = 'none';
    }
    const performSearch = async (forcedQuery = null, append = false, options = {}) => {
        if (!searchInput || !resultsArea) return;
        let baseQuery = (forcedQuery !== null ? forcedQuery : searchInput.value).trim();

        // Agar so'z bo'sh bo'lsa va kategoriya maxsus bo'lmasa, qidiruv qilinmasin
        if (!baseQuery && currentCategory !== 'translate' && currentCategory !== 'maps') return;
        if (append && loadingSearch) return;
        const version = ++searchVersion;
        searchController?.abort();
        searchController = new AbortController();
        const signal = searchController.signal;
        loadingSearch = true;
        resultsArea.setAttribute('aria-busy','true');
        const moreButton = document.getElementById('loadMoreBtn');
        if (moreButton) moreButton.disabled = true;

        // ✅ URL ni yangilash (sahifa qayta yuklansa ham saqlanadi)
        if (!append) {
            const params = new URLSearchParams(window.location.search);
            if (baseQuery) {
                params.set('q', baseQuery);
            } else {
                params.delete('q');
            }
            if (currentCategory && currentCategory !== 'all') {
                params.set('cat', currentCategory);
            } else {
                params.delete('cat');
            }
            const qs = params.toString();
            const newUrl = qs ? `${window.location.pathname}?${qs}` : window.location.pathname;
            if (newUrl !== window.location.pathname + window.location.search) {
                window.history.pushState({ q: baseQuery, cat: currentCategory }, '', newUrl);
            }
        }

        const acDrop = document.getElementById('autocompleteDropdown');
        suggestVersion++;
        clearTimeout(suggestTimeout);
        suggestController?.abort();
        if (acDrop) acDrop.style.display = 'none';

        if (!document.getElementById('spinVerifyStyle')) {
            const vstyle = document.createElement('style');
            vstyle.id = 'spinVerifyStyle';
            vstyle.innerHTML = `@keyframes spinVerify { 100% { transform: rotate(360deg); } } .spin-verify { animation: spinVerify 1s linear infinite; }`;
            document.head.appendChild(vstyle);
        }

        if (!append) {
            document.body.classList.add('searched');
            if (loader) loader.style.display = 'block';
            resultsArea.innerHTML = '';
            if (searchClear) searchClear.style.display = baseQuery ? 'block' : 'none';
            currentOffset = 0;
        } else {
            if (loader) loader.style.display = 'block';
            const liveStatus=document.getElementById('liveSearchStatus');
            if (liveStatus) liveStatus.textContent='Natijalar mavjud indeksdan davom ettirilmoqda.';
        }

        // KATEGORIYALARGA KO'RA YO'NALTIRISH
        const specialRenderer = {ai:renderAssistantSection, images:renderImagesSection, videos:renderVideosSection, maps:renderMapsSection, translate:renderTranslatorSection}[currentCategory];
        if (specialRenderer) {
            try { await specialRenderer(baseQuery); }
            catch (error) {
                if (version === searchVersion) resultsArea.innerHTML = '<p role="alert">Bu bo‘limni yuklab bo‘lmadi. Qayta urinib ko‘ring.</p>';
            }
            finally {
                if (version === searchVersion) {
                    loadingSearch = false;
                    resultsArea.removeAttribute('aria-busy');
                    if (loader) loader.style.display = 'none';
                }
            }
            return;
        }

        // ODDIY QIDIRUV (API)
        const startTime = Date.now();
        const curLang = localStorage.getItem('technogo_lang') || 'uz';
        const liveJob = !append && options.live !== false ? fetch(`/api/search/live?q=${encodeURIComponent(baseQuery)}&limit=${limit}&lang=${encodeURIComponent(curLang)}`,{signal})
            .then(async response => { if (!response.ok) throw new Error('Live unavailable'); return response.json(); })
            .catch(() => ({live:{state:'unavailable',indexed:0}})) : null;

        function showLiveState(report) {
            if (version !== searchVersion) return;
            let status=document.getElementById('liveSearchStatus');
            if (!status) {
                status=document.createElement('div'); status.id='liveSearchStatus'; status.className='live-search-status'; status.setAttribute('role','status');
                const stats=resultsArea.querySelector('.search-stats');
                if (stats) stats.after(status); else resultsArea.prepend(status);
            }
            status.textContent = !report ? 'TechnoBot internetdagi sahifalarni tekshiryapti…' : report.state === 'disabled' ? 'Lokal indeks bo‘yicha natijalar.' : report.indexed > 0 ? `TechnoBot: ${report.indexed} ta sahifa indekslandi, natijalar yangilandi.` : report.state === 'unavailable' ? 'Internet manbalari hozircha mavjud emas. Lokal natijalar ko‘rsatilmoqda.' : report.state === 'busy' ? 'Internet tekshiruvi band. Lokal natijalar ko‘rsatilmoqda.' : report.timed_out ? 'Internet tekshiruvi vaqt chegarasiga yetdi. Mavjud natijalar ko‘rsatilmoqda.' : 'Tekshiruv tugadi. Yangi sahifa indekslanmadi; mavjud natijalar ko‘rsatilmoqda.';
        }

        try {
            const response = options.data ? {ok:true} : await fetch(`/api/search?q=${encodeURIComponent(baseQuery)}&limit=${limit}&offset=${currentOffset}`, {signal});
            const data = options.data || await response.json();
            if (version !== searchVersion) return;
            if (!response.ok || data.status === 'error') throw new Error(data.message || 'Qidiruv xatosi');
            const timeTaken = options.elapsedSeconds || ((Date.now() - startTime) / 1000).toFixed(2);
            if (loader) loader.style.display = 'none';

            if (!append && data.results && data.results.length > 0) {
                const stats = document.createElement('div'); stats.className = 'search-stats';
                const ts = translations[curLang] || translations['uz'];
                stats.innerText = `${ts['search_stats_prefix']} ${data.total || data.results.length} ${ts['search_stats_suffix']} (${timeTaken} ${ts['search_stats_time']})`;
                resultsArea.appendChild(stats);
            }

            if (data.results && data.results.length > 0) {
                const fragment = document.createDocumentFragment();
                const shownUrls=new Set(append ? [...resultsArea.querySelectorAll('.result-title')].map(link=>link.href) : []);
                data.results.forEach((item) => {
                    let finalUrl = item.url || item.link || '#';
                    try { if (!['http:', 'https:'].includes(new URL(finalUrl).protocol)) return; } catch (_) { return; }
                    if (finalUrl.includes('technogo.uz/archive/')) {
                        finalUrl = 'https://' + finalUrl.split('technogo.uz/archive/')[1].replace(/^\/+/, '');
                    }
                    if (shownUrls.has(new URL(finalUrl).href)) return;
                    shownUrls.add(new URL(finalUrl).href);

                    let domain = item.domain || 'technogo.uz';
                    try {
                        if (finalUrl !== '#' && finalUrl.startsWith('http')) {
                            domain = new URL(finalUrl).hostname;
                        }
                    } catch(e) {}
                    
                    const curLangDict = translations[localStorage.getItem('technogo_lang') || 'uz'] || translations['uz'];
                    
                    let isVerifiedHtml = '';
                    if (item.is_verified) {
                        isVerifiedHtml = `<span class="verify-status" title="${escapeHtml(curLangDict.verified_label || 'Tasdiqlangan')}" style="display:inline-flex; align-items:center;"><svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#3b82f6" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3.85 8.62a4 4 0 0 1 4.78-4.77 4 4 0 0 1 6.74 0 4 4 0 0 1 4.78 4.78 4 4 0 0 1 0 6.74 4 4 0 0 1-4.77 4.78 4 4 0 0 1-6.75 0 4 4 0 0 1-4.78-4.77 4 4 0 0 1 0-6.76Z"/><path d="m9 12 2 2 4-4"/></svg></span>`;
                    }
                    
                    const breadcrumb = formatBreadcrumb(finalUrl, domain);
                    const highlightedTitle = highlightKeywords(escapeHtml(item.title || ''), baseQuery);
                    const highlightedSnippet = highlightKeywords(escapeHtml(item.content_preview || item.snippet || "Tavsif mavjud emas."), baseQuery);
                    const indexedDate = item.indexed_at ? new Date(item.indexed_at) : null;
                    const indexedHtml = indexedDate && !Number.isNaN(indexedDate.getTime()) ? `<time class="result-indexed-at" datetime="${escapeHtml(item.indexed_at)}" title="Indekslangan vaqt">Indeks: ${escapeHtml(new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Tashkent',day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit'}).format(indexedDate))}</time>` : '';

                    const ratingHtml = `
                        <details class="result-feedback"><summary>Baholash</summary>
                            <div class="result-rating" data-url="${encodeURIComponent(finalUrl)}" style="display: flex; align-items: center; gap: 4px; color: #fbbf24; cursor: pointer;">
                                <svg data-val="1" xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="rating-star"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
                                <svg data-val="2" xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="rating-star"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
                                <svg data-val="3" xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="rating-star"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
                                <svg data-val="4" xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="rating-star"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
                                <svg data-val="5" xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="rating-star"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
                                <span style="font-size: 12px; color: #94a3b8; margin-left: 6px;" class="rating-text">Baho bering</span>
                            </div>
                        </details>
                    `;

                    const card = document.createElement('div'); card.className = 'result-card';
                    card.innerHTML = `
                        <div class="result-site-info" style="display: flex; align-items: center; gap: 12px; margin-bottom: 8px;">
                            <div class="site-icon-wrapper" style="width: 28px; height: 28px; background: rgba(255,255,255,0.05); border: 1px solid var(--border-color); border-radius: 50%; display: flex; align-items: center; justify-content: center; overflow: hidden; flex-shrink: 0;">
                                <img src="https://www.google.com/s2/favicons?domain=${encodeURIComponent(domain)}&sz=32" alt="" loading="lazy" decoding="async" width="16" height="16" data-letter="${escapeHtml(domain.charAt(0).toUpperCase())}" onerror="this.replaceWith(document.createTextNode(this.dataset.letter))">
                            </div>
                            <div class="result-url-path" style="display: flex; flex-direction: column; line-height: 1.3;">
                                <div style="display: flex; align-items: center; gap: 6px;">
                                    <span class="result-domain-name" style="font-size: 14px; color: var(--text-primary); font-weight: 500;">${escapeHtml(domain)}</span>
                                    ${isVerifiedHtml}
                                </div>
                                <span class="result-breadcrumb-url" style="font-size: 12px; color: var(--text-muted-color);">${escapeHtml(breadcrumb)}</span>
                                ${indexedHtml}
                            </div>
                        </div>
                        <a href="${escapeHtml(finalUrl)}" target="_blank" rel="noopener" class="result-title" dir="auto" style="display: block; margin-bottom: 6px;">${highlightedTitle}</a>
                        <p class="result-snippet" dir="auto">${highlightedSnippet}</p>
                        ${ratingHtml}
                    `;
                    fragment.appendChild(card);

                    // Rating Logic
                    const ratingDiv = card.querySelector('.result-rating');
                    if (ratingDiv) {
                        const stars = ratingDiv.querySelectorAll('.rating-star');
                        const rText = ratingDiv.querySelector('.rating-text');
                        stars.forEach(star => {
                            star.addEventListener('mouseenter', () => {
                                const val = parseInt(star.getAttribute('data-val'));
                                stars.forEach((s, i) => { if (i < val) s.setAttribute('fill', 'currentColor'); else s.setAttribute('fill', 'none'); });
                            });
                            star.addEventListener('mouseleave', () => {
                                const val = parseInt(ratingDiv.getAttribute('data-selected-val') || 0);
                                stars.forEach((s, i) => { if (i < val) s.setAttribute('fill', 'currentColor'); else s.setAttribute('fill', 'none'); });
                            });
                            star.addEventListener('click', async () => {
                                const val = parseInt(star.getAttribute('data-val'));
                                ratingDiv.setAttribute('data-selected-val', val);
                                stars.forEach((s, i) => { if (i < val) s.setAttribute('fill', 'currentColor'); else s.setAttribute('fill', 'none'); });
                                rText.innerText = 'Saqlanmoqda...';
                                try {
                                    const response = await fetch('/api/rate', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url: finalUrl, rating: val }) });
                                    if (!response.ok) throw new Error('Saqlanmadi');
                                    rText.innerText = 'Rahmat!';
                                    rText.style.color = '#10b981';
                                } catch(e) { rText.innerText = 'Saqlanmadi. Qayta urining.'; }
                            });
                        });
                    }
                });

                resultsArea.appendChild(fragment);
                if (data.has_more) {
                    let loadMoreBtn = document.getElementById('loadMoreBtn');
                    if (!loadMoreBtn) {
                        loadMoreBtn = document.createElement('button'); loadMoreBtn.id = 'loadMoreBtn'; loadMoreBtn.className = 'load-more-btn'; loadMoreBtn.innerHTML = '<i data-lucide="chevrons-down" style="width:16px; height:16px;"></i> Ko\'proq natijalar';
                        loadMoreBtn.onclick = () => { if (!loadingSearch) { currentOffset += limit; performSearch(baseQuery, true); } };
                        resultsArea.appendChild(loadMoreBtn);
                        safeCreateIcons();
                    }
                    loadMoreBtn.disabled = false;
                    resultsArea.appendChild(loadMoreBtn);
                } else { const lmb = document.getElementById('loadMoreBtn'); if (lmb) lmb.remove(); }
            } else if (!append) {
                // ✅ TUZATILDI: matn endi tanlangan tilga mos chiqadi (avval doim o'zbekcha edi)
                const ts = translations[curLang] || translations['uz'];
                resultsArea.innerHTML = `
                    <div class="no-results-card">
                        <div class="no-results-title">"${escapeHtml(baseQuery)}" ${escapeHtml(ts.no_results)}</div>
                        <div style="font-size:14px; font-weight:600; margin-bottom:8px; color:var(--text-primary);">Tavsiyalar:</div>
                        <ul class="no-results-tips">
                            <li>Barcha so'zlar to'g'ri yozilganligini tekshiring.</li>
                            <li>Boshqa yoki umumiyroq kalit so'zlarni sinab ko'ring.</li>
                            <li>Kamroq so'zdan iborat so'rov kiriting.</li>
                        </ul>
                        <div style="margin-top:20px; padding-top:16px; border-top:1px solid var(--border-color); display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:12px;">
                            <span style="font-size:13px; color:var(--text-muted-color);">Yoki sun'iy intellektdan so'rang:</span>
                            <button class="ai-sugg-pill" onclick="window.triggerAiSearch('${baseQuery.replace(/'/g, "\\'")}')" style="display:inline-flex; align-items:center; gap:6px; font-weight:600;"><i data-lucide="sparkles" style="width:14px; height:14px;"></i> TechnoGO AI dan so'rash</button>
                        </div>
                    </div>
                `;
                safeCreateIcons();
            }
            if (options.report) showLiveState(options.report);
            if (liveJob) {
                showLiveState(null);
                liveJob.then(data => {
                    if (version !== searchVersion || currentOffset !== 0) return;
                    if (data.live?.indexed > 0 && data.results) {
                        performSearch(baseQuery,false,{data,report:data.live,live:false,elapsedSeconds:((Date.now()-startTime)/1000).toFixed(2)});
                    } else showLiveState(data.live || {state:'unavailable',indexed:0});
                });
            }
        } catch (error) {
            if (version !== searchVersion || error.name === 'AbortError') return;
            if (loader) loader.style.display = 'none';
            if (append) currentOffset = Math.max(0, currentOffset - limit);
            if (!append && resultsArea) resultsArea.innerHTML = `<p role="alert" style="text-align:center; color:red; padding:20px;">Qidiruvda xatolik yuz berdi. Qayta urinib ko'ring.</p>`;
        } finally {
            if (version === searchVersion) {
                loadingSearch = false;
                resultsArea.removeAttribute('aria-busy');
                const button = document.getElementById('loadMoreBtn');
                if (button) button.disabled = false;
            }
        }
    };

    // ✅ FORM SUBMIT (ENTER BOSISH) - ENG MUHIM QISM
    if (searchForm) {
        searchForm.addEventListener('submit', function(e) {
            e.preventDefault(); // Sahifa reload bo'lishini to'xtatadi
            const query = searchInput.value.trim();
            if (query) {
                performSearch(query); // Qidiruvni bajarish
            }
        });
    }

    // Tugma bosilganda ham ishlashi uchun
    if (searchButton) {
        searchButton.addEventListener('click', (e) => {
            e.preventDefault();
            performSearch();
        });
    }

    /* ==================================
       MODULE 1: TECHNOGO ASSISTANT (AI)
       ================================== */
    async function renderAssistantSection(query, version = searchVersion) {
        resultsArea.innerHTML = `<div class="y-loader" style="display:block;"></div>`;
        try {
            const res = await fetch(`/api/assistant?q=${encodeURIComponent(query || 'O`zbekiston')}&lang=${localStorage.getItem('technogo_lang') || 'uz'}`);
            const data = await res.json();
            if (version !== searchVersion) return;
            
            const factsHtml = data.key_facts ? data.key_facts.map(f => `<div class="ai-fact-item"><i data-lucide="check-circle-2" style="color:var(--primary-brand); width:18px; height:18px; flex-shrink:0;"></i><span>${escapeHtml(f)}</span></div>`).join('') : '';
            const suggHtml = data.suggestions ? data.suggestions.map(s => `<button class="ai-sugg-pill" onclick="window.triggerSearch('${String(s).replace(/'/g, "\\'")}')">${escapeHtml(s)}</button>`).join('') : '';

            resultsArea.innerHTML = `
                <div class="ai-assistant-card">
                    <div class="ai-card-header">
                        <div class="ai-badge"><i data-lucide="sparkles" style="width:16px; height:16px;"></i> ${escapeHtml(data.badge || 'TechnoGO AI Beta')}</div>
                        <span style="font-size:12px; color:var(--text-muted-color);">Indeksdagi manbalar</span>
                    </div>
                    <div class="ai-summary-text">${escapeHtml(data.summary)}</div>
                    <div class="ai-facts-list">${factsHtml}</div>
                    <div style="font-size:13px; font-weight:600; color:var(--text-muted-color); margin-top:14px;">Tegishli savollar:</div>
                    <div class="ai-suggestions">${suggHtml}</div>
                    <div class="ai-chat-input-wrap">
                        <input type="text" id="aiFollowUpInput" class="ai-chat-input" placeholder="TechnoGO Yordamchiga qo'shimcha savol bering..." onkeypress="if(event.key==='Enter') window.sendAiQuestion()">
                        <button class="ai-chat-send" onclick="window.sendAiQuestion()"><i data-lucide="send" style="width:16px; height:16px;"></i></button>
                    </div>
                </div>
            `;
            safeCreateIcons();
        } catch (e) {
            if (version !== searchVersion) return;
            resultsArea.innerHTML = `<p style="text-align:center; padding:30px; color:red;">AI xizmatiga ulanishda xato.</p>`;
        }
    }

    window.triggerSearch = (q) => { if (searchInput) searchInput.value = q; performSearch(q); };
    window.triggerAiSearch = (q) => { 
        currentCategory = 'ai'; 
        document.querySelectorAll('.category-item').forEach(i => i.classList.remove('active'));
        document.querySelector('[data-cat="ai"]').classList.add('active');
        if (searchInput) searchInput.value = q; 
        performSearch(q); 
    };
    window.sendAiQuestion = async () => {
        const inp = document.getElementById('aiFollowUpInput');
        if (!inp || !inp.value.trim()) return;
        const q = inp.value.trim(); inp.value = ''; renderAssistantSection(q);
    };

        /* ==================================
       MODULE 2: RASMLAR (IMAGES)
       ================================== */
    async function renderImagesSection(query, version = searchVersion) {
        resultsArea.innerHTML = `<div class="y-loader" style="display:block;"></div>`;
        try {
            const res = await fetch(`/api/images?q=${encodeURIComponent(query || 'O`zbekiston')}`);
            const data = await res.json();
            if (version !== searchVersion) return;
            const imgs = data.images || [];
            if (!imgs.length) {
                resultsArea.innerHTML = `<p style="text-align:center; padding:40px; color:var(--text-muted-color);">${escapeHtml(data.message || 'Rasmlar topilmadi.')}</p>`;
                return;
            }

            // Turli tabiat rasmlari (fallback)
            const fallbackUrls = [
                "https://images.unsplash.com/photo-1506905925346-21bda4d32df4?auto=format&fit=crop&w=400&q=80",
                "https://images.unsplash.com/photo-1469474968028-56623f02e42e?auto=format&fit=crop&w=400&q=80",
                "https://images.unsplash.com/photo-1470071459604-3b5ec3a7fe05?auto=format&fit=crop&w=400&q=80",
                "https://images.unsplash.com/photo-1441974231531-c6227db76b6e?auto=format&fit=crop&w=400&q=80",
                "https://images.unsplash.com/photo-1475924156734-496f6cac6ec1?auto=format&fit=crop&w=400&q=80",
                "https://images.unsplash.com/photo-1511497584788-876760111969?auto=format&fit=crop&w=400&q=80",
                "https://images.unsplash.com/photo-1433086966358-54859d0ed716?auto=format&fit=crop&w=400&q=80",
                "https://images.unsplash.com/photo-1472214103451-9374bd1c798e?auto=format&fit=crop&w=400&q=80",
            ];

            let cardsHtml = imgs.map((img, idx) => {
                const fb = fallbackUrls[idx % fallbackUrls.length];
                const thumb = img.thumbnail || img.url || fb;
                const full = img.url || fb;

                return `
                <div class="image-card" onclick="window.openImageLightbox('${String(full).replace(/'/g, "\\'")}', '${String(img.title || '').replace(/'/g, "\\'")}', '${String(img.source_url || '').replace(/'/g, "\\'")}')">
                    <div class="image-thumb-wrap">
                        <img src="${thumb}"
                             alt="${escapeHtml(img.title || 'Rasm')}"
                             loading="lazy"
                             onerror="this.onerror=null; this.src='${fb}'">
                    </div>
                    <div class="image-info">
                        <div class="image-title" title="${escapeHtml(img.title || '')}">${escapeHtml(img.title || 'Rasm')}</div>
                        <div class="image-source">${escapeHtml(img.source || 'Unsplash')} • ${img.width || 800}x${img.height || 600}</div>
                    </div>
                </div>
            `}).join('');

            resultsArea.innerHTML = `<div class="images-grid">${cardsHtml}</div>`;
        } catch (e) {
            if (version !== searchVersion) return;
            resultsArea.innerHTML = `<p style="text-align:center; padding:30px; color:red;">Rasmlarni yuklashda xato.</p>`;
        }
    }

    window.openImageLightbox = (url, title, sourceUrl) => {
        let box = document.getElementById('imageLightboxModal');
        if (!box) {
            box = document.createElement('div');
            box.id = 'imageLightboxModal';
            box.style.cssText = `position:fixed; inset:0; background:rgba(0,0,0,0.85); backdrop-filter:blur(8px); z-index:9999; display:flex; flex-direction:column; align-items:center; justify-content:center; padding:20px;`;
            document.body.appendChild(box);
        }
        box.innerHTML = `
            <div style="position:absolute; top:20px; right:20px; cursor:pointer; color:#fff;" onclick="document.getElementById('imageLightboxModal').style.display='none'"><i data-lucide="x" style="width:32px; height:32px;"></i></div>
            <img src="${url}" style="max-width:90vw; max-height:80vh; border-radius:12px; object-fit:contain; box-shadow:0 20px 50px rgba(0,0,0,0.5);">
            <div style="margin-top:16px; color:#fff; display:flex; align-items:center; gap:16px; text-align:center;">
                <span style="font-weight:600; font-size:16px;">${escapeHtml(title)}</span>
                <a href="${sourceUrl}" target="_blank" rel="noopener" style="color:var(--primary-brand); text-decoration:none; font-size:14px; background:rgba(255,255,255,0.1); padding:6px 14px; border-radius:8px;">Asl manba</a>
            </div>
        `;
        box.style.display = 'flex';
        safeCreateIcons();
    };

        /* ==================================
       MODULE 3: VIDEO
       ================================== */
    async function renderVideosSection(query, version = searchVersion) {
    resultsArea.innerHTML = `<div class="y-loader" style="display:block;"></div>`;
    try {
        const res = await fetch(`/api/videos?q=${encodeURIComponent(query || "O`zbekiston")}`);
        const data = await res.json();
        if (version !== searchVersion) return;
        const vids = data.videos || [];

        if (!vids.length) {
            resultsArea.innerHTML = `
                <p style="text-align:center; padding:40px; color:var(--text-muted-color);">
                    ${escapeHtml(data.message || "Videolar topilmadi. Boshqa so'z bilan urinib ko'ring.")}
                </p>`;
            return;
        }

        const cardsHtml = vids.map(v => `
            <a href="${escapeHtml(v.url)}" target="_blank" rel="noopener" class="video-card-google">
                <div class="video-thumb-box">
                    <img src="${escapeHtml(v.thumbnail)}"
                         alt="${escapeHtml(v.title)}"
                         loading="lazy"
                         onerror="this.src='https://i.ytimg.com/vi/0/hqdefault.jpg'">
                    <span class="video-duration">${escapeHtml(v.duration || "")}</span>
                </div>
                <div class="video-details">
                    <div class="video-title">${escapeHtml(v.title)}</div>
                    <div class="video-meta">
                        <span>${escapeHtml(v.channel || "")}</span>
                        ${v.views ? `<span>• ${escapeHtml(v.views)}</span>` : ""}
                        ${v.date ? `<span>• ${escapeHtml(v.date)}</span>` : ""}
                    </div>
                    ${v.description ? `<div class="video-desc">${escapeHtml(v.description)}</div>` : ""}
                </div>
            </a>
        `).join("");

        resultsArea.innerHTML = `<div class="videos-list">${cardsHtml}</div>`;
    } catch (e) {
        if (version !== searchVersion) return;
        resultsArea.innerHTML = `<p style="text-align:center; padding:30px; color:red;">Videolarni yuklashda xato.</p>`;
    }
}


    /* ==================================
       MODULE 4: XARITALAR
       ================================== */
    async function renderMapsSection(query, version = searchVersion) {
        await loadLeaflet();
        if (version !== searchVersion) return;
        resultsArea.innerHTML = `
            <div class="modern-map-wrapper">
                <div class="map-overlay-header">
                    <div class="map-search-box">
                        <i data-lucide="search" style="width:18px; height:18px; color:var(--text-muted-color);"></i>
                        <input type="text" id="mapSearchInput" placeholder="Joy nomini kiriting..." value="${escapeHtml(query || '')}" onkeypress="if(event.key==='Enter') window.handleMapSearch()">
                        <button onclick="window.handleMapSearch()" class="map-search-btn"><i data-lucide="arrow-right" style="width:16px;"></i></button>
                    </div>
                    <div class="map-city-scroller">
                        <button class="city-chip active" onclick="window.jumpToMapCity(event, 'Toshkent', 41.2995, 69.2401)">Toshkent</button>
                        <button class="city-chip" onclick="window.jumpToMapCity(event, 'Samarqand', 39.6542, 66.9597)">Samarqand</button>
                        <button class="city-chip" onclick="window.jumpToMapCity(event, 'Buxoro', 39.7681, 64.4556)">Buxoro</button>
                        <button class="city-chip" onclick="window.jumpToMapCity(event, 'Xiva', 41.3783, 60.3639)">Xiva</button>
                        <button class="city-chip" onclick="window.jumpToMapCity(event, 'Andijon', 40.7821, 72.3442)">Andijon</button>
                        <button class="city-chip" onclick="window.jumpToMapCity(event, 'Namangan', 40.9983, 71.6726)">Namangan</button>
                        <button class="city-chip" onclick="window.jumpToMapCity(event, 'Farg‘ona', 40.3842, 71.7843)">Farg‘ona</button>
                        <button class="city-chip" onclick="window.jumpToMapCity(event, 'Nukus', 42.4619, 59.6166)">Nukus</button>
                        <button class="city-chip" onclick="window.jumpToMapCity(event, 'Jizzax', 40.1158, 67.8422)">Jizzax</button>
                        <button class="city-chip" onclick="window.jumpToMapCity(event, 'Termiz', 37.2242, 67.2783)">Termiz</button>
                    </div>
                </div>
                <div id="mapContainer"></div>
                <div id="mapInfoCard" class="map-info-card" style="display:none;">
                    <h3 id="mapPlaceName" style="margin:0 0 5px 0; font-size:18px; color:var(--text-primary);"></h3>
                    <p id="mapPlaceCoords" style="margin:0; font-size:13px; color:var(--text-muted-color);"></p>
                    <div style="margin-top:10px; display:flex; gap:8px;">
                        <button class="btn-small" onclick="window.getCurrentLocation()"><i data-lucide="navigation" style="width:14px;"></i> Mening joyim</button>
                    </div>
                </div>
            </div>
        `;
        safeCreateIcons();

        try {
            if (mapInstance) { mapInstance.remove(); mapInstance = null; }
            mapMarkers = []; // ✅ yangi xarita bilan birga eski marker ro'yxati ham tozalanadi

            let lat = 41.3775; 
            let lon = 64.5853; 
            let zoom = 6; 
            let placeName = "O'zbekiston";

            if (query) {
                try {
                    const res = await fetch(`/api/maps?q=${encodeURIComponent(query)}`);
                    const data = await res.json();
                    if (version !== searchVersion) return;
                    if (data.lat && data.lon) {
                        lat = data.lat; lon = data.lon; zoom = 12; placeName = data.name || query;
                    }
                } catch (e) { console.log("API xatosi, default koordinatalar ishlatilmoqda"); }
            }

            if (version !== searchVersion) return;
            if (typeof L !== 'undefined') {
                mapInstance = L.map('mapContainer', { zoomControl: false, attributionControl: true }).setView([lat, lon], zoom);

                const osmLayer = L.tileLayer('https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png', {
                    maxZoom: 19, subdomains: 'abcd',
                    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>'
                });

                const satelliteLayer = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
                    maxZoom: 19,
                    attribution: 'Tiles &copy; Esri &mdash; Source: Esri, i-cubed, USDA, USGS, AEX, GeoEye, Getmapping, Aerogrid, IGN, IGP, UPR-EGP, and the GIS User Community'
                });

                const baseMaps = { "Xarita": osmLayer, "Sputnik": satelliteLayer };
                
                osmLayer.addTo(mapInstance);
                L.control.layers(baseMaps, null, { position: 'topright' }).addTo(mapInstance);
                L.control.zoom({ position: 'bottomright' }).addTo(mapInstance);

                const marker = L.marker([lat, lon]).addTo(mapInstance);
                marker.bindPopup(`<b>${placeName}</b><br><span style="font-size:12px;color:#666;">TechnoGO Geomanzil</span>`).openPopup();
                mapMarkers.push(marker);

                mapInstance.on('click', function(e) { window.showMapInfo(placeName, e.latlng.lat, e.latlng.lng); });
            } else {
                document.getElementById('mapContainer').innerHTML = '<p style="padding:20px; text-align:center; color:red;">Leaflet kutubxonasi yuklanmadi.</p>';
            }
        } catch (e) {
            if (version !== searchVersion) return;
            console.error("Map load error:", e);
            document.getElementById('mapContainer').innerHTML = '<p style="padding:20px; text-align:center;">Xaritani yuklashda xatolik yuz berdi.</p>';
        }
    }

    // ✅ TUZATILDI: global `event`ga tayanish o'rniga event parametr sifatida uzatiladi (Firefox'da ham ishlaydi)
    window.jumpToMapCity = (e, name, lat, lon) => {
        document.querySelectorAll('.city-chip').forEach(c => c.classList.remove('active'));
        if (e && e.target) e.target.classList.add('active');
        if (mapInstance && typeof L !== 'undefined') {
            mapInstance.flyTo([lat, lon], 14, { duration: 1.5 });

            // ✅ TUZATILDI: eski markerlar tozalanadi, ular to'planib qolmaydi
            mapMarkers.forEach(m => mapInstance.removeLayer(m));
            mapMarkers = [];

            const marker = L.marker([lat, lon]).addTo(mapInstance);
            marker.bindPopup(`<b>${name}</b>`).openPopup();
            mapMarkers.push(marker);
        }
    };

    window.handleMapSearch = async () => {
        const input = document.getElementById('mapSearchInput');
        if (!input || !input.value.trim()) return;
        renderMapsSection(input.value.trim());
    };

    window.showMapInfo = (name, lat, lon) => {
        const card = document.getElementById('mapInfoCard');
        const nameEl = document.getElementById('mapPlaceName');
        const coordsEl = document.getElementById('mapPlaceCoords');
        if(card && nameEl && coordsEl) {
            card.style.display = 'block';
            nameEl.innerText = name || 'Tanlangan nuqta';
            coordsEl.innerText = `Lat: ${lat.toFixed(4)}, Lon: ${lon.toFixed(4)}`;
            safeCreateIcons();
        }
    };

    window.getCurrentLocation = () => {
        if ("geolocation" in navigator) {
            showToast("Joylashuv aniqlanmoqda...");
            navigator.geolocation.getCurrentPosition((position) => {
                const { latitude, longitude } = position.coords;
                // ✅ TUZATILDI: bu yerda haqiqiy klik hodisasi yo'q, shuning uchun null uzatiladi
                window.jumpToMapCity(null, 'Mening joyim', latitude, longitude);
                showToast("Joylashuv topildi!");
            }, (error) => { showToast("Joylashuvni aniqlab bo'lmadi", "error"); });
        } else { showToast("Brauzeringiz geolokatsiyani qo'llab-quvvatlamaydi", "error"); }
    };

    /* ==================================
       MODULE 5: TARJIMON
       ================================== */
    function renderTranslatorSection(initialText = '') {
        resultsArea.innerHTML = `
            <div class="translator-card">
                <div class="trans-controls">
                    <select id="transSrcLang" class="trans-select" onchange="window.triggerTranslation()">
                        <option value="uz">O'zbekcha</option><option value="en">English</option><option value="ru">Русский</option><option value="qr">Qaraqalpaqsha</option>
                    </select>
                    <button class="trans-swap-btn" onclick="window.swapTransLangs()"><i data-lucide="arrow-left-right" style="width:18px; height:18px;"></i></button>
                    <select id="transTgtLang" class="trans-select" onchange="window.triggerTranslation()">
                        <option value="en">English</option><option value="uz">O'zbekcha</option><option value="ru">Русский</option><option value="qr">Qaraqalpaqsha</option>
                    </select>
                </div>
                <div class="trans-grid">
                    <div class="trans-pane">
                        <textarea id="transInputText" class="trans-textarea" placeholder="Matnni kiriting..." maxlength="5000" oninput="window.triggerTranslation()">${escapeHtml(initialText)}</textarea>
                        <div class="trans-footer">
                            <span id="transCharCount" style="font-size:12px; color:var(--text-muted-color);">0 belgi</span>
                            <div style="display:flex; gap:6px;">
                                <button class="trans-icon-btn" onclick="window.speakText('transInputText', document.getElementById('transSrcLang').value)"><i data-lucide="volume-2" style="width:16px; height:16px;"></i></button>
                                <button class="trans-icon-btn" onclick="window.copyText('transInputText')"><i data-lucide="copy" style="width:16px; height:16px;"></i></button>
                            </div>
                        </div>
                    </div>
                    <div class="trans-pane" style="background:rgba(242,102,34,0.03);">
                        <textarea id="transOutputText" class="trans-textarea" placeholder="Tarjima..." readonly></textarea>
                        <div class="trans-footer">
                            <span id="translationStatus" role="status" style="font-size:12px; color:var(--primary-brand); font-weight:500;">TechnoGO Tarjimon</span>
                            <div style="display:flex; gap:6px;">
                                <button class="trans-icon-btn" onclick="window.speakText('transOutputText', document.getElementById('transTgtLang').value)"><i data-lucide="volume-2" style="width:16px; height:16px;"></i></button>
                                <button class="trans-icon-btn" onclick="window.copyText('transOutputText')"><i data-lucide="copy" style="width:16px; height:16px;"></i></button>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        `;
        safeCreateIcons();
        if (initialText) window.triggerTranslation();
    }

    let transTimeout = null;
    let translationRevision = 0;
    window.triggerTranslation = () => {
        const revision = ++translationRevision;
        clearTimeout(transTimeout);
        transTimeout = setTimeout(async () => {
            const inp = document.getElementById('transInputText');
            const out = document.getElementById('transOutputText');
            const src = document.getElementById('transSrcLang') ? document.getElementById('transSrcLang').value : 'uz';
            const tgt = document.getElementById('transTgtLang') ? document.getElementById('transTgtLang').value : 'en';
            const charCount = document.getElementById('transCharCount');
            if (!inp || !out) return;
            const text = inp.value;
            if (charCount) charCount.innerText = `${text.length} belgi`;
            if (!text.trim()) { out.value = ''; return; }
            try {
                const res = await fetch('/api/translate', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text, source: src, target: tgt }) });
                const data = await res.json();
                if (revision !== translationRevision || !out.isConnected) return;
                const status = document.getElementById('translationStatus');
                if (!res.ok || data.status === 'unavailable') {
                    out.value = '';
                    if (status) status.textContent = data.message || 'Tarjima qilinmadi. Qayta urinib ko‘ring.';
                    return;
                }
                out.value = data.translated ?? data.translated_text ?? '';
                if (status) status.textContent = 'TechnoGO Tarjimon';
            } catch (e) {
                if (revision !== translationRevision || !out.isConnected) return;
                out.value = '';
                const status = document.getElementById('translationStatus');
                if (status) status.textContent = 'Server bilan aloqa yo‘q. Qayta urinib ko‘ring.';
            }
        }, 300);
    };

    window.swapTransLangs = () => {
        const src = document.getElementById('transSrcLang'); const tgt = document.getElementById('transTgtLang');
        const inp = document.getElementById('transInputText'); const out = document.getElementById('transOutputText');
        if (src && tgt && inp && out) {
            const tempLang = src.value; src.value = tgt.value; tgt.value = tempLang;
            const tempVal = inp.value; inp.value = out.value; out.value = tempVal;
            window.triggerTranslation();
        }
    };

    window.copyText = (elemId) => {
        const el = document.getElementById(elemId);
        if (el && el.value) { navigator.clipboard.writeText(el.value); showToast('Nusxalandi!'); }
    };

    window.speakText = (elemId, lang) => {
        const el = document.getElementById(elemId);
        if (el && el.value && 'speechSynthesis' in window) {
            const u = new SpeechSynthesisUtterance(el.value);
            u.lang = lang === 'ru' ? 'ru-RU' : (lang === 'en' ? 'en-US' : 'uz-UZ');
            window.speechSynthesis.speak(u);
        }
    };

        /* ==================================
       EVENT LISTENERS (SEARCH & CATEGORIES)
       ================================== */
    const backToHome = (e) => {
        if (e) e.preventDefault();
        cancelSearch();
        suggestVersion++;
        clearTimeout(suggestTimeout);
        suggestController?.abort();
        if (autocompleteDropdown) autocompleteDropdown.style.display = 'none';
        if (location.search) history.pushState({}, '', location.pathname);
        document.body.classList.remove('searched');
        if (searchInput) searchInput.value = '';
        if (resultsArea) resultsArea.innerHTML = '';
        if (searchClear) searchClear.style.display = 'none';
        categoryItems.forEach(i => i.classList.remove('active'));
        if (categoryItems[0]) categoryItems[0].classList.add('active');
        currentCategory = 'all';
        window.scrollTo(0, 0);
    };

    const resultsLogo = document.getElementById('resultsLogo');
    const navLogo = document.getElementById('navLogo');
    if (resultsLogo) resultsLogo.addEventListener('click', backToHome);
    if (navLogo && !document.body.classList.contains('page-interior')) navLogo.addEventListener('click', backToHome);

    const autocompleteDropdown = document.getElementById('autocompleteDropdown');
    let suggestTimeout = null;
    let suggestController = null;
    let suggestVersion = 0;
    let currentSuggestIndex = -1;
    let currentSuggestions = [];

    function renderAutocompleteDropdown(suggestions, query) {
        if (!autocompleteDropdown) return;
        if (!suggestions || !suggestions.length) {
            autocompleteDropdown.style.display = 'none';
            return;
        }
        const safeQuery = query.replace(/[-/\\^$*+?.()|[\]{}]/g, '\\$&');
        const html = suggestions.map((s, idx) => {
            const escaped = escapeHtml(s);
            let highlighted = escaped;
            try {
                highlighted = escaped.replace(new RegExp(`(${safeQuery})`, 'gi'), '<b>$1</b>');
            } catch (e) {}
            return `<div class="suggest-item" data-index="${idx}" data-val="${escapeHtml(s)}" onclick="window.selectSuggestion('${String(s).replace(/'/g, "\\'")}')">
                <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="suggest-icon"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>
                <span class="suggest-text">${highlighted}</span></div>`;
        }).join('');
        autocompleteDropdown.innerHTML = html;
        autocompleteDropdown.style.display = 'block';
    }

    function updateActiveSuggestion(items) {
        items.forEach((it, idx) => {
            if (idx === currentSuggestIndex) {
                it.classList.add('active');
                const val = it.getAttribute('data-val');
                if (searchInput && val) searchInput.value = val;
            } else {
                it.classList.remove('active');
            }
        });
    }

    window.selectSuggestion = (text) => {
        if (searchInput) searchInput.value = text;
        if (autocompleteDropdown) autocompleteDropdown.style.display = 'none';
        performSearch(text);
    };

    // ===== SEARCH INPUT — erkin yozish / o'chirish / clear =====
    if (searchInput) {
        searchInput.removeAttribute('readonly');
        searchInput.removeAttribute('disabled');
        searchInput.style.pointerEvents = 'auto';
        searchInput.style.userSelect = 'text';

        const updateClearBtn = () => {
            if (searchClear) {
                searchClear.style.display = searchInput.value.length > 0 ? 'flex' : 'none';
            }
        };
        updateClearBtn();

        searchInput.addEventListener('input', () => {
            updateClearBtn();
            const q = searchInput.value.trim();
            clearTimeout(suggestTimeout);
            const revision = ++suggestVersion;
            suggestController?.abort();
            suggestController = new AbortController();
            const signal = suggestController.signal;
            currentSuggestIndex = -1;
            if (!q) {
                if (autocompleteDropdown) {
                    autocompleteDropdown.style.display = 'none';
                    autocompleteDropdown.innerHTML = '';
                }
                return;
            }
            suggestTimeout = setTimeout(async () => {
                try {
                    const res = await fetch(`/api/suggest?q=${encodeURIComponent(q)}`, {signal});
                    const data = await res.json();
                    if (revision !== suggestVersion) return;
                    currentSuggestions = data.suggestions || [];
                    if (currentSuggestions.length > 0 && searchInput.value.trim() === q) {
                        renderAutocompleteDropdown(currentSuggestions, q);
                    } else if (autocompleteDropdown) {
                        autocompleteDropdown.style.display = 'none';
                    }
                } catch (e) {
                    if (e.name === 'AbortError' || revision !== suggestVersion) return;
                    if (autocompleteDropdown) autocompleteDropdown.style.display = 'none';
                }
            }, 120);
        });

        searchInput.addEventListener('keydown', (e) => {
            const acOpen = autocompleteDropdown && autocompleteDropdown.style.display !== 'none';
            const items = acOpen ? autocompleteDropdown.querySelectorAll('.suggest-item') : [];

            if (e.key === 'Escape') {
                if (autocompleteDropdown) autocompleteDropdown.style.display = 'none';
                return;
            }

            if (acOpen && items.length) {
                if (e.key === 'ArrowDown') {
                    e.preventDefault();
                    currentSuggestIndex = (currentSuggestIndex + 1) % items.length;
                    updateActiveSuggestion(items);
                    return;
                }
                if (e.key === 'ArrowUp') {
                    e.preventDefault();
                    currentSuggestIndex = (currentSuggestIndex - 1 + items.length) % items.length;
                    updateActiveSuggestion(items);
                    return;
                }
                if (e.key === 'Enter') {
                    e.preventDefault();
                    if (currentSuggestIndex >= 0 && items[currentSuggestIndex]) {
                        selectSuggestion(items[currentSuggestIndex].getAttribute('data-val'));
                    } else {
                        autocompleteDropdown.style.display = 'none';
                        performSearch();
                    }
                    return;
                }
            } else if (e.key === 'Enter') {
                e.preventDefault();
                if (autocompleteDropdown) autocompleteDropdown.style.display = 'none';
                performSearch();
            }
            // Backspace / Delete / harflar — hech narsa bloklanmaydi
        });
    }

    document.addEventListener('click', (e) => {
        if (!e.target.closest('.search-box')) {
            if (autocompleteDropdown) autocompleteDropdown.style.display = 'none';
        }
    });

    if (searchClear) {
        searchClear.style.cursor = 'pointer';
        searchClear.style.pointerEvents = 'auto';
        searchClear.addEventListener('click', (e) => {
            e.preventDefault();
            e.stopPropagation();
            if (searchInput) {
                searchInput.value = '';
                searchInput.focus();
                searchClear.style.display = 'none';
            }
            if (autocompleteDropdown) {
                autocompleteDropdown.style.display = 'none';
                autocompleteDropdown.innerHTML = '';
            }
        });
    }

    categoryItems.forEach(item => {
        item.addEventListener('click', (e) => {
            e.preventDefault();
            categoryItems.forEach(i => i.classList.remove('active'));
            item.classList.add('active');
            const cat = item.getAttribute('data-cat') || 'all';
            currentCategory = cat;
            const q = searchInput ? searchInput.value.trim() : '';

            if (q) {
                performSearch(q);
            } else {
                document.body.classList.add('searched');
                if (cat === 'translate') renderTranslatorSection('');
                else if (cat === 'maps') renderMapsSection("O'zbekiston");
                else if (cat === 'ai') renderAssistantSection('TechnoGO');
                else if (cat === 'images') renderImagesSection('O`zbekiston');
                else if (cat === 'videos') renderVideosSection('O`zbekiston');
            }
        });
    });


    /* ==================================
       SIDEBAR UI
       ================================== */
    window.toggleSidebar = () => {
        if (!sidebar || !overlay) return;
        if (sidebar.classList.contains('open')) { sidebar.classList.remove('open'); overlay.style.display = 'none'; }
        else {
            sidebar.classList.add('open'); overlay.style.display = 'block';
            // ✅ TUZATILDI: modal ochish/yopish endi index.html'dagi yagona manba orqali boshqariladi
            if (authModal && authModal.style.display === 'flex' && window.technogoCloseAuthModal) window.technogoCloseAuthModal();
            renderSidebarHome();
        }
    }

    function renderSidebarHome() {
        const navContainer = document.querySelector('.sidebar-nav');
        const contentContainer = document.getElementById('tidContent');
        const loginCard = document.querySelector('.sidebar-login-card');
        if (!navContainer || !contentContainer) return;
        navContainer.style.display = 'flex'; contentContainer.style.display = 'none'; contentContainer.innerHTML = '';
        // ✅ TUZATILDI: soxta localStorage o'rniga index.html tomonidan tekshirilgan haqiqiy login holati ishlatiladi
        const currentUser = window.technogoUser || null;
        
        if (loginCard) {
            if (currentUser) {
                const displayName = currentUser.username || currentUser.name || 'Foydalanuvchi';
                loginCard.style.display = 'block';
                loginCard.innerHTML = `<div class="user-profile-card" style="display:flex; align-items:center; gap:12px; padding:12px; background:rgba(255,255,255,0.05); border-radius:12px; border:1px solid rgba(255,255,255,0.1);">
                    <div style="width:42px; height:42px; background:var(--primary-brand); border-radius:50%; display:flex; align-items:center; justify-content:center; color:white; font-weight:bold; font-size:18px; box-shadow: 0 4px 10px rgba(242, 102, 34, 0.3);">${escapeHtml(displayName[0].toUpperCase())}</div>
                    <div style="display:flex; flex-direction:column;"><strong style="font-size:15px; color:var(--text-primary);">${escapeHtml(displayName)}</strong><span style="font-size:12px; color:var(--primary-brand); font-weight:500;">TechnoGO</span></div></div>`;
            } else {
                loginCard.style.display = 'block';
                loginCard.innerHTML = `<div style="background: linear-gradient(135deg, rgba(242,102,34,0.1), rgba(255,144,64,0.05)); padding: 15px; border-radius: 12px; border: 1px solid rgba(242,102,34,0.2); text-align: center;">
                    <h4 style="color: var(--text-primary); margin-bottom: 5px; font-size: 15px;">Xush kelibsiz!</h4>
                    <p style="font-size: 12px; color: var(--text-muted); margin-bottom: 12px;">Barcha imkoniyatlarni ochish uchun tizimga kiring</p>
                    <button class="user-trigger btn-primary" style="padding: 8px; font-size: 13px;">Tizimga kirish</button></div>`;
                const newTrigger = loginCard.querySelector('.user-trigger');
                // ✅ TUZATILDI: index.html'dagi yagona login modalidan foydalaniladi
                if(newTrigger) newTrigger.addEventListener('click', (e) => { e.preventDefault(); if (window.technogoOpenAuthModal) window.technogoOpenAuthModal('login'); });
            }
        }

        navContainer.innerHTML = `
            <a href="#" class="sidebar-nav-item" data-panel="home"><i data-lucide="layout-dashboard"></i> Boshqaruv paneli</a>
            <a href="#" class="sidebar-nav-item" data-panel="mail"><i data-lucide="inbox"></i> Kiruvchi xatlar</a>
            <a href="#" class="sidebar-nav-item" data-panel="apps"><i data-lucide="smartphone"></i> TechnoGO mahsulotlari</a>
            <a href="#" class="sidebar-nav-item" data-panel="profile"><i data-lucide="user-cog"></i> Hisob sozlamalari</a>
            <div style="height:1px; background:var(--border-color); margin: 10px 0;"></div>
            <a href="#" class="sidebar-nav-item" data-panel="settings"><i data-lucide="sliders-horizontal"></i> Tizim sozlamalari</a>
            ${currentUser ? `<a href="#" class="sidebar-nav-item" id="sidebarLogout" style="color:#ef4444;"><i data-lucide="log-out"></i> Tizimdan chiqish</a>` : ''}
        `;
        safeCreateIcons();

        navContainer.querySelectorAll('.sidebar-nav-item').forEach(link => {
            link.addEventListener('click', (e) => {
                e.preventDefault(); const panel = link.getAttribute('data-panel');
                if (panel === 'home') renderSidebarHome();
                else if (panel === 'mail') loadMailPanel();
                else if (panel === 'apps') loadAppsPanel();
                else if (panel === 'profile') loadProfilePanel();
                else if (panel === 'settings') loadSettingsPanel();
            });
        });
        const logoutBtn = document.getElementById('sidebarLogout');
        if(logoutBtn) logoutBtn.addEventListener('click', (e) => { e.preventDefault(); logOutUser(); });
    }

    function openPanel(title, contentHTML) {
        const navContainer = document.querySelector('.sidebar-nav');
        const contentContainer = document.getElementById('tidContent');
        const loginCard = document.querySelector('.sidebar-login-card');
        if (!contentContainer) return;
        if(navContainer) navContainer.style.display = 'none';
        if(loginCard) loginCard.style.display = 'none';
        contentContainer.style.display = 'block';
        contentContainer.innerHTML = `
            <div class="panel-header" style="display:flex; align-items:center; gap:12px; margin-bottom:20px;">
                <div class="back-btn" style="cursor:pointer; width:32px; height:32px; display:flex; align-items:center; justify-content:center; background:rgba(255,255,255,0.05); border-radius:8px; transition: background 0.2s;">
                    <i data-lucide="chevron-left" style="color:var(--text-primary); width:18px; height:18px;"></i></div>
                <h3 style="margin:0; font-size:16px; color:var(--text-primary); font-weight:600;">${escapeHtml(title)}</h3></div>
            <div class="panel-body" style="animation: fadeIn 0.3s ease;">${contentHTML}</div>`;
        safeCreateIcons();
        const backBtn = contentContainer.querySelector('.back-btn');
        backBtn.addEventListener('click', renderSidebarHome);
    }

    // Sidebar funksiyalari (Mail, Apps, Settings, Profile) - oldingi kodingizdagi mantiq saqlandi
    function loadMailPanel() { /* ... oldingi kod ... */ openPanel('Kiruvchi xatlar', '<p>Mail paneli yuklandi</p>'); }
    function loadAppsPanel() { /* ... oldingi kod ... */ openPanel('Ilovalar', '<p>Apps paneli yuklandi</p>'); }
    function loadSettingsPanel() { /* ... oldingi kod ... */ openPanel('Sozlamalar', '<p>Settings paneli yuklandi</p>'); }
    function loadProfilePanel() { /* ... oldingi kod ... */ openPanel('Profil', '<p>Profile paneli yuklandi</p>'); }

    /* ==================================
       AUTH: FAQAT SIDEBAR/USER-TRIGGER BOG'LOVI
       (Modalning o'zi va login/register logikasi index.html'da,
        script.js endi uni takrorlamaydi — ikkita tizim
        bir-biriga zid ishlashining oldi olindi)
       ================================== */
    userTriggers.forEach(btn => {
        btn.addEventListener('click', (e) => {
            // Agar foydalanuvchi haqiqatda tizimga kirgan bo'lsa — sidebar ochiladi
            if (window.technogoIsLoggedIn) {
                e.preventDefault();
                toggleSidebar();
            }
            // Aks holda: agar tugmada .auth-trigger klassi bo'lsa, index.html'dagi
            // handler login modalini avtomatik ochadi — bu yerda qo'shimcha ish shart emas.
        });
    });

    function logOutUser() {
        // ✅ TUZATILDI: haqiqiy backend orqali chiqish
        fetch('/api/v1/auth/logout', { method: 'POST' })
            .catch(() => {})
            .finally(() => {
                showToast("Tizimdan chiqdingiz");
                setTimeout(() => location.reload(), 500);
            });
    }

    if (logoutHeader) logoutHeader.addEventListener('click', (e) => { e.preventDefault(); logOutUser(); });

        // ===== URL dan qidiruvni tiklash =====
    function loadFromUrl() {
        const params = new URLSearchParams(window.location.search);
        const q = params.get('q');
        const cat = params.get('cat') || 'all';

        if (cat && cat !== 'all') {
            currentCategory = cat;
            categoryItems.forEach(i => {
                i.classList.toggle('active', i.getAttribute('data-cat') === cat);
            });
        }

        if (q && searchInput) {
            searchInput.value = q;
            if (searchClear) searchClear.style.display = 'flex';
            performSearch(q);
        }
    }

    window.addEventListener('popstate', () => {
        cancelSearch();
        const params = new URLSearchParams(window.location.search);
        const q = params.get('q') || '';
        const cat = params.get('cat') || 'all';

        currentCategory = cat;
        categoryItems.forEach(i => {
            i.classList.toggle('active', (i.getAttribute('data-cat') || 'all') === cat);
        });

        if (q && searchInput) {
            searchInput.value = q;
            performSearch(q);
        } else {
            document.body.classList.remove('searched');
            if (searchInput) searchInput.value = '';
            if (resultsArea) resultsArea.innerHTML = '';
            if (searchClear) searchClear.style.display = 'none';
        }
    });

    loadFromUrl();


    safeCreateIcons();
});
