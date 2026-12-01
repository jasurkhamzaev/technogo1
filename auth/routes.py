# auth/routes.py

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
import time

from .auth_service import (
    register_user,
    login_user,
    logout_user,
    get_current_user,
    update_password,
    get_user_profile,
    get_user_services,
)
from .auth_models import RegisterRequest, LoginRequest, SecurityUpdate
from .auth_security import get_session

router = APIRouter(tags=["TechnoGO ID Routes"])

# ======================================================
# 🌟 GLOBAL CONSTANTS & ASSETS
# ======================================================

BRAND_COLOR = "#ff6b00" # TechnoGO Orange
# Google Dark Mode ranglari
BG_COLOR = "#202124"
SURFACE_COLOR = "#303134"
TEXT_MAIN = "#e8eaed"
TEXT_MUTED = "#9aa0a6"

ICONS = {
    "search": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line></svg>',
    "mic": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"></path><path d="M19 10v2a7 7 0 0 1-14 0v-2"></path><line x1="12" y1="19" x2="12" y2="23"></line><line x1="8" y1="23" x2="16" y2="23"></line></svg>',
    "camera": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"></path><circle cx="12" cy="13" r="4"></circle></svg>',
    "user": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path><circle cx="12" cy="7" r="4"></circle></svg>',
    "grid": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7"></rect><rect x="14" y="3" width="7" height="7"></rect><rect x="14" y="14" width="7" height="7"></rect><rect x="3" y="14" width="7" height="7"></rect></svg>',
    "logout": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"></path><polyline points="16 17 21 12 16 7"></polyline><line x1="21" y1="12" x2="9" y2="12"></line></svg>',
    "home": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"></path><polyline points="9 22 9 12 15 12 15 22"></polyline></svg>',
    "shield": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"></path></svg>',
    "chevron": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"></polyline></svg>',
    "plus": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line></svg>'
}

# ======================================================
# 🧩 LAYOUT COMPONENTS
# ======================================================

def get_header(user_name: str = "Mehmon", user_email: str = "", is_logged_in: bool = False) -> str:
    """
    Google uslubidagi Header (O'ng tomonda: Pocta, Kartinki, Grid, Avatar)
    """
    avatar_letter = user_name[0].upper() if user_name else "G"
    
    if is_logged_in:
        profile_section = f"""
        <div class="profile-dropdown-container">
            <button class="profile-chip" onclick="toggleDropdown(event)">
                <div class="chip-avatar">{avatar_letter}</div>
            </button>
            
            <div class="dropdown-menu" id="userDropdown">
                <div class="dropdown-header">
                    <div class="dd-avatar">{avatar_letter}</div>
                    <div class="dd-info">
                        <div class="dd-name">{user_name}</div>
                        <div class="dd-email">{user_email}</div>
                    </div>
                </div>
                <div class="dropdown-divider"></div>
                <a href="/api/v1/auth/profile" class="dropdown-item">
                    <div class="dd-icon">{ICONS['user']}</div>
                    <span>Mening profilim</span>
                </a>
                <a href="/api/v1/auth/security" class="dropdown-item">
                    <div class="dd-icon">{ICONS['shield']}</div>
                    <span>Xavfsizlik</span>
                </a>
                <div class="dropdown-divider"></div>
                <a href="/api/v1/auth/logout" class="dropdown-item logout-item">
                    <div class="dd-icon">{ICONS['logout']}</div>
                    <span>Tizimdan chiqish</span>
                </a>
            </div>
        </div>
        """
    else:
        profile_section = f'<a href="/api/v1/auth/login" class="btn-login-header">Kirish</a>'

    return f"""
    <header class="top-nav">
        <div class="nav-left">
            <!-- Chap tomon bo'sh yoki logo bo'lishi mumkin, Google'da bo'sh -->
        </div>
        <div class="nav-right">
            <a href="#" class="nav-link">Pochta</a>
            <a href="#" class="nav-link">Rasmlar</a>
            <button class="icon-btn grid-btn" title="Ilovalar">{ICONS['grid']}</button>
            {profile_section}
        </div>
    </header>
    
    <script>
        function toggleDropdown(e) {{
            e.stopPropagation();
            document.getElementById('userDropdown').classList.toggle('show');
        }}
        window.onclick = function(event) {{
            if (!event.target.closest('.profile-dropdown-container')) {{
                const dd = document.getElementById('userDropdown');
                if(dd) dd.classList.remove('show');
            }}
        }}
    </script>
    """

