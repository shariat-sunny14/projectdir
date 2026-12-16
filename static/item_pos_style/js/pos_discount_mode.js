/*
 * pos_discount_mode.js — discount as "%" or "Amt." (billing + Post Order Update)
 *
 * 1) Bill discount: an "Amt. / %" switch next to "Discount Amt:".
 *    Amt. mode = as before (type the taka, % is shown).
 *    %    mode = type the %, the taka amount is worked out from the bill total.
 * 2) Every item row: a small "৳ / %" button in the Discount cell.
 *    % mode = type the %, the row's discount taka = qty x rate x % / 100
 *    (follows qty / rate changes).
 *
 * Only the screen changes: the form still sends the same discount_amt and
 * item_w_dis[] taka amounts, so saving, receipts and reports are unchanged.
 */
(function ($) {
    'use strict';
    if (!$ || window.PosDiscountMode) { return; }

    var billMode = 'amt';      // 'amt' | 'pct'
    var billPct = '';          // what the user typed in % mode

    function num(v) { v = parseFloat(v); return isFinite(v) ? v : 0; }
    function r2(v) { return Math.round(v * 100) / 100; }
    function clean(v) { return String(r2(v)).replace(/\.0+$/, ''); }

    function css() {
        if (document.getElementById('pdm-css')) { return; }
        var st = document.createElement('style');
        st.id = 'pdm-css';
        st.textContent = [
            '.pdm-btn{flex:0 0 auto;display:inline-flex;align-items:center;justify-content:center;gap:0;height:30px;min-width:34px;padding:0 7px;margin:0;border:1px solid #b9dcd4;border-radius:8px;background:#ecf7f4;color:#0f6b61;font-weight:800;font-size:12.5px;line-height:1;cursor:pointer;user-select:none;transition:background .12s,color .12s,border-color .12s;}',
            '.pdm-btn:hover{border-color:#14998b;}',
            '.pdm-btn.is-pct{background:#fff4d6;border-color:#f0c35a;color:#9a5d00;}',
            '.pdm-btn:focus-visible{outline:0;box-shadow:0 0 0 3px rgba(20,153,139,.22);}',
            /* bill level: segmented Amt. | % switch */
            '.pdm-bill-box{display:flex !important;align-items:center;gap:4px;min-width:0;}',
            '.pdm-bill-box > input{flex:1 1 auto;min-width:0;width:auto !important;}',
            /* Amt. box wide, % box small (the taka box is the one used most) */
            '.pdm-bill-box{flex:1 1 auto !important;width:auto !important;max-width:none !important;}',
            '.pdm-perc-box{flex:0 0 92px !important;width:92px !important;max-width:92px !important;}',
            '.pdm-perc-box > input{text-align:center;}',
            '.pdm-seg{flex:0 0 auto;display:inline-flex;align-self:center;padding:2px;margin:0;border:1px solid #cfe3df;border-radius:9px;background:#f1f6f5;}',
            '.pdm-seg button{height:26px;padding:0 7px;border:0;border-radius:7px;background:transparent;color:#5b6f6b;font-weight:700;font-size:11.5px;cursor:pointer;}',
            '.pdm-seg button.on{background:#fff;color:#0f6b61;box-shadow:0 1px 3px rgba(16,32,29,.15);}',
            '.pdm-seg button.on.pct{color:#9a5d00;}',
            '.pdm-active-in{background:#fffbea !important;border-color:#f0c35a !important;}',
            '.pdm-calc-in{background:#f5f9f8 !important;color:#475569 !important;}',
            /* row level */
            'td.item_w_dis .pdm-cell{display:flex;align-items:center;gap:4px;width:95%;margin:0 auto;}',
            'td.item_w_dis .pdm-cell > input{flex:1 1 auto;min-width:0;width:auto !important;}',
            'td.item_w_dis .pdm-pct{display:none;}',
            'tr.pdm-row-pct td.item_w_dis .pdm-pct{display:block;background:#fffbea !important;border-color:#f0c35a !important;}',
            'tr.pdm-row-pct td.item_w_dis .item_w_dis_input{display:none !important;}',
            'td.item_w_dis .pdm-amt-note{display:none;font-size:10.5px;color:#9a5d00;font-weight:700;margin-top:2px;white-space:nowrap;}',
            'tr.pdm-row-pct td.item_w_dis .pdm-amt-note{display:block;}'
        ].join('\n');
        document.head.appendChild(st);
    }

    /* ------------------------------------------------------------ item rows */
    function rowBase(tr) {
        var $tr = $(tr);
        return num($tr.find('[name="item_price[]"]').val()) * Math.max(num($tr.find('[name="sales_qty[]"]').val()), 0);
    }

    function enhanceRow(tr) {
        if (!tr || tr.nodeType !== 1 || tr.tagName !== 'TR' || tr._pdm) { return; }
        var $td = $(tr).children('td.item_w_dis').first();
        var $amt = $td.find('input.item_w_dis_input').first();
        if (!$amt.length) { return; }
        tr._pdm = true;
        var $cell = $('<div class="pdm-cell"></div>');
        var $pct = $('<input type="number" class="form-control text-center pos_salesDisInput pdm-pct" min="0" max="100" step="any" autocomplete="off" placeholder="%" title="Discount %">');
        var $btn = $('<button type="button" class="pdm-btn" title="Discount type: taka (Amt.) / percent (%)">৳</button>');
        $amt.before($cell);
        $cell.append($amt, $pct, $btn);
        $cell.after('<div class="pdm-amt-note"></div>');
    }

    function setRowMode(tr, mode) {
        var $tr = $(tr), $btn = $tr.find('.pdm-btn'), $pct = $tr.find('.pdm-pct'), $amt = $tr.find('input.item_w_dis_input');
        if (mode === 'pct') {
            var base = rowBase(tr);
            var amt = num($amt.val());
            $pct.val(base > 0 && amt > 0 ? clean(amt / base * 100) : '');
            $tr.addClass('pdm-row-pct');
            $btn.addClass('is-pct').text('%');
            setTimeout(function () { $pct.trigger('focus'); }, 0);
        } else {
            $tr.removeClass('pdm-row-pct');
            $btn.removeClass('is-pct').text('৳');
        }
        runCalc();
    }

    function syncRows() {
        $('#mytbody > tr.pdm-row-pct').each(function () {
            var pct = Math.min(Math.max(num($(this).find('.pdm-pct').val()), 0), 100);
            var amt = r2(rowBase(this) * pct / 100);
            $(this).find('input.item_w_dis_input').val(amt);
            $(this).find('.pdm-amt-note').text('= ' + amt.toLocaleString('en-US') + ' ৳');
        });
    }

    /* ------------------------------------------------------------ bill discount */
    function buildBill() {
        var $amt = $('#discount_amt'), $perc = $('#discount_perc');
        if (!$amt.length || !$perc.length || $('#pdm-seg').length) { return; }
        var $seg = $('<span class="pdm-seg" id="pdm-seg" title="Discount type"><button type="button" data-m="amt" class="on">Amt.</button><button type="button" data-m="pct" class="pct">%</button></span>');
        // the switch sits INSIDE the Discount box (before the input), so the row keeps its old width
        $amt.before($seg);
        $amt.parent().addClass('pdm-bill-box');
        $perc.parent().addClass('pdm-perc-box');
        $seg.on('click', 'button', function () { setBillMode($(this).data('m')); });
        $perc.on('input', function () {
            if (billMode !== 'pct') { return; }
            billPct = $(this).val();
            runCalc();
        }).on('focus', function () { if (billMode === 'pct' && $(this).val() === '0') { $(this).val(''); } });
        paintBill();
    }

    function paintBill() {
        var $amt = $('#discount_amt'), $perc = $('#discount_perc'), pct = billMode === 'pct';
        $('#pdm-seg button').each(function () { $(this).toggleClass('on', $(this).data('m') === billMode); });
        $amt.prop('readonly', pct).toggleClass('pdm-calc-in', pct).toggleClass('pdm-active-in', false);
        $perc.prop('readonly', !pct).toggleClass('pdm-active-in', pct).toggleClass('pdm-calc-in', !pct);
        $('label[for="discount_amt"]').first().contents().filter(function () { return this.nodeType === 3 && this.nodeValue.trim(); })
            .first().each(function () { this.nodeValue = pct ? ' Discount %: ' : ' Discount Amt: '; });
    }

    function setBillMode(m) {
        if (m === billMode) { return; }
        if (m === 'pct') {
            var actual = num($('[name="actual_amount"]').val()), amt = num($('#discount_amt').val());
            billPct = actual > 0 && amt > 0 ? clean(amt / actual * 100) : '';
        }
        billMode = m;
        paintBill();
        runCalc();
        if (m === 'pct') {
            $('#discount_perc').val(billPct);
            setTimeout(function () { $('#discount_perc').trigger('focus'); }, 0);
        }
    }

    /* ------------------------------------------------------------ calc hook */
    var orig = null, busy = false;
    function runCalc() { if (typeof window.calc === 'function') { window.calc(); } }

    function hookCalc() {
        if (orig || typeof window.calc !== 'function') { return !!orig; }
        orig = window.calc;
        window.calc = function () {
            if (busy) { return orig.apply(this, arguments); }
            busy = true;
            try {
                syncRows();
                if (billMode === 'pct') {
                    orig.apply(this, arguments);                     // 1st run: bill total after row discounts
                    var actual = num($('[name="actual_amount"]').val());
                    var pct = Math.min(Math.max(num(billPct), 0), 100);
                    $('#discount_amt').val(Math.round(actual * pct / 100));
                }
                var r = orig.apply(this, arguments);
                if (billMode === 'pct') { $('#discount_perc').val(billPct); }
                return r;
            } finally { busy = false; }
        };
        return true;
    }

    $(function () {
        css();
        if (!hookCalc()) { var n = 0, t = setInterval(function () { if (hookCalc() || ++n > 40) { clearInterval(t); } }, 250); }
        buildBill();
        $('#mytbody > tr').each(function () { enhanceRow(this); });
        var tb = document.getElementById('mytbody');
        if (tb) {
            new MutationObserver(function (muts) {
                muts.forEach(function (m) { for (var i = 0; i < m.addedNodes.length; i++) { enhanceRow(m.addedNodes[i]); } });
            }).observe(tb, { childList: true });
        }
        $(document)
            .on('click', '#mytbody .pdm-btn', function () {
                var tr = $(this).closest('tr')[0];
                setRowMode(tr, $(tr).hasClass('pdm-row-pct') ? 'amt' : 'pct');
            })
            .on('input', '#mytbody .pdm-pct', function () { runCalc(); })
            .on('focus', '#mytbody .pdm-pct', function () { if ($(this).val() === '0') { $(this).val(''); } })
            // some pages bind calc() to qty / rate before this file loads (old copy of calc):
            // run once more so a % discount follows the new qty / rate
            .on('input change', '#mytbody [name="sales_qty[]"], #mytbody [name="item_price[]"]', function () {
                if (billMode === 'pct' || $(this).closest('tr').hasClass('pdm-row-pct')) { runCalc(); }
            });
    });

    window.PosDiscountMode = { sync: syncRows };
})(window.jQuery);
