/* =====================================================================
   Print Settings > Select Bill Templates : screen template picker
   ---------------------------------------------------------------------
   Same look as Select Bill Receipt (bill_receipt/js/receipt_manager.js):
   ready-made cards with a preview, click = used at once (no Save button),
   "Use for all 5 screens", "Customize a copy" -> edit form -> Your templates
   (Edit / Remove).  One tab per screen: Billing, Inv Cancel, Item Cancel,
   Refund Coll., Due Coll.  The stored values are the old ones, so the
   screens themselves do not change.
   ===================================================================== */
(function ($, w, d) {
    'use strict';

    var $root = $('#at-root');
    if (!$root.length) return;

    var URLS = {
        state: $root.data('url-state'),
        select: $root.data('url-select'),
        save: $root.data('url-save'),
        del: $root.data('url-delete')
    };
    var CSRF = $root.data('csrf');
    var CAT = JSON.parse(d.getElementById('at-catalog').textContent || '{}');
    var DOCS = CAT.docs || [];
    var SHOPS = CAT.shops || [];
    var DEF = $.extend({ id: '' }, CAT.default_billing || {});
    var SHOP = {};
    SHOPS.forEach(function (s) { SHOP[s.id] = s; });

    var S = {
        doc: (DOCS[0] || {}).id || 'billing',
        sets: [],
        selected: {},
        saved: false,
        edit: null,      // {set_id, base_shop}
        busy: false
    };

    /* ---------------- helpers ---------------- */
    function esc(s) {
        return String(s === undefined || s === null ? '' : s).replace(/[&<>"']/g, function (c) {
            return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
        });
    }
    function org() { return $('#id_org').val(); }
    function toast(kind, msg) { if (w.toastr) w.toastr[kind](msg); }
    function docInfo(id) { return DOCS.filter(function (x) { return x.id === id; })[0] || { id: id, label: id, title: id }; }
    function shopInfo(doc, id) {
        if (!id) return doc === 'billing' ? DEF : null;
        return SHOP[id] || null;
    }
    function shopName(doc, id) {
        var s = shopInfo(doc, id);
        if (s) return s.name;
        return id ? id : 'Not chosen';
    }
    function canUse(doc, id) {
        if (!id) return doc === 'billing';
        return !!(SHOP[id] && SHOP[id].available && SHOP[id].available[doc]);
    }
    // ready-made cards for one screen: the shop types + Standard POS on Billing
    function readyFor(doc) {
        var out = SHOPS.filter(function (s) { return canUse(doc, s.id); });
        if (doc === 'billing') out.push(DEF);
        return out;
    }
    function setKey(s) { return 'set:' + s.id; }
    function setInUse(s) {
        return DOCS.every(function (x) { return (s.choices[x.id] || '') === (S.selected[x.id] || ''); });
    }

    /* ---------------- mini screen preview ---------------- */
    var COLS = {
        billing: function (s) { return s.dup_rate ? 6 : 5; },
        inv_cancel: function () { return 4; },
        item_cancel: function () { return 5; },
        refund_coll: function () { return 4; },
        due_coll: function () { return 4; }
    };
    var WORD = { billing: 'BILL', inv_cancel: 'INV CANCEL', item_cancel: 'ITEM CANCEL', refund_coll: 'REFUND', due_coll: 'DUE COLL.' };

    function rows(n, cols, check) {
        var h = '';
        for (var i = 0; i < n; i++) {
            h += '<div class="at-tr">' + (check ? '<i class="at-cb"></i>' : '');
            for (var j = 0; j < cols; j++) h += '<i class="at-td' + (j === 1 ? ' at-wide' : '') + '"></i>';
            h += '</div>';
        }
        return h;
    }

    function mini(doc, s, big) {
        if (!s) {
            return '<div class="at-mini at-none' + (big ? ' at-mini-lg' : '') + '"><span>Not chosen</span></div>';
        }
        var acc = s.accent || '#0f766e';
        var cols = (COLS[doc] || COLS.inv_cancel)(s);
        var search = '<div class="at-search"><i class="at-in"></i>' + (s.scan ? '<i class="at-scan" title="Barcode scan"></i>' : '') + '</div>';
        var head = '<div class="at-th">';
        for (var j = 0; j < cols; j++) head += '<i class="at-td' + (j === 1 ? ' at-wide' : '') + (doc === 'billing' && s.dup_rate && j === cols - 2 ? ' at-dup' : '') + '"></i>';
        head += '</div>';
        var main, side = '';
        if (doc === 'billing') {
            main = search + head + rows(4, cols);
            side = '<div class="at-side-p"><i class="at-tot"></i><i class="at-tot"></i><i class="at-tot at-tot-b"></i>' +
                (s.chalan ? '<i class="at-chip" title="Delivery chalan">CH</i>' : '') +
                '<i class="at-btn" style="background:' + esc(acc) + '"></i></div>';
        } else if (doc === 'due_coll') {
            main = search + head + rows(4, cols);
            side = '<div class="at-side-p"><i class="at-tot"></i><i class="at-tot at-tot-b"></i><i class="at-btn" style="background:' + esc(acc) + '"></i></div>';
        } else if (doc === 'refund_coll') {
            main = search + head + rows(3, cols) + '<div class="at-foot"><i class="at-tot"></i><i class="at-btn" style="background:' + esc(acc) + '"></i></div>';
        } else {
            main = search + head + rows(doc === 'item_cancel' ? 4 : 3, cols, doc === 'item_cancel') +
                '<div class="at-foot"><i class="at-btn at-btn-x"></i></div>';
        }
        return '<div class="at-mini' + (big ? ' at-mini-lg' : '') + '" style="--at-acc:' + esc(acc) + '">' +
            '<div class="at-bar"><span>' + esc(WORD[doc] || '') + '</span></div>' +
            '<div class="at-body"><div class="at-main">' + main + '</div>' + side + '</div></div>';
    }

    /* ---------------- gallery ---------------- */
    function readyCard(s) {
        var doc = S.doc, key = 'shop:' + (s.id || '');
        var used = (S.selected[doc] || '') === (s.id || '');
        var h = '<div class="rm-item" data-key="' + esc(key) + '">' +
            '<div class="rm-card at-card' + (used ? ' is-used' : '') + '" data-act="use" title="Click to use it for ' + esc(docInfo(doc).title) + '">' +
            '<span class="rm-check"><i class="bx bx-check"></i></span>' + mini(doc, s) +
            '<div class="rm-name">' + esc(s.name) + '</div>' +
            '<div class="rm-desc">' + esc(doc === 'billing' ? (s.desc || '') : 'The ' + docInfo(doc).title.toLowerCase() + ' screen that goes with the ' + s.name + ' billing screen.') + '</div>' +
            '<div class="rm-meta">' + esc(doc === 'billing' ? (s.features || []).join(' · ') : 'Same look as ' + s.name + ' billing') + '</div></div>' +
            '<div class="rm-links">';
        if (s.id) {
            h += '<button type="button" class="rm-link" data-act="all" title="Billing, Inv Cancel, Item Cancel, Refund Coll. and Due Coll."><i class="bx bx-check-double"></i>Use for all 5</button>' +
                '<button type="button" class="rm-link" data-act="copy"><i class="bx bxs-copy"></i>Customize a copy</button>';
        }
        return h + '</div></div>';
    }

    function setCard(set) {
        var doc = S.doc, used = S.saved && setInUse(set);
        var meta = DOCS.map(function (x) { return x.label + ': ' + shopName(x.id, set.choices[x.id]); }).join(' · ');
        var dots = '<div class="at-dots">' + DOCS.map(function (x) {
            var s = shopInfo(x.id, set.choices[x.id]);
            return '<i title="' + esc(x.label + ': ' + shopName(x.id, set.choices[x.id])) + '" style="background:' + esc(s ? s.accent : '#cbd5e1') + '"></i>';
        }).join('') + '</div>';
        return '<div class="rm-item" data-key="' + esc(setKey(set)) + '">' +
            '<div class="rm-card at-card' + (used ? ' is-used' : '') + '" data-act="use" title="Click to use it for every screen">' +
            '<span class="rm-check"><i class="bx bx-check"></i></span>' + mini(doc, shopInfo(doc, set.choices[doc])) + dots +
            '<div class="rm-name">' + esc(set.name) + '</div>' +
            '<div class="rm-desc at-setmeta">' + esc(meta) + '</div></div>' +
            '<div class="rm-links">' +
            '<button type="button" class="rm-link" data-act="edit"><i class="bx bxs-pencil"></i>Edit</button>' +
            '<button type="button" class="rm-link rm-danger" data-act="remove"><i class="bx bxs-trash"></i>Remove</button>' +
            '</div></div>';
    }

    function strip() {
        return DOCS.map(function (x) {
            var id = S.selected[x.id] || '', s = shopInfo(x.id, id);
            var name = shopName(x.id, id);
            return '<button type="button" class="at-pill' + (x.id === S.doc ? ' active' : '') + (s ? '' : ' at-pill-off') + '" data-doc="' + esc(x.id) + '">' +
                '<i class="bx ' + esc(x.icon) + '"></i><span class="at-pill-l">' + esc(x.label) + '</span>' +
                '<b style="' + (s ? 'color:' + esc(s.accent) : '') + '">' + esc(name) + '</b></button>';
        }).join('');
    }

    function render() {
        var doc = S.doc, info = docInfo(doc);
        $('#at-tabs button').removeClass('active').filter('[data-doc="' + doc + '"]').addClass('active');
        $('#at-ready-sub').text('Click a card to use it on the ' + info.title + ' screen at once.' +
            (doc === 'billing' ? ' Standard POS is used when no shop type is chosen.' : ''));
        $('#at-ready').html(readyFor(doc).map(readyCard).join(''));
        $('#at-own').html(S.sets.length
            ? S.sets.map(setCard).join('')
            : '<div class="rm-empty">No own template yet. Use <b>Customize a copy</b> on a ready-made one, or <b>New template</b>.</div>');
        $('#at-strip').html(strip());
        var cur = S.selected[doc] || '';
        $('#at-inuse').html('In use for <b>' + esc(info.title) + '</b>: <b>' + esc(shopName(doc, cur)) + '</b>');

        var missing = DOCS.filter(function (x) { return x.id !== 'billing' && !S.selected[x.id]; });
        if (S.saved && missing.length) {
            $('#at-note').text('No template chosen yet for: ' + missing.map(function (x) { return x.label; }).join(', ') +
                '. Those screens show "Templates Not Found" until you pick one.').show();
        } else if (!S.saved) {
            $('#at-note').text('No templates chosen yet for this organization. Click a card: the other screens get the same shop type, you can change each one later.').show();
        } else {
            $('#at-note').hide().text('');
        }
    }

    function load() {
        var o = org();
        if (!o) return;
        $.getJSON(URLS.state, { org_filter: o }).done(function (r) {
            if (!r.success) { toast('warning', r.errmsg || 'Could not load templates'); return; }
            S.sets = r.sets || [];
            S.selected = r.selected || {};
            S.saved = !!r.saved;
            render();
        }).fail(function () { toast('warning', 'Could not load templates'); });
    }

    function changed() {
        load();
        if (typeof w.AT_reloadTable === 'function') w.AT_reloadTable();
    }

    function post(url, data) {
        data.org = org();
        return $.ajax({ url: url, method: 'POST', headers: { 'X-CSRFToken': CSRF }, data: data, dataType: 'json' })
            .done(function (r) {
                if (r.success) { toast('success', r.msg); changed(); } else toast('warning', r.errmsg || 'Failed');
            })
            .fail(function () { toast('error', 'Could not save, please try again'); });
    }

    function use(doc, key) {
        if (S.busy) return;
        S.busy = true;
        post(URLS.select, { doc: doc, key: key }).always(function () { S.busy = false; });
    }

    /* ---------------- edit form ---------------- */
    function buildForm() {
        $('#at-f-docs').html(DOCS.map(function (x) {
            var opts = SHOPS.filter(function (s) { return canUse(x.id, s.id); })
                .map(function (s) { return '<option value="' + esc(s.id) + '">' + esc(s.name) + '</option>'; });
            if (x.id === 'billing') opts.push('<option value="">' + esc(DEF.name) + '</option>');
            else opts.unshift('<option value="" disabled>Choose a template</option>');
            return '<div class="rm-col at-f-col"><label class="rm-label" for="at-f-' + esc(x.id) + '"><i class="bx ' + esc(x.icon) + '"></i> ' + esc(x.title) + '</label>' +
                '<select class="form-select" id="at-f-' + esc(x.id) + '" data-doc="' + esc(x.id) + '">' + opts.join('') + '</select></div>';
        }).join(''));
    }

    function formChoices() {
        var c = {};
        DOCS.forEach(function (x) { c[x.id] = $('#at-f-' + x.id).val() || ''; });
        return c;
    }

    function refreshEdit() {
        var c = formChoices();
        $('#at-e-prev').html(DOCS.map(function (x) {
            return '<div class="at-side-item' + (x.id === S.doc ? ' active' : '') + '">' + mini(x.id, shopInfo(x.id, c[x.id])) +
                '<div class="at-side-l">' + esc(x.label) + '</div></div>';
        }).join(''));
    }

    function openEdit(title, name, choices, setId, base) {
        S.edit = { set_id: setId || '', base_shop: base || '' };
        $('#at-e-title').text(title);
        $('#at-f-name').val(name);
        DOCS.forEach(function (x) {
            var v = choices[x.id] || '';
            if (!canUse(x.id, v)) v = x.id === 'billing' ? '' : null;
            $('#at-f-' + x.id).val(v === null ? '' : v);
        });
        refreshEdit();
        $('#at-edit').addClass('show');
        $('html, body').animate({ scrollTop: $('#at-edit').offset().top - 90 }, 250);
        $('#at-f-name').trigger('focus');
    }

    function saveEdit(useIt) {
        var name = $.trim($('#at-f-name').val());
        if (!name) { toast('warning', 'Please give the template a name'); $('#at-f-name').trigger('focus'); return; }
        var c = formChoices();
        var miss = DOCS.filter(function (x) { return x.id !== 'billing' && !c[x.id]; })[0];
        if (miss) { toast('warning', 'Please choose a template for ' + miss.title); $('#at-f-' + miss.id).trigger('focus'); return; }
        post(URLS.save, {
            set_id: S.edit.set_id, base_shop: S.edit.base_shop, name: name,
            choices: JSON.stringify(c), use_it: useIt ? 1 : 0
        }).done(function (r) { if (r.success) $('#at-edit').removeClass('show'); });
    }

    /* ---------------- events ---------------- */
    $root.on('click', '#at-tabs button, .at-pill', function () {
        S.doc = $(this).data('doc');
        render();
        if ($('#at-edit').hasClass('show')) refreshEdit();
    });

    $root.on('click', '[data-act]', function (e) {
        var act = $(this).data('act');
        var key = String($(this).closest('.rm-item').data('key') || '');
        e.stopPropagation();
        if (key.indexOf('set:') === 0) {
            var set = S.sets.filter(function (x) { return setKey(x) === key; })[0];
            if (!set) return;
            if (act === 'use') {
                use('all', key);
            } else if (act === 'edit') {
                openEdit('Edit “' + set.name + '”', set.name, set.choices, set.id, set.base_shop);
            } else if (act === 'remove') {
                if (!w.confirm('Remove the template "' + set.name + '"? The screens keep what they use now.')) return;
                post(URLS.del, { set_id: set.id }).done(function (r) {
                    if (r.success && S.edit && String(S.edit.set_id) === String(set.id)) $('#at-edit').removeClass('show');
                });
            }
            return;
        }
        var id = key.slice(5), s = shopInfo(S.doc, id);
        if (!s) return;
        if (act === 'use') {
            use(S.doc, key);
        } else if (act === 'all') {
            use('all', key);
        } else if (act === 'copy') {
            var c = {};
            DOCS.forEach(function (x) { c[x.id] = canUse(x.id, id) ? id : (S.selected[x.id] || ''); });
            openEdit('Customize a copy of “' + s.name + '”', s.name + ' (copy)', c, '', id);
        }
    });

    $('#at-new').on('click', function () {
        var c = {};
        DOCS.forEach(function (x) { c[x.id] = S.selected[x.id] || ((SHOPS[0] && canUse(x.id, SHOPS[0].id)) ? SHOPS[0].id : ''); });
        openEdit('New template', 'My template', c, '', '');
    });
    $('#at-edit').on('input change', 'select', refreshEdit);
    $('#at-e-cancel').on('click', function () { $('#at-edit').removeClass('show'); });
    $('#at-e-save').on('click', function () { saveEdit(false); });
    $('#at-e-use').on('click', function () { saveEdit(true); });

    buildForm();
    $('#id_org').on('change', function () { $('#at-edit').removeClass('show'); load(); });
    load();
})(jQuery, window, document);
