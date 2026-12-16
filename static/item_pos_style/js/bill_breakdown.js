/* Bill Summary at a glance (Billing form + Post Order Update).
 *
 * Shows the whole hisab in one place, in reading order:
 *     Sales bill  -  Return  =  Net bill (Bill - Return)
 *     + VAT  - Discount  + Carrying cost (buyer)  + Cash out charge  =  TOTAL PAYABLE
 *     Paid
 *     => DUE (customer er baki)  /  REFUND (customer ke ferot)  /  Full paid
 *
 * VISUAL ONLY. It reads the values the page's calc() (and pos_extras.js) already wrote and never writes
 * any input, so nothing that is saved changes. The old summary rows (Total Bill, VAT amt, Discount,
 * Total Pay Amt, Due Amount) are only hidden: their hidden inputs stay in the form and are still posted.
 * The VAT (%) input, the big TOTAL AMOUNT bar and the carrying cost rows stay where they are.
 * Remove the <script> tag to switch it off.
 */
(function ($) {
    'use strict';
    if (!$ || window.BillBreakdown) { return; }

    var TBODY = '#mytbody';

    function num(v) {
        if (v === undefined || v === null) { return 0; }
        v = parseFloat(String(v).replace(/,/g, '').replace(/[^\d.\-]/g, ''));
        return isNaN(v) ? 0 : v;
    }
    function tk(v) {
        v = Math.round(num(v));
        return (v < 0 ? '-' : '') + Math.abs(v).toLocaleString('en-US');
    }
    function hiddenVal(name) { return num($('[name="' + name + '"]').first().val()); }
    function spanVal(id) { return num($('#' + id).first().text()); }
    function isReturnRow(tr) { return window.PosReturn ? PosReturn.isReturn(tr) : $(tr).hasClass('pos-return-row'); }
    function isUpdatePage() { return $('#POSUP_field').length > 0; }

    function css() {
        if (document.getElementById('bill-bd-css')) { return; }
        var st = document.createElement('style');
        st.id = 'bill-bd-css';
        st.textContent = [
            /* old rows: hidden only (inputs inside are still posted) */
            '.bill-bd-on .bill-bd-old, .bill-bd-on #pos-co-sum-row, .bill-bd-on #pos-return-summary{display:none !important;}',
            '.bill-bd{font-variant-numeric:tabular-nums;margin:2px 0 4px;}',
            '.bill-bd-line{display:flex;justify-content:space-between;align-items:center;padding:4px 10px;font-size:13px;color:#344054;border-radius:6px;}',
            '.bill-bd-line .k{font-weight:600;}',
            '.bill-bd-line .k small{font-weight:500;color:#667085;margin-left:4px;font-size:11px;}',
            '.bill-bd-line .v{font-weight:700;min-width:90px;text-align:right;}',
            '.bill-bd-line.muted{color:#98a2b3;}',
            '.bill-bd-line.muted .v{font-weight:600;}',
            '.bill-bd-line.ret{color:#b42318;background:#fff1f0;}',
            '.bill-bd-line.net{margin-top:3px;border-top:1px dashed #cfd8d5;border-radius:0;padding-top:6px;font-size:13.5px;color:#0f5132;}',
            '.bill-bd-line.paid{background:#ecfdf3;color:#05603a;font-size:13.5px;}',
            '.bill-bd-line.paid .k small{color:#05603a;opacity:.8;}',
            '.bill-bd-res{margin:6px 0 2px;padding:9px 12px;border-radius:10px;border:1px solid;display:flex;flex-direction:column;gap:2px;}',
            '.bill-bd-res .top{display:flex;justify-content:space-between;align-items:center;}',
            '.bill-bd-res .lbl{font-size:12.5px;font-weight:800;letter-spacing:.04em;text-transform:uppercase;}',
            '.bill-bd-res .amt{font-size:21px;font-weight:800;}',
            '.bill-bd-res .why{font-size:11.5px;font-weight:600;opacity:.9;}',
            '.bill-bd-res.due{background:#fef3f2;border-color:#fda29b;color:#b42318;}',
            '.bill-bd-res.refund{background:#fff6ed;border-color:#f9b27c;color:#b93815;}',
            '.bill-bd-res.clear{background:#ecfdf3;border-color:#75e0a7;color:#05603a;}',
            '.bill-bd-res.empty{background:#f9fafb;border-color:#eaecf0;color:#667085;}'
        ].join('\n');
        document.head.appendChild(st);
    }

    function line(cls, key, hint, val) {
        return '<div class="bill-bd-line ' + cls + '"><span class="k">' + key + (hint ? '<small>' + hint + '</small>' : '') +
            '</span><span class="v">' + val + '</span></div>';
    }

    var $top, $bottom, built = false;

    function build() {
        if (built) { return true; }
        var $totalRow = $('#total_amount').closest('.row');
        if (!$totalRow.length || !$('#due_amount').length) { return false; }
        css();
        // rows replaced by the breakdown (kept in the DOM for their hidden inputs)
        $.each(['actual_amount', 'vat_amount', 'total_discount', 'receivable_amt', 'due_amount'], function (_, id) {
            $('#' + id).closest('.row').addClass('bill-bd-old');
        });
        $top = $('<div class="bill-bd bill-bd-top"></div>');
        $bottom = $('<div class="bill-bd bill-bd-bottom"></div>');
        $totalRow.before($top);
        // after the Due row (the last of the old rows), i.e. right under TOTAL AMOUNT once the old ones are hidden
        $('#due_amount').closest('.row').after($bottom);
        $totalRow.closest('.card, .pos_card_body').first().addClass('bill-bd-on');
        built = true;
        return true;
    }

    function render() {
        if (!build()) { return; }

        // sales / return split straight from the item rows (same formula as calc())
        var sales = 0, ret = 0, hasReturn = false, rows = 0;
        $(TBODY).children('tr').each(function () {
            if (!$(this).find('[name="item_price[]"]').length) { return; }
            rows++;
            var p = num($(this).find('[name="item_price[]"]').val());
            var q = num($(this).find('[name="sales_qty[]"]').val());
            var d = num($(this).find('[name="item_w_dis[]"]').val());
            if (q < 0) { q = 0; }
            if (isReturnRow(this)) { ret += p * q - d; hasReturn = true; } else { sales += p * q - d; }
        });

        var netItems = hiddenVal('actual_amount');          // = sales - return
        var vat = hiddenVal('vat_amount');
        var disc = hiddenVal('total_discount');
        var billTotal = hiddenVal('total_amount');           // with carrying cost, without cash out charge
        var carrying = Math.round(billTotal - (netItems + vat - disc));
        var cashout = $('#pos_co_sum').length ? spanVal('pos_co_sum') : 0;
        // shown values (pos_extras.js adds the cash out charge to the shown text only)
        var payable = $('#total_amount').length ? spanVal('total_amount') : billTotal;
        var paid = spanVal('receivable_amt');
        var due = Math.round(payable - paid);

        var html = '';
        html += line('', 'Sales Bill', 'bikri', tk(sales));
        html += line(ret > 0 ? 'ret' : 'muted', 'Return (−)', 'ferot item', ret > 0 ? '-' + tk(ret) : '0');
        html += line('net', 'Net Bill', 'Bill − Return', tk(netItems));
        html += line(vat ? '' : 'muted', 'VAT (+)', '', tk(vat));
        html += line(disc ? '' : 'muted', 'Discount (−)', '', disc ? '-' + tk(disc) : '0');
        html += line(carrying ? '' : 'muted', 'Carrying Cost (+)', 'buyer', tk(carrying));
        if (cashout) { html += line('', 'Cash Out Charge (+)', '', tk(cashout)); }
        $top.html(html);

        var res;
        var after = isUpdatePage() ? 'Update' : 'Save';
        if (!rows && !paid) {
            res = '<div class="bill-bd-res empty"><div class="top"><span class="lbl">Item add korun</span><span class="amt">0</span></div></div>';
        } else if (due > 0) {
            res = '<div class="bill-bd-res due"><div class="top"><span class="lbl">Due (baki)</span><span class="amt">৳ ' + tk(due) + '</span></div>' +
                '<div class="why">Payable ' + tk(payable) + ' − Paid ' + tk(paid) + ' → customer er kache ' + tk(due) + ' Tk baki. ' +
                'Pore Due Collection kora jabe.</div></div>';
        } else if (due < 0) {
            var how = hasReturn
                ? after + ' korle ' + tk(-due) + ' Tk cash refund auto hobe.'
                : after + ' er por Due/Refund page er Refund tab theke ferot din.';
            res = '<div class="bill-bd-res refund"><div class="top"><span class="lbl">Refund (ferot)</span><span class="amt">৳ ' + tk(-due) + '</span></div>' +
                '<div class="why">Paid ' + tk(paid) + ' − Payable ' + tk(payable) + ' → customer ke ' + tk(-due) + ' Tk ferot dite hobe. ' + how + '</div></div>';
        } else {
            res = '<div class="bill-bd-res clear"><div class="top"><span class="lbl">Full Paid</span><span class="amt">৳ 0</span></div>' +
                '<div class="why">Payable = Paid. কোনো বাকি বা ফেরত নেই।</div></div>';
        }
        $bottom.html(line('paid', 'Paid', isUpdatePage() ? 'ag e payment, refund baad' : 'payment', tk(paid)) + res);
    }

    var timer = null;
    function schedule() {
        if (timer) { return; }
        timer = setTimeout(function () { timer = null; render(); }, 30);
    }

    window.BillBreakdown = { render: render };

    $(function () {
        if (!$('#total_amount').length || !$('#due_amount').length) { return; }
        render();
        // calc() / pos_extras.js write these spans: redraw whenever any of them changes
        if (window.MutationObserver) {
            var mo = new MutationObserver(schedule);
            $.each(['actual_amount', 'vat_amount', 'total_discount', 'total_amount', 'receivable_amt', 'due_amount'], function (_, id) {
                var el = document.getElementById(id);
                if (el) { mo.observe(el, { childList: true, characterData: true, subtree: true }); }
            });
            var tb = document.querySelector(TBODY);
            if (tb) { mo.observe(tb, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] }); }
        }
        $(document).on('input change', 'input, select', schedule);
        $(document).ajaxComplete(schedule);
        $(document).on('reset', 'form', function () { setTimeout(render, 50); });
    });
})(window.jQuery);