def get_base_layout(title: str, body_content: str, user_name: str = "Mehmon", user_email: str = "", is_logged_in: bool = False) -> str:
    """
    Asosiy shablon (Home, Login, Register uchun)
    Google Chrome New Tab uslubida
    """
    return f"""
    <!DOCTYPE html>
    <html lang="uz">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>{title} | TechnoGO</title>
        <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
        <style>
            :root {{
                --primary: {BRAND_COLOR};
                --bg-color: {BG_COLOR};
                --surface: {SURFACE_COLOR};
                --text-main: {TEXT_MAIN};
                --text-muted: {TEXT_MUTED};
                --border: #5f6368;
            }}
            * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: 'Inter', sans-serif; }}
            body {{ background-color: var(--bg-color); color: var(--text-main); min-height: 100vh; display: flex; flex-direction: column; }}
            
            /* Header Styles */
            .top-nav {{ display: flex; justify-content: space-between; align-items: center; padding: 15px 30px; }}
            .nav-right {{ display: flex; align-items: center; gap: 15px; }}
            .nav-link {{ color: var(--text-main); text-decoration: none; font-size: 13px; opacity: 0.8; transition: 0.2s; }}
            .nav-link:hover {{ opacity: 1; text-decoration: underline; }}
            
            .icon-btn {{ background: transparent; border: none; color: var(--text-main); padding: 8px; border-radius: 50%; cursor: pointer; transition: 0.2s; display: flex; opacity: 0.8; }}
            .icon-btn:hover {{ background: rgba(255,255,255,0.1); opacity: 1; }}
            .icon-btn svg {{ width: 24px; height: 24px; }}
            
            /* Profile Dropdown */
            .profile-dropdown-container {{ position: relative; }}
            .profile-chip {{ background: transparent; border: none; padding: 0; cursor: pointer; display: flex; }}
            .chip-avatar {{ width: 32px; height: 32px; background: #5f6368; border-radius: 50%; display: flex; align-items: center; justify-content: center; color: white; font-weight: 600; font-size: 14px; transition: 0.2s; }}
            .profile-chip:hover .chip-avatar {{ box-shadow: 0 0 0 2px rgba(255,255,255,0.2); }}
            
            .dropdown-menu {{ 
                display: none; position: absolute; right: 0; top: 45px; 
                width: 300px; background: var(--surface); 
                border: 1px solid var(--border); border-radius: 12px; 
                box-shadow: 0 4px 20px rgba(0,0,0,0.5); 
                z-index: 1000; overflow: hidden;
                animation: fadeIn 0.2s ease-out;
            }}
            .dropdown-menu.show {{ display: block; }}
            @keyframes fadeIn {{ from {{ opacity: 0; transform: translateY(-10px); }} to {{ opacity: 1; transform: translateY(0); }} }}
            
            .dropdown-header {{ padding: 20px; display: flex; gap: 15px; align-items: center; border-bottom: 1px solid var(--border); }}
            .dd-avatar {{ width: 48px; height: 48px; background: var(--primary); border-radius: 50%; display: flex; align-items: center; justify-content: center; color: white; font-size: 20px; font-weight: bold; }}
            .dd-info {{ display: flex; flex-direction: column; }}
            .dd-name {{ font-weight: 600; font-size: 15px; color: white; }}
            .dd-email {{ font-size: 13px; color: var(--text-muted); margin-top: 2px; }}
            
            .dropdown-divider {{ height: 1px; background: var(--border); margin: 0; }}
            .dropdown-item {{ display: flex; align-items: center; gap: 15px; padding: 12px 20px; color: var(--text-main); text-decoration: none; font-size: 14px; transition: 0.2s; }}
            .dropdown-item:hover {{ background: rgba(255,255,255,0.05); }}
            .dd-icon {{ width: 20px; height: 20px; display: flex; align-items: center; justify-content: center; color: var(--text-muted); }}
            .dd-icon svg {{ width: 18px; height: 18px; }}
            .logout-item {{ color: #ef4444; }}
            .logout-item .dd-icon {{ color: #ef4444; }}

            .btn-login-header {{ background: var(--primary); color: white; padding: 8px 20px; border-radius: 4px; text-decoration: none; font-size: 13px; font-weight: 600; transition: 0.2s; }}
            .btn-login-header:hover {{ opacity: 0.9; }}

            /* Main Content Centering */
            .main-container {{ flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 20px; width: 100%; max-width: 800px; margin: 0 auto; margin-top: -50px; }}
            
            /* Home Specifics (Google Style) */
            .hero-logo {{ font-size: 80px; font-weight: 400; margin-bottom: 30px; color: white; letter-spacing: -2px; font-family: 'Product Sans', Arial, sans-serif; }}
            .hero-logo span {{ color: var(--primary); }}
            
            .search-box {{ width: 100%; max-width: 584px; position: relative; margin-bottom: 30px; }}
            .search-input {{ width: 100%; background: var(--surface); border: 1px solid transparent; border-radius: 24px; padding: 15px 50px 15px 25px; color: white; font-size: 16px; outline: none; box-shadow: 0 1px 6px rgba(0,0,0,0.3); transition: 0.2s; }}
            .search-input:hover, .search-input:focus {{ background: #3c4043; box-shadow: 0 1px 6px rgba(0,0,0,0.5); border-color: var(--border); }}
            
            .search-icons {{ position: absolute; right: 15px; top: 50%; transform: translateY(-50%); display: flex; gap: 15px; align-items: center; }}
            .search-icon-btn {{ background: transparent; border: none; color: var(--text-muted); cursor: pointer; padding: 5px; border-radius: 50%; display: flex; transition: 0.2s; }}
            .search-icon-btn:hover {{ color: var(--text-main); background: rgba(255,255,255,0.1); }}
            .search-icon-btn svg {{ width: 20px; height: 20px; }}
            
            .ai-mode-btn {{ background: var(--surface); border: 1px solid var(--border); color: var(--text-main); padding: 8px 16px; border-radius: 18px; font-size: 13px; cursor: pointer; display: flex; align-items: center; gap: 8px; transition: 0.2s; }}
            .ai-mode-btn:hover {{ background: #3c4043; border-color: var(--text-muted); }}
            
            /* Shortcuts (Tezkor havolalar) */
            .shortcuts {{ display: flex; gap: 20px; justify-content: center; flex-wrap: wrap; margin-top: 20px; }}
            .shortcut-item {{ display: flex; flex-direction: column; align-items: center; gap: 10px; width: 100px; cursor: pointer; group; }}
            .shortcut-icon {{ width: 48px; height: 48px; background: var(--surface); border-radius: 50%; display: flex; align-items: center; justify-content: center; color: var(--text-main); transition: 0.2s; border: 1px solid transparent; }}
            .shortcut-item:hover .shortcut-icon {{ background: #3c4043; border-color: var(--border); }}
            .shortcut-icon svg {{ width: 24px; height: 24px; }}
            .shortcut-text {{ font-size: 12px; color: var(--text-main); text-align: center; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; width: 100%; }}
            
            /* Auth Card Styles */
            .auth-card {{ background: var(--surface); padding: 40px; border-radius: 12px; width: 100%; max-width: 400px; box-shadow: 0 4px 20px rgba(0,0,0,0.3); text-align: center; }}
            .auth-title {{ font-size: 24px; margin-bottom: 10px; color: white; }}
            .auth-subtitle {{ color: var(--text-muted); margin-bottom: 30px; font-size: 14px; }}
            
            .form-group {{ margin-bottom: 20px; text-align: left; }}
            .form-label {{ display: block; margin-bottom: 8px; font-size: 13px; color: var(--text-muted); }}
            .form-input {{ width: 100%; background: var(--bg-color); border: 1px solid var(--border); border-radius: 6px; padding: 12px; color: white; font-size: 15px; outline: none; transition: 0.2s; }}
            .form-input:focus {{ border-color: var(--primary); }}
            
            .btn-primary {{ width: 100%; background: var(--primary); color: white; border: none; padding: 12px; border-radius: 6px; font-size: 15px; font-weight: 600; cursor: pointer; transition: 0.2s; margin-top: 10px; }}
            .btn-primary:hover {{ opacity: 0.9; }}
            
            .msg {{ margin-top: 15px; padding: 10px; border-radius: 6px; font-size: 13px; display: none; }}
            .msg.error {{ display: block; background: rgba(239, 68, 68, 0.1); color: #ef4444; }}
            .msg.success {{ display: block; background: rgba(16, 185, 129, 0.1); color: #10b981; }}
            
            .footer-links {{ margin-top: 20px; font-size: 13px; color: var(--text-muted); }}
            .footer-links a {{ color: var(--primary); text-decoration: none; }}
        </style>
    </head>
    <body>
        {get_header(user_name, user_email, is_logged_in)}
        
        <div class="main-container">
            {body_content}
        </div>
        
        <script>
            function showMsg(msg, isError = false) {{
                const el = document.getElementById('message');
                if(!el) return;
                el.innerText = msg; 
                el.className = 'msg ' + (isError ? 'error' : 'success');
            }}
        </script>
    </body>
    </html>
    """

