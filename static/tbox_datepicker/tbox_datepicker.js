/* =====================================================================
   TBOX premium datepicker
   ---------------------------------------------------------------------
   Takes over every <input type="date"> on the page, including fields
   added later by JS / AJAX / modals (it listens on the document, so no
   per-field setup is needed).
   The field stays type="date": its value is still YYYY-MM-DD, so every
   existing backend view, jQuery handler and .val() keeps working.
   Picking a day sets the value and fires "input" + "change".
   Opt out on a single field:  class="no-datepicker"  or  data-native-date
   Options (optional, set before this file loads):
       window.TBOX_DATEPICKER = { firstDay: 0 }   // 0 = Sunday, 6 = Saturday
   Loaded on every page by storeapp/datepicker_middleware.py
   ===================================================================== */
(function () {
    'use strict';
    if (window.TBoxDatePicker) return;

    var cfg = window.TBOX_DATEPICKER || {};
    var FIRST_DAY = (typeof cfg.firstDay === 'number') ? cfg.firstDay % 7 : 0;
    var WEEKEND = cfg.weekend || [5];               // Friday
    var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
    var MON3 = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    var DAYS = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'];
    var DAYS_LONG = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
    var isFirefox = /firefox/i.test(navigator.userAgent);
    var valueSetter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;

    var pop, els = {}, input = null, viewY, viewM, focusDate = null, closeTimer = null;

    /* ---------- date helpers ---------- */
    function pad(n) { return (n < 10 ? '0' : '') + n; }
    function iso(d) { return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); }
    function parse(s) {
        var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || '');
        if (!m) return null;
        var d = new Date(+m[1], +m[2] - 1, +m[3]);
        return isNaN(d) ? null : d;
    }
    function today() { var t = new Date(); return new Date(t.getFullYear(), t.getMonth(), t.getDate()); }
    function same(a, b) { return a && b && a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate(); }
    function addDays(d, n) { return new Date(d.getFullYear(), d.getMonth(), d.getDate() + n); }
    function addMonths(d, n) {
        var y = d.getFullYear(), m = d.getMonth() + n, last = new Date(y, m + 1, 0).getDate();
        return new Date(y, m, Math.min(d.getDate(), last));
    }
    function bounds() {
        return { min: parse(input && input.min), max: parse(input && input.max) };
    }
    function allowed(d) {
        var b = bounds();
        return !((b.min && d < b.min) || (b.max && d > b.max));
    }
    function clampDate(d) {
        var b = bounds();
        if (b.min && d < b.min) return b.min;
        if (b.max && d > b.max) return b.max;
        return d;
    }

    /* ---------- which inputs we handle ---------- */
    function isDateInput(el) {
        return el && el.tagName === 'INPUT' && (el.type || '').toLowerCase() === 'date' &&
            !el.classList.contains('no-datepicker') && !el.hasAttribute('data-native-date');
    }
    function usable(el) { return isDateInput(el) && !el.disabled && !el.readOnly; }

    /* ---------- build the popup once ---------- */
    var ICON_L = '<svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true"><path d="M15 6l-6 6 6 6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    var ICON_R = '<svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true"><path d="M9 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';

    function build() {
        pop = document.createElement('div');
        pop.className = 'tdp';
        pop.setAttribute('role', 'dialog');
        pop.setAttribute('aria-label', 'Choose date');
        pop.setAttribute('aria-hidden', 'true');
        var week = '';
        for (var i = 0; i < 7; i++) {
            var dw = (FIRST_DAY + i) % 7;
            week += '<span class="' + (WEEKEND.indexOf(dw) > -1 ? 'tdp-we' : '') + '">' + DAYS[dw] + '</span>';
        }
        var cells = '';
        for (var c = 0; c < 42; c++) cells += '<button type="button" class="tdp-day" tabindex="-1"></button>';
        var months = '';
        for (var m = 0; m < 12; m++) months += '<option value="' + m + '">' + MONTHS[m] + '</option>';
        pop.innerHTML =
            '<div class="tdp-hero">' +
            '<div class="tdp-hero-lbl">Selected date</div>' +
            '<div class="tdp-hero-row"><div class="tdp-hero-date"></div><div class="tdp-hero-year"></div></div>' +
            '</div>' +
            '<div class="tdp-body">' +
            '<div class="tdp-head">' +
            '<button type="button" class="tdp-nav tdp-prev" aria-label="Previous month">' + ICON_L + '</button>' +
            '<div class="tdp-title">' +
            '<select class="tdp-sel tdp-month" aria-label="Month">' + months + '</select>' +
            '<select class="tdp-sel tdp-year" aria-label="Year"></select>' +
            '</div>' +
            '<button type="button" class="tdp-nav tdp-next" aria-label="Next month">' + ICON_R + '</button>' +
            '</div>' +
            '<div class="tdp-week">' + week + '</div>' +
            '<div class="tdp-grid" role="grid">' + cells + '</div>' +
            '</div>' +
            '<div class="tdp-foot">' +
            '<button type="button" class="tdp-btn tdp-clear">Clear</button>' +
            '<div class="tdp-foot-r">' +
            '<button type="button" class="tdp-btn tdp-yday">Yesterday</button>' +
            '<button type="button" class="tdp-btn tdp-today">Today</button>' +
            '</div>' +
            '</div>';
        els.heroDate = pop.querySelector('.tdp-hero-date');
        els.heroYear = pop.querySelector('.tdp-hero-year');
        els.month = pop.querySelector('.tdp-month');
        els.year = pop.querySelector('.tdp-year');
        els.prev = pop.querySelector('.tdp-prev');
        els.next = pop.querySelector('.tdp-next');
        els.grid = pop.querySelector('.tdp-grid');
        els.days = pop.querySelectorAll('.tdp-day');
        els.clear = pop.querySelector('.tdp-clear');
        els.today = pop.querySelector('.tdp-today');
        els.yday = pop.querySelector('.tdp-yday');

        // keep focus on the field when clicking buttons (selects still take focus)
        pop.addEventListener('mousedown', function (e) {
            if (e.target.tagName !== 'SELECT' && e.target.tagName !== 'OPTION') e.preventDefault();
        });
        pop.addEventListener('focusout', scheduleCloseCheck);
        els.prev.addEventListener('click', function () { shiftView(-1); });
        els.next.addEventListener('click', function () { shiftView(1); });
        els.month.addEventListener('change', function () { viewM = +els.month.value; render(); });
        els.year.addEventListener('change', function () { viewY = +els.year.value; render(); });
        els.grid.addEventListener('click', function (e) {
            var b = e.target.closest('.tdp-day');
            if (!b || b.disabled) return;
            pick(parse(b.getAttribute('data-date')));
        });
        els.grid.addEventListener('keydown', gridKeys);
        els.clear.addEventListener('click', function () { setValue(''); close(true); });
        els.today.addEventListener('click', function () { var t = today(); if (allowed(t)) pick(t); });
        els.yday.addEventListener('click', function () { var y = addDays(today(), -1); if (allowed(y)) pick(y); });
        pop.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(true); }
        });
    }

    /* ---------- rendering ---------- */
    function fillYears() {
        var t = today().getFullYear(), b = bounds();
        var from = b.min ? b.min.getFullYear() : t - 80, to = b.max ? b.max.getFullYear() : t + 20;
        from = Math.min(from, viewY); to = Math.max(to, viewY);
        if (els.year.getAttribute('data-r') !== from + ':' + to) {
            var h = '';
            for (var y = to; y >= from; y--) h += '<option value="' + y + '">' + y + '</option>';
            els.year.innerHTML = h;
            els.year.setAttribute('data-r', from + ':' + to);
        }
        els.year.value = String(viewY);
    }

    function render() {
        if (!pop || !input) return;
        var sel = parse(input.value), t = today(), b = bounds();
        if (sel) {
            els.heroDate.textContent = DAYS_LONG[sel.getDay()].slice(0, 3) + ', ' + sel.getDate() + ' ' + MON3[sel.getMonth()];
            els.heroYear.textContent = sel.getFullYear();
            pop.classList.remove('tdp-empty');
        } else {
            els.heroDate.textContent = 'Pick a date';
            els.heroYear.textContent = '';
            pop.classList.add('tdp-empty');
        }
        els.month.value = String(viewM);
        fillYears();

        var first = new Date(viewY, viewM, 1);
        var start = addDays(first, -((first.getDay() - FIRST_DAY + 7) % 7));
        if (!focusDate || focusDate.getMonth() !== viewM || focusDate.getFullYear() !== viewY) {
            focusDate = (sel && sel.getMonth() === viewM && sel.getFullYear() === viewY) ? sel :
                (t.getMonth() === viewM && t.getFullYear() === viewY) ? t : first;
        }
        for (var i = 0; i < 42; i++) {
            var d = addDays(start, i), btn = els.days[i], cls = 'tdp-day';
            if (d.getMonth() !== viewM) cls += ' tdp-out';
            if (WEEKEND.indexOf(d.getDay()) > -1) cls += ' tdp-we';
            if (same(d, t)) cls += ' tdp-is-today';
            if (same(d, sel)) cls += ' tdp-sel-day';
            btn.className = cls;
            btn.textContent = d.getDate();
            btn.setAttribute('data-date', iso(d));
            btn.setAttribute('aria-label', DAYS_LONG[d.getDay()] + ', ' + d.getDate() + ' ' + MONTHS[d.getMonth()] + ' ' + d.getFullYear());
            btn.setAttribute('aria-selected', same(d, sel) ? 'true' : 'false');
            btn.disabled = !allowed(d);
            btn.tabIndex = same(d, focusDate) ? 0 : -1;
        }
        var prevEnd = new Date(viewY, viewM, 0), nextStart = new Date(viewY, viewM + 1, 1);
        els.prev.disabled = !!(b.min && prevEnd < b.min);
        els.next.disabled = !!(b.max && nextStart > b.max);
        els.today.disabled = !allowed(t);
        els.yday.disabled = !allowed(addDays(t, -1));
        els.clear.style.visibility = input.required ? 'hidden' : '';
    }

    function shiftView(n) {
        var d = new Date(viewY, viewM + n, 1);
        viewY = d.getFullYear(); viewM = d.getMonth();
        render();
    }

    /* ---------- open / close / position ---------- */
    function open(el) {
        if (!usable(el)) return;
        if (!pop) build();
        clearTimeout(closeTimer);
        if (input && input !== el) input.classList.remove('tdp-active');
        input = el;
        input.classList.add('tdp-active');
        var host = el.closest('.modal, dialog') || document.body;   // inside a Bootstrap modal so its focus trap leaves us alone
        if (pop.parentNode !== host) host.appendChild(pop);
        var d = parse(el.value) || clampDate(today());
        viewY = d.getFullYear(); viewM = d.getMonth(); focusDate = d;
        render();
        pop.setAttribute('aria-hidden', 'false');
        pop.classList.add('tdp-open');
        place();
        requestAnimationFrame(function () { pop.classList.add('tdp-in'); });
    }

    function close(refocus) {
        if (!pop || !input) return;
        pop.classList.remove('tdp-in', 'tdp-open', 'tdp-up');
        pop.setAttribute('aria-hidden', 'true');
        var el = input;
        el.classList.remove('tdp-active');
        input = null;
        if (refocus) { try { el.focus({ preventScroll: true }); } catch (e) { el.focus(); } }
    }

    function isOpen() { return !!(pop && input && pop.classList.contains('tdp-open')); }

    function place() {
        if (!isOpen()) return;
        var r = input.getBoundingClientRect(), vw = window.innerWidth, vh = window.innerHeight;
        if (r.bottom < 0 || r.top > vh || (r.width === 0 && r.height === 0)) { close(false); return; }
        var w = pop.offsetWidth, h = pop.offsetHeight, gap = 6;
        var top = r.bottom + gap, up = false;
        if (top + h > vh - 8 && r.top - gap - h > 8) { top = r.top - gap - h; up = true; }
        else if (top + h > vh - 8) { top = Math.max(8, vh - h - 8); }
        var left = Math.min(Math.max(8, r.left), Math.max(8, vw - w - 8));
        pop.style.top = Math.round(top) + 'px';
        pop.style.left = Math.round(left) + 'px';
        pop.classList.toggle('tdp-up', up);
    }

    function scheduleCloseCheck() {
        clearTimeout(closeTimer);
        closeTimer = setTimeout(function () {
            if (!isOpen()) return;
            var a = document.activeElement;
            if (a !== input && !pop.contains(a)) close(false);
        }, 0);
    }

    /* ---------- value ---------- */
    function setValue(v) {
        var el = input;
        if (!el) return;
        valueSetter.call(el, v);
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
    }
    function pick(d) {
        if (!d || !allowed(d)) return;
        setValue(iso(d));
        close(true);
    }

    /* ---------- keyboard inside the calendar ---------- */
    function gridKeys(e) {
        var d = focusDate || today(), n = null;
        switch (e.key) {
            case 'ArrowLeft': n = addDays(d, -1); break;
            case 'ArrowRight': n = addDays(d, 1); break;
            case 'ArrowUp': n = addDays(d, -7); break;
            case 'ArrowDown': n = addDays(d, 7); break;
            case 'PageUp': n = addMonths(d, e.shiftKey ? -12 : -1); break;
            case 'PageDown': n = addMonths(d, e.shiftKey ? 12 : 1); break;
            case 'Home': n = addDays(d, -((d.getDay() - FIRST_DAY + 7) % 7)); break;
            case 'End': n = addDays(d, 6 - ((d.getDay() - FIRST_DAY + 7) % 7)); break;
            case 'Enter': case ' ': e.preventDefault(); pick(d); return;
            default: return;
        }
        e.preventDefault();
        focusDate = n; viewY = n.getFullYear(); viewM = n.getMonth();
        render();
        var b = els.grid.querySelector('.tdp-day[tabindex="0"]');
        if (b) b.focus();
    }
    function focusGrid() {
        var b = els.grid.querySelector('.tdp-day[tabindex="0"]');
        if (b) b.focus();
    }

    /* ---------- document-level wiring (covers fields added later) ---------- */
    document.addEventListener('click', function (e) {
        var el = e.target;
        if (!isDateInput(el)) return;
        if (isFirefox) e.preventDefault();        // Firefox opens its own popup on click
        if (!usable(el)) return;
        if (isOpen() && input === el) return;
        open(el);
    }, true);

    document.addEventListener('mousedown', function (e) {
        if (!isOpen()) return;
        if (e.target === input || pop.contains(e.target)) return;
        close(false);
    }, true);

    document.addEventListener('keydown', function (e) {
        var el = e.target;
        if (!isDateInput(el)) return;
        var openKey = (e.key === 'ArrowDown' && e.altKey) || e.key === 'F4' || (e.key === ' ' && !isOpen());
        if (openKey) {
            e.preventDefault();
            if (!usable(el)) return;
            if (!isOpen() || input !== el) open(el);
            else focusGrid();
            return;
        }
        if (isOpen() && input === el) {
            if (e.key === 'Escape') { e.preventDefault(); close(false); }
            else if (e.key === 'Enter' || e.key === 'Tab') { close(false); }
        }
    }, true);

    document.addEventListener('focusout', function (e) {
        if (isOpen() && e.target === input) scheduleCloseCheck();
    }, true);

    // the user typed in the field: follow it
    document.addEventListener('input', function (e) {
        if (isOpen() && e.target === input) {
            var d = parse(input.value);
            if (d) { viewY = d.getFullYear(); viewM = d.getMonth(); focusDate = d; }
            render();
        }
    }, true);

    window.addEventListener('resize', place);
    window.addEventListener('scroll', place, true);

    // page code calling el.showPicker() gets our picker too
    var nativeShow = HTMLInputElement.prototype.showPicker;
    if (nativeShow) {
        HTMLInputElement.prototype.showPicker = function () {
            if (isDateInput(this)) { open(this); return; }
            return nativeShow.apply(this, arguments);
        };
    }

    /* ---------- jQuery UI datepicker (text fields using $(..).datepicker()) gets the same look ---------- */
    function enhanceJqui() {
        var $ = window.jQuery;
        if (!$ || !$.datepicker || $.datepicker.__tdp) return;
        var dp = $.datepicker;
        dp.__tdp = true;
        // defaults only fill options a page did not set itself
        dp.setDefaults({ showOtherMonths: true, selectOtherMonths: true, showButtonPanel: true, currentText: 'Today', closeText: 'Close' });
        // "Today" picks today (stock jQuery UI only jumps to the month)
        var gotoToday = dp._gotoToday;
        dp._gotoToday = function (id) {
            var target = $(id), inst = this._getInst(target[0]);
            gotoToday.apply(this, arguments);
            if (!inst) return;
            var t = new Date();
            this._setDate(inst, t);
            this._selectDate(id, this._formatDate(inst, inst.currentDay, inst.currentMonth, inst.currentYear));
        };
        // hero band with the selected date, like the main picker
        var update = dp._updateDatepicker;
        dp._updateDatepicker = function (inst) {
            update.apply(this, arguments);
            try {
                var div = inst.dpDiv, d = this._getDate(inst);
                div.find('.tdp-hero').remove();
                var h = '<div class="tdp-hero"><div class="tdp-hero-lbl">Selected date</div><div class="tdp-hero-row">' +
                    (d ? '<div class="tdp-hero-date">' + DAYS_LONG[d.getDay()].slice(0, 3) + ', ' + d.getDate() + ' ' + MON3[d.getMonth()] +
                        '</div><div class="tdp-hero-year">' + d.getFullYear() + '</div>'
                        : '<div class="tdp-hero-date" style="font-size:14.5px">Pick a date</div>') + '</div></div>';
                div.prepend(h);
            } catch (e) { }
        };
    }
    enhanceJqui();
    if (!window.jQuery || !window.jQuery.datepicker) {
        document.addEventListener('DOMContentLoaded', enhanceJqui);
        window.addEventListener('load', enhanceJqui);
    }

    window.TBoxDatePicker = { open: open, close: function () { close(false); }, version: '1.0' };
})();
