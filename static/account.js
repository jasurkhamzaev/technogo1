document.addEventListener('DOMContentLoaded', async () => {
    const $ = id => document.getElementById(id);
    const icons = () => { if (window.lucide) lucide.createIcons(); };
    const escape = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
    const icon = name => `<i data-lucide="${escape(name)}" aria-hidden="true"></i>`;
    const section = location.pathname.split('/')[2] || 'overview';
    let state;
    let avatarColor = 'blue';
    let toastTimer;
    function toast(message, error = false) {
        $('accountToast').textContent = message;
        $('accountToast').hidden = false;
        $('accountToast').classList.toggle('error', error);
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => { $('accountToast').hidden = true; }, 5000);
    }
    async function api(path = '', body, method = 'GET') {
        const response = await fetch('/api/v1/account' + path, {method, headers: {'Content-Type':'application/json'}, body: body === undefined ? undefined : JSON.stringify(body)});
        if (response.status === 401) { location.replace('/login?next=' + encodeURIComponent(location.pathname)); throw new Error('Avval hisobingizga kiring.'); }
        const data = await response.json();
        if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Ma’lumotlarni tekshiring va qayta urinib ko‘ring.');
        return data;
    }
    const date = timestamp => {
        if (!timestamp) return 'Ma’lumot yo‘q';
        const parts = new Intl.DateTimeFormat('en-US', {timeZone:'Asia/Tashkent',day:'numeric',month:'numeric',year:'numeric'}).formatToParts(new Date(timestamp * 1000));
        const part = type => parts.find(item => item.type === type).value;
        const months = ['yanvar','fevral','mart','aprel','may','iyun','iyul','avgust','sentabr','oktabr','noyabr','dekabr'];
        return `${part('day')}-${months[Number(part('month')) - 1]}, ${part('year')}`;
    };
    const avatar = (size = '') => `<span class="user-avatar ${size} ${escape(state.profile.avatar_color)}">${escape((state.profile.display_name || state.profile.username)[0].toUpperCase())}</span>`;
    const pageTitle = (title, subtitle) => `<div class="account-page-title"><h1>${title}</h1><p>${subtitle}</p></div>`;
    const serviceTile = service => `<a class="service-tile" href="${escape(service.url)}">${icon(service.icon)}<strong>${escape(service.name)}</strong><span>Ochish</span></a>`;
    function overview() {
        const user = state.profile;
        const services = state.catalog.filter(service => state.services.includes(service.id));
        return `<section class="account-banner"><div class="workspace-intro"><span class="eyebrow">SIZNING BOSHQARUV MAYDONINGIZ</span><h1>Xush kelibsiz, <span>${escape(user.display_name)}!</span></h1><p>Xizmatlar, shaxsiy tanlovlar va himoya — sizga mos bir makonda.</p><div class="workspace-actions"><a class="account-button" href="/account/profile">${icon('user-pen')}Profilni tahrirlash</a><a class="workspace-web-link" href="/">Qidiruvga o‘tish</a></div></div><div class="workspace-identity">${avatar('large')}<span>@${escape(user.username)}</span><span class="workspace-location">${escape(state.preferences.region)}</span></div></section>
            <div class="account-section-heading"><h2>Hisob xaritasi</h2><span class="section-note">Kerakli bo‘limga bir qadam</span></div>
            <div class="account-route-grid"><a href="/account/security" class="account-route route-orange">${icon('shield-check')}<div><strong>Kirish va himoya</strong><span>Parolingizni boshqaring</span></div>${icon('chevron-right')}</a><a href="/account/sessions" class="account-route route-cyan">${icon('monitor-smartphone')}<div><strong>Qurilmalaringiz</strong><span>${state.sessions.length} ta faol sessiya</span></div>${icon('chevron-right')}</a><a href="/account/privacy" class="account-route route-purple">${icon('sliders-horizontal')}<div><strong>Shaxsiy tanlovlar</strong><span>Ma’lumot va maxfiylik</span></div>${icon('chevron-right')}</a></div>
            <div class="account-section-heading"><h2>Mening xizmatlarim</h2><a href="/account/services">Xizmatlarni boshqarish</a></div><div class="service-tiles">${services.map(serviceTile).join('')}</div>
            <div class="overview-grid"><section class="identity-card"><h2>Hisob ma’lumotlari</h2><div class="profile-summary">${avatar()}<div><h3>${escape(user.display_name)}</h3><p>${escape(user.email)}</p></div></div><dl class="account-facts"><div><dt>Hisob raqami</dt><dd>${escape(user.user_id)}</dd></div><div><dt>Hisob yaratilgan</dt><dd>${date(user.created_at)}</dd></div><div><dt>Foydalanuvchi nomi</dt><dd>@${escape(user.username)}</dd></div></dl></section>
            <section class="identity-card"><h2>Hisobingiz nazorat ostida</h2><div class="account-number">${state.sessions.length}</div><p class="card-muted">ta faol sessiya. Hisobingiz ochiq bo‘lgan qurilmalarni ko‘rib chiqing.</p><a class="card-link" href="/account/sessions">${icon('monitor-smartphone')}Sessiyalarni ko‘rish</a><a class="card-link" href="/account/security">${icon('shield-check')}Parol va xavfsizlik</a><a class="card-link" href="/account/privacy">${icon('lock-keyhole')}Ma’lumotlarni boshqarish</a></section></div>`;
    }
    function profile() {
        const user = state.profile;
        return pageTitle('Shaxsiy ma’lumotlar', 'TechnoGO profilingizni o‘zingizga moslang.') + `<section class="identity-card"><div class="profile-summary">${avatar('large')}<div><h2>${escape(user.display_name)}</h2><p class="card-muted">Hisob belgisi uchun rang tanlang.</p></div></div><div class="avatar-options" aria-label="Profil belgisi rangi">${['blue','orange','purple','cyan'].map(color => `<button type="button" data-color="${color}" aria-label="${color}" aria-pressed="${color === user.avatar_color}"></button>`).join('')}</div><form class="account-form" id="profileForm"><label>Ko‘rinadigan ism<input name="display_name" required maxlength="80" value="${escape(user.display_name)}" autocomplete="name"></label><label>Email<input type="email" value="${escape(user.email)}" disabled><small>Email hisob identifikatori sifatida ishlatiladi.</small></label><label>O‘zingiz haqingizda<textarea name="bio" maxlength="240">${escape(user.bio)}</textarea></label><button class="account-button primary" type="submit">O‘zgarishlarni saqlash</button></form></section>`;
    }
    function services() {
        return pageTitle('Xizmatlar va ruxsatlar', 'O‘zingizga kerakli xizmatlarni ulang. Tanlovingiz hisobingizda saqlanadi.') + `<div class="service-catalog">${state.catalog.map(service => `<article class="catalog-card ${service.available ? '' : 'unavailable'}">${icon(service.icon)}<h2>${escape(service.name)}</h2><p>${escape(service.description)}</p>${service.available ? (service.id === 'search' ? `<a class="account-button" href="/">Asosiy xizmatni ochish</a>` : `<button class="account-button ${state.services.includes(service.id) ? '' : 'primary'}" data-toggle-service="${service.id}">${state.services.includes(service.id) ? 'Hisobdan uzish' : 'Xizmatni qo‘shish'}</button>`) : '<span class="service-unavailable">Hozircha mavjud emas</span>'}</article>`).join('')}</div>`;
    }
    function security() {
        return pageTitle('Xavfsizlik', 'Hisobingizni kuchli parol bilan himoya qiling.') + `<section class="identity-card"><h2>Parolni o‘zgartirish</h2><form class="account-form" id="passwordForm"><label>Joriy parol<input type="password" name="current_password" required autocomplete="current-password"></label><label>Yangi parol<input type="password" name="new_password" required minlength="6" maxlength="100" autocomplete="new-password"><small>Kamida 6 ta belgi, harf va raqam. Parol o‘zgarganda boshqa sessiyalar yopiladi.</small></label><label>Yangi parolni takrorlang<input type="password" name="confirm_password" required autocomplete="new-password"></label><button class="account-button primary">Parolni yangilash</button></form></section><section class="identity-card" style="margin-top:18px"><h2>Qo‘shimcha himoya</h2><p class="card-muted">Ikki bosqichli tasdiqlash va email orqali tiklash hozircha ulanmagan. Hisobingiz uchun boshqa xizmatlarda ishlatilmagan parol tanlang.</p><a class="account-button" href="/account/sessions">Faol sessiyalarni ko‘rish</a></section>`;
    }
    function toggle(name, title, description, checked) {
        return `<label class="setting-row"><div><strong>${title}</strong><p>${description}</p></div><input type="checkbox" name="${name}" ${checked ? 'checked' : ''} aria-label="${title}"></label>`;
    }
    function preferences(kind) {
        const prefs = state.preferences;
        if (kind === 'language') return pageTitle('Til va mintaqa', 'TechnoGO uchun qulay til va mintaqani tanlang.') + `<section class="identity-card"><form id="preferencesForm" class="account-form"><label>Interfeys tili<select name="language">${[['uz','O‘zbekcha'],['qr','Qaraqalpaqsha'],['ru','Русский'],['en','English']].map(([key,name]) => `<option value="${key}" ${prefs.language === key ? 'selected' : ''}>${name}</option>`).join('')}</select></label><label>Mintaqa<input name="region" required maxlength="80" value="${escape(prefs.region)}"></label><button class="account-button primary">Saqlash</button></form></section>`;
        if (kind === 'privacy') return pageTitle('Maxfiylik', 'Shaxsiy ma’lumotlaringiz va tanlovlaringizni boshqaring.') + `<section class="identity-card"><form id="preferencesForm">${toggle('personalization','Shaxsiylashtirish tanlovi','Kelajakdagi xizmatlar uchun shaxsiylashtirish afzalligingizni saqlang. Hozirgi qidiruv reytingi bundan foydalanmaydi.', prefs.privacy.personalization)}<button class="account-button primary" style="margin-top:22px">Saqlash</button></form></section><section class="identity-card" style="margin-top:18px"><h2>Hisob ma’lumotlari</h2><p class="card-muted">Profil, xizmatlar va sozlamalaringizni JSON formatida yuklab oling. Faylga parol yoki sessiya kalitlari kiritilmaydi.</p><a class="account-button" href="/api/v1/account/export" download>${icon('download')}Ma’lumotlarni yuklab olish</a></section>`;
        return pageTitle('Bildirishnomalar', 'Xabarnomalar bo‘yicha tanlovlaringizni saqlang.') + `<section class="identity-card"><p class="card-muted">Hozircha xabarnoma yuborish xizmati ulanmagan. Quyidagi afzalliklar hisobingizda saqlanadi.</p><form id="preferencesForm">${toggle('security','Hisob va xavfsizlik','Hisob xavfsizligi haqidagi xabarlar.',prefs.notifications.security)}${toggle('updates','Xizmat yangiliklari','Yangi imkoniyatlar haqida ma’lumot.',prefs.notifications.updates)}${toggle('tips','Maslahatlar','Xizmatlardan foydalanish tavsiyalari.',prefs.notifications.tips)}<button class="account-button primary" style="margin-top:22px">Saqlash</button></form></section>`;
    }
    function sessions() {
        return pageTitle('Faol sessiyalar', 'Hisobingizga kirilgan haqiqiy sessiyalar. Keraksiz ulanishni yoping.') + `<section class="identity-card">${state.sessions.map(session => `<div class="session-row">${icon(/mobile|android|iphone/i.test(session.agent) ? 'smartphone' : 'monitor')}<div><strong>${session.current ? 'Joriy qurilma' : 'Boshqa qurilma'}</strong><p>${escape(session.agent || 'Qurilma ma’lumoti mavjud emas')}<br>${escape(session.ip || '')} · ${date(session.created_at)}</p></div>${session.current ? '<span class="current-device">Shu qurilma</span>' : `<button class="account-button danger" data-revoke-session="${session.id}">Sessiyani yopish</button>`}</div>`).join('')}</section>`;
    }
    function storage() { return pageTitle('Saqlash', 'TechnoDrive holati.') + `<section class="identity-card empty-service">${icon('cloud')}<h2>Saqlash xizmati hali ulanmagan</h2><p>TechnoDrive ishga tushgach, fayllaringiz va saqlash hajmi shu yerda ko‘rinadi. Hozir hisobingizga fayllar yuklanmaydi.</p><a class="account-button" href="/account/services">Mavjud xizmatlarni ko‘rish</a></section>`; }
    function render() {
        const views = {overview, profile, services, security, privacy:()=>preferences('privacy'), notifications:()=>preferences('notifications'), language:()=>preferences('language'), sessions, storage};
        $('accountMain').innerHTML = (views[section] || overview)();
        document.querySelectorAll('[data-user-name]').forEach(el => el.textContent = state.profile.display_name);
        document.querySelectorAll('[data-user-initial]').forEach(el => { el.textContent = state.profile.display_name[0].toUpperCase(); el.className = `user-avatar small ${state.profile.avatar_color}`; });
        document.querySelectorAll('[data-section], [data-mobile-section]').forEach(el => { const active = (el.dataset.section || el.dataset.mobileSection) === section; el.classList.toggle('active',active); if (active) el.setAttribute('aria-current','page'); });
        icons();
    }
    $('accountMain').addEventListener('click', async event => {
        const colorButton = event.target.closest('[data-color]');
        if (colorButton) { avatarColor = colorButton.dataset.color; document.querySelectorAll('[data-color]').forEach(button => button.setAttribute('aria-pressed',String(button === colorButton))); $('accountMain').querySelector('.user-avatar').className = 'user-avatar large ' + avatarColor; return; }
        const serviceButton = event.target.closest('[data-toggle-service]');
        const sessionButton = event.target.closest('[data-revoke-session]');
        if (!serviceButton && !sessionButton) return;
        const button = serviceButton || sessionButton;
        button.disabled = true;
        try {
            if (serviceButton) {
                const id = serviceButton.dataset.toggleService;
                const services = state.services.includes(id) ? state.services.filter(value => value !== id) : [...state.services,id];
                const result = await api('/services',{services},'PUT'); state.services = result.services;
                toast('Xizmatlar yangilandi.');
            } else { await api('/sessions/' + sessionButton.dataset.revokeSession,undefined,'DELETE'); state.sessions = state.sessions.filter(s => s.id !== sessionButton.dataset.revokeSession); toast('Sessiya yopildi.'); }
            render();
        } catch (error) { toast(error.message,true); button.disabled = false; }
    });
    $('accountMain').addEventListener('submit', async event => {
        event.preventDefault(); const form = event.target; const button = form.querySelector('button[type="submit"], button:not([type])');
        if (button) button.disabled = true;
        try {
            if (form.id === 'profileForm') {
                const result = await api('/profile',{display_name:form.display_name.value,bio:form.bio.value,avatar_color:avatarColor},'PATCH'); state.profile = result.profile; render();
            } else if (form.id === 'passwordForm') {
                if (form.new_password.value !== form.confirm_password.value) throw new Error('Yangi parollar bir xil emas.');
                const response = await fetch('/api/v1/auth/security',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({current_password:form.current_password.value,new_password:form.new_password.value})});
                const result = await response.json(); if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Parolni tekshiring.'); form.reset();
            } else if (form.id === 'preferencesForm') {
                const prefs = structuredClone(state.preferences);
                if (section === 'language') { prefs.language = form.language.value; prefs.region = form.region.value; }
                if (section === 'privacy') prefs.privacy.personalization = form.personalization.checked;
                if (section === 'notifications') ['security','updates','tips'].forEach(key => { prefs.notifications[key] = form.elements.namedItem(key).checked; });
                const result = await api('/preferences',prefs,'PUT'); state.preferences = result.preferences;
                localStorage.setItem('technogo_lang',prefs.language);
            }
            toast('O‘zgarishlar saqlandi.');
        } catch (error) { toast(error.message,true); }
        finally { if (button) button.disabled = false; }
    });
    async function logout(switching) {
        try {
            const response = await fetch('/api/v1/auth/logout',{method:'POST'});
            if (!response.ok) throw new Error('Tizimdan chiqib bo‘lmadi. Qayta urinib ko‘ring.');
            location.assign(switching ? '/login?next=/account' : '/');
        } catch (error) { toast(error.message,true); }
    }
    document.querySelectorAll('[data-logout]').forEach(button => button.addEventListener('click',()=>logout(false)));
    document.querySelectorAll('[data-switch-account]').forEach(button => button.addEventListener('click',()=>logout(true)));
    function setMenu(open) {
        $('accountSidebar').classList.toggle('open',open);
        $('accountMenu').setAttribute('aria-expanded',String(open));
        $('accountBackdrop').hidden = !open;
        document.body.classList.toggle('drawer-open',open);
        if (open) $('closeAccountMenu').focus();
        else $('accountMenu').focus();
    }
    $('accountMenu').addEventListener('click',()=>setMenu(!$('accountSidebar').classList.contains('open')));
    $('closeAccountMenu').addEventListener('click',()=>setMenu(false));
    $('accountBackdrop').addEventListener('click',()=>setMenu(false));
    const settings = [
        {path:'/account/profile',name:'Shaxsiy ma’lumotlar',description:'Ism, email va profil rangi',icon:'user-round',keywords:'ism email profil rang name pochta'},
        {path:'/account/security',name:'Kirish va himoya',description:'Parolni o‘zgartirish',icon:'shield-check',keywords:'parol xavfsizlik password kirish himoya'},
        {path:'/account/sessions',name:'Faol qurilmalar',description:'Sessiyalar va ulanishlarni boshqarish',icon:'monitor-smartphone',keywords:'qurilma sessiya telefon kompyuter chiqish'},
        {path:'/account/services',name:'Xizmatlar',description:'Xizmat qo‘shish yoki uzish',icon:'layout-grid',keywords:'xizmat ilova ulash ruxsat xarita tarjimon'},
        {path:'/account/privacy',name:'Maxfiylik va ma’lumotlar',description:'Tanlovlar va ma’lumotlarni yuklab olish',icon:'lock-keyhole',keywords:'maxfiylik malumot yuklab olish export'},
        {path:'/account/notifications',name:'Bildirishnomalar',description:'Xabarlar bo‘yicha tanlovlar',icon:'bell',keywords:'bildirishnoma xabar yangilik notification'},
        {path:'/account/language',name:'Til va mintaqa',description:'Interfeys tili va mintaqa',icon:'globe-2',keywords:'til mintaqa language uzbek english rus'},
        {path:'/account/storage',name:'Saqlash',description:'TechnoDrive holati',icon:'cloud',keywords:'saqlash drive xotira fayl'}
    ];
    const normalize = value => value.toLowerCase().replace(/[‘’ʻ'`]/g,'').trim();
    function closeFinder() { $('settingsResults').hidden = true; $('accountSettingsSearch').setAttribute('aria-expanded','false'); }
    function findSettings() {
        const words = normalize($('accountSettingsSearch').value).split(/\s+/).filter(Boolean);
        const matches = settings.filter(item => words.every(word => normalize(`${item.name} ${item.description} ${item.keywords}`).includes(word)));
        $('settingsResults').innerHTML = '<div class="finder-caption">HISOB SOZLAMALARI</div>' + (matches.length ? matches.slice(0,6).map(item => `<a href="${item.path}">${icon(item.icon)}<span><strong>${item.name}</strong><small>${item.description}</small></span>${icon('chevron-right')}</a>`).join('') : '<p class="finder-empty">Mos bo‘lim topilmadi. “Parol”, “profil” yoki “qurilma” deb izlab ko‘ring.</p>');
        $('settingsResults').hidden = false;
        $('accountSettingsSearch').setAttribute('aria-expanded','true');
        icons();
    }
    $('accountSettingsSearch').addEventListener('input',findSettings);
    $('accountSettingsSearch').addEventListener('focus',findSettings);
    $('accountSettingsSearch').addEventListener('keydown',event=>{ if (event.key === 'ArrowDown') { event.preventDefault(); $('settingsResults').querySelector('a')?.focus(); } });
    $('settingsSearchForm').addEventListener('submit',event=>{ event.preventDefault(); findSettings(); const match = $('settingsResults').querySelector('a'); if (match) location.assign(match.getAttribute('href')); });
    $('settingsResults').addEventListener('keydown',event=>{
        const links = [...$('settingsResults').querySelectorAll('a')];
        const index = links.indexOf(document.activeElement);
        if (event.key === 'ArrowDown') { event.preventDefault(); links[(index+1)%links.length]?.focus(); }
        if (event.key === 'ArrowUp') { event.preventDefault(); if (index <= 0) $('accountSettingsSearch').focus(); else links[index-1].focus(); }
    });
    document.addEventListener('click',event=>{ if (!event.target.closest('.account-finder')) closeFinder(); });
    document.querySelector('.account-finder').addEventListener('focusout',()=>setTimeout(()=>{ if (!document.activeElement.closest('.account-finder')) closeFinder(); },0));
    window.matchMedia('(min-width:801px)').addEventListener('change',event=>{ if (event.matches) { $('accountSidebar').classList.remove('open'); $('accountBackdrop').hidden = true; document.body.classList.remove('drawer-open'); $('accountMenu').setAttribute('aria-expanded','false'); } });
    document.addEventListener('keydown',event=>{
        if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); $('accountSettingsSearch').focus(); }
        if (event.key === 'Escape') { if ($('accountSidebar').classList.contains('open')) setMenu(false); closeFinder(); }
        if (event.key === 'Tab' && $('accountSidebar').classList.contains('open')) {
            const focusable = [...$('accountSidebar').querySelectorAll('a,button')];
            if (event.shiftKey && document.activeElement === focusable[0]) { event.preventDefault(); focusable.at(-1).focus(); }
            if (!event.shiftKey && document.activeElement === focusable.at(-1)) { event.preventDefault(); focusable[0].focus(); }
        }
    });
    try { state = await api(); avatarColor = state.profile.avatar_color; render(); }
    catch (error) { $('accountMain').innerHTML = `<section class="identity-card"><h1>Hisobni yuklab bo‘lmadi</h1><p class="card-muted">${escape(error.message)}</p><button class="account-button" id="retryAccount">Qayta urinish</button></section>`; $('retryAccount').addEventListener('click',()=>location.reload()); }
    icons();
});
