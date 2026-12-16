/*
 * tb_select.js — premium, searchable look for plain <select> boxes on the POS screen.
 *
 * The native <select> stays in the form (hidden visually), so its name, value and
 * every existing jQuery handler keep working: picking an option sets select.value
 * and fires a normal 'change' event. Options added later by ajax, .empty()/.append(),
 * and programmatic $(sel).val(x) are all picked up.
 *
 * Enhanced here: #id_filter_suppliers (always searchable) and every row's
 * select.item_uoms_select (search box appears only when it has many options).
 * Any other page can opt in with <select data-tb-search> (always searchable)
 * or <select data-tb-search="auto">, and an optional data-tb-placeholder="...".
 * Inside a Bootstrap modal the list opens inside the modal, so the modal's
 * focus trap does not steal the search box focus.
 */
(function ($) {
    'use strict';
    if (!$ || window.TbSelect) { return; }

    var TARGETS = [
        { sel: '#id_filter_suppliers', search: true, placeholder: 'সাপ্লায়ার খুঁজুন…', cls: 'tbs--supplier' },
        { sel: 'select.item_uoms_select', search: 'auto', placeholder: 'UOM খুঁজুন…', cls: 'tbs--uom' },
        { sel: 'select[data-tb-search]', search: 'attr', placeholder: 'খুঁজুন…', cls: 'tbs--field' }
    ];
    var AUTO_SEARCH_MIN = 8;
    var open = null;            // the instance whose panel is open

    function esc(s) {
        return String(s).replace(/[&<>"']/g, function (c) {
            return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
        });
    }

    function Inst(select, cfg) {
        this.sel = select;
        this.cfg = cfg;
        var h = select.offsetHeight;
        select.classList.add('tbs-native');
        select.setAttribute('tabindex', '-1');
        select.setAttribute('aria-hidden', 'true');

        var btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'tbs-trigger ' + (cfg.cls || '');
        btn.setAttribute('aria-haspopup', 'listbox');
        btn.setAttribute('aria-expanded', 'false');
        btn.innerHTML = '<span class="tbs-label"></span><span class="tbs-caret" aria-hidden="true"></span>';
        if (h > 24) { btn.style.height = h + 'px'; }
        select.parentNode.insertBefore(btn, select.nextSibling);
        this.btn = btn;
        this.label = btn.querySelector('.tbs-label');

        var self = this;
        btn.addEventListener('click', function () { self.isOpen() ? self.close() : self.open(); });
        btn.addEventListener('keydown', function (e) { self.onTriggerKey(e); });
        select.addEventListener('change', function () { self.btn.classList.remove('is-invalid'); self.refresh(); });
        // required + empty on submit: show it on the visible box
        select.addEventListener('invalid', function () { self.btn.classList.add('is-invalid'); });
        new MutationObserver(function () { self.refresh(); if (self.isOpen()) { self.build(); } })
            .observe(select, { childList: true, subtree: true, attributes: true, characterData: true,
                               attributeFilter: ['disabled', 'selected', 'label'] });
        this.refresh();
    }

    Inst.prototype.isOpen = function () { return open === this; };

    Inst.prototype.refresh = function () {
        var o = this.sel.options[this.sel.selectedIndex];
        var txt = o ? o.text : '';
        this.label.textContent = txt || '—';
        this.btn.title = txt;
        this.btn.disabled = !!this.sel.disabled;
        this.btn.classList.toggle('is-empty', !this.sel.options.length);
        this.btn.classList.toggle('is-placeholder', !o || !o.value || o.disabled);
    };

    Inst.prototype.wantsSearch = function () {
        var s = this.cfg.search;
        if (s === 'attr') { s = this.sel.getAttribute('data-tb-search') === 'auto' ? 'auto' : true; }
        return s === true || (s === 'auto' && this.sel.options.length >= AUTO_SEARCH_MIN);
    };

    Inst.prototype.open = function (seed) {
        if (this.btn.disabled) { return; }
        if (open && open !== this) { open.close(true); }
        open = this;
        var p = document.createElement('div');
        p.className = 'tbs-panel ' + (this.cfg.cls || '');
        p.setAttribute('role', 'listbox');
        var hasSearch = this.wantsSearch();
        p.innerHTML = (hasSearch
            ? '<div class="tbs-search"><span class="tbs-search-ico" aria-hidden="true"></span>' +
              '<input type="text" autocomplete="off" spellcheck="false" placeholder="' + esc(this.sel.getAttribute('data-tb-placeholder') || this.cfg.placeholder || 'Search…') + '"></div>'
            : '') + '<ul class="tbs-list"></ul>';
        (this.sel.closest('.modal') || document.body).appendChild(p);
        this.panel = p;
        this.list = p.querySelector('.tbs-list');
        this.input = p.querySelector('.tbs-search input');
        var self = this;
        p.addEventListener('mousedown', function (e) { if (e.target !== self.input) { e.preventDefault(); } });
        this.list.addEventListener('click', function (e) {
            var li = e.target.closest('.tbs-opt');
            if (li && !li.classList.contains('is-disabled')) { self.pick(+li.getAttribute('data-i')); }
        });
        this.list.addEventListener('mousemove', function (e) {
            var li = e.target.closest('.tbs-opt');
            if (li) { self.setActive(li, false); }
        });
        if (this.input) {
            this.input.value = seed || '';
            this.input.addEventListener('input', function () { self.build(); });
            this.input.addEventListener('keydown', function (e) { self.onPanelKey(e); });
        } else {
            p.tabIndex = -1;
            p.addEventListener('keydown', function (e) { self.onPanelKey(e); });
        }
        this.build();
        this.place();
        this.btn.classList.add('is-open');
        this.btn.setAttribute('aria-expanded', 'true');
        requestAnimationFrame(function () {
            p.classList.add('is-in');
            (self.input || p).focus({ preventScroll: true });
            var a = self.list.querySelector('.is-active');
            if (a) { a.scrollIntoView({ block: 'nearest' }); }
        });
    };

    Inst.prototype.close = function (silent) {
        if (!this.panel) { return; }
        this.panel.remove();
        this.panel = this.list = this.input = null;
        this.btn.classList.remove('is-open');
        this.btn.setAttribute('aria-expanded', 'false');
        if (open === this) { open = null; }
        if (!silent) { this.btn.focus({ preventScroll: true }); }
    };

    Inst.prototype.build = function () {
        if (!this.list) { return; }
        var q = this.input ? this.input.value.trim().toLowerCase() : '';
        var html = '', cur = this.sel.selectedIndex, n = 0;
        for (var i = 0; i < this.sel.options.length; i++) {
            var o = this.sel.options[i], t = o.text, k = t.toLowerCase().indexOf(q);
            if (q && k < 0) { continue; }
            var label = q ? esc(t.slice(0, k)) + '<mark>' + esc(t.slice(k, k + q.length)) + '</mark>' + esc(t.slice(k + q.length)) : esc(t);
            html += '<li class="tbs-opt' + (i === cur ? ' is-selected' : '') + (o.disabled ? ' is-disabled' : '') +
                    '" role="option" data-i="' + i + '"><span class="tbs-opt-txt">' + label + '</span>' +
                    '<span class="tbs-check" aria-hidden="true"></span></li>';
            n++;
        }
        this.list.innerHTML = n ? html : '<li class="tbs-empty">কোনো মিল পাওয়া যায়নি</li>';
        var first = (!q && this.list.querySelector('.is-selected')) || this.list.querySelector('.tbs-opt:not(.is-disabled)');
        if (first) { this.setActive(first, false); }
    };

    Inst.prototype.setActive = function (li, scroll) {
        var prev = this.list.querySelector('.tbs-opt.is-active');
        if (prev === li) { return; }
        if (prev) { prev.classList.remove('is-active'); }
        li.classList.add('is-active');
        if (scroll) { li.scrollIntoView({ block: 'nearest' }); }
    };

    Inst.prototype.move = function (d) {
        var opts = Array.prototype.slice.call(this.list.querySelectorAll('.tbs-opt:not(.is-disabled)'));
        if (!opts.length) { return; }
        var i = opts.indexOf(this.list.querySelector('.tbs-opt.is-active'));
        i = i < 0 ? 0 : Math.max(0, Math.min(opts.length - 1, i + d));
        this.setActive(opts[i], true);
    };

    Inst.prototype.pick = function (i) {
        var changed = this.sel.selectedIndex !== i;
        this.sel.selectedIndex = i;
        this.close();
        this.refresh();
        if (changed) { this.sel.dispatchEvent(new Event('change', { bubbles: true })); }
    };

    Inst.prototype.onTriggerKey = function (e) {
        var k = e.key;
        if (k === 'Enter' || k === ' ' || k === 'ArrowDown' || k === 'ArrowUp') {
            e.preventDefault(); e.stopPropagation();
            this.open();
        } else if (k.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey && this.wantsSearch()) {
            e.preventDefault();
            this.open(k);
        }
    };

    Inst.prototype.onPanelKey = function (e) {
        var k = e.key;
        if (k === 'ArrowDown') { e.preventDefault(); this.move(1); }
        else if (k === 'ArrowUp') { e.preventDefault(); this.move(-1); }
        else if (k === 'Home' && !this.input) { e.preventDefault(); this.move(-1e6); }
        else if (k === 'End' && !this.input) { e.preventDefault(); this.move(1e6); }
        else if (k === 'Enter') {
            e.preventDefault(); e.stopPropagation();
            var a = this.list.querySelector('.tbs-opt.is-active');
            if (a) { this.pick(+a.getAttribute('data-i')); }
        }
        else if (k === 'Escape') { e.preventDefault(); this.close(); }
        else if (k === 'Tab') { this.close(true); }
    };

    Inst.prototype.place = function () {
        if (!this.panel) { return; }
        var r = this.btn.getBoundingClientRect();
        if (r.bottom < 0 || r.top > window.innerHeight || (!r.width && !r.height)) { this.close(true); return; }
        var p = this.panel, vw = window.innerWidth, vh = window.innerHeight;
        var w = Math.max(r.width, this.cfg.cls === 'tbs--uom' ? 150 : 240);
        p.style.minWidth = w + 'px';
        p.style.maxWidth = Math.max(w, 380) + 'px';
        var below = vh - r.bottom - 12, above = r.top - 12;
        var up = below < 220 && above > below;
        var maxH = Math.min(360, up ? above : below);
        p.style.maxHeight = Math.max(140, maxH) + 'px';
        var left = Math.min(r.left, vw - p.offsetWidth - 8);
        p.style.left = Math.max(8, left) + 'px';
        if (up) { p.style.top = ''; p.style.bottom = (vh - r.top + 6) + 'px'; p.classList.add('is-up'); }
        else { p.style.bottom = ''; p.style.top = (r.bottom + 6) + 'px'; p.classList.remove('is-up'); }
    };

    // ---- global wiring ---------------------------------------------------
    document.addEventListener('mousedown', function (e) {
        if (open && !open.panel.contains(e.target) && !open.btn.contains(e.target)) { open.close(true); }
    }, true);
    window.addEventListener('resize', function () { if (open) { open.place(); } });
    window.addEventListener('scroll', function (e) {
        if (open && !(open.panel && open.panel.contains(e.target))) { open.place(); }
    }, true);

    // programmatic $(select).val(x) does not fire change: refresh the label anyway
    var hook = $.valHooks.select, origSet = hook && hook.set;
    if (hook) {
        hook.set = function (elem, value) {
            var r = origSet ? origSet.apply(this, arguments) : undefined;
            if (elem._tbs) { setTimeout(function () { elem._tbs.refresh(); }, 0); }
            return r;
        };
    }

    function enhance(root) {
        TARGETS.forEach(function (t) {
            var nodes = [];
            if (root.matches && root.matches(t.sel)) { nodes.push(root); }
            if (root.querySelectorAll) { nodes = nodes.concat(Array.prototype.slice.call(root.querySelectorAll(t.sel))); }
            nodes.forEach(function (s) {
                if (!s._tbs && !s.multiple) { s._tbs = new Inst(s, t); }
            });
        });
    }

    $(function () {
        enhance(document);
        new MutationObserver(function (muts) {
            muts.forEach(function (m) {
                for (var i = 0; i < m.addedNodes.length; i++) {
                    if (m.addedNodes[i].nodeType === 1) { enhance(m.addedNodes[i]); }
                }
                if (open && !document.body.contains(open.btn)) { open.close(true); }
            });
        }).observe(document.body, { childList: true, subtree: true });
    });

    window.TbSelect = { enhance: enhance };
})(window.jQuery);
