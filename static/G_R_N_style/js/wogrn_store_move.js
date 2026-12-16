/*
 * wogrn_store_move.js — Without GRN add / edit: move items to another store
 * without deleting them.
 *
 *  - Every item row gets a small "⇄" button (next to X): pick a store, the row
 *    moves to that store's group.
 *  - Every "Store: ..." group header gets "Move all to [store]": every item of
 *    that store moves to the picked store at once.
 *
 * Only the row's hidden row_store_id[] / row_store_name[] and its place in the
 * table change; qty, price, batch etc. stay as they are. Stock Qty is refreshed
 * for the new store. On the edit page the save view moves the saved line
 * (row_dtl_id[]) to the new store instead of making a second line.
 */
(function ($) {
    'use strict';
    if (!$ || window.WogrnStoreMove) { return; }

    var TBODY = '#WOGRN-Field table tbody';
    var pop = null;

    function css() {
        if (document.getElementById('wsm-style')) { return; }
        var s = document.createElement('style');
        s.id = 'wsm-style';
        s.textContent = [
            '.wsm-head{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}',
            '.wsm-group{display:inline-flex;align-items:center;gap:6px;font-weight:600;font-size:12px;color:#0f5a53}',
            '.wsm-group select{height:28px;min-width:190px;padding:0 26px 0 10px;border:1px solid #b9d8d1;border-radius:8px;background-color:#fff;font-size:12.5px;font-weight:600;color:#0f2e2b;cursor:pointer}',
            '.wsm-group select:focus{outline:0;border-color:#14998b;box-shadow:0 0 0 3px rgba(20,153,139,.18)}',
            '.wsm-ico{display:inline-grid;place-items:center;width:22px;height:22px;border-radius:7px;background:#14998b;color:#fff;font-size:13px;line-height:1}',
            '.wsm-row-btn{display:inline-grid;place-items:center;width:26px;height:24px;margin-right:4px;padding:0;border:1px solid #9fd3c9;border-radius:6px;background:#e8f5f2;color:#0f7a70;font-size:14px;font-weight:700;line-height:1;cursor:pointer;vertical-align:middle}',
            '.wsm-row-btn:hover{background:#14998b;border-color:#14998b;color:#fff}',
            '.wsm-pop{position:fixed;z-index:3000;min-width:220px;max-width:320px;max-height:320px;overflow:auto;padding:6px;background:#fff;border:1px solid #dfe9e7;border-radius:12px;box-shadow:0 18px 40px -16px rgba(12,52,47,.45)}',
            '.wsm-pop h6{margin:4px 8px 6px;font-size:11px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;color:#6b7c78}',
            '.wsm-pop button{display:block;width:100%;padding:8px 10px;border:0;border-radius:8px;background:transparent;text-align:left;font-size:13px;font-weight:600;color:#1f3a36;cursor:pointer}',
            '.wsm-pop button:hover{background:linear-gradient(100deg,#0b5f57,#14998b);color:#fff}',
            '.wsm-pop button.is-cur{opacity:.45;cursor:default;background:#f1f5f4;color:#1f3a36}',
            '.wsm-moved td{animation:wsmFlash 1.4s ease}',
            '@keyframes wsmFlash{0%{background:#fff3c4}100%{background:transparent}}'
        ].join('');
        document.head.appendChild(s);
    }

    function locked() {
        // approved / read-only receive note: no moving
        var ap = $('input[name="is_approved_by"]').first();
        return !!(ap.length && ap.prop('disabled') && ap.prop('checked'));
    }

    function stores() {
        var list = [];
        $('#id_current_store option').each(function () {
            if (this.value) { list.push({ id: String(this.value), name: $(this).text().trim() }); }
        });
        return list;
    }

    function itemRows() { return $(TBODY).find('tr').not('.store-group-header').filter(function () { return $(this).find('[name="row_store_id[]"]').length; }); }

    function storeNameOf(sid) {
        var n = '';
        itemRows().each(function () {
            if (String($(this).attr('data-store-id')) === String(sid)) { n = $(this).find('[name="row_store_name[]"]').val(); return false; }
        });
        if (!n) { stores().forEach(function (s) { if (s.id === String(sid)) { n = s.name; } }); }
        return n;
    }

    function headerFor(sid) { return $(TBODY).find('tr.store-group-header').filter(function () { return String($(this).attr('data-store-id')) === String(sid); }); }

    function makeHeader(sid, name) {
        var $h = $('<tr class="store-group-header"><td colspan="14" style="text-align:left; font-weight:bold; background:#dcecd2; padding:4px 8px;"></td></tr>');
        $h.attr('data-store-id', sid);
        $h.find('td').text('Store: ' + name);
        return $h;
    }

    function renumber() {
        itemRows().each(function (i) { $(this).find('.serial-number').text(i + 1); });
        $(TBODY).find('tr.store-group-header').each(function () {
            var sid = $(this).attr('data-store-id');
            var n = itemRows().filter(function () { return String($(this).attr('data-store-id')) === String(sid); }).length;
            if (!n) { $(this).remove(); }
        });
        if (typeof window.Calculate === 'function') { try { window.Calculate(); } catch (e) { /* page calc */ } }
    }

    function refreshStock($row, sid) {
        var itemId = $row.find('[name="item_id[]"]').val();
        if (!itemId) { return; }
        $.ajax({
            url: '/get_rec_stock_without_grn_details/',
            type: 'GET', dataType: 'json',
            data: { selectedItem: itemId, store_id: sid, selected_id_org: $('#id_org').val() },
            success: function (r) {
                var d = r && r.data && r.data[0];
                if (d && String($row.attr('data-store-id')) === String(sid)) {
                    $row.find('[name="stock_qty[]"]').val(parseInt(d.grandQty, 10) || 0);
                }
            }
        });
    }

    function moveRows($rows, sid, sname) {
        sid = String(sid);
        var moved = 0;
        $rows.each(function () {
            var $r = $(this);
            if (String($r.attr('data-store-id')) === sid) { return; }
            $r.attr('data-store-id', sid);
            $r.find('[name="row_store_id[]"]').val(sid);
            $r.find('[name="row_store_name[]"]').val(sname);

            var $h = headerFor(sid);
            if (!$h.length) { $h = makeHeader(sid, sname); $(TBODY).append($h); enhanceHeader($h); }
            var $last = itemRows().filter(function () { return this !== $r[0] && String($(this).attr('data-store-id')) === sid; }).last();
            ($last.length ? $last : $h).after($r);

            $r.removeClass('wsm-moved'); void $r[0].offsetWidth; $r.addClass('wsm-moved');
            refreshStock($r, sid);
            moved++;
        });
        renumber();
        if (moved && window.toastr) { toastr.success(moved + ' item ' + sname + ' store e shorano holo. Save / Update dite bhulben na.'); }
        return moved;
    }

    // ---- row button + popover ------------------------------------------------
    function closePop() { if (pop) { pop.remove(); pop = null; } }

    function openPop(btn, $row) {
        closePop();
        var cur = String($row.attr('data-store-id'));
        var list = stores();
        if (!list.length) { if (window.toastr) { toastr.warning('Store list ekhono load hoyni.'); } return; }
        pop = document.createElement('div');
        pop.className = 'wsm-pop';
        var h = document.createElement('h6'); h.textContent = 'Move item to store'; pop.appendChild(h);
        list.forEach(function (s) {
            var b = document.createElement('button');
            b.type = 'button';
            b.textContent = s.name + (s.id === cur ? '  (current)' : '');
            if (s.id === cur) { b.className = 'is-cur'; b.disabled = true; }
            b.addEventListener('click', function () { closePop(); moveRows($row, s.id, s.name); });
            pop.appendChild(b);
        });
        document.body.appendChild(pop);
        var r = btn.getBoundingClientRect();
        var left = Math.min(r.right - pop.offsetWidth, window.innerWidth - pop.offsetWidth - 8);
        pop.style.left = Math.max(8, left) + 'px';
        var below = window.innerHeight - r.bottom;
        if (below < pop.offsetHeight + 12 && r.top > pop.offsetHeight + 12) { pop.style.top = (r.top - pop.offsetHeight - 6) + 'px'; }
        else { pop.style.top = (r.bottom + 6) + 'px'; }
    }

    document.addEventListener('mousedown', function (e) {
        if (pop && !pop.contains(e.target) && !(e.target.closest && e.target.closest('.wsm-row-btn'))) { closePop(); }
    }, true);
    window.addEventListener('scroll', closePop, true);
    window.addEventListener('resize', closePop);
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { closePop(); } });

    function enhanceRow($r) {
        if ($r.data('wsm') || !$r.find('[name="row_store_id[]"]').length) { return; }
        var $x = $r.find('.itemAdd_del_btn').first();
        if (!$x.length) { return; }
        $r.data('wsm', 1);
        var $b = $('<button type="button" class="wsm-row-btn" title="Onno store e shoran">&#8644;</button>');
        $b.on('click', function (e) {
            e.preventDefault(); e.stopPropagation();
            if (pop) { closePop(); return; }
            if ($x.prop('disabled')) { if (window.toastr) { toastr.warning('Approve kora item er store change kora jabe na.'); } return; }
            openPop(this, $r);
        });
        $x.before($b);
    }

    // ---- group header "Move all to" -----------------------------------------
    function fillSelect(sel, cur) {
        var keep = sel.value;
        $(sel).empty().append('<option value="">Move all to…</option>');
        stores().forEach(function (s) {
            if (s.id !== String(cur)) { $(sel).append($('<option>').val(s.id).text(s.name)); }
        });
        sel.value = keep;
    }

    function enhanceHeader($h) {
        if ($h.data('wsm')) { return; }
        var $td = $h.children('td').first();
        if (!$td.length) { return; }
        $h.data('wsm', 1);
        var title = $td.text().trim();
        var $wrap = $('<div class="wsm-head"><span class="wsm-title"></span><span class="wsm-group"><span class="wsm-ico">&#8644;</span><select title="Ei store er sob item onno store e shoran"></select></span></div>');
        $wrap.find('.wsm-title').text(title);
        $td.empty().append($wrap);
        var sel = $wrap.find('select')[0];
        fillSelect(sel, $h.attr('data-store-id'));
        $(sel).on('mousedown focus', function () { fillSelect(sel, $h.attr('data-store-id')); });
        $(sel).on('change', function () {
            var sid = sel.value;
            if (!sid) { return; }
            var sname = $(sel).find('option:selected').text();
            var from = String($h.attr('data-store-id'));
            var $rows = itemRows().filter(function () { return String($(this).attr('data-store-id')) === from; });
            sel.value = '';
            moveRows($rows, sid, sname);
        });
    }

    function enhance() {
        if (locked()) { return; }
        css();
        $(TBODY).find('tr.store-group-header').each(function () { enhanceHeader($(this)); });
        itemRows().each(function () { enhanceRow($(this)); });
    }

    $(function () {
        enhance();
        var tb = document.querySelector(TBODY);
        if (tb) {
            new MutationObserver(function () { enhance(); }).observe(tb, { childList: true });
        }
        // store list arrives by ajax: refresh the header selects when it does
        var cs = document.getElementById('id_current_store');
        if (cs) {
            new MutationObserver(function () {
                $(TBODY).find('tr.store-group-header').each(function () {
                    var s = $(this).find('.wsm-group select')[0];
                    if (s) { fillSelect(s, $(this).attr('data-store-id')); }
                });
            }).observe(cs, { childList: true });
        }
    });

    window.WogrnStoreMove = { moveRows: moveRows, enhance: enhance };
})(window.jQuery);
