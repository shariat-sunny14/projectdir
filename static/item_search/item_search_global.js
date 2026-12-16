/*
 * GLOBAL ITEM SEARCH behaviour (loaded once from main_base.html, so it works on every page).
 * Change it here once -> every item-entry page changes together.
 *
 *  1. Item search kore select korle -> "Quantity" box auto focus + select hoy.
 *  2. Enter chaple form SUBMIT hoy na.
 *       - Search / Quantity box e Enter -> "Add" button click (item add hoy), tarpor abar Search e focus.
 *       - Table er row er box e Enter -> Search e focus (porer item er jonno).
 *  3. Je page e item search kore select korlei row add hoy (Delivery Chalan, Order Update,
 *     Stock Reconciliation), shekhane notun row er Quantity box auto focus hoy.
 *
 * POS billing (/item_pos_billing/) e kichu kore na: oi page er nijer flow ache.
 * Notun page add korte: niche SETUPS e ekta line likhun.
 */
(function () {
    'use strict';

    // search box, quantity box, Add button (first one found on the page is used)
    var SETUPS = [
        // Opening Stock, Without GRN, Local Purchase (+approval), Manual Return Receive,
        // Purchase Order, Store Transfer
        { search: '#items_name', qty: '#id_item_qty, #id_transfer_qty',
          add: '#addOPSitem, #addWOGRNitem, #addlpritem' },
        // Delivery Chalan (manual/edit), Post Order Update: select korle row add hoy
        { search: '#positem_name', direct: true, onlyIn: '#MDELICHALAN, #UPDMDELICHALAN, #posup-form' },
        // Stock Reconciliation: select korle row add hoy
        { search: '#reconItemSearch', direct: true },
    ];

    // Opening Stock + Without GRN: premium look (css: item_search_global.css)
    var PREMIUM_FORMS = '#OPstock-form, #edit_update-ops, #stockRec_WOGRN, #edit_stockRec_WOGRN, #lpr_from, #edit_lpr_from, #LPR-form';

    var SKIP_PATHS = ['/item_pos_billing'];

    function $q(sel, root) { return (root || document).querySelector(sel); }
    function visible(el) { return !!(el && (el.offsetWidth || el.offsetHeight || el.getClientRects().length)); }
    function firstVisible(sel) {
        if (!sel) { return null; }
        var list = document.querySelectorAll(sel);
        for (var i = 0; i < list.length; i++) { if (visible(list[i]) && !list[i].closest('noscript')) { return list[i]; } }
        return null;
    }
    function focusSelect(el) {
        if (!el) { return; }
        try { el.focus(); if (el.select) { el.select(); } } catch (e) { /* ignore */ }
    }
    function typeaheadOf(el) {
        var $ = window.jQuery;
        return $ ? $(el).data('typeahead') : null;
    }
    // wait until the item-details ajax (fired on select) is done, then run fn
    function whenAjaxIdle(fn) {
        var $ = window.jQuery, waited = 0;
        (function tick() {
            if (!$ || !$.active || waited >= 2500) { fn(); return; }
            waited += 60; setTimeout(tick, 60);
        })();
    }

    var active = []; // setups present on this page

    function qtyInRow(tr) {
        var inputs = tr.querySelectorAll('input');
        for (var i = 0; i < inputs.length; i++) {
            var n = (inputs[i].name || inputs[i].id || '').toLowerCase();
            if (inputs[i].type === 'hidden' || inputs[i].readOnly || inputs[i].disabled) { continue; }
            if (n.indexOf('qty') === -1) { continue; }
            if (n.indexOf('stock') !== -1 && n.indexOf('recon') === -1) { continue; }
            if (n.indexOf('bonus') !== -1) { continue; }
            return inputs[i];
        }
        return null;
    }

    function onSelected(setup) {
        if (setup.direct) {
            // row is added by the page (often after an ajax call): focus the new row's qty
            var tbodies = document.querySelectorAll('table tbody');
            var before = setup.__rowsBefore || new Map();
            setup.__rowsBefore = null;
            var waited = 0;
            (function tick() {
                var found = null;
                tbodies.forEach(function (tb) {
                    if (!found && tb.rows.length > (before.get(tb) || 0)) { found = tb.rows[tb.rows.length - 1]; }
                });
                if (found) { focusSelect(qtyInRow(found)); return; }
                if ((waited += 80) < 3000) { setTimeout(tick, 80); }
            })();
            return;
        }
        var qty = firstVisible(setup.qty);
        if (qty) { focusSelect(qty); }
        else { var add = firstVisible(setup.add); if (add) { add.focus(); } }
    }

    function wrapTypeahead(setup, el) {
        var ta = typeaheadOf(el);
        if (!ta || ta.__tbGlobalWrapped) { return; }
        var origUpdater = ta.updater;
        ta.updater = function () {
            // remember row counts BEFORE the page adds the row (some pages add it right here)
            var m = new Map();
            document.querySelectorAll('table tbody').forEach(function (tb) { m.set(tb, tb.rows.length); });
            setup.__rowsBefore = m;
            return origUpdater.apply(this, arguments);
        };
        var orig = ta.afterSelect;
        ta.afterSelect = function () {
            try { if (typeof orig === 'function') { orig.apply(this, arguments); } } finally {
                setTimeout(function () { onSelected(setup); }, 40);
            }
        };
        ta.__tbGlobalWrapped = true;
    }

    function clickAdd(setup) {
        var add = firstVisible(setup.add);
        if (!add) { return false; }
        whenAjaxIdle(function () {
            add.click();
            var s = firstVisible(setup.search);
            if (s) { setTimeout(function () { s.focus(); }, 30); }
        });
        return true;
    }

    function setupFor(el) {
        for (var i = 0; i < active.length; i++) {
            var s = active[i];
            if (el.matches(s.search)) { return { setup: s, role: 'search' }; }
            if (s.qty && el.matches(s.qty)) { return { setup: s, role: 'qty' }; }
        }
        return null;
    }

    function onKeydown(e) {
        if (e.key !== 'Enter' || e.isComposing) { return; }
        var el = e.target;
        if (!el || !el.closest) { return; }
        var tag = (el.tagName || '').toLowerCase();
        if (tag === 'textarea' || tag === 'button' || tag === 'a') { return; }
        if (tag === 'input' && /^(submit|button|reset|image|checkbox|radio|file)$/i.test(el.type)) { return; }
        if (tag !== 'input' && tag !== 'select') { return; }

        var hit = setupFor(el);
        if (hit && hit.role === 'search') {
            e.preventDefault();                       // never submit from the search box
            var ta = typeaheadOf(el);
            if (ta && ta.shown) { return; }           // list open: typeahead selects it on keyup
            if (hit.setup.direct) { return; }
            var qty = firstVisible(hit.setup.qty);
            if (qty && String(qty.value).trim() === '') { focusSelect(qty); return; }
            clickAdd(hit.setup);
            return;
        }
        if (hit && hit.role === 'qty') {
            e.preventDefault();
            clickAdd(hit.setup);
            return;
        }
        // any other box inside the entry form: no submit
        if (el.closest('form')) {
            e.preventDefault();
            if (el.closest('tbody')) {                // row box -> go back to search for next item
                var s = active.length ? firstVisible(active[0].search) : null;
                if (s) { s.focus(); }
            } else if (active.length && !active[0].direct && el.closest('.div_id_item_name, .col-sm-3_mody')) {
                clickAdd(active[0]);                  // e.g. supplier filter beside the search box
            }
        }
    }

    function start() {
        var path = window.location.pathname || '';
        if (SKIP_PATHS.some(function (p) { return path.indexOf(p) === 0; })) { return; }

        if ($q(PREMIUM_FORMS)) { document.body.classList.add('tb-entry-premium'); }

        SETUPS.forEach(function (s) {
            var el = firstVisible(s.search) || $q(s.search);
            if (!el) { return; }
            if (s.onlyIn && !$q(s.onlyIn)) { return; }
            active.push(s);
            el.classList.add('tb-item-search');
            // typeahead is set up by the page's own script; wrap it once it exists
            var tries = 0;
            (function tryWrap() {
                wrapTypeahead(s, el);
                if (!typeaheadOf(el) && tries++ < 40) { setTimeout(tryWrap, 250); }
            })();
            el.addEventListener('focus', function () { wrapTypeahead(s, el); });
        });
        if (!active.length) { return; }
        document.body.classList.add('tb-item-entry');
        // capture phase: runs before any form submit handler
        document.addEventListener('keydown', onKeydown, true);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', start);
    } else {
        start();
    }
})();
