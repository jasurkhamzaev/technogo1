document.addEventListener('DOMContentLoaded', () => {
    const $ = id => document.getElementById(id);
    const icons = () => { if (window.lucide) lucide.createIcons(); };
    const form = $('identityForm');
    const registering = location.pathname === '/register';
    const requestedNext = new URLSearchParams(location.search).get('next') || '/account';
    const allowedNext = ['/developers', '/account', '/account/overview', '/account/profile', '/account/services', '/account/security', '/account/privacy', '/account/notifications', '/account/sessions', '/account/language', '/account/storage'];
    const destination = allowedNext.includes(requestedNext) ? requestedNext : '/account';
    const nextQuery = `?next=${encodeURIComponent(destination)}`;
    $('loginTab').href = '/login' + nextQuery;
    $('registerTab').href = '/register' + nextQuery;
    $(registering ? 'registerTab' : 'loginTab').classList.add('active');
    $('usernameField').hidden = !registering;
    form.username.required = registering;
    form.username.disabled = !registering;
    $('termsField').hidden = !registering;
    form.terms.required = registering;
    form.terms.disabled = !registering;
    $('passwordMeter').hidden = !registering;
    $('signupSteps').hidden = !registering;
    form.password.autocomplete = registering ? 'new-password' : 'current-password';
    form.password.minLength = registering ? 6 : 0;
    $('authHeading').textContent = registering ? 'TechnoGO hisobingizni yarating' : 'Yana ko‘rishganimizdan xursandmiz!';
    $('authDescription').textContent = registering ? 'Hisobingizni yarating, so‘ng o‘zingizga kerakli xizmatlarni tanlang.' : 'Davom etish uchun hisobingizga kiring.';
    $('authSubmit').textContent = registering ? 'Hisob yaratish' : 'Tizimga kirish';
    $('authSwitch').replaceChildren(document.createTextNode(registering ? 'Hisobingiz bormi? ' : 'Hisobingiz yo‘qmi? '));
    const other = document.createElement('a');
    other.href = (registering ? '/login' : '/register') + nextQuery;
    other.textContent = registering ? 'Tizimga kirish' : 'Hisob yaratish';
    $('authSwitch').append(other);
    $('togglePassword').addEventListener('click', () => {
        const visible = form.password.type === 'password';
        form.password.type = visible ? 'text' : 'password';
        $('togglePassword').setAttribute('aria-label', visible ? 'Parolni yashirish' : 'Parolni ko‘rsatish');
    });
    form.password.addEventListener('input', () => {
        const value = form.password.value;
        const score = Number(value.length >= 6) + Number(/[a-zA-Z]/.test(value) && /\d/.test(value)) + Number(value.length >= 10) + Number(/[^a-zA-Z0-9]/.test(value));
        $('passwordMeter').querySelectorAll('span').forEach((span, i) => span.classList.toggle('filled', i < score));
        $('passwordHint').textContent = score >= 3 ? 'Yaxshi parol. Uni boshqalarga bermang.' : 'Kamida 6 ta belgi, harf va raqam ishlating.';
    });
    function message(text, error = false) {
        $('authFeedback').hidden = false;
        $('authFeedback').classList.toggle('error', error);
        $('authFeedback').textContent = text;
    }
    async function request(path, body, method = 'POST') {
        const response = await fetch(path, { method, headers: {'Content-Type': 'application/json'}, body: body ? JSON.stringify(body) : undefined });
        const data = await response.json();
        if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Ma’lumotlarni tekshiring va qayta urinib ko‘ring.');
        return data;
    }
    let accountCreated = false;
    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (!form.reportValidity()) return;
        $('authSubmit').disabled = true;
        $('authSubmit').textContent = 'Tekshirilmoqda…';
        $('authFeedback').hidden = true;
        try {
            const credentials = { email: form.email.value.trim(), password: form.password.value };
            if (registering && !accountCreated) {
                await request('/api/v1/auth/register', { ...credentials, username: form.username.value.trim() });
                accountCreated = true;
            }
            await request('/api/v1/auth/login', credentials);
            form.password.value = '';
            if (!registering) { location.assign(destination); return; }
            form.hidden = true;
            $('authTabs').hidden = true;
            $('authSwitch').hidden = true;
            $('authHeading').textContent = 'Xizmatlaringizni tanlang';
            $('authDescription').textContent = 'Kerakli xizmatlarni hozir ulang. Ularni keyin ham o‘zgartirish mumkin.';
            $('signupSteps').children[1].classList.add('active');
            const state = await request('/api/v1/account', null, 'GET');
            const container = $('onboardingCatalog');
            state.catalog.filter(service => service.available).forEach(service => {
                const label = document.createElement('label');
                const checkbox = document.createElement('input');
                checkbox.type = 'checkbox'; checkbox.value = service.id;
                checkbox.checked = state.services.includes(service.id);
                checkbox.disabled = service.id === 'search';
                const icon = document.createElement('i'); icon.dataset.lucide = service.icon;
                label.append(checkbox, icon, document.createTextNode(service.name));
                container.append(label);
            });
            $('readyName').textContent = state.profile.display_name;
            $('onboardingServices').hidden = false;
            icons();
        } catch (error) {
            message((accountCreated ? 'Hisob yaratildi. ' : '') + (error.message || 'Server bilan aloqa yo‘q.'), true);
        } finally {
            $('authSubmit').disabled = false;
            $('authSubmit').textContent = registering ? (accountCreated ? 'Hisobga kirishni davom ettirish' : 'Hisob yaratish') : 'Tizimga kirish';
        }
    });
    $('saveOnboarding').addEventListener('click', async () => {
        $('saveOnboarding').disabled = true;
        try {
            const services = Array.from($('onboardingCatalog').querySelectorAll('input:checked'), input => input.value);
            await request('/api/v1/account/services', {services}, 'PUT');
            $('authFeedback').hidden = true;
            $('onboardingServices').hidden = true;
            $('signupSteps').children[2].classList.add('active');
            $('authHeading').textContent = 'TechnoGO hisobingiz tayyor!';
            $('authDescription').textContent = 'Endi boshqaruv sizning qo‘lingizda.';
            $('onboardingReady').hidden = false;
            $('readyLink').href = destination;
        } catch (error) { message(error.message, true); }
        finally { $('saveOnboarding').disabled = false; }
    });
    icons();
});
