document.addEventListener('DOMContentLoaded', () => {
    const next = location.pathname === '/developers' ? '/developers' : '/account';
    window.technogoIsLoggedIn = false;
    window.technogoUser = null;
    window.technogoOpenAuthModal = (action = 'login') => {
        location.assign((action === 'register' ? '/register' : '/login') + '?next=' + encodeURIComponent(next));
    };
    window.technogoCloseAuthModal = () => {};
    const requestedAuth = new URLSearchParams(location.search).get('auth');
    if (location.pathname === '/developers' && ['login','register'].includes(requestedAuth)) {
        window.technogoOpenAuthModal(requestedAuth);
        return;
    }
    document.querySelectorAll('.auth-trigger').forEach(button => button.addEventListener('click', event => {
        event.preventDefault();
        window.technogoOpenAuthModal(button.dataset.action || 'login');
    }));
    fetch('/api/v1/auth/me').then(async response => {
        if (!response.ok) return;
        const data = await response.json();
        window.technogoIsLoggedIn = true;
        window.technogoUser = data.user;
        const container = document.getElementById('navAuthContainer');
        if (!container) return;
        const link = document.createElement('a');
        link.href = '/account'; link.className = 'nav-account-link';
        link.setAttribute('aria-label','TechnoGO hisobim');
        const initial = document.createElement('span');
        initial.textContent = (data.user.display_name || data.user.username || 'T')[0].toUpperCase();
        const name = document.createElement('span'); name.textContent = 'Hisobim';
        link.append(initial,name); container.replaceChildren(link);
    }).catch(() => {});
});
