/* Pasting item on the Delivery Chalan page (update_delivery_chalan.html).
 *
 * getDeliveryChalanDataAPI sends, for a pasting row, is_pasting + pasting_components
 * (component, qty per unit, stores with stock) + pasting_delivered (what already left the stores).
 * The pasting item itself is never in a store: only its components leave stock, at delivery.
 *
 * Under the pasting row each component gets a line: Out Qty (filled with qty per unit x pending qty,
 * editable) and a store. The + button clones a component line so the same component can leave
 * from more than one store. Each line posts pasting_store[] = "invdtl_id|component_item_id|store_id|qty".
 */
(function ($) {
    'use strict';
    if (!$ || window.PastingChalan) { return; }

    var TBODY = '#chalandtlTb';

    function num(v) { var n = parseFloat(v); return isNaN(n) ? 0 : n; }
    function r4(v) { return Math.round(num(v) * 10000) / 10000; }
    function esc(v) { return $('<div>').text(v == null ? '' : v).html(); }


    var CSS = '' +
        '#chalandtlTb tr.pasting-sub > td, #chalandtlTb tr.pasting-sub tr > *{background:transparent !important; box-shadow:none !important; --bs-table-accent-bg:transparent !important;}' +
        '.pcx{position:relative; margin:2px 0 6px; border:1px solid #cdeee6; border-radius:14px; background:linear-gradient(180deg,#ffffff 0%,#f6fcfa 100%); box-shadow:0 6px 18px -10px rgba(15,118,110,.35); overflow:hidden;}' +
        '.pcx:before{content:""; position:absolute; left:0; top:0; bottom:0; width:4px; background:linear-gradient(180deg,#14b8a6,#0f766e);}' +
        '.pcx-head{display:flex; align-items:center; gap:12px; padding:12px 16px 10px 20px; border-bottom:1px dashed #d5efe8;}' +
        '.pcx-ico{flex:0 0 38px; height:38px; border-radius:11px; background:linear-gradient(135deg,#14b8a6,#0f766e); color:#fff; display:flex; align-items:center; justify-content:center; font-size:20px; box-shadow:0 4px 10px -4px rgba(15,118,110,.6);}' +
        '.pcx-title{font-size:14px; font-weight:700; color:#0f3d3a; line-height:1.3; text-align:left;}' +
        '.pcx-title .pcx-x{display:inline-block; margin-left:6px; padding:1px 9px; border-radius:20px; background:#0f766e; color:#fff; font-size:12px;}' +
        '.pcx-sub{font-size:12.5px; color:#64748b; margin-top:2px; text-align:left;}' +
        '.pcx-pill{margin-left:auto; padding:4px 12px; border-radius:20px; font-size:12px; font-weight:700; white-space:nowrap;}' +
        '.pcx-pill.done{background:#dcfce7; color:#15803d;} .pcx-pill.todo{background:#fef3c7; color:#b45309;}' +
        '.pcx-body{padding:8px 16px 12px 20px;}' +
        '.pcx-sec{display:flex; align-items:center; gap:6px; font-size:13px; font-weight:700; color:#0f766e; text-transform:none; margin:6px 0 6px;}' +
        '.pcx-sec .bx{font-size:16px;}' +
        '.pcx-tbl{width:100%; border-collapse:separate; border-spacing:0 6px; font-size:13px;}' +
        '.pcx-tbl thead th{font-size:12px; font-weight:700; color:#94a3b8; letter-spacing:.3px; padding:0 10px; text-align:left; border:none !important;}' +
        '.pcx-tbl tbody td{background:#fff !important; padding:8px 10px; border-top:1px solid #e6f2ef !important; border-bottom:1px solid #e6f2ef !important; vertical-align:middle; text-align:left;}' +
        '.pcx-tbl tbody td:first-child{border-left:1px solid #e6f2ef !important; border-radius:10px 0 0 10px;}' +
        '.pcx-tbl tbody td:last-child{border-right:1px solid #e6f2ef !important; border-radius:0 10px 10px 0;}' +
        '.pcx-tbl tr.pc-clone td{background:#f8fafc !important;}' +
        '.pcx-name{font-weight:600; color:#1e293b;} .pcx-no{display:inline-block; margin-left:6px; padding:0 6px; border-radius:6px; background:#f1f5f9; color:#64748b; font-size:11px; font-weight:500;}' +
        '.pcx-chip{display:inline-flex; align-items:center; gap:5px; padding:3px 10px; border-radius:20px; font-size:12px; font-weight:600; white-space:nowrap;}' +
        '.pcx-chip.qty{background:#ecfdf5; color:#047857; border:1px solid #a7f3d0;}' +
        '.pcx-chip.per{background:#f1f5f9; color:#334155;}' +
        '.pcx-chip.store{background:#eff6ff; color:#1d4ed8; border:1px solid #bfdbfe;}' +
        '.pcx-chip.ok{background:#dcfce7; color:#15803d;}' +
        '.pcx-qtybox{display:flex; align-items:center; gap:6px;}' +
        '.pcx-qtybox input{height:32px; width:96px; text-align:center; font-weight:700; font-size:13px; border-radius:8px !important;}' +
        '.pcx-tbl select.pc-store{height:32px; font-size:12px; border-radius:8px !important;}' +
        '.pcx-btn{width:30px; height:30px; padding:0; border-radius:8px; display:inline-flex; align-items:center; justify-content:center;}' +
        '.pcx-sum{font-size:11px; margin-top:2px;}' +
        '.pcx-empty{padding:10px 12px; border-radius:10px; background:#fef2f2; color:#b91c1c; font-size:12px; font-weight:600;}' +
        '.pcx-hist{display:inline-block; margin-left:8px; padding:1px 8px; border-radius:20px; background:#ccfbf1; color:#0f766e; font-size:11px; font-weight:700;}';

    function injectCss() {
        if (document.getElementById('pcx-style')) { return; }
        var st = document.createElement('style'); st.id = 'pcx-style'; st.textContent = CSS;
        document.head.appendChild(st);
    }

    function rowsOf(invdtl) {
        return $(TBODY).find('tr.chalan-row').filter(function () {
            return String($(this).find('input[name="invdtl_id[]"]').val()) === String(invdtl);
        });
    }

    function deliveryQty(invdtl) {
        var total = 0;
        rowsOf(invdtl).each(function () {
            var inp = $(this).find('.delivery_qty_input')[0];
            if (inp && !inp.disabled) { total += num(inp.value); }
        });
        return total;
    }

    // keep the hidden pasting_store[] of a line in step with its store + qty, colour qty over stock
    function sync($line) {
        var stock = num($line.find('.pc-store option:selected').attr('data-stock'));
        var qty = $line.find('.pc-qty').val();
        $line.find('.pc-qty').css('color', num(qty) > stock ? '#dc2626' : '#0f766e');
        $line.find('.pc-post').val($line.attr('data-invdtl') + '|' + $line.attr('data-comp') + '|' +
            $line.find('.pc-store').val() + '|' + (qty === '' ? '0' : qty));
        summary($line.attr('data-invdtl'), $line.attr('data-comp'));
    }

    // "mot X / dorkar Y" for a component (sum of its lines)
    function summary(invdtl, comp) {
        var $lines = $(TBODY).find('tr.pc-line[data-invdtl="' + invdtl + '"][data-comp="' + comp + '"]');
        var total = 0;
        $lines.each(function () { total += num($(this).find('.pc-qty').val()); });
        var need = num($lines.first().attr('data-need'));
        var $s = $lines.first().find('.pc-sum');
        if ($lines.length > 1 || r4(total) !== r4(need)) {
            $s.html('মোট ' + r4(total) + ' / হিসাবে ' + r4(need)).css('color', r4(total) === r4(need) ? '#64748b' : '#b45309');
        } else {
            $s.html('');
        }
    }

    function storeSelect(c, pickId) {
        var opts = '';
        $.each(c.stores || [], function (_, s) {
            var sel = pickId != null ? String(s.store_id) === String(pickId) : s.selected;
            opts += '<option value="' + s.store_id + '" data-stock="' + num(s.stock_qty) + '"' + (sel ? ' selected' : '') + '>' +
                esc(s.store_name) + ' (Stock: ' + num(s.stock_qty) + ')</option>';
        });
        return '<select class="form-control item_inputbox pc-store" style="height:1.9rem; font-size:12px;">' + opts + '</select>';
    }

    function lineHtml(d, c, need, isClone, qty, pickStore) {
        return '<tr class="pc-line' + (isClone ? ' pc-clone' : '') + '" data-invdtl="' + d.invdtl_id + '" data-comp="' + c.component_item_id + '"' +
            ' data-per="' + num(c.qty_per_unit) + '" data-need="' + need + '">' +
            '<td>' + (isClone
                ? '<span style="color:#94a3b8; padding-left:14px;">&#8627; ' + esc(c.item_name) + ' <small>(অন্য স্টোর)</small></span>'
                : '<span class="pcx-name">' + esc(c.item_name) + '</span><span class="pcx-no">' + esc(c.item_no) + '</span><div class="pc-sum pcx-sum"></div>') +
            '</td>' +
            '<td style="text-align:center;">' + (isClone ? '' : '<span class="pcx-chip per">' + num(c.qty_per_unit) + ' ' + esc(c.uom_name) + '</span>') + '</td>' +
            '<td><div class="pcx-qtybox">' +
            '<input type="number" class="form-control pos_inputbox pc-qty" min="0" step="any" value="' + r4(qty) + '">' +
            '<small style="color:#64748b">' + esc(c.uom_name) + '</small></div></td>' +
            '<td>' + storeSelect(c, pickStore) +
            '<input type="hidden" name="pasting_store[]" class="pc-post"></td>' +
            '<td style="text-align:center;">' + (isClone
                ? '<button type="button" class="btn btn-danger text-white pcx-btn pc-del" title="বাদ দিন"><i class="bx bx-x"></i></button>'
                : '<button type="button" class="btn btn-success text-white pcx-btn pc-clone-btn" title="অন্য স্টোর থেকেও নিন"><i class="bx bx-list-plus"></i></button>') +
            '</td></tr>';
    }

    function deliveredBox(d) {
        var list = d.pasting_delivered || [];
        if (!list.length) { return ''; }
        var lines = '';
        $.each(list, function (_, r) {
            lines += '<tr>' +
                '<td><i class="bx bx-check-circle" style="color:#16a34a; font-size:16px; vertical-align:-3px;"></i> <span class="pcx-name">' + esc(r.item_name) + '</span><span class="pcx-no">' + esc(r.item_no) + '</span></td>' +
                '<td><span class="pcx-chip qty">' + num(r.qty) + ' ' + esc(r.uom_name) + '</span></td>' +
                '<td><span class="pcx-chip store"><i class="bx bx-store-alt"></i> ' + esc(r.store_name) + '</span></td></tr>';
        });
        return '<div class="pcx-sec"><i class="bx bx-check-double"></i> আগের ডেলিভারিতে স্টোর থেকে যা বের হয়েছে</div>' +
            '<table class="pcx-tbl"><thead><tr><th>উপকরণ</th><th style="width:18%;">বের হয়েছে</th><th style="width:34%;">কোন স্টোর থেকে</th></tr></thead>' +
            '<tbody>' + lines + '</tbody></table>';
    }

    var compsByKey = {};

    function render(details) {
        injectCss();
        $(TBODY).find('tr.pasting-sub').remove();
        compsByKey = {};
        $.each(details || [], function (_, d) {
            if (!d.is_pasting) { return; }
            var $rows = rowsOf(d.invdtl_id);
            if (!$rows.length) { return; }
            var $main = $rows.not('.cloned-row').first();
            var done = $main.find('.delivery_qty_input').prop('disabled');
            var q = deliveryQty(d.invdtl_id);
            var comps = d.pasting_components || [];
            var body = '';

            if (!done) {
                if (!comps.length) {
                    body += '<div class="pcx-empty"><i class="bx bx-error-circle"></i> এই পেস্টিং আইটেমের কোনো উপকরণ নেই। ' +
                        'Pasting Item Mapping বা Post Order Update থেকে উপকরণ যোগ না করলে ডেলিভারি হবে না।</div>';
                } else {
                    var lines = '';
                    $.each(comps, function (_, c) {
                        compsByKey[d.invdtl_id + '|' + c.component_item_id] = { d: d, c: c };
                        // what is still to go out for this component (sold x per unit - already out);
                        // 0 is allowed: that component (and so the pasting item) stays pending
                        var need = (d.sales_qty != null)
                            ? Math.max(r4(num(c.qty_per_unit) * num(d.sales_qty) - num(c.delivered_qty)), 0)
                            : r4(num(c.qty_per_unit) * q);
                        lines += lineHtml(d, c, need, false, need, null);
                    });
                    body += '<div class="pcx-sec"><i class="bx bx-package"></i> এই ডেলিভারিতে স্টোর থেকে যা বের হবে</div>' +
                        '<table class="pcx-tbl"><thead><tr>' +
                        '<th>উপকরণ</th><th style="width:12%; text-align:center;">প্রতি ১টিতে</th>' +
                        '<th style="width:16%;">বের হবে</th><th style="width:30%;">কোন স্টোর থেকে</th><th style="width:6%;"></th></tr></thead>' +
                        '<tbody>' + lines + '</tbody></table>';
                }
            }
            body += deliveredBox(d);
            if (!body) { return; }

            var html = '<tr class="pasting-sub" data-invdtl="' + d.invdtl_id + '">' +
                '<td style="border-style:hidden;"></td>' +
                '<td colspan="8" style="border-style:hidden; padding:0 8px 12px;">' +
                '<div class="pcx">' +
                '<div class="pcx-head"><div class="pcx-ico"><i class="bx bx-layer"></i></div><div>' +
                '<div class="pcx-title">পেস্টিং: ' + esc(d.item_name) + (done ? '' : '<span class="pcx-x">&times; ' + r4(q) + '</span>') + '</div>' +
                '<div class="pcx-sub">' + (done
                    ? 'এই আইটেমের ডেলিভারি শেষ। মূল আইটেমের স্টক কমেনি, নিচের উপকরণগুলো স্টোর থেকে কমেছে।'
                    : 'মূল আইটেমের স্টক কমবে না। নিচের উপকরণগুলো স্টোর থেকে কমবে। পরিমাণ বদলাতে পারবেন, + দিয়ে একাধিক স্টোর থেকে নিতে পারবেন।') +
                '</div></div>' +
                '<span class="pcx-pill ' + (done ? 'done' : 'todo') + '">' + (done ? '<i class="bx bx-check"></i> ডেলিভারি শেষ' : 'ডেলিভারি বাকি') + '</span>' +
                '</div><div class="pcx-body">' + body + '</div></div></td></tr>';
            $rows.last().after(html);
        });
        $(TBODY).find('tr.pc-line').each(function () { sync($(this)); });
    }

    function recalc() {
        $(TBODY).find('tr.pc-line').each(function () { sync($(this)); });
    }

    $(document).on('input change', TBODY + ' .pc-qty, ' + TBODY + ' .pc-store', function () {
        sync($(this).closest('tr.pc-line'));
    });

    $(document).on('click', TBODY + ' .pc-clone-btn', function () {
        var $line = $(this).closest('tr.pc-line');
        var key = $line.attr('data-invdtl') + '|' + $line.attr('data-comp');
        var info = compsByKey[key];
        if (!info) { return; }
        var $all = $(TBODY).find('tr.pc-line[data-invdtl="' + $line.attr('data-invdtl') + '"][data-comp="' + $line.attr('data-comp') + '"]');
        var used = {}, total = 0;
        $all.each(function () { used[$(this).find('.pc-store').val()] = true; total += num($(this).find('.pc-qty').val()); });
        var rest = Math.max(r4(num($line.attr('data-need')) - total), 0);
        // next store not used yet, the one with most stock first
        var pick = null, best = -Infinity;
        $.each(info.c.stores || [], function (_, s) {
            if (!used[String(s.store_id)] && num(s.stock_qty) > best) { best = num(s.stock_qty); pick = s.store_id; }
        });
        var $new = $(lineHtml(info.d, info.c, $line.attr('data-need'), true, rest, pick));
        $all.last().after($new);
        sync($new);
        $new.find('.pc-qty').focus().select();
    });

    $(document).on('click', TBODY + ' .pc-del', function () {
        var $line = $(this).closest('tr.pc-line');
        var invdtl = $line.attr('data-invdtl'), comp = $line.attr('data-comp');
        $line.remove();
        summary(invdtl, comp);
    });

    // before Save: qty must be a number >= 0, and the same store must not be picked twice for a component
    function validate() {
        var ok = true, seen = {};
        $(TBODY).find('tr.pc-line').each(function () {
            var $l = $(this), v = $l.find('.pc-qty').val();
            if (v !== '' && !isNaN(parseFloat(v)) && parseFloat(v) > r4(num($l.attr('data-need'))) + 0.0001 &&
                    $(TBODY).find('tr.pc-line[data-invdtl="' + $l.attr('data-invdtl') + '"][data-comp="' + $l.attr('data-comp') + '"]').length === 1) {
                ok = false; $l.find('.pc-qty').focus();
                if (window.toastr) { toastr.error('উপকরণের পরিমাণ বাকি পরিমাণের (' + r4(num($l.attr('data-need'))) + ') বেশি হতে পারবে না'); }
                return false;
            }
            if (v === '' || isNaN(parseFloat(v)) || parseFloat(v) < 0) {
                ok = false; $l.find('.pc-qty').focus();
                if (window.toastr) { toastr.error('উপকরণের পরিমাণ ঠিক করে দিন'); }
                return false;
            }
            var k = $l.attr('data-invdtl') + '|' + $l.attr('data-comp') + '|' + $l.find('.pc-store').val();
            if (seen[k]) {
                ok = false; $l.find('.pc-store').focus();
                if (window.toastr) { toastr.error('একই উপকরণের জন্য একই স্টোর দুইবার দেওয়া হয়েছে'); }
                return false;
            }
            seen[k] = true;
        });
        return ok;
    }

    // component qty going out now (all pasting lines)
    function componentOut() {
        var t = 0;
        $(TBODY).find('tr.pc-line .pc-qty').each(function () { t += num(this.value); });
        return r4(t);
    }

    window.PastingChalan = { render: render, recalc: recalc, validate: validate, componentOut: componentOut };
})(window.jQuery);