def get_dashboard_layout(user_data: dict, body_content: str, active_tab: str) -> str:
    """
    Dashboard Layout (Profile, Security, Service)
    Google Account uslubida
    """
    tabs = [
        ("home", "Bosh sahifa", ICONS['home'], "/"),
        ("profile", "Shaxsiy ma'lumotlar", ICONS['user'], "/api/v1/auth/profile"),
        ("security", "Xavfsizlik", ICONS['shield'], "/api/v1/auth/security"),
        ("service", "Ilovalar", ICONS['grid'], "/api/v1/auth/service"),
    ]

    nav_html = ""
    for key, name, icon, link in tabs:
        is_active = key == active_tab
        bg_style = "background: rgba(255, 107, 0, 0.15);" if is_active else ""
        text_style = f"color: {BRAND_COLOR};" if is_active else "color: var(--text-main);"
        
        nav_html += f'''
        <a href="{link}" class="side-link" style="{bg_style}">
            <div class="side-icon" style="{text_style}">{icon}</div>
            <span style="{text_style}">{name}</span>
        </a>
        '''

    return f"""
    <!DOCTYPE html>
    <html lang="uz">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>TechnoGO Akkaunt</title>
        <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
        <style>
            :root {{
                --primary: {BRAND_COLOR};
                --bg-body: {BG_COLOR};
                --bg-sidebar: {BG_COLOR};
                --bg-card: {SURFACE_COLOR};
                --text-main: {TEXT_MAIN};
                --text-muted: {TEXT_MUTED};
                --border: #3c4043;
                --hover: #3c4043;
            }}
            * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: 'Inter', sans-serif; }}
            body {{ background-color: var(--bg-body); color: var(--text-main); display: flex; min-height: 100vh; }}
            
            /* Sidebar */
            .sidebar {{ width: 280px; padding: 20px 10px; display: flex; flex-direction: column; gap: 5px; overflow-y: auto; }}
            .side-header {{ padding: 10px 20px 20px; display: flex; align-items: center; gap: 10px; }}
            .logo-icon-sm {{ width: 28px; height: 28px; background: var(--primary); border-radius: 6px; display: flex; align-items: center; justify-content: center; color: white; font-weight: bold; }}
            
            .side-link {{ display: flex; align-items: center; gap: 15px; padding: 12px 20px; border-radius: 0 20px 20px 0; text-decoration: none; transition: 0.2s; font-size: 14px; font-weight: 500; color: var(--text-main); }}
            .side-link:hover {{ background: var(--hover); }}
            .side-icon {{ width: 20px; height: 20px; display: flex; align-items: center; justify-content: center; }}
            .side-icon svg {{ width: 20px; height: 20px; stroke: currentColor; }}
            
            /* Main Content */
            .main-area {{ flex: 1; padding: 20px 40px; overflow-y: auto; }}
            
            /* Top Bar inside Dashboard */
            .dash-header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 30px; }}
            .dash-title {{ font-size: 28px; font-weight: 400; color: var(--text-main); display: flex; align-items: center; gap: 10px; }}
            .dash-title svg {{ width: 28px; height: 28px; color: var(--text-muted); }}
            
            .user-actions {{ display: flex; align-items: center; gap: 15px; }}
            
            /* Re-using header styles for dashboard top bar consistency */
            .nav-link {{ color: var(--text-main); text-decoration: none; font-size: 13px; opacity: 0.8; }}
            .nav-link:hover {{ opacity: 1; text-decoration: underline; }}
            .icon-btn {{ background: transparent; border: none; color: var(--text-main); padding: 8px; border-radius: 50%; cursor: pointer; transition: 0.2s; display: flex; opacity: 0.8; }}
            .icon-btn:hover {{ background: rgba(255,255,255,0.1); opacity: 1; }}
            .icon-btn svg {{ width: 24px; height: 24px; }}
            
            .profile-dropdown-container {{ position: relative; }}
            .profile-chip {{ background: transparent; border: none; padding: 0; cursor: pointer; display: flex; }}
            .chip-avatar {{ width: 32px; height: 32px; background: #5f6368; border-radius: 50%; display: flex; align-items: center; justify-content: center; color: white; font-weight: 600; font-size: 14px; transition: 0.2s; }}
            .profile-chip:hover .chip-avatar {{ box-shadow: 0 0 0 2px rgba(255,255,255,0.2); }}
            
            .dropdown-menu {{ 
                display: none; position: absolute; right: 0; top: 45px; 
                width: 300px; background: var(--bg-card); 
                border: 1px solid var(--border); border-radius: 12px; 
                box-shadow: 0 4px 20px rgba(0,0,0,0.5); 
                z-index: 1000; overflow: hidden;
            }}
            .dropdown-menu.show {{ display: block; }}
            .dropdown-header {{ padding: 20px; display: flex; gap: 15px; align-items: center; border-bottom: 1px solid var(--border); }}
            .dd-avatar {{ width: 48px; height: 48px; background: var(--primary); border-radius: 50%; display: flex; align-items: center; justify-content: center; color: white; font-size: 20px; font-weight: bold; }}
            .dd-info {{ display: flex; flex-direction: column; }}
            .dd-name {{ font-weight: 600; font-size: 15px; color: white; }}
            .dd-email {{ font-size: 13px; color: var(--text-muted); margin-top: 2px; }}
            .dropdown-divider {{ height: 1px; background: var(--border); margin: 0; }}
            .dropdown-item {{ display: flex; align-items: center; gap: 15px; padding: 12px 20px; color: var(--text-main); text-decoration: none; font-size: 14px; transition: 0.2s; }}
            .dropdown-item:hover {{ background: rgba(255,255,255,0.05); }}
            .dd-icon {{ width: 20px; height: 20px; display: flex; align-items: center; justify-content: center; color: var(--text-muted); }}
            .dd-icon svg {{ width: 18px; height: 18px; }}
            .logout-item {{ color: #ef4444; }}
            .logout-item .dd-icon {{ color: #ef4444; }}

            /* Cards */
            .card {{ background: var(--bg-card); border: 1px solid var(--border); border-radius: 12px; padding: 25px; margin-bottom: 20px; }}
            .card-header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; }}
            .card-title {{ font-size: 18px; font-weight: 500; }}
            
            /* Profile Specifics */
            .profile-hero {{ display: flex; flex-direction: column; align-items: center; text-align: center; padding: 40px 0; }}
            .profile-avatar-xl {{ width: 96px; height: 96px; background: var(--primary); border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 40px; color: white; margin-bottom: 20px; position: relative; }}
            .camera-badge {{ position: absolute; bottom: 0; right: 0; background: var(--bg-card); border: 1px solid var(--border); border-radius: 50%; width: 28px; height: 28px; display: flex; align-items: center; justify-content: center; cursor: pointer; }}
            .camera-badge svg {{ width: 16px; height: 16px; fill: var(--text-main); }}
            
            .profile-name {{ font-size: 28px; font-weight: 400; margin-bottom: 5px; }}
            .profile-email {{ color: var(--text-muted); font-size: 15px; margin-bottom: 25px; }}
            
            .search-dash {{ width: 100%; max-width: 500px; position: relative; margin-bottom: 20px; }}
            .search-dash input {{ width: 100%; background: var(--bg-body); border: 1px solid transparent; border-radius: 24px; padding: 12px 20px 12px 45px; color: white; outline: none; }}
            .search-dash input:focus {{ background: var(--hover); }}
            .search-dash svg {{ position: absolute; left: 15px; top: 50%; transform: translateY(-50%); width: 18px; height: 18px; color: var(--text-muted); }}
            
            .quick-actions {{ display: flex; gap: 10px; justify-content: center; flex-wrap: wrap; }}
            .action-chip {{ background: transparent; border: 1px solid var(--border); color: var(--text-main); padding: 8px 16px; border-radius: 18px; font-size: 13px; cursor: pointer; transition: 0.2s; text-decoration: none; }}
            .action-chip:hover {{ background: var(--hover); border-color: var(--text-muted); }}
            
            /* Forms */
            .form-row {{ margin-bottom: 20px; }}
            .form-label {{ display: block; margin-bottom: 8px; color: var(--text-muted); font-size: 13px; }}
            .form-input {{ width: 100%; background: var(--bg-body); border: 1px solid var(--border); border-radius: 6px; padding: 12px; color: white; outline: none; }}
            .form-input:focus {{ border-color: var(--primary); }}
            .btn-save {{ background: var(--primary); color: white; border: none; padding: 10px 24px; border-radius: 6px; font-weight: 500; cursor: pointer; }}
            .btn-save:hover {{ opacity: 0.9; }}
            
            .info-list {{ list-style: none; }}
            .info-item {{ display: flex; justify-content: space-between; padding: 15px 0; border-bottom: 1px solid var(--border); }}
            .info-item:last-child {{ border-bottom: none; }}
            .info-key {{ color: var(--text-muted); }}
            .info-val {{ color: var(--text-main); font-weight: 500; }}
            
            .msg {{ margin-top: 15px; padding: 10px; border-radius: 6px; font-size: 13px; display: none; text-align: center; }}
            .msg.success {{ display: block; background: rgba(16, 185, 129, 0.1); color: #10b981; }}
            .msg.error {{ display: block; background: rgba(239, 68, 68, 0.1); color: #ef4444; }}

        </style>
    </head>
    <body>
        <!-- Sidebar -->
        <aside class="sidebar">
            <div class="side-header">
                <div class="logo-icon-sm">T</div>
                <span style="font-weight: 600; font-size: 18px;">TechnoGO</span>
            </div>
            {nav_html}
            <div style="flex:1"></div>
            <a href="/api/v1/auth/logout" class="side-link" style="color: #ef4444;">
                <div class="side-icon">{ICONS['logout']}</div>
                <span>Chiqish</span>
            </a>
        </aside>

        <!-- Main Content -->
        <main class="main-area">
            <div class="dash-header">
                <div class="dash-title">
                    {ICONS['user']}
                    <span>TechnoGO Akkaunt</span>
                </div>
                <div class="user-actions">
                    <a href="#" class="nav-link">Pochta</a>
                    <a href="#" class="nav-link">Rasmlar</a>
                    <button class="icon-btn">{ICONS['grid']}</button>
                    
                    <div class="profile-dropdown-container">
                        <button class="profile-chip" onclick="toggleDropdown(event)">
                            <div class="chip-avatar">{user_data['username'][0].upper()}</div>
                        </button>
                        
                        <div class="dropdown-menu" id="userDropdown">
                            <div class="dropdown-header">
                                <div class="dd-avatar">{user_data['username'][0].upper()}</div>
                                <div class="dd-info">
                                    <div class="dd-name">{user_data['username']}</div>
                                    <div class="dd-email">{user_data['email']}</div>
                                </div>
                            </div>
                            <div class="dropdown-divider"></div>
                            <a href="/api/v1/auth/profile" class="dropdown-item">
                                <div class="dd-icon">{ICONS['user']}</div>
                                <span>Mening profilim</span>
                            </a>
                            <a href="/api/v1/auth/security" class="dropdown-item">
                                <div class="dd-icon">{ICONS['shield']}</div>
                                <span>Xavfsizlik</span>
                            </a>
                            <div class="dropdown-divider"></div>
                            <a href="/api/v1/auth/logout" class="dropdown-item logout-item">
                                <div class="dd-icon">{ICONS['logout']}</div>
                                <span>Tizimdan chiqish</span>
                            </a>
                        </div>
                    </div>
                </div>
            </div>

            {body_content}
        </main>
        
        <script>
            function toggleDropdown(e) {{
                e.stopPropagation();
                document.getElementById('userDropdown').classList.toggle('show');
            }}
            window.onclick = function(event) {{
                if (!event.target.closest('.profile-dropdown-container')) {{
                    const dd = document.getElementById('userDropdown');
                    if(dd) dd.classList.remove('show');
                }}
            }}
            
            function showMsg(msg, isError = false) {{
                const el = document.getElementById('message');
                if(!el) return;
                el.innerText = msg; 
                el.className = 'msg ' + (isError ? 'error' : 'success');
            }}
        </script>
    </body>
    </html>
    """


