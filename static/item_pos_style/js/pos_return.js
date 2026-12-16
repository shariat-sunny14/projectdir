/* Item return on the billing form.
 *
 * Every item row gets a "Return" checkbox next to the X button (inside the same OPT. cell, so no column is
 * added and the theme's layout script is not disturbed) and a hidden is_return[] input that lines up with
 * item_id[]. A ticked row:
 *   - turns red and its total counts as minus in calc() (net bill = sales - return)
 *   - shows a store picker; the picked store goes into the row's store_id[] (stock is added back there)
 * The page's calc() calls PosReturn.sign(row), PosReturn.fixShares() and PosReturn.afterCalc();
 * the page's submit handler calls PosReturn.validate() (a return row must have a store).
 */
(function ($) {
    'use strict';
    if (!$ || window.PosReturn) { return; }

    var TBODY = '#mytbody';
    var storeCache = {};

    function css() {
        if (document.getElementById('pos-return-css')) { return; }
        var st = document.createElement('style');
        st.id = 'pos-return-css';
        st.textContent = [
            '.pos-ret-wrap{display:inline-flex;align-items:center;gap:3px;margin-left:6px;cursor:pointer;vertical-align:middle;font-size:11px;font-weight:700;color:#b42318;user-select:none;}',
            '.pos-ret-wrap input{width:16px;height:16px;margin:0;cursor:pointer;accent-color:#d92d20;}',
            '#mytbody tr.pos-return-row, #mytbody tr.pos-return-row td{background:#fff1f0 !important;}',
            '#mytbody tr.pos-return-row .product_total{color:#d92d20 !important;font-weight:700;}',
            '.pos-ret-store{margin-top:4px;height:30px;font-size:12px;padding:2px 6px;border:1px solid #f04438;border-radius:6px;width:100%;background:#fff;color:#b42318;}',
            '.pos-ret-tag{display:inline-block;margin-top:3px;font-size:10px;font-weight:700;color:#fff;background:#d92d20;border-radius:4px;padding:0 5px;}',
            '#pos-return-summary{display:none;margin:6px 0;padding:6px 10px;border-radius:8px;background:#fff1f0;border:1px solid #fda29b;color:#b42318;font-weight:700;font-size:13px;}'
        ].join('\n');
        document.head.appendChild(st);
    }

    function isReturn(tr) { return $(tr).hasClass('pos-return-row'); }

    function orgId() { return $('#id_org').val() || ''; }

    function loadStores(cb) {
        var org = orgId();
        if (storeCache[org]) { cb(storeCache[org]); return; }
        $.getJSON('/pos_return_stores/', { org_id: org }).done(function (r) {
            storeCache[org] = (r && r.stores) || [];
            cb(storeCache[org]);
        }).fail(function () {
            // fall back to the stores of the Cash Point list
            var list = [];
            $('#cash_point option').each(function () {
                if (this.value) { list.push({ store_id: this.value, store_name: $(this).text() }); }
            });
            cb(list);
        });
    }

    function storeInput(tr) { return $(tr).find('input[name="store_id[]"]').first(); }

    function showStorePicker(tr) {
        var $tr = $(tr);
        var $store = storeInput(tr);
        if (!$store.length) { return; }
        if ($tr.data('ret-orig-store') === undefined) { $tr.data('ret-orig-store', $store.val()); }
        var $host = $tr.find('input[name="item_names[]"]').first().parent();
        if (!$host.length) { $host = $tr.find('.itemAdd_del_btn, .posupItemdelBtn').parent(); }
        var $sel = $('<select class="pos-ret-store" title="Return item kon store e jabe"></select>');
        var $wrap = $('<div class="pos-ret-store-wrap"><span class="pos-ret-tag">RETURN</span></div>').append($sel);
        $host.append($wrap);
        loadStores(function (stores) {
            var cur = String($tr.data('ret-orig-store') || '');
            $sel.empty().append('<option value="">-- Return Store --</option>');
            $.each(stores, function (_, s) {
                $sel.append($('<option>', { value: s.store_id, text: s.store_name, selected: String(s.store_id) === cur }));
            });
            if (!$sel.val() && cur) { $sel.append($('<option>', { value: cur, text: 'Current store', selected: true })); }
            $store.val($sel.val() || cur);
        });
        $sel.on('change', function () { $store.val(this.value || $tr.data('ret-orig-store')); });
    }

    function hideStorePicker(tr) {
        var $tr = $(tr);
        $tr.find('.pos-ret-store-wrap').remove();
        if ($tr.data('ret-orig-store') !== undefined) { storeInput(tr).val($tr.data('ret-orig-store')); }
    }

    function setReturn(tr, on) {
        var $tr = $(tr);
        $tr.toggleClass('pos-return-row', !!on);
        $tr.find('input[name="is_return[]"]').val(on ? '1' : '0');
        if (on) { showStorePicker(tr); } else { hideStorePicker(tr); }
        if (typeof window.calc === 'function') { window.calc(); }
    }

    function decorate(tr) {
        var $tr = $(tr);
        if (tr.nodeName !== 'TR' || $tr.data('ret-ready')) { return; }
        var $del = $tr.find('.itemAdd_del_btn, .posupItemdelBtn').first();
        if (!$del.length || !$tr.find('input[name="item_id[]"]').length) { return; }
        $tr.data('ret-ready', 1);
        if (!$tr.find('input[name="is_return[]"]').length) {
            $del.after('<input type="hidden" name="is_return[]" value="0">');
        }
        var $lbl = $('<label class="pos-ret-wrap" title="Return item (tick korle ei item return hobe)"><input type="checkbox" class="pos-ret-chk"><span>R</span></label>');
        $del.after($lbl);
    }

    function scan() { $(TBODY).children('tr').each(function () { decorate(this); }); }

    function summaryBox() {
        var $b = $('#pos-return-summary');
        if (!$b.length) {
            $b = $('<div id="pos-return-summary"></div>');
            var $anchor = $('#POS-field, #POSUP_field').first();
            if ($anchor.length) { $anchor.after($b); }
        }
        return $b;
    }

    var PosReturn = {
        isReturn: isReturn,
        // +1 for a sold row, -1 for a return row: multiply the row total with it in calc()
        sign: function (tr) { return isReturn(tr) ? -1 : 1; },
        // bill discount / VAT share only on the sold rows; return rows carry 0
        fixShares: function () {
            var $rows = $(TBODY).children('tr');
            var $sales = $rows.filter(function () { return !isReturn(this); });
            var disc = parseFloat($('[name="total_discount"]').first().val()) || 0;
            var vat = parseFloat($('[name="vat_amount"]').first().val()) || 0;
            var n = $sales.length || 1;
            $rows.filter(function () { return isReturn(this); }).find('[name="gross_dis[]"], [name="gross_vat_tax[]"]').val('0');
            $sales.find('[name="gross_dis[]"]').val((disc / n).toFixed(3));
            $sales.find('[name="gross_vat_tax[]"]').val((vat / n).toFixed(3));
        },
        afterCalc: function () {
            // cash out charge rows in the Bill Summary (pos_extras.js), after calc() has written its totals
            if (window.PosExtras && PosExtras.afterCalc) { setTimeout(PosExtras.afterCalc, 0); }
            var sales = 0, ret = 0, rq = 0, sq = 0;
            $(TBODY).children('tr').each(function () {
                var p = parseFloat($(this).find('[name="item_price[]"]').val()) || 0;
                var q = parseFloat($(this).find('[name="sales_qty[]"]').val()) || 0;
                var d = parseFloat($(this).find('[name="item_w_dis[]"]').val()) || 0;
                if (isReturn(this)) { ret += p * q - d; rq += q; } else { sales += p * q - d; sq += q; }
            });
            if ($('.sum_qty_total').length) { $('.sum_qty_total').val(sq - rq); }
            var $b = summaryBox();
            if (ret <= 0) { $b.hide(); return; }
            var net = parseFloat($('[name="total_amount"]').first().val()) || 0;
            var html = 'Sales: ' + sales.toFixed(0) + ' &nbsp;|&nbsp; Return (-): ' + ret.toFixed(0) + ' &nbsp;|&nbsp; Net Bill: ' + net.toFixed(0);
            var due = parseFloat($('[name="due_amount"]').first().val());
            if (!isNaN(due) && due < 0) { html += ' &nbsp;&rarr;&nbsp; Customer ke ferot (Refund): ' + Math.abs(due).toFixed(0) + ' Tk'; }
            $b.html(html).show();
        },
        // a saved return row loaded on Post Order Update: tick it and keep its store
        markReturn: function (tr, storeId) {
            decorate(tr);
            var $tr = $(tr);
            if (storeId !== undefined && storeId !== null) { $tr.data('ret-orig-store', String(storeId)); }
            $tr.find('.pos-ret-chk').prop('checked', true);
            setReturn(tr, true);
        },
        validate: function () {
            var ok = true;
            $(TBODY).children('tr.pos-return-row').each(function () {
                var $sel = $(this).find('.pos-ret-store');
                if ($sel.length && !$sel.val()) { ok = false; $sel.css('background', '#fee4e2'); }
            });
            if (!ok && window.toastr) { toastr.warning('Return item er jonno Store select korun.'); }
            return ok;
        }
    };
    window.PosReturn = PosReturn;

    $(function () {
        css();
        scan();
        var tb = document.querySelector(TBODY);
        if (tb && window.MutationObserver) {
            new MutationObserver(function () { scan(); }).observe(tb, { childList: true });
        }
        $(document).on('change', TBODY + ' .pos-ret-chk', function () { setReturn($(this).closest('tr')[0], this.checked); });
        // form reset / bill saved: summary off
        $(document).on('reset', '#pos-form, #Grocery-form, #posup-form', function () { $('#pos-return-summary').hide(); });
    });
})(window.jQuery);
