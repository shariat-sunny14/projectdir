/* Billing form: registered customer bill History + item search box styling
 *
 *  1) "History" button next to the Customer  Non Register / Register toggle (same line).
 *     Works only when "Register" is ticked and a registered customer is selected (#id_reg_id has a value).
 *     Click -> modal with that customer's earlier bills (GET /pos_customer_history/?reg_id=&page=&page_size=&q=).
 *     Top: Show (rows per page) + search (invoice no / item name). Bottom: "Showing x-y of N" + First/Prev/1 2 3 4/Next/Last.
 *     "Load" on a bill -> PosExtras.loadInvoice(inv_no): the old bill's items come on the form as a NEW bill
 *     (the selected customer stays as it is).
 *  2) The item search box (#positem_name) is styled so it is clear where to search items.
 */
(function ($) {
    'use strict';
    if (!$ || window.PosHistory) { return; }

    var state = { reg: '', page: 1, size: 10, q: '', req: 0 };

    function toast(kind, msg) { if (window.toastr) { toastr[kind](msg); } else { console.log(msg); } }
    function esc(v) {
        return String(v === null || v === undefined ? '' : v).replace(/[&<>"']/g, function (c) {
            return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
        });
    }
    function money(n) {
        n = Math.round(parseFloat(n) || 0);
        return n.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    }

    function css() {
        if (document.getElementById('pos-history-css')) { return; }
        var st = document.createElement('style');
        st.id = 'pos-history-css';
        st.textContent = [
            /* ---------- History button: same line as the Customer toggle ---------- */
            '.pos-hist-host{display:flex !important;flex-wrap:nowrap !important;align-items:center !important;gap:10px;}',
            '.pos-hist-host > .radioBtnAlign{flex:0 0 auto !important;width:fit-content !important;margin:0 !important;}',
            '.pos-hist-host > #pos-hist-btn{flex:0 0 auto !important;width:auto !important;max-width:none !important;margin:0 !important;}',
            '#pos-hist-btn{display:inline-flex;align-items:center;gap:6px;height:38px;padding:0 16px !important;border-radius:10px;border:1px solid #99d5cb;background:#e6f4f1;color:#0f5f58;font-weight:700;font-size:13.5px;white-space:nowrap;cursor:pointer;transition:background .12s,color .12s,box-shadow .12s;}',
            '#pos-hist-btn i{font-size:18px;}',
            '#pos-hist-btn:hover:not(.is-off){background:#0f766e;color:#fff;border-color:#0f766e;box-shadow:0 4px 12px -6px rgba(15,118,110,.6);}',
            '#pos-hist-btn.is-off{opacity:.55;cursor:not-allowed;background:#f1f5f4;color:#64748b;border-color:#dbe4e2;}',
            /* ---------- modal ---------- */
            '#pos-hist-modal{position:fixed;inset:0;z-index:10550;display:none;align-items:flex-start;justify-content:center;padding:32px 16px;background:rgba(15,40,36,.45);backdrop-filter:blur(2px);}',
            '#pos-hist-modal.open{display:flex;}',
            '#pos-hist-modal .ph-box{position:relative;width:100%;max-width:1000px;max-height:calc(100vh - 64px);display:flex;flex-direction:column;background:#fff;border-radius:18px;box-shadow:0 24px 60px -20px rgba(0,0,0,.45);overflow:hidden;}',
            '#pos-hist-modal .ph-box::before{content:"";position:absolute;left:0;right:0;top:0;height:4px;background:linear-gradient(90deg,#0f766e,#14b8a6 70%,#eab308);}',
            '#pos-hist-modal .ph-head{display:flex;align-items:center;gap:14px;padding:20px 24px 14px;border-bottom:1px solid #e5eeec;}',
            '#pos-hist-modal .ph-ico{flex:0 0 52px;height:52px;border-radius:14px;display:flex;align-items:center;justify-content:center;background:linear-gradient(160deg,#12857b,#0f5f58);color:#fff;font-size:26px;box-shadow:0 6px 14px -6px rgba(15,118,110,.7);}',
            '#pos-hist-modal .ph-title{margin:0;font-size:20px;font-weight:800;color:#10201d;}',
            '#pos-hist-modal .ph-sub{margin:2px 0 0;font-size:13.5px;color:#64748b;}',
            '#pos-hist-modal .ph-x{margin-left:auto;border:0;background:transparent;font-size:28px;color:#475569;cursor:pointer;line-height:1;padding:4px;border-radius:8px;}',
            '#pos-hist-modal .ph-x:hover{background:#f1f5f4;}',
            '#pos-hist-modal .ph-top{padding:14px 24px 0;}',
            '#pos-hist-modal .ph-cust{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:11px 16px;border-radius:12px;background:#e6f4f1;border:1px solid #c5e6df;color:#475569;font-size:14px;}',
            '#pos-hist-modal .ph-cust b{color:#0f3d38;font-size:15px;} #pos-hist-modal .ph-cust i{color:#0f5f58;font-size:18px;}',
            '#pos-hist-modal .ph-cust .ph-count{margin-left:auto;font-weight:700;color:#0f5f58;}',
            /* toolbar: show + search */
            '#pos-hist-modal .ph-tools{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:12px 0 2px;}',
            '#pos-hist-modal .ph-show{display:flex;align-items:center;gap:8px;margin:0;font-size:13.5px;color:#475569;font-weight:600;}',
            '#pos-hist-modal .ph-show select{height:36px;padding:0 10px;border:1px solid #cfe0dc;border-radius:9px;background:#fff;color:#0f3d38;font-weight:700;cursor:pointer;}',
            '#pos-hist-modal .ph-search{position:relative;flex:0 1 340px;}',
            '#pos-hist-modal .ph-search i{position:absolute;left:11px;top:50%;transform:translateY(-50%);font-size:18px;color:#14a394;pointer-events:none;}',
            '#pos-hist-modal .ph-search input{width:100%;height:36px;padding:0 12px 0 36px;border:1px solid #cfe0dc;border-radius:9px;background:#f7fbfa;font-size:13.5px;color:#10201d;outline:none;transition:border-color .12s,box-shadow .12s,background .12s;}',
            '#pos-hist-modal .ph-search input:focus{border-color:#0f766e;background:#fff;box-shadow:0 0 0 3px rgba(15,118,110,.15);}',
            '#pos-hist-modal .ph-show select:focus{outline:none;border-color:#0f766e;box-shadow:0 0 0 3px rgba(15,118,110,.15);}',
            /* list */
            '#pos-hist-modal .ph-body{padding:12px 24px 8px;overflow-y:auto;flex:1 1 auto;min-height:120px;transition:opacity .12s;}',
            '#pos-hist-modal .ph-body.is-busy{opacity:.55;pointer-events:none;}',
            '#pos-hist-modal .ph-card{display:flex;align-items:center;gap:16px;padding:14px 18px;margin-bottom:12px;border:1px solid #e2ebe9;border-radius:14px;background:#fff;transition:border-color .12s,box-shadow .12s;}',
            '#pos-hist-modal .ph-card:hover{border-color:#99d5cb;box-shadow:0 6px 18px -12px rgba(15,118,110,.55);}',
            '#pos-hist-modal .ph-card.is-cancel{background:#fffafa;}',
            '#pos-hist-modal .ph-date{flex:0 0 84px;height:72px;border-radius:12px;background:linear-gradient(160deg,#12857b,#0f5f58);color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;box-shadow:0 6px 14px -8px rgba(15,118,110,.8);}',
            '#pos-hist-modal .ph-date .d{font-size:26px;font-weight:800;line-height:1;}',
            '#pos-hist-modal .ph-date .m{font-size:11.5px;font-weight:700;margin-top:4px;letter-spacing:.02em;}',
            '#pos-hist-modal .ph-main{flex:1 1 auto;min-width:0;}',
            '#pos-hist-modal .ph-row1{display:flex;flex-wrap:wrap;align-items:center;gap:8px;}',
            '#pos-hist-modal .ph-no{font-size:16.5px;font-weight:800;color:#10201d;letter-spacing:.01em;}',
            '#pos-hist-modal .ph-tag{font-size:11.5px;font-weight:700;padding:3px 9px;border-radius:7px;background:#d5efe9;color:#0f5f58;}',
            '#pos-hist-modal .ph-tag.due{background:#fef3c7;color:#92400e;} #pos-hist-modal .ph-tag.paid{background:#dcfce7;color:#166534;}',
            '#pos-hist-modal .ph-tag.cancel{background:#fee4e2;color:#b42318;}',
            '#pos-hist-modal .ph-meta{display:flex;flex-wrap:wrap;gap:16px;margin-top:5px;font-size:13.5px;color:#475569;}',
            '#pos-hist-modal .ph-meta span{display:inline-flex;align-items:center;gap:5px;} #pos-hist-modal .ph-meta i{color:#14a394;font-size:16px;}',
            '#pos-hist-modal .ph-chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;}',
            '#pos-hist-modal .ph-chip{font-size:12.5px;padding:4px 11px;border-radius:999px;background:#f3f7f6;border:1px solid #e2ebe9;color:#334155;max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}',
            '#pos-hist-modal .ph-chip.ret{background:#fff1f0;border-color:#fda29b;color:#b42318;}',
            '#pos-hist-modal .ph-chip.more{background:#fff;color:#0f5f58;font-weight:700;}',
            '#pos-hist-modal .ph-side{flex:0 0 auto;display:flex;flex-direction:column;align-items:flex-end;gap:8px;}',
            '#pos-hist-modal .ph-amt{text-align:right;font-size:12px;color:#64748b;line-height:1.35;}',
            '#pos-hist-modal .ph-amt b{display:block;font-size:17px;color:#0f3d38;}',
            '#pos-hist-modal .ph-load{display:inline-flex;align-items:center;gap:6px;height:36px;padding:0 16px;border-radius:10px;border:1px solid #99d5cb;background:#e6f4f1;color:#0f5f58;font-weight:700;font-size:14px;cursor:pointer;}',
            '#pos-hist-modal .ph-load:hover{background:#0f766e;border-color:#0f766e;color:#fff;}',
            '#pos-hist-modal .ph-load i{font-size:17px;}',
            '#pos-hist-modal .ph-empty{padding:40px 10px;text-align:center;color:#64748b;font-size:14.5px;}',
            '#pos-hist-modal .ph-empty i{display:block;font-size:40px;color:#99d5cb;margin-bottom:8px;}',
            /* footer: showing + pagination */
            '#pos-hist-modal .ph-foot{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;padding:12px 24px 16px;border-top:1px solid #e5eeec;background:#fbfdfc;}',
            '#pos-hist-modal .ph-info{font-size:13.5px;color:#475569;} #pos-hist-modal .ph-info b{color:#0f3d38;}',
            '#pos-hist-modal .ph-pager{display:flex;align-items:center;gap:5px;flex-wrap:wrap;}',
            '#pos-hist-modal .ph-pg{min-width:36px;height:34px;padding:0 11px;border:1px solid #d6e5e1;border-radius:9px;background:#fff;color:#0f5f58;font-weight:700;font-size:13px;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;gap:3px;transition:background .12s,color .12s,border-color .12s;}',
            '#pos-hist-modal .ph-pg:hover:not(:disabled):not(.on){background:#e6f4f1;border-color:#99d5cb;}',
            '#pos-hist-modal .ph-pg.on{background:linear-gradient(160deg,#12857b,#0f5f58);border-color:#0f5f58;color:#fff;box-shadow:0 4px 10px -6px rgba(15,118,110,.8);cursor:default;}',
            '#pos-hist-modal .ph-pg:disabled{opacity:.45;cursor:not-allowed;}',
            '#pos-hist-modal .ph-pg i{font-size:16px;}',
            '#pos-hist-modal .ph-dots{padding:0 3px;color:#94a3b8;font-weight:700;}',
            '@media (max-width:700px){#pos-hist-modal .ph-card{flex-wrap:wrap;} #pos-hist-modal .ph-side{flex-direction:row;align-items:center;width:100%;justify-content:space-between;} #pos-hist-modal .ph-tools{flex-wrap:wrap;} #pos-hist-modal .ph-search{flex:1 1 100%;}}',

            /* ---------- item search box ---------- */
            /* frame: amber -> teal gradient border, warm white inside */
            'body .item_search-body:has(#positem_name), body .block_body .tb-pos .item_search-body:has(#positem_name){' +
                'height:50px !important;border:2px solid transparent !important;border-radius:14px !important;overflow:visible;' +
                'background:linear-gradient(#fffdf5,#fffdf5) padding-box,linear-gradient(100deg,#f5b93b 0%,#f2d472 45%,#5ec7b6 100%) border-box !important;' +
                'box-shadow:0 8px 22px -14px rgba(180,120,0,.55),0 0 0 4px rgba(245,185,59,.12) !important;transition:box-shadow .15s;}',
            'body .item_search-body:has(#positem_name:focus), body .block_body .tb-pos .item_search-body:has(#positem_name:focus){' +
                'background:linear-gradient(#fff,#fff) padding-box,linear-gradient(100deg,#0f766e 0%,#14b8a6 60%,#f5b93b 100%) border-box !important;' +
                'box-shadow:0 10px 26px -14px rgba(15,118,110,.6),0 0 0 4px rgba(20,184,166,.16) !important;}',
            /* left icon block */
            'body .item_search-body:has(#positem_name) .search-icon, body .block_body .tb-pos .item_search-body:has(#positem_name) .search-icon{' +
                'width:50px !important;border-radius:12px 0 0 12px !important;background:linear-gradient(160deg,#fbbf24,#f59e0b) !important;' +
                'display:flex !important;align-items:center;justify-content:center;transition:background .15s;}',
            'body .item_search-body:has(#positem_name) .search-icon i{color:#fff !important;font-size:22px !important;margin:0 !important;}',
            'body .item_search-body:has(#positem_name:focus) .search-icon, body .block_body .tb-pos .item_search-body:has(#positem_name:focus) .search-icon{background:linear-gradient(160deg,#14a394,#0f5f58) !important;}',
            /* the input */
            'body #positem_name, body .block_body .tb-pos .item_search-body #positem_name.pos_searchBox{' +
                'background:transparent !important;color:#10201d !important;font-size:15.5px !important;font-weight:600 !important;letter-spacing:.01em;' +
                'padding:0 16px !important;border:0 !important;box-shadow:none !important;outline:none !important;}',
            'body #positem_name:focus, body .block_body .tb-pos .item_search-body #positem_name.pos_searchBox:focus{background:transparent !important;}',
            'body #positem_name::placeholder{color:#a07a12 !important;font-weight:500 !important;opacity:1;}',
            'body #positem_name:focus::placeholder{color:#94a3b8 !important;}',
            /* mic block on the right */
            'body .item_search-body:has(#positem_name) .speech-icon{background:transparent !important;border-left:1px solid rgba(245,185,59,.35) !important;border-radius:0 12px 12px 0 !important;}',
            'body .item_search-body:has(#positem_name) .speech-icon:hover{background:#fff4d6 !important;}'
        ].join('\n');
        document.head.appendChild(st);
    }

    function prettySearchBox() {
        var $i = $('#positem_name');
        if (!$i.length) { return; }
        var ph = String($i.attr('placeholder') || '');
        if (/^search\.*$/i.test(ph) || /^search item by name/i.test(ph)) {
            $i.attr('placeholder', 'আইটেম খুঁজুন: নাম / আইটেম নম্বর / বারকোড স্ক্যান করুন...');
        }
    }

    /* ------------------------------------------------------------------ button */
    function regId() { return String($('#id_reg_id').val() || '').trim(); }
    function registerOn() { var $r = $('#id_register'); return !$r.length || $r.is(':checked'); }
    function ready() { return registerOn() && !!regId(); }

    function sync() {
        var $b = $('#pos-hist-btn');
        if (!$b.length) { return; }
        var ok = ready();
        $b.toggleClass('is-off', !ok).attr('aria-disabled', ok ? 'false' : 'true')
            .attr('title', ok ? 'Ei customer er ager bill gulo dekhun'
                : (registerOn() ? 'Age Register customer search kore select korun' : 'History shudhu Register customer er jonno'));
    }

    function buildButton() {
        if ($('#pos-hist-btn').length) { return; }
        var $radios = $('#id_register').closest('.radioBtnAlign');
        if (!$radios.length) { return; }
        var $btn = $('<button type="button" id="pos-hist-btn"><i class="bx bx-history"></i><span>History</span></button>');
        $radios.parent().addClass('pos-hist-host');
        $radios.after($btn);
        $btn.on('click', function () {
            if (!registerOn()) { toast('warning', 'History dekhte age "Register" select korun.'); return; }
            if (!regId()) { toast('warning', 'Age Register customer search kore select korun.'); $('#register_customer').trigger('focus'); return; }
            open();
        });
        sync();
    }

    /* ------------------------------------------------------------------ modal */
    function modal() {
        var $m = $('#pos-hist-modal');
        if ($m.length) { return $m; }
        $m = $('<div id="pos-hist-modal" role="dialog" aria-modal="true" aria-labelledby="pos-hist-title">' +
            '<div class="ph-box">' +
            '<div class="ph-head"><div class="ph-ico"><i class="bx bx-history"></i></div>' +
            '<div><h4 class="ph-title" id="pos-hist-title">Customer bill history</h4>' +
            '<p class="ph-sub">Ager bill gulo &mdash; ekta te click korle oi bill er item form e load hobe</p></div>' +
            '<button type="button" class="ph-x" aria-label="Close">&times;</button></div>' +
            '<div class="ph-top"><div class="ph-cust"></div>' +
            '<div class="ph-tools">' +
            '<label class="ph-show">Show <select class="ph-size">' +
            '<option value="5">5</option><option value="10" selected>10</option><option value="20">20</option><option value="50">50</option><option value="100">100</option>' +
            '</select> entries</label>' +
            '<div class="ph-search"><i class="bx bx-search"></i><input type="search" class="ph-q" placeholder="Search invoice no / item name..." autocomplete="off"></div>' +
            '</div></div>' +
            '<div class="ph-body"><div class="ph-list"></div></div>' +
            '<div class="ph-foot"><div class="ph-info"></div><div class="ph-pager"></div></div>' +
            '</div></div>');
        $('body').append($m);
        $m.on('click', function (e) { if (e.target === this) { close(); } });
        $m.on('click', '.ph-x', close);
        $m.on('click', '.ph-load', function () {
            var no = $(this).data('inv');
            close();
            if (window.PosExtras && typeof PosExtras.loadInvoice === 'function') {
                PosExtras.loadInvoice(no);
            } else {
                toast('error', 'Ei page e invoice load kora jacche na.');
            }
        });
        $m.on('click', '.ph-pg', function () {
            var p = parseInt($(this).data('p'), 10);
            if (!p || $(this).is(':disabled') || $(this).hasClass('on')) { return; }
            state.page = p;
            fetch();
        });
        $m.on('change', '.ph-size', function () { state.size = parseInt(this.value, 10) || 10; state.page = 1; fetch(); });
        var tmr = null;
        $m.on('input', '.ph-q', function () {
            var v = this.value.trim();
            clearTimeout(tmr);
            tmr = setTimeout(function () { if (v !== state.q) { state.q = v; state.page = 1; fetch(); } }, 350);
        });
        $m.on('keydown', '.ph-q', function (e) {
            if (e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); clearTimeout(tmr); state.q = this.value.trim(); state.page = 1; fetch(); return false; }
        });
        $(document).on('keydown.poshist', function (e) { if (e.key === 'Escape' && $m.hasClass('open')) { close(); } });
        return $m;
    }

    function custHtml(name, no, mob) {
        return '<i class="bx bxs-user"></i><b>' + esc(name || 'Customer') + '</b>' +
            (no ? '<span>&middot; ' + esc(no) + '</span>' : '') +
            (mob ? '<span>&middot; ' + esc(mob) + '</span>' : '') + '<span class="ph-count"></span>';
    }

    function open() {
        var $m = modal();
        state.reg = regId();
        state.page = 1;
        state.q = '';
        $m.find('.ph-q').val('');
        $m.find('.ph-size').val(String(state.size));
        $m.find('.ph-cust').html(custHtml($('#customer_name').val(), '', $('#mobile_number').val()));
        $m.find('.ph-list').html('<div class="ph-empty"><i class="bx bx-loader-alt bx-spin"></i>Loading...</div>');
        $m.find('.ph-info, .ph-pager').empty();
        $m.addClass('open');
        $('body').css('overflow', 'hidden');
        fetch();
        setTimeout(function () { $m.find('.ph-q').trigger('focus'); }, 50);
    }

    function close() {
        $('#pos-hist-modal').removeClass('open');
        $('body').css('overflow', '');
    }

    function card(r) {
        var chips = $.map(r.items || [], function (it) {
            return '<span class="ph-chip' + (it.ret ? ' ret' : '') + '" title="' + esc(it.name) + '">' +
                (it.ret ? 'Return: ' : '') + esc(it.name) + ' &times; ' + esc(it.qty) + '</span>';
        }).join('');
        if (r.more_items) { chips += '<span class="ph-chip more">+' + r.more_items + ' more</span>'; }
        var tag = r.is_cancel ? '<span class="ph-tag cancel">Cancelled</span>'
            : (r.due > 0 ? '<span class="ph-tag due">Due ' + money(r.due) + '</span>' : '<span class="ph-tag paid">Paid</span>');
        var place = esc(r.branch) + (r.org ? ' &middot; ' + esc(r.org) : '');
        return '<div class="ph-card' + (r.is_cancel ? ' is-cancel' : '') + '">' +
            '<div class="ph-date"><span class="d">' + esc(r.day) + '</span><span class="m">' + esc(r.mon_year) + '</span></div>' +
            '<div class="ph-main">' +
            '<div class="ph-row1"><span class="ph-no">' + esc(r.inv_no) + '</span>' +
            '<span class="ph-tag">' + r.item_count + ' item' + (r.item_count === 1 ? '' : 's') + '</span>' + tag + '</div>' +
            '<div class="ph-meta">' +
            (r.time ? '<span><i class="bx bx-time-five"></i>' + esc(r.time) + '</span>' : '') +
            (place ? '<span><i class="bx bxs-map"></i>' + place + '</span>' : '') +
            '</div>' +
            (chips ? '<div class="ph-chips">' + chips + '</div>' : '') +
            '</div>' +
            '<div class="ph-side"><div class="ph-amt">Total<b>&#2547; ' + money(r.net) + '</b></div>' +
            '<button type="button" class="ph-load" data-inv="' + esc(r.inv_no) + '"><i class="bx bx-download"></i>Load</button></div>' +
            '</div>';
    }

    function pager(page, pages) {
        function btn(p, label, title, disabled, on) {
            return '<button type="button" class="ph-pg' + (on ? ' on' : '') + '" data-p="' + p + '" title="' + title + '"' +
                (disabled ? ' disabled' : '') + '>' + label + '</button>';
        }
        // 4 page numbers around the current page
        var span = 4, start = Math.max(1, page - 1), end = start + span - 1;
        if (end > pages) { end = pages; start = Math.max(1, end - span + 1); }
        var h = btn(1, '<i class="bx bx-chevrons-left"></i>First', 'First page', page <= 1) +
            btn(page - 1, '<i class="bx bx-chevron-left"></i>Previous', 'Previous page', page <= 1);
        if (start > 1) { h += '<span class="ph-dots">&hellip;</span>'; }
        for (var p = start; p <= end; p++) { h += btn(p, p, 'Page ' + p, false, p === page); }
        if (end < pages) { h += '<span class="ph-dots">&hellip;</span>'; }
        h += btn(page + 1, 'Next<i class="bx bx-chevron-right"></i>', 'Next page', page >= pages) +
            btn(pages, 'Last<i class="bx bx-chevrons-right"></i>', 'Last page', page >= pages);
        return h;
    }

    function fetch() {
        var $m = modal(), $list = $m.find('.ph-list'), $body = $m.find('.ph-body');
        var my = ++state.req;
        $body.addClass('is-busy');
        $.getJSON('/pos_customer_history/', { reg_id: state.reg, page: state.page, page_size: state.size, q: state.q }).done(function (r) {
            if (my !== state.req) { return; }
            if (!r || !r.success) {
                $list.html('<div class="ph-empty"><i class="bx bx-error-circle"></i>' + esc((r && r.errmsg) || 'History pawa jay nai') + '</div>');
                $m.find('.ph-info, .ph-pager').empty();
                return;
            }
            var c = r.customer || {};
            if (c.name || c.customer_no) {
                $m.find('.ph-cust').html(custHtml(c.name || $('#customer_name').val(), c.customer_no, c.mobile));
            }
            $m.find('.ph-count').text(r.all_count + ' bill');
            state.page = r.page;
            if (!r.rows.length) {
                $list.html('<div class="ph-empty"><i class="bx bx-receipt"></i>' +
                    (state.q ? '"' + esc(state.q) + '" diye kono bill pawa jay nai.' : 'Ei customer er kono ager bill nai.') + '</div>');
            } else {
                $list.html($.map(r.rows, card).join(''));
            }
            $body.scrollTop(0);
            $m.find('.ph-info').html(r.total
                ? 'Showing <b>' + r.start + '&ndash;' + r.end + '</b> of <b>' + r.total + '</b> bill' +
                  (state.q ? ' (filtered from ' + r.all_count + ')' : '') + ' &nbsp;&middot;&nbsp; Page <b>' + r.page + '</b> of <b>' + r.pages + '</b>'
                : 'Showing 0 of 0');
            $m.find('.ph-pager').html(r.total ? pager(r.page, r.pages) : '');
        }).fail(function () {
            if (my !== state.req) { return; }
            $list.html('<div class="ph-empty"><i class="bx bx-wifi-off"></i>Network error. Abar try korun.</div>');
            toast('error', 'History load hoy nai (network error).');
        }).always(function () { if (my === state.req) { $body.removeClass('is-busy'); } });
    }

    window.PosHistory = { open: open, sync: sync };

    $(function () {
        css();
        prettySearchBox();
        // after the page's own layout script and pos_extras.js have run
        setTimeout(buildButton, 450);
        $(document).on('change', '#id_register, #id_non_register', function () { setTimeout(sync, 0); });
        // #id_reg_id is filled by script (no change event), so watch it lightly
        var last = null;
        setInterval(function () {
            var cur = regId() + '|' + registerOn();
            if (cur !== last) { last = cur; sync(); }
        }, 500);
    });
})(window.jQuery);
