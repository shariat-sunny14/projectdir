/* Helpers for the registered customer reports (number format, pay mode, date). */
(function (w) {
    'use strict';
    function num(v) { var n = parseFloat(v); return isFinite(n) ? n : 0; }
    function esc(s) {
        return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
            return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
        });
    }
    function money(v) {
        return num(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    }
    // amount cell html: zero -> muted dash, minus -> red
    function amt(v) {
        var n = num(v);
        if (Math.abs(n) < 0.005) return '<span class="z">-</span>';
        return n < 0 ? '<span class="neg">' + money(n) + '</span>' : money(n);
    }
    function qty(v) { return num(v).toLocaleString('en-US', { maximumFractionDigits: 2 }); }
    function pct(v) { var n = num(v); return Math.abs(n) < 0.005 ? '0' : n.toLocaleString('en-US', { maximumFractionDigits: 2 }); }
    function date(s) {
        s = String(s || '');
        var p = s.split('-');
        return p.length === 3 && p[0].length === 4 ? p[2] + '-' + p[1] + '-' + p[0] : s;
    }
    var PAY = { 1: 'Cash', 2: 'Cheque', 3: 'Debit Card', 4: 'Credit Card', 5: 'Bkash', 6: 'Nagad', 7: 'Upay', 8: 'UCash', 9: 'Bank Deposit' };
    function payMode(code) {
        var t = PAY[parseInt(code, 10)];
        return t ? '<span class="rr-pm">' + t + '</span>' : '<span class="rr-pm na">N/A</span>';
    }
    w.RR = { num: num, esc: esc, money: money, amt: amt, qty: qty, pct: pct, date: date, payMode: payMode };
})(window);

/* Print: signature row (Prepared By / Checked By / Authorized Signature) only once,
   at the bottom of the LAST page, right above the page footer.
   Chrome lays the page out for print before the "print" media query listener runs,
   so there we can measure where the signature row falls on its page and add a spacer
   above it that fills the rest of that page. Page: Legal landscape (215.9 mm high),
   margins 10 mm top / 14 mm bottom (report_print/js/tbox_report.js). */
(function (w, d) {
    'use strict';
    var PAGE_H_MM = 215.9 - 10 - 14;
    var PX_PER_MM = 96 / 25.4;

    function clearSpacer() {
        var old = d.querySelectorAll('.rr-sign-spacer');
        for (var i = 0; i < old.length; i++) old[i].parentNode.removeChild(old[i]);
    }

    function placeSign() {
        clearSpacer();
        var sign = d.querySelector('.tb-sign');
        if (!sign) return;
        var pageH = PAGE_H_MM * PX_PER_MM;
        var spacer = d.createElement('div');
        spacer.className = 'rr-sign-spacer';
        spacer.style.height = '0px';
        sign.parentNode.insertBefore(spacer, sign);
        var r = sign.getBoundingClientRect();
        var bottom = r.bottom + (w.pageYOffset || 0);
        var page = Math.floor(bottom / pageH);
        var used = bottom - page * pageH;
        var room = Math.floor(pageH - used - 14);   // small safety gap above the footer
        if (room <= 0) return;
        spacer.style.height = room + 'px';
        // safety: if the spacer pushed the row onto another page, take it out again
        var b2 = sign.getBoundingClientRect().bottom + (w.pageYOffset || 0);
        if (Math.floor(b2 / pageH) !== page) spacer.style.height = '0px';
    }

    if (w.matchMedia) {
        var mq = w.matchMedia('print');
        var on = function (e) { if (e.matches) placeSign(); else clearSpacer(); };
        if (mq.addEventListener) mq.addEventListener('change', on);
        else if (mq.addListener) mq.addListener(on);
    }
    w.addEventListener('afterprint', clearSpacer);
    w.RR = w.RR || {};
    w.RR.placeSign = placeSign;
})(window, document);
