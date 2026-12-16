/*
 * Auto Batch No (Opening Stock / Good Receive Note Without GRN)
 * New item row added -> empty Batch No box is filled with the next number, e.g. TBB-02-12-2026-000001.
 * This is only a preview: the real number is reserved by the server on save (blank or TBB-... box),
 * so 2 users saving at the same time never get the same batch. A batch typed by hand is kept.
 * Rows already saved (edit page) are never changed.
 */
(function () {
    'use strict';
    var SEL = 'input[name="item_batchs[]"]';
    var info = null;

    function pad(n, d) { n = String(n); while (n.length < d) { n = '0' + n; } return n; }

    function autoRe() {
        var p = (info && info.prefix ? info.prefix : 'TBB').replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        return new RegExp('^' + p + '-\\d{2}-\\d{2}-\\d{4}-(\\d+)$', 'i');
    }

    function nextNo() {
        // never show the same preview twice on this page
        var rx = autoRe(), max = 0;
        document.querySelectorAll(SEL).forEach(function (el) {
            if (el.closest('noscript')) { return; }
            var m = rx.exec((el.value || '').trim());
            if (m) { max = Math.max(max, parseInt(m[1], 10)); }
        });
        return Math.max(info.next_no, max + 1);
    }

    function fill(inputs) {
        inputs.forEach(function (el) {
            if ((el.value || '').trim() !== '' || el.dataset.autoBatch) { return; }
            el.dataset.autoBatch = '1';
            el.placeholder = 'Auto';
            el.title = 'Auto Batch No (save korle final number boshbe)';
            if (info && info.success) {
                el.value = info.prefix + '-' + info.date + '-' + pad(nextNo(), info.digits || 6);
            }
        });
    }

    function refreshThenFill(inputs) {
        fetch('/get_next_batch_no/', { credentials: 'same-origin', headers: { 'X-Requested-With': 'XMLHttpRequest' } })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (d) { if (d && d.success) { info = d; } fill(inputs); })
            .catch(function () { fill(inputs); });
    }

    function newInputs(node) {
        if (node.nodeType !== 1) { return []; }
        var list = node.matches && node.matches(SEL) ? [node] : Array.prototype.slice.call(node.querySelectorAll(SEL));
        return list.filter(function (el) { return !el.closest('noscript') && (el.value || '').trim() === ''; });
    }

    function start() {
        if (!document.querySelector('noscript#item-clone') && !document.querySelector(SEL)) { return; }
        new MutationObserver(function (muts) {
            var found = [];
            muts.forEach(function (m) {
                m.addedNodes.forEach(function (n) { found = found.concat(newInputs(n)); });
            });
            if (found.length) { refreshThenFill(found); }
        }).observe(document.body, { childList: true, subtree: true });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', start);
    } else {
        start();
    }
})();