# ======================================================
# 🚀 ROUTES
# ======================================================

# 1. ASOSIY SAHIFA (HOME) - Google Chrome New Tab uslubida
@router.get("/", response_class=HTMLResponse)
async def home_page(request: Request):
    return RedirectResponse(url="/account", status_code=303)


# 2. LOGIN
@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return RedirectResponse(url="/login", status_code=303)


# 3. REGISTER
@router.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    return RedirectResponse(url="/register", status_code=303)


# 4. PROFILE (DASHBOARD)
@router.get("/profile", response_class=HTMLResponse)
async def profile_page(request: Request):
    return RedirectResponse(url="/account/profile", status_code=303)


# 5. SECURITY
@router.get("/security", response_class=HTMLResponse)
async def security_page(request: Request):
    return RedirectResponse(url="/account/security", status_code=303)


# 6. SERVICE
@router.get("/service", response_class=HTMLResponse)
async def service_page(request: Request):
    return RedirectResponse(url="/account/services", status_code=303)


# ======================================================
# API ENDPOINTS
# ======================================================

@router.post("/register")
async def register_api(data: RegisterRequest):
    return await register_user(data)

@router.post("/login")
async def login_api(data: LoginRequest, response: Response, request: Request):
    return await login_user(data, response, request)

@router.post("/logout")
@router.get("/logout")
async def logout(request: Request, response: Response):
    redirect = RedirectResponse(url="/", status_code=303)
    await logout_user(request, redirect)
    return redirect

@router.post("/security")
async def update_security_api(data: SecurityUpdate, request: Request):
    return await update_password(data, request)
