/* Multi pay mode for Due Collection (#due_ref_form) and Refund (#ref_amt_form).
 *
 * The first pay row of the form stays as it is (Pay Mode, Pay Amt, Given, Change, Calc).
 * "+ Add Pay Mode" adds more lines under it. Every extra line is posted as
 *     <prefix>extra_pay_mode[], extra_pay_amt[], extra_card_info[], extra_pay_mob_number[],
 *     extra_pay_reference[], extra_bank_name[]
 * and the server saves one payment row per pay mode (refund_due_collection/views.py).
 * Total of all lines can not be more than the due / refundable amount.
 */
(function ($) {
    'use strict';

    var FORMS = [
        { form: '#due_ref_form', sfx: '', due: 'total_due_amount', search: '#dueRef_searchBtn', label: 'Collection' },
        { form: '#ref_amt_form', sfx: '_ref', due: 'total_due_amount_ref', search: '#refAmt_searchBtn', label: 'Refund' }
    ];

    function num(v) { var n = parseFloat(v); return isNaN(n) ? 0 : n; }
    function fmt(n) { return (Math.round(n * 100) / 100).toLocaleString('en-US', { minimumFractionDigits: 0, maximumFractionDigits: 2 }); }

    function injectCss() {
        if (document.getElementById('mpm-css')) return;
        var css =
            '.mpm-box{margin:.2rem 0 .6rem;padding:.5rem .8rem;border:1px dashed var(--tb-line,#dfe9e6);border-radius:var(--tb-radius,10px);background:var(--tb-primary-50,#effaf7)}' +
            '.mpm-head{display:flex;align-items:center;justify-content:space-between;gap:.6rem;flex-wrap:wrap}' +
            '.mpm-title{font-size:.78rem;font-weight:700;color:var(--tb-primary,#0f766e)}' +
            '.mpm-add{font-size:.75rem;font-weight:600;padding:.2rem .8rem;border-radius:8px;border:1px solid var(--tb-primary,#0f766e);background:#fff;color:var(--tb-primary,#0f766e);cursor:pointer}' +
            '.mpm-add:hover{background:var(--tb-primary,#0f766e);color:#fff}' +
            '.mpm-table{width:100%;margin-top:.4rem;font-size:.74rem}' +
            '.mpm-table th{font-size:.68rem;font-weight:700;text-transform:uppercase;letter-spacing:.04em;color:var(--tb-muted,#6b7c78);text-align:left;padding:.2rem .3rem;border:0!important;background:transparent!important}' +
            '.mpm-table td{padding:.2rem .3rem;border:0!important;background:transparent!important}' +
            '.mpm-table .form-control,.mpm-table .form-select{height:30px;font-size:.75rem}' +
            '.mpm-del{border:0;background:#fdf0f0;color:var(--tb-danger,#dc4b4b);border-radius:8px;width:30px;height:30px;cursor:pointer;font-weight:700}' +
            '.mpm-sum{display:flex;gap:1.2rem;justify-content:flex-end;font-size:.76rem;margin-top:.35rem;flex-wrap:wrap}' +
            '.mpm-sum b{font-family:var(--tb-mono,monospace)}' +
            '.mpm-over{color:var(--tb-danger,#dc4b4b)!important}' +
            '.mpm-hide{visibility:hidden}' +
            /* ---- Bill Collection Summary polish (Due Collection + Refund forms only) ---- */
            '.mpm-scope table.paymode_table{margin-bottom:.35rem!important;background:transparent!important}' +
            '.mpm-scope table.paymode_table td{border:0!important;background:transparent!important;box-shadow:none!important;vertical-align:middle}' +
            '.mpm-scope table.paymode_table td>div{width:100%!important;margin-left:0!important;padding:0!important}' +
            '.mpm-scope table.paymode_table .form-control,.mpm-scope table.paymode_table .form-select,.mpm-box .form-control,.mpm-box .form-select{' +
                'height:38px!important;min-height:38px;margin-left:0!important;border:1px solid var(--tb-line,#dfe9e6)!important;border-radius:var(--tb-radius,10px)!important;' +
                'background-color:#fff!important;font-size:.82rem!important;color:var(--tb-ink,#10201d);box-shadow:none!important;padding:.35rem .75rem!important}' +
            '.mpm-scope table.paymode_table .form-select,.mpm-box .form-select{padding-right:2rem!important}' +
            '.mpm-scope table.paymode_table .form-control:focus,.mpm-scope table.paymode_table .form-select:focus,.mpm-box .form-control:focus,.mpm-box .form-select:focus{' +
                'border-color:var(--tb-primary-400,#14a394)!important;box-shadow:var(--tb-ring,0 0 0 3px rgba(20,163,148,.18))!important}' +
            '.mpm-scope table.paymode_table .form-control[readonly]{background-color:var(--tb-bg,#f3f7f6)!important}' +
            /* label + input rows (Discount Amt / Discount Per / Remarks) */
            '.mpm-scope tr.mpm-inline{display:flex!important;align-items:center;gap:.55rem;margin:0!important;padding:.2rem .25rem}' +
            '.mpm-scope tr.mpm-inline>td{padding:0!important;margin:0!important}' +
            '.mpm-scope tr.mpm-inline>td.remarks-label{flex:0 0 auto!important;width:auto!important;white-space:nowrap;font-size:.74rem;font-weight:600;color:var(--tb-muted,#6b7c78);text-align:right}' +
            '.mpm-scope tr.mpm-inline>td:not(.remarks-label){flex:1 1 0!important;width:auto!important;min-width:0}' +
            '.mpm-scope tr.mpm-inline>td.mpm-wide{flex:2.2 1 0!important}' +
            '.mpm-scope tr.mpm-inline>td.remarks-label:not(:first-child){margin-left:.6rem!important}' +
            /* column labels above the pay inputs */
            '.mpm-scope tr.mpm-labels>td{font-size:.68rem!important;font-weight:700;text-transform:uppercase;letter-spacing:.04em;color:var(--tb-muted,#6b7c78);' +
                'text-align:left!important;padding:.45rem .4rem .15rem!important}' +
            '.mpm-scope tr.mpm-inputs>td{padding:.1rem .4rem .35rem!important}' +
            '.mpm-scope tr.mpm-labels>td:last-child,.mpm-scope tr.mpm-inputs>td:last-child{text-align:center!important;width:80px!important}' +
            '.mpm-scope .calcBtn{height:38px;min-width:64px;border-radius:var(--tb-radius,10px)!important;font-weight:600}';
        $('<style id="mpm-css">').text(css).appendTo('head');
    }

    /* tag the existing rows so the polish CSS can target them (no change to ids / names) */
    function markLayout($form) {
        var $body = $form.find('.item_table_body').has('table.paymode_table').first();
        if (!$body.length) $body = $form;
        $body.addClass('mpm-scope');
        $body.find('table.paymode_table tr').each(function () {
            var $tr = $(this);
            if ($tr.children('td.remarks-label').length) {
                $tr.addClass('mpm-inline');
                // the last input cell (Remarks) gets more room
                $tr.children('td:not(.remarks-label)').last().addClass('mpm-wide');
                return;
            }
            if ($tr.find('input, select, button').length) { $tr.addClass('mpm-inputs'); return; }
            // a label row is directly followed (next tbody) by an input row
            var $next = $tr.closest('tbody').next('tbody').find('tr').first();
            if ($next.find('input, select').length) $tr.addClass('mpm-labels');
        });
    }

    function setup(cfg) {
        var $form = $(cfg.form);
        if (!$form.length || $form.data('mpm')) return;
        var $mainMode = $form.find('[name="pay_mode' + cfg.sfx + '"]').first();
        var $mainAmt = $form.find('[name="total_payment_amt' + cfg.sfx + '"]').first();
        if (!$mainMode.length || !$mainAmt.length) return;
        $form.data('mpm', true);

        var options = $mainMode.html();
        var p = cfg.sfx ? 'ref_' : '';   // field prefix for the refund form
        var $anchor = $mainMode.closest('table.paymode_table');
        markLayout($form);
        var $box = $(
            '<div class="mpm-box">' +
            '<div class="mpm-head"><span class="mpm-title">Multi Pay Mode ' + cfg.label + '</span>' +
            '<button type="button" class="mpm-add">+ Add Pay Mode</button></div>' +
            '<table class="mpm-table" style="display:none"><thead><tr>' +
            '<th style="width:16%">Pay Mode</th><th style="width:14%">Amount</th><th>CQ/CC/DC/MB No</th><th>Mobile Number</th>' +
            '<th>Reference</th><th>Bank Name</th><th style="width:40px"></th></tr></thead><tbody></tbody></table>' +
            '<div class="mpm-sum" style="display:none"><span>1st row: <b class="mpm-main">0</b></span>' +
            '<span>Others: <b class="mpm-extra">0</b></span>' +
            '<span>Total ' + cfg.label + ': <b class="mpm-total">0</b></span>' +
            '<span>Max: <b class="mpm-max">0</b></span></div>' +
            '</div>');
        $anchor.after($box);
        var $tbody = $box.find('tbody');

        function maxAmt() {
            var m = $mainAmt.attr('max');
            if (m !== undefined && m !== '' && !isNaN(parseFloat(m))) return Math.abs(num(m));
            return Math.abs(num($form.find('[name="' + cfg.due + '"]').val()));
        }
        function extraSum() {
            var s = 0;
            $tbody.find('.mpm-amt').each(function () { s += num($(this).val()); });
            return s;
        }
        function refresh() {
            var rows = $tbody.children().length;
            $box.find('.mpm-table, .mpm-sum').toggle(rows > 0);
            var main = num($mainAmt.val()), ex = extraSum(), tot = main + ex, mx = maxAmt();
            $box.find('.mpm-main').text(fmt(main));
            $box.find('.mpm-extra').text(fmt(ex));
            $box.find('.mpm-total').text(fmt(tot)).toggleClass('mpm-over', mx > 0 && tot > mx + 0.001);
            $box.find('.mpm-max').text(fmt(mx));
        }
        function toggleRef($tr) {
            var cash = String($tr.find('.mpm-mode').val()) === '1';
            $tr.find('.mpm-ref').toggleClass('mpm-hide', cash);
        }
        function addRow() {
            var $tr = $(
                '<tr>' +
                '<td><select class="form-select pos_inputbox mpm-mode" name="' + p + 'extra_pay_mode[]">' + options + '</select></td>' +
                '<td><input type="number" step="0.01" min="0" class="form-control pos_inputbox mpm-amt" name="' + p + 'extra_pay_amt[]" value="" style="text-align:center" autocomplete="off"></td>' +
                '<td><input type="text" class="form-control pos_inputbox mpm-ref" name="' + p + 'extra_card_info[]"></td>' +
                '<td><input type="text" class="form-control pos_inputbox mpm-ref" name="' + p + 'extra_pay_mob_number[]"></td>' +
                '<td><input type="text" class="form-control pos_inputbox mpm-ref" name="' + p + 'extra_pay_reference[]"></td>' +
                '<td><input type="text" class="form-control pos_inputbox mpm-ref" name="' + p + 'extra_bank_name[]"></td>' +
                '<td><button type="button" class="mpm-del" title="Remove">&times;</button></td>' +
                '</tr>');
            // default: a different mode than the first row (first row is usually Cash)
            var used = String($mainMode.val());
            $tr.find('.mpm-mode').val(used === '1' ? '5' : '1');
            // amount: whatever is still left
            var left = maxAmt() - num($mainAmt.val()) - extraSum();
            if (left > 0) $tr.find('.mpm-amt').val(Math.round(left * 100) / 100);
            $tbody.append($tr);
            toggleRef($tr);
            refresh();
            $tr.find('.mpm-amt').trigger('focus');
        }
        function clearRows() { $tbody.empty(); refresh(); }

        $box.on('click', '.mpm-add', addRow);
        $box.on('click', '.mpm-del', function () { $(this).closest('tr').remove(); refresh(); });
        $box.on('change', '.mpm-mode', function () { toggleRef($(this).closest('tr')); });
        $box.on('input change', '.mpm-amt', refresh);
        $form.on('input change', '[name="total_payment_amt' + cfg.sfx + '"], [name="' + cfg.due + '"]', refresh);

        // Calc fills the 1st row with the full amount: keep the other lines and put only the rest there
        $form.on('click', '.calcBtn', function () {
            setTimeout(function () {
                var ex = extraSum();
                if (ex > 0) {
                    var v = Math.max(num($mainAmt.val()) - ex, 0);
                    $mainAmt.val(Math.round(v * 100) / 100).trigger('input');
                }
                refresh();
            }, 0);
        });

        // a new invoice search (also done after every successful save) starts clean
        $(document).on('click', cfg.search, clearRows);

        // stop the save when the total is more than allowed (server checks it again)
        $form.on('submit', function (e) {
            var ex = extraSum(), mx = maxAmt(), tot = num($mainAmt.val()) + ex;
            var bad = false;
            $tbody.find('.mpm-amt').each(function () { if (num($(this).val()) < 0) bad = true; });
            if (bad || (ex > 0 && mx > 0 && tot > mx + 0.001)) {
                e.preventDefault();
                e.stopImmediatePropagation();
                var msg = bad ? 'Pay amount can not be minus.' : (cfg.label + ' total (' + fmt(tot) + ') is more than ' + fmt(mx) + ' Tk.');
                if (window.toastr) toastr.warning(msg); else alert(msg);
                return false;
            }
        });
        // run our check before the template's own submit handler
        var ev = $._data($form[0], 'events');
        if (ev && ev.submit && ev.submit.length > 1) ev.submit.unshift(ev.submit.pop());

        refresh();
    }

    $(function () {
        injectCss();
        FORMS.forEach(setup);
        // template submit handlers are bound in their own $(function); bind order fix after they ran
        setTimeout(function () {
            FORMS.forEach(function (cfg) {
                var f = $(cfg.form)[0];
                if (!f) return;
                var ev = $._data(f, 'events');
                if (!ev || !ev.submit || ev.submit.length < 2) return;
                for (var i = 0; i < ev.submit.length; i++) {
                    if (ev.submit[i].handler && String(ev.submit[i].handler).indexOf('mpm-amt') !== -1 && i !== 0) {
                        ev.submit.unshift(ev.submit.splice(i, 1)[0]);
                        break;
                    }
                }
            });
        }, 0);
    });
})(window.jQuery);
