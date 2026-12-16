/* Branch wise stock guard on the billing form (board / sanitary / grocery / pharmacy / default POS).
 *
 * branchslist.allow_negative_stock (Branch setup, "Allow Negative Stock Billing"):
 *   true  -> stock 0 / minus holeo billing cholbe
 *   false -> stock er beshi qty bill kora jabe na
 *
 * The flag is read from /get_branch_wise_discount_vat_tax/ whenever the Branch select changes.
 * While blocking:
 *   - a sold row whose stock is 0 or less is taken off the list as soon as it is added
 *   - the page's submit handler calls PosStockGuard.validate(): bill qty per item + store <= stock
 * While allowed: the qty box's max (= stock) is dropped so the qty can go above stock.
 * The server checks the same rule again on save (item_pos/stock_guard.py).
 */
(function ($) {
    'use strict';
    if (!$ || window.PosStockGuard) { return; }

    var TBODY = '#mytbody';
    var BRANCH = '#id_branchs';
    var state = { blocks: false, branch: null };

    function num(v) { var n = parseFloat(v); return isNaN(n) ? 0 : n; }
    function isReturnRow(tr) { return !!(window.PosReturn && PosReturn.isReturn(tr)); }
    // pasting item: never in stock itself (its components leave the store at delivery)
    function isPastingRow(tr) {
        var id = $(tr).find('input[name="item_id[]"]').val();
        return !!(window.PosPasting && id && PosPasting.isPasting(id));
    }
    function warn(msg) { if (window.toastr) { toastr.warning(msg); } else { console.warn(msg); } }

    function rowInfo(tr) {
        var $tr = $(tr);
        return {
            itemId: $tr.find('input[name="item_id[]"]').val(),
            storeId: $tr.find('input[name="store_id[]"]').val(),
            qty: num($tr.find('input[name="sales_qty[]"]').val()),
            stock: num($tr.find('input[name="stock_qty[]"]').val()),
            // default POS allows stock + extended_stock and puts that in the qty box's max
            limit: Math.max(num($tr.find('input[name="stock_qty[]"]').val()), num($tr.find('input[name="sales_qty[]"]').attr('max'))),
            name: $tr.attr('data-item-name') || $.trim($tr.find('input[name="item_names[]"]').val() || '') || $.trim($tr.children('td').eq(1).text())
        };
    }

    function loadFlag() {
        var branchId = $(BRANCH).val();
        if (!branchId) { return; }
        state.branch = branchId;
        $.getJSON('/get_branch_wise_discount_vat_tax/', { branch_id: branchId }).done(function (r) {
            if (String(state.branch) !== String(branchId)) { return; }
            state.blocks = !!(r && r.block_zero_stock);
            window.POS_ALLOW_NEG_STOCK = !state.blocks;
            sweep();
        });
    }

    // a sold row with no stock: take it off the list (only while blocking)
    function checkNewRow(tr) {
        if (!state.blocks || tr.nodeName !== 'TR' || isReturnRow(tr) || isPastingRow(tr)) { return; }
        var info = rowInfo(tr);
        if (!info.itemId || !$(tr).find('input[name="stock_qty[]"]').length) { return; }
        if (info.limit <= 0) {
            warn('এই আইটেমের স্টক শূন্য (০)। এই ব্রাঞ্চে স্টক ছাড়া বিল করা যাবে না।');
            $(tr).remove();
            if (typeof window.calc === 'function') { window.calc(); }
        }
    }

    function sweep() {
        // allowed: drop the max = stock limit on qty boxes
        if (!state.blocks) { $(TBODY).find('input[name="sales_qty[]"][max]').removeAttr('max'); }
    }

    var PosStockGuard = {
        blocks: function () { return state.blocks; },
        validate: function () {
            if (!state.blocks) { return true; }
            var want = {}, bad = [];
            $(TBODY).children('tr').each(function () {
                if (isReturnRow(this) || isPastingRow(this)) { return; }
                var info = rowInfo(this);
                if (!info.itemId || info.qty <= 0) { return; }
                var key = info.itemId + '|' + (info.storeId || '');
                if (!want[key]) { want[key] = { qty: 0, stock: info.limit, name: info.name, rows: [] }; }
                want[key].qty += info.qty;
                want[key].stock = Math.max(want[key].stock, info.limit);
                want[key].rows.push(this);
            });
            $.each(want, function (_, w) {
                if (w.qty > w.stock + 1e-9) {
                    bad.push(w.name + ' (Stock: ' + Math.max(w.stock, 0) + ', Qty: ' + w.qty + ')');
                    $(w.rows).find('input[name="sales_qty[]"]').css('background', '#fee4e2');
                }
            });
            if (bad.length) {
                warn('Stock er beshi billing allow na: ' + bad.join(', '));
                return false;
            }
            return true;
        }
    };
    window.PosStockGuard = PosStockGuard;
    window.POS_ALLOW_NEG_STOCK = true;  // until the branch flag arrives

    $(function () {
        $(document).on('change', BRANCH, loadFlag);
        loadFlag();
        var tb = document.querySelector(TBODY);
        if (tb && window.MutationObserver) {
            new MutationObserver(function (muts) {
                muts.forEach(function (m) {
                    Array.prototype.forEach.call(m.addedNodes, function (n) {
                        // let the page finish filling the row first
                        setTimeout(function () { checkNewRow(n); }, 0);
                    });
                });
                sweep();
            }).observe(tb, { childList: true });
        }
        // allowed: qty may go above stock, so no max on the box being typed in
        $(document).on('focusin', TBODY + ' input[name="sales_qty[]"]', function () {
            if (!state.blocks) { this.removeAttribute('max'); }
            $(this).css('background', '');
        });
    });
})(window.jQuery);
