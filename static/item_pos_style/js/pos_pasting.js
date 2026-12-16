/* Pasting item on the board billing form and Post Order Update.
 *
 * A pasting item (Item Setup "Pasting?") is made from other items (gum, atha ...).
 * When such an item lands in the bill table, a modal shows its components
 * (the bill's own list, else the Pasting Item Mapping). The user can change the per unit qty / UoM,
 * remove a component, add one, and tick "Save as default" to update the mapping.
 *
 * The list rides with the row as <input type="hidden" name="pasting_data[]"> (JSON) and is saved by
 * item_pos.pasting.save_invoice_pasting(). A "Pasting" button on the row opens the modal again.
 *
 * Row rules: rows of #mytbody with input[name="item_id[]"]; return rows (PosReturn) are skipped.
 * Post Order Update rows that came from the bill carry data-invdtl_id on their delete button:
 * their list is loaded from the bill and the modal is not opened by itself.
 */
(function ($) {
    'use strict';
    if (!$ || window.PosPasting) { return; }

    var TBODY = '#mytbody';
    var ORG = '#id_org';
    var state = { ids: {}, org: null, uoms: [], suppliers: [], current: null, timer: null };

    function num(v) { var n = parseFloat(v); return isNaN(n) ? 0 : n; }
    function esc(v) { return $('<div>').text(v == null ? '' : v).html(); }
    function warn(m) { if (window.toastr) { toastr.warning(m); } else { alert(m); } }
    function isReturnRow(tr) { return !!(window.PosReturn && PosReturn.isReturn && PosReturn.isReturn(tr)); }
    function rowItemId(tr) { return $(tr).find('input[name="item_id[]"]').val(); }
    function rowQty(tr) { return num($(tr).find('input[name="sales_qty[]"]').val()); }
    function rowInvdtl(tr) { var v = $(tr).find('[data-invdtl_id]').attr('data-invdtl_id'); return (v && v !== 'undefined') ? v : ''; }
    // branch blocks billing over stock (Allow Negative Stock Billing = off)
    function blocks() { return !!(window.PosStockGuard && PosStockGuard.blocks && PosStockGuard.blocks()); }
    var ZERO_MSG = 'এই পেস্টিং আইটেমের উপকরণের স্টক শূন্য (০): ';
    var BLOCK_TAIL = '। এই ব্রাঞ্চে স্টক ছাড়া বিল করা যাবে না।';
    function rowName(tr) { return $.trim($(tr).find('input[name="item_names[]"]').val() || '') || $(tr).attr('data-item-name') || ''; }

    // ------------------------------------------------------------ styles + modal
    var CSS = '' +
        '.pp-btn-row{position:absolute;right:6px;top:50%;transform:translateY(-50%);border:0;border-radius:999px;padding:2px 9px;font-size:11px;font-weight:700;cursor:pointer;background:#ccfbf1;color:#0f766e;z-index:2}' +
        '.pp-btn-row.empty{background:#fee2e2;color:#b91c1c}' +
        '.pp-overlay{position:fixed;inset:0;background:rgba(15,23,42,.45);z-index:20000;display:none;align-items:flex-start;justify-content:center;padding-top:6vh}' +
        '.pp-modal{background:#fff;width:min(920px,96vw);max-height:86vh;border-radius:16px;box-shadow:0 24px 60px rgba(15,23,42,.3);display:flex;flex-direction:column;overflow:hidden;font-size:14px;color:#0f172a}' +
        '.pp-head{padding:16px 20px;border-bottom:1px solid #e2e8f0;display:flex;align-items:center;gap:12px;background:linear-gradient(120deg,#f0fdfa,#ecfeff)}' +
        '.pp-head-icon{width:40px;height:40px;border-radius:10px;background:#fff;color:#0f766e;display:flex;align-items:center;justify-content:center;font-size:22px;box-shadow:0 2px 8px rgba(15,118,110,.15)}' +
        '.pp-title{font-weight:700;font-size:16px}.pp-sub{font-size:12.5px;color:#64748b}' +
        '.pp-x{margin-left:auto;border:0;background:transparent;font-size:24px;line-height:1;color:#64748b;cursor:pointer}' +
        '.pp-body{padding:14px 20px;overflow:auto}' +
        '.pp-add{display:grid;grid-template-columns:2fr 1.3fr .9fr 1fr auto;gap:10px;align-items:end;margin-bottom:12px;padding:12px;border:1px solid #e2e8f0;border-radius:12px;background:#fcfdfd}' +
        '.pp-lbl{display:block;font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.5px;color:#64748b;margin-bottom:4px}' +
        '.pp-in{width:100%;height:36px;border:1px solid #cbd5e1;border-radius:9px;padding:0 10px;font-size:13.5px;background:#fff;outline:none}' +
        '.pp-in:focus{border-color:#14b8a6;box-shadow:0 0 0 3px rgba(20,184,166,.15)}' +
        '.pp-sw{position:relative}.pp-dd{position:absolute;left:0;right:0;top:calc(100% + 4px);background:#fff;border:1px solid #e2e8f0;border-radius:10px;max-height:240px;overflow:auto;box-shadow:0 12px 30px rgba(15,23,42,.15);display:none;z-index:5;padding:4px}' +
        '.pp-opt{padding:7px 9px;border-radius:7px;cursor:pointer;display:flex;justify-content:space-between;gap:8px}.pp-opt:hover{background:#f0fdfa}' +
        '.pp-opt small{color:#64748b}.pp-chip{font-size:11px;background:#f1f5f9;padding:1px 8px;border-radius:999px;color:#475569;white-space:nowrap}' +
        '.pp-clear{position:absolute;right:7px;top:28px;width:20px;height:20px;border:0;border-radius:50%;background:#e2e8f0;color:#475569;cursor:pointer;display:none;line-height:1;padding:0}' +
        '.pp-btn{height:36px;border:0;border-radius:9px;padding:0 16px;font-weight:600;cursor:pointer}' +
        '.pp-primary{background:linear-gradient(135deg,#0f766e,#14b8a6);color:#fff}.pp-ghost{background:#fff;border:1px solid #cbd5e1;color:#334155}' +
        '.pp-table{width:100%;border-collapse:separate;border-spacing:0;border:1px solid #e2e8f0;border-radius:12px;overflow:hidden}' +
        '.pp-table th{background:#f8fafc;font-size:11px;text-transform:uppercase;letter-spacing:.5px;color:#64748b;padding:9px 10px;text-align:left;border-bottom:1px solid #e2e8f0}' +
        '.pp-table td{padding:8px 10px;border-bottom:1px solid #f1f5f9;vertical-align:middle}.pp-table tr:last-child td{border-bottom:0}' +
        '.pp-table .pp-in{height:32px}.pp-del{width:32px;height:32px;border:1px solid #fecaca;border-radius:8px;background:#fff;color:#dc2626;cursor:pointer}' +
        '.pp-empty{text-align:center;color:#94a3b8;padding:22px}' +
        '.pp-foot{padding:12px 20px;border-top:1px solid #e2e8f0;display:flex;align-items:center;gap:10px;background:#fcfdfd}' +
        '.pp-foot label{display:flex;align-items:center;gap:6px;margin:0;font-size:13px;cursor:pointer}.pp-foot .pp-sp{flex:1}';

    var HTML = '' +
        '<div class="pp-overlay" id="pp_overlay"><div class="pp-modal">' +
        '<div class="pp-head"><div class="pp-head-icon"><i class="bx bx-layer"></i></div>' +
        '<div><div class="pp-title" id="pp_title">Pasting Items</div><div class="pp-sub" id="pp_sub"></div></div>' +
        '<button type="button" class="pp-x" id="pp_close">&times;</button></div>' +
        '<div class="pp-body">' +
        '<div class="pp-add">' +
        '<div class="pp-sw"><span class="pp-lbl">Component Item</span><input type="text" class="pp-in" id="pp_search" placeholder="Search active item (gum, atha ...)" autocomplete="off"><button type="button" class="pp-clear" id="pp_search_clear">&times;</button><div class="pp-dd" id="pp_dd"></div></div>' +
        '<div><span class="pp-lbl">Supplier Filter</span><select class="pp-in" id="pp_supplier"><option value="">All Supplier</option></select></div>' +
        '<div><span class="pp-lbl">Qty / unit</span><input type="number" step="any" min="0" class="pp-in" id="pp_qty" placeholder="0.00"></div>' +
        '<div><span class="pp-lbl">UoM</span><select class="pp-in" id="pp_uom"></select></div>' +
        '<button type="button" class="pp-btn pp-primary" id="pp_add">+ Add</button>' +
        '</div>' +
        '<table class="pp-table"><thead><tr><th style="width:40px">#</th><th>Component Item</th><th style="width:120px">Qty / unit</th><th style="width:110px">Total Qty</th><th style="width:90px">Stock</th><th style="width:140px">UoM</th><th style="width:44px"></th></tr></thead>' +
        '<tbody id="pp_tbody"></tbody></table>' +
        '</div>' +
        '<div class="pp-foot"><label><input type="checkbox" id="pp_default"> Default hisebe save koro (Pasting Item Mapping update hobe)</label><span class="pp-sp"></span>' +
        '<button type="button" class="pp-btn pp-ghost" id="pp_cancel">Cancel</button><button type="button" class="pp-btn pp-primary" id="pp_save">Save</button></div>' +
        '</div></div>';

    function ensureUi() {
        if ($('#pp_overlay').length) { return; }
        $('<style id="pp_style"></style>').text(CSS).appendTo('head');
        $('body').append(HTML);
        bindModal();
    }

    function uomOptions(selected) {
        var h = '<option value="">--</option>';
        state.uoms.forEach(function (u) {
            h += '<option value="' + u.item_uom_id + '"' + (String(u.item_uom_id) === String(selected) ? ' selected' : '') + '>' + esc(u.item_uom_name) + '</option>';
        });
        return h;
    }
    function uomName(id) {
        for (var i = 0; i < state.uoms.length; i++) { if (String(state.uoms[i].item_uom_id) === String(id)) { return state.uoms[i].item_uom_name; } }
        return '';
    }

    // ------------------------------------------------------------ org data
    function loadOrgData() {
        var org = $(ORG).val();
        if (!org || org === state.org) { return; }
        state.org = org;
        $.getJSON('/get_pasting_item_ids/', { org_id: org }).done(function (r) {
            state.ids = {};
            (r.item_ids || []).forEach(function (id) { state.ids[String(id)] = true; });
            $(TBODY).children('tr').each(function () { checkRow(this, false); });
        });
        $.getJSON('/get_list_of_item_uom/', { org_id: org }).done(function (r) { state.uoms = r.iuom_list || []; });
        $.getJSON('/get_pasting_suppliers/', { org_id: org }).done(function (r) {
            var h = '<option value="">All Supplier</option>';
            (r.data || []).forEach(function (s) { h += '<option value="' + s.supplier_id + '">' + esc(s.supplier_name) + '</option>'; });
            $('#pp_supplier').html(h);
        });
    }

    // ------------------------------------------------------------ rows
    function getData(tr) {
        var raw = $(tr).find('input[name="pasting_data[]"]').val();
        if (!raw) { return null; }
        try { return JSON.parse(raw); } catch (e) { return null; }
    }
    function setData(tr, data) {
        var $inp = $(tr).find('input[name="pasting_data[]"]');
        if (!$inp.length) {
            $inp = $('<input type="hidden" name="pasting_data[]">');
            $(tr).find('input[name="item_id[]"]').after($inp);
        }
        $inp.val(data ? JSON.stringify(data) : '');
        paintButton(tr);
    }
    function paintButton(tr) {
        var data = getData(tr);
        var n = data && data.components ? data.components.length : 0;
        var $cell = $(tr).find('td.posItemsName_id');
        if (!$cell.length) { $cell = $(tr).find('input[name="item_names[]"]').closest('td'); }
        var $b = $cell.find('.pp-btn-row');
        if (!$b.length) {
            $b = $('<button type="button" class="pp-btn-row" title="Pasting items"></button>');
            $cell.css('position', 'relative').append($b);
        }
        $b.text('Pasting · ' + n).toggleClass('empty', n === 0);
    }

    function fetchComponents(tr, autoOpen) {
        var itemId = rowItemId(tr);
        $.getJSON('/get_pasting_components/', { item_id: itemId, invdtl_id: rowInvdtl(tr), org_id: $(ORG).val() || '' }).done(function (r) {
            if (!r.success || !r.is_pasting) { return; }
            var comps = r.components || [];
            // new row: it stays only after the modal is saved (Cancel / close takes it off again)
            if (autoOpen) { $(tr).attr('data-pasting-pending', '1'); }
            if (!getData(tr)) {
                setData(tr, { item_id: itemId, components: comps, save_default: false });
            } else {
                // keep the stock figure fresh on the saved list
                var d = getData(tr), byId = {};
                comps.forEach(function (c) { byId[String(c.component_item_id)] = c.stock; });
                (d.components || []).forEach(function (c) { if (byId[String(c.component_item_id)] != null) { c.stock = byId[String(c.component_item_id)]; } });
                setData(tr, d);
            }
            $(tr).attr('data-pasting-uom', r.uom_name || '');
            if (autoOpen) { openModal(tr); }
        });
    }

    function checkRow(tr, isNew) {
        if (!tr || tr.nodeName !== 'TR' || isReturnRow(tr)) { return; }
        if ($(ORG).val() && String($(ORG).val()) !== String(state.org)) { loadOrgData(); }
        var itemId = rowItemId(tr);
        if (!itemId || !state.ids[String(itemId)]) { return; }
        if ($(tr).attr('data-pasting') === '1') { return; }
        $(tr).attr('data-pasting', '1');
        setData(tr, getData(tr));  // makes the hidden input + button
        var fromBill = !!rowInvdtl(tr);
        fetchComponents(tr, isNew && !fromBill);
    }

    // ------------------------------------------------------------ modal
    function renderTable() {
        var c = state.current;
        var $tb = $('#pp_tbody').empty();
        if (!c.list.length) {
            $tb.html('<tr><td colspan="7" class="pp-empty">Kono component nai. Upore search kore add korun.</td></tr>');
            return;
        }
        var q = rowQty(c.tr);
        c.list.forEach(function (it, i) {
            var total = Math.round(num(it.qty_per_unit) * q * 10000) / 10000;
            $tb.append('<tr data-i="' + i + '">' +
                '<td>' + (i + 1) + '</td>' +
                '<td><b>' + esc(it.component_item_name) + '</b><br><small style="color:#64748b">' + esc(it.component_item_no) + '</small></td>' +
                '<td><input type="number" step="any" min="0" class="pp-in pp-q" value="' + esc(it.qty_per_unit) + '"></td>' +
                '<td class="pp-total" style="font-weight:700;color:' + (blocks() && total > num(it.stock) ? '#dc2626' : '#0f766e') + '">' + total + '</td>' +
                '<td><span class="pp-chip" style="' + (num(it.stock) <= 0 ? 'background:#fee2e2;color:#b91c1c' : '') + '">' + (it.stock == null ? '-' : num(it.stock)) + '</span></td>' +
                '<td><select class="pp-in pp-u">' + uomOptions(it.uom_id) + '</select></td>' +
                '<td><button type="button" class="pp-del" title="Remove">&#128465;</button></td></tr>');
        });
    }

    function openModal(tr) {
        ensureUi();
        var data = getData(tr) || { item_id: rowItemId(tr), components: [], save_default: false };
        state.current = { tr: tr, list: JSON.parse(JSON.stringify(data.components || [])) };
        $('#pp_title').text(rowName(tr) || 'Pasting Item');
        var uom = $(tr).attr('data-pasting-uom') || 'unit';
        $('#pp_sub').text('Bill qty: ' + rowQty(tr) + ' ' + uom + '  ·  1 ' + uom + ' banate ja ja lagbe');
        $('#pp_default').prop('checked', !!data.save_default);
        $('#pp_uom').html(uomOptions(''));
        clearAdd();
        renderTable();
        $('#pp_overlay').css('display', 'flex');
        if (blocks()) {
            var zero = state.current.list.filter(function (it) { return it.stock != null && num(it.stock) <= 0; });
            if (zero.length) {
                $('#pp_sub').append($('<div style="color:#b91c1c;font-weight:600;margin-top:2px"></div>').text(
                    'স্টক নেই: ' + zero.map(function (it) { return it.component_item_name; }).join(', ') + '। এগুলো বাদ দিয়ে স্টক আছে এমন উপকরণ যোগ করুন।'));
            }
        }
        setTimeout(function () { $('#pp_search').focus(); }, 50);
    }
    function closeModal() {
        var c = state.current;
        $('#pp_overlay').hide();
        state.current = null;
        // a new pasting row whose modal was never saved is not added to the bill
        if (c && c.tr && $(c.tr).attr('data-pasting-pending') === '1') {
            $(c.tr).remove();
            if (typeof window.calc === 'function') { window.calc(); }
        }
    }

    function clearAdd() {
        $('#pp_search').val('').removeData('item');
        $('#pp_qty').val('');
        $('#pp_uom').val('');
        $('#pp_dd').hide().empty();
        $('#pp_search_clear').hide();
    }

    function bindModal() {
        $('#pp_close, #pp_cancel').on('click', closeModal);
        $('#pp_overlay').on('mousedown', function (e) { if (e.target === this) { closeModal(); } });
        $(document).on('keydown', function (e) { if (e.key === 'Escape' && state.current && !$('#pp_search').val()) { closeModal(); } });

        $('#pp_tbody').on('input change', '.pp-q', function () {
            var i = $(this).closest('tr').data('i');
            state.current.list[i].qty_per_unit = $(this).val();
            var total = Math.round(num($(this).val()) * rowQty(state.current.tr) * 10000) / 10000;
            $(this).closest('tr').find('.pp-total').text(total)
                .css('color', blocks() && total > num(state.current.list[i].stock) ? '#dc2626' : '#0f766e');
        });
        $('#pp_tbody').on('change', '.pp-u', function () {
            var i = $(this).closest('tr').data('i');
            state.current.list[i].uom_id = $(this).val();
            state.current.list[i].uom_name = uomName($(this).val());
        });
        $('#pp_tbody').on('click', '.pp-del', function () {
            state.current.list.splice($(this).closest('tr').data('i'), 1);
            renderTable();
        });

        $('#pp_search').on('input', function () {
            $(this).removeData('item');
            var q = $.trim($(this).val());
            $('#pp_search_clear').toggle(!!q);
            clearTimeout(state.timer);
            if (!q) { $('#pp_dd').hide().empty(); return; }
            state.timer = setTimeout(function () {
                $.getJSON('/search_pasting_components/', {
                    org_id: $(ORG).val(), search_query: q,
                    exclude_id: rowItemId(state.current.tr), supplier_id: $('#pp_supplier').val() || ''
                }).done(function (r) {
                    var $dd = $('#pp_dd').empty();
                    var data = r.data || [];
                    if (!data.length) { $dd.html('<div class="pp-opt"><small>Kono active item pawa jay nai</small></div>').show(); return; }
                    data.forEach(function (it) {
                        $('<div class="pp-opt"><div>' + esc(it.item_name) + '<br><small>' + esc(it.item_no) + '</small></div>' +
                            '<span><span class="pp-chip" style="' + (num(it.stock) <= 0 ? 'background:#fee2e2;color:#b91c1c' : 'background:#dcfce7;color:#15803d') + '">Stock: ' + num(it.stock) + '</span> ' +
                            (it.uom_name ? '<span class="pp-chip">' + esc(it.uom_name) + '</span>' : '') + '</span></div>').data('item', it).appendTo($dd);
                    });
                    $dd.show();
                });
            }, 250);
        });
        $('#pp_search').on('blur', function () { setTimeout(function () { $('#pp_dd').hide(); }, 150); });
        $('#pp_search').on('keydown', function (e) {
            if (e.key === 'Escape' && $(this).val()) { e.stopPropagation(); clearAdd(); }
        });
        $('#pp_search_clear').on('mousedown', function (e) { e.preventDefault(); }).on('click', function () { clearAdd(); $('#pp_search').focus(); });
        $('#pp_dd').on('mousedown', '.pp-opt', function (e) {
            e.preventDefault();
            var it = $(this).data('item');
            if (!it) { return; }
            $('#pp_search').val(it.item_name).data('item', it);
            if (it.item_uom_id) { $('#pp_uom').val(String(it.item_uom_id)); }
            $('#pp_dd').hide();
            $('#pp_qty').focus();
        });
        $('#pp_supplier').on('change', function () { clearAdd(); $('#pp_search').focus(); });
        $('#pp_qty').on('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); $('#pp_add').click(); } });

        $('#pp_add').on('click', function () {
            var it = $('#pp_search').data('item');
            var q = num($('#pp_qty').val());
            if (!it) { warn('List theke component item select korun'); return; }
            if (q <= 0) { warn('Qty 0 er beshi dite hobe'); return; }
            if (blocks() && num(it.stock) <= 0) { warn(ZERO_MSG + it.item_name + BLOCK_TAIL); return; }
            for (var i = 0; i < state.current.list.length; i++) {
                if (String(state.current.list[i].component_item_id) === String(it.item_id)) { warn('Ei item already list e ache'); return; }
            }
            var uomId = $('#pp_uom').val() || it.item_uom_id || '';
            state.current.list.push({
                component_item_id: it.item_id, component_item_no: it.item_no || '', component_item_name: it.item_name || '',
                qty_per_unit: q, uom_id: uomId, uom_name: uomName(uomId) || it.uom_name || '', stock: num(it.stock)
            });
            clearAdd();
            renderTable();
            $('#pp_search').focus();
        });

        $('#pp_save').on('click', function () {
            var c = state.current;
            if (!c.list.length) { warn('Pasting item er jonno kompokkhe ekta component dite hobe'); return; }
            for (var i = 0; i < c.list.length; i++) {
                if (num(c.list[i].qty_per_unit) <= 0) { warn(c.list[i].component_item_name + ': qty 0 er beshi dite hobe'); return; }
            }
            if (blocks()) {
                var q = rowQty(c.tr), bad = [];
                c.list.forEach(function (it) {
                    if (it.stock == null) { return; }
                    var need = Math.round(num(it.qty_per_unit) * q * 10000) / 10000;
                    if (num(it.stock) <= 0 || need > num(it.stock) + 1e-9) {
                        bad.push(it.component_item_name + ' (Stock: ' + Math.max(num(it.stock), 0) + (q > 0 ? ', লাগবে: ' + need : '') + ')');
                    }
                });
                if (bad.length) { warn('এই উপকরণের স্টক নেই/কম: ' + bad.join(', ') + BLOCK_TAIL + ' বাদ দিয়ে বা বদলে আবার Save করুন।'); return; }
            }
            setData(c.tr, { item_id: rowItemId(c.tr), components: c.list, save_default: $('#pp_default').is(':checked') });
            $(c.tr).removeAttr('data-pasting-pending');
            closeModal();
        });
    }

    // ------------------------------------------------------------ wiring
    function start() {
        ensureUi();
        loadOrgData();
        $(document).on('change', ORG, function () { state.org = null; loadOrgData(); });
        $(document).on('click', TBODY + ' .pp-btn-row', function (e) {
            e.preventDefault();
            e.stopPropagation();
            openModal($(this).closest('tr')[0]);
        });
        var tbody = document.querySelector(TBODY);
        if (tbody && window.MutationObserver) {
            new MutationObserver(function (muts) {
                muts.forEach(function (m) {
                    Array.prototype.forEach.call(m.addedNodes, function (n) { checkRow(n, true); });
                });
            }).observe(tbody, { childList: true });
        }
        $(TBODY).children('tr').each(function () { checkRow(this, false); });
    }

    window.PosPasting = {
        isPasting: function (itemId) { return !!state.ids[String(itemId)]; },
        // true when every pasting row has at least one component (else opens the first bad row)
        validate: function () {
            var ok = true;
            $(TBODY).children('tr[data-pasting="1"]').each(function () {
                if (isReturnRow(this)) { return; }
                var d = getData(this);
                if (!d || !d.components || !d.components.length) {
                    ok = false;
                    warn(rowName(this) + ': pasting component add korun');
                    openModal(this);
                    return false;
                }
            });
            if (!ok || !blocks()) { return ok; }
            // branch blocks: what all pasting rows need of a component <= its stock
            var need = {};
            $(TBODY).children('tr[data-pasting="1"]').each(function () {
                if (isReturnRow(this)) { return; }
                var q = rowQty(this), d = getData(this);
                ((d && d.components) || []).forEach(function (c) {
                    var k = String(c.component_item_id);
                    if (!need[k]) { need[k] = { name: c.component_item_name, qty: 0, stock: c.stock }; }
                    need[k].qty += num(c.qty_per_unit) * q;
                });
            });
            var bad = [];
            $.each(need, function (_, n) {
                if (n.stock != null && n.qty > num(n.stock) + 1e-9) {
                    bad.push(n.name + ' (Stock: ' + Math.max(num(n.stock), 0) + ', লাগবে: ' + Math.round(n.qty * 10000) / 10000 + ')');
                }
            });
            if (bad.length) { warn('পেস্টিং উপকরণের স্টক কম: ' + bad.join(', ') + BLOCK_TAIL); return false; }
            return ok;
        },
        open: openModal
    };

    $(start);
})(window.jQuery);
