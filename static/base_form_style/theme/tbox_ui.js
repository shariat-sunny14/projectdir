/* =====================================================================
   TBOX header: colour theme, display size, date chip, user menu
   - The choice is saved for each user in this browser (localStorage).
     Signing out clears localStorage, so a copy is also kept in IndexedDB
     and put back on the next login.
   - The user menu is the old sign-out panel (#logout/confirmation):
     same links, same scripts. It now opens as a drop-down card.
   ===================================================================== */
(function () {
    'use strict';
    var KEY = window.TB_UI_KEY || 'tb-ui:';
    var THEMES = ['teal', 'sand', 'midnight'];
    var SIZES = ['sm', '', 'lg', 'xl'];
    var root = document.documentElement;

    /* ---------------- saved choice ---------------- */
    function readLocal() {
        try { var v = JSON.parse(localStorage.getItem(KEY) || 'null'); return v && typeof v === 'object' ? v : null; }
        catch (e) { return null; }
    }
    function withDb(cb) {
        try {
            if (!window.indexedDB) return;
            var req = indexedDB.open('tbox-ui', 1);
            req.onupgradeneeded = function () { req.result.createObjectStore('prefs'); };
            req.onsuccess = function () { try { cb(req.result); } catch (e) { } };
        } catch (e) { }
    }
    function save(v) {
        try { localStorage.setItem(KEY, JSON.stringify(v)); } catch (e) { }
        withDb(function (db) { db.transaction('prefs', 'readwrite').objectStore('prefs').put(v, KEY); });
    }

    var state = readLocal() || {};

    function apply() {
        var theme = THEMES.indexOf(state.theme) > -1 ? state.theme : 'teal';
        var size = SIZES.indexOf(state.size) > -1 ? state.size : '';
        if (theme === 'teal') root.removeAttribute('data-tb-theme'); else root.setAttribute('data-tb-theme', theme);
        if (!size) root.removeAttribute('data-tb-size'); else root.setAttribute('data-tb-size', size);
        each('[data-tb-theme-set]', function (b) { mark(b, b.getAttribute('data-tb-theme-set') === theme); });
        each('[data-tb-size-set]', function (b) { mark(b, b.getAttribute('data-tb-size-set') === size); });
        fitContent();
    }

    /* ---------------- space under the header ----------------
       The header is fixed and its height depends on the screen width
       (and on the display size). Start the page 8px below it.            */
    var GAP = 8;
    function fitContent() {
        var hd = document.querySelector('.header');
        var bb = document.querySelector('.block_body');
        if (!hd || !bb) return;
        var bottom = Math.round(hd.getBoundingClientRect().bottom);
        var pos = getComputedStyle(hd).position;
        if (pos !== 'fixed' && pos !== 'sticky') {
            root.style.removeProperty('--tb-content-top');
            root.style.removeProperty('--tb-head-bottom');
            return;
        }
        root.style.setProperty('--tb-head-bottom', bottom + 'px');
        var cs = getComputedStyle(bb);
        var zoom = parseFloat(cs.zoom) || 1;
        var cur = parseFloat(cs.marginTop) || 0;
        var top = bb.getBoundingClientRect().top + (window.pageYOffset || 0);
        var next = Math.max(0, cur + (bottom + GAP - top) / zoom);
        if (Math.abs(next - cur) > 0.5) root.style.setProperty('--tb-content-top', Math.round(next) + 'px');
    }
    function mark(el, on) { el.classList.toggle('is-on', on); el.setAttribute('aria-checked', on ? 'true' : 'false'); }
    function each(sel, fn) { Array.prototype.forEach.call(document.querySelectorAll(sel), fn); }

    function setTheme(t) { state.theme = t; save(state); apply(); }
    function setSize(s) { state.size = s; save(state); apply(); }

    apply();
    if (!readLocal()) {   /* signed in again after a sign-out: bring the choice back */
        withDb(function (db) {
            var q = db.transaction('prefs').objectStore('prefs').get(KEY);
            q.onsuccess = function () {
                if (q.result && typeof q.result === 'object') {
                    state = q.result;
                    try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { }
                    apply();
                }
            };
        });
    }

    function ready(fn) { if (document.readyState !== 'loading') fn(); else document.addEventListener('DOMContentLoaded', fn); }

    ready(function () {
        apply();
        window.addEventListener('load', fitContent);
        window.addEventListener('resize', fitContent);
        if (window.ResizeObserver) {
            var hd = document.querySelector('.header');
            if (hd) new ResizeObserver(function () { fitContent(); }).observe(hd);
        }

        /* ---------------- date chip ---------------- */
        var dateEl = document.getElementById('tbHeaderDate');
        function paintDate() {
            if (!dateEl) return;
            var d = new Date();
            var days = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
            var months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
            dateEl.textContent = days[d.getDay()] + ', ' + d.getDate() + ' ' + months[d.getMonth()] + ' ' + d.getFullYear();
        }
        paintDate();
        setInterval(paintDate, 60000);

        /* "(Software Admin)" -> "Software Admin" in the user chip */
        each('.title_user_name .designation', function (el) {
            var t = (el.textContent || '').trim();
            var m = t.match(/^\((.*)\)$/);
            if (m) el.textContent = m[1];
        });

        /* ---------------- pop-up placement ---------------- */
        function placeUnder(panel, anchor) {
            if (!panel || !anchor) return;
            var r = anchor.getBoundingClientRect();
            panel.style.top = Math.round(r.bottom + 10) + 'px';
            panel.style.right = Math.max(10, Math.round(window.innerWidth - r.right)) + 'px';
        }

        /* ---------------- theme picker ---------------- */
        var themeBtn = document.getElementById('tbThemeBtn');
        var themePop = document.getElementById('tbThemePop');
        function closeTheme() {
            if (!themePop) return;
            themePop.classList.remove('is-open');
            if (themeBtn) themeBtn.setAttribute('aria-expanded', 'false');
        }
        function openTheme() {
            closeUser();
            placeUnder(themePop, themeBtn);
            themePop.classList.add('is-open');
            themeBtn.setAttribute('aria-expanded', 'true');
        }
        if (themeBtn && themePop) {
            themeBtn.addEventListener('click', function (e) {
                e.stopPropagation();
                if (themePop.classList.contains('is-open')) closeTheme(); else openTheme();
            });
        }
        document.addEventListener('click', function (e) {
            var t = e.target.closest ? e.target.closest('[data-tb-theme-set],[data-tb-size-set]') : null;
            if (!t) return;
            e.preventDefault();
            if (t.hasAttribute('data-tb-theme-set')) {
                setTheme(t.getAttribute('data-tb-theme-set'));
                if (themePop && themePop.contains(t)) setTimeout(closeTheme, 160);
            } else {
                setSize(t.getAttribute('data-tb-size-set'));
            }
        });

        /* ---------------- user menu ---------------- */
        var menu = document.getElementById('logout/confirmation');
        var chip = document.querySelector('.title_user_name');
        var avatar = document.querySelector('a.modern-avatar-wrapper');
        function isUserOpen() { return menu && (menu.classList.contains('tb-open') || location.hash === '#logout/confirmation'); }
        function closeUser() {
            if (!menu) return;
            menu.classList.remove('tb-open');
            if (chip) chip.classList.remove('is-open');
            if (location.hash === '#logout/confirmation' && window.history && history.replaceState) {
                history.replaceState(null, '', location.pathname + location.search);
            }
        }
        function openUser() {
            if (!menu) return;
            closeTheme();
            placeUnder(menu.querySelector('.modalcontent'), chip && chip.offsetParent ? chip : avatar);
            menu.classList.add('tb-open');
            if (chip) chip.classList.add('is-open');
        }
        function toggleUser(e) {
            if (e) { e.preventDefault(); e.stopPropagation(); }
            if (isUserOpen()) closeUser(); else openUser();
        }
        if (menu) {
            if (avatar) avatar.addEventListener('click', toggleUser);
            if (chip) chip.addEventListener('click', function (e) {
                if (e.target.closest && e.target.closest('.previewDetails')) return;   /* Total Due keeps its own click */
                toggleUser(e);
            });
            /* click on the empty page around the card closes it */
            menu.addEventListener('click', function (e) { if (e.target === menu) closeUser(); });
            /* a link in the menu (User Info, Password, ...) opens its own window: close the card first */
            Array.prototype.forEach.call(menu.querySelectorAll('ul a'), function (a) {
                a.addEventListener('click', function () { closeUser(); });
            });
            var x = menu.querySelector('.modalclose');
            if (x) x.addEventListener('click', function (e) { e.preventDefault(); closeUser(); });
            if (location.hash === '#logout/confirmation') { placeUnder(menu.querySelector('.modalcontent'), chip && chip.offsetParent ? chip : avatar); }
        }

        document.addEventListener('click', function (e) {
            if (themePop && themePop.classList.contains('is-open') && !themePop.contains(e.target)) closeTheme();
        });
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') { closeTheme(); if (isUserOpen()) closeUser(); }
        });
        window.addEventListener('resize', function () {
            if (themePop && themePop.classList.contains('is-open')) placeUnder(themePop, themeBtn);
            if (isUserOpen()) placeUnder(menu.querySelector('.modalcontent'), chip && chip.offsetParent ? chip : avatar);
        });

        /* ---------------- org monogram: "M/S. RONI ENTERPRISE" -> "RE" ---------------- */
        (function () {
            var brand = document.querySelector('.modern-brand');
            var org = document.querySelector('.modern-org-name');
            if (!brand || !org) return;
            var name = (org.textContent || '').replace(/^\s*(m\s*\/\s*s\.?|messrs\.?)\s*/i, '').trim();
            var words = name.split(/[\s.&,_-]+/).filter(function (w) { return /^[A-Za-z0-9ঀ-৿]/.test(w); });
            var ini = words.slice(0, 2).map(function (w) { return w.charAt(0); }).join('').toUpperCase();
            if (ini) { brand.setAttribute('data-initials', ini); brand.classList.add('tb-has-initials'); }
            org.setAttribute('title', (org.textContent || '').trim());
        })();

        /* ---------------- notice ticker and Total Due share one slot ----------------
           One at a time: Total Due (only when there is something due) for a few
           seconds, then the notice scrolls once, then Total Due again ...
           The Total Due chip is the same element (its click is delegated on
           document, so it keeps working after the move).                          */
        (function () {
            var slot = document.getElementById('scrollNotification');
            var due = document.querySelector('.software-balance');
            if (!slot || !due) return;
            var text = slot.querySelector('.scroll-notifications');
            var amtEl = document.getElementById('service_due_amt');
            var amount = parseFloat(amtEl ? amtEl.value : '0') || 0;
            var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
            var DUE_MS = 8000, NOTICE_MS = reduce ? 15000 : 90000;   /* NOTICE_MS = safety net only */
            var timer = null;

            slot.appendChild(due);
            slot.classList.add('tb-slot');

            function showNotice() {
                clearTimeout(timer);
                slot.classList.remove('is-due');
                slot.classList.add('is-notice');
                if (text) { text.style.animation = 'none'; void text.offsetWidth; text.style.animation = ''; }
                if (amount > 0) timer = setTimeout(showDue, NOTICE_MS);
            }
            function showDue() {
                clearTimeout(timer);
                slot.classList.remove('is-notice');
                slot.classList.add('is-due');
                timer = setTimeout(showNotice, DUE_MS);
            }
            if (text) text.addEventListener('animationend', function () { if (amount > 0) showDue(); else showNotice(); });
            if (amount > 0) showDue(); else showNotice();
        })();

        /* ---------------- AI / voice / command / bell / theme in one tray ----------------
           Same elements (ids, onclick and listeners move with them), just grouped
           so the spacing between them is even.                                    */
        (function () {
            var side = document.querySelector('.modern-right-side');
            if (!side || side.querySelector('.tb-tools')) return;
            var items = ['.modern-action-btn.ai-assistant', '.modern-action-btn.voice-assistant',
                         '.modern-action-btn.command-infoBtn', '.modern-bell-wrapper', '#tbThemeBtn']
                .map(function (s) { return side.querySelector(s); })
                .filter(function (el) { return el; });
            if (items.length < 2) return;
            var tray = document.createElement('div');
            tray.className = 'tb-tools';
            tray.setAttribute('role', 'toolbar');
            tray.setAttribute('aria-label', 'Tools');
            side.insertBefore(tray, items[0]);
            items.forEach(function (el) { tray.appendChild(el); });
        })();
    });
})();
