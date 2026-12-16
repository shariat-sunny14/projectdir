/* =====================================================================
   Print Settings > Select Bill Receipt : print template manager
   ---------------------------------------------------------------------
   Ready-made templates (gallery) -> Adjust -> Save & use it
   Customize a copy / New template -> edit form -> Your templates
   Separate choice for Bill Receipt and Delivery Chalan.
   Preview with last bill opens the real bill window with the settings.
   ===================================================================== */
(function ($, w, d) {
    'use strict';

    var $root = $('#rm-root');
    if (!$root.length) return;

    var URLS = {
        list: $root.data('url-list'),
        select: $root.data('url-select'),
        save: $root.data('url-save'),
        del: $root.data('url-delete'),
        style: $root.data('url-style'),
        header: $root.data('url-header'),
        receipt: $root.data('url-receipt'),
        chalan: $root.data('url-chalan')
    };
    var CSRF = $root.data('csrf');
    var PRESETS = JSON.parse(d.getElementById('rm-presets').textContent || '[]');
    var OPTS = JSON.parse(d.getElementById('rm-options').textContent || '{}');
    var hdNode = d.getElementById('rm-headers');
    var HEADERS = JSON.parse(hdNode ? hdNode.textContent || '[]' : '[]');
    var hcNode = d.getElementById('rm-hcolors');
    var HCOLORS = JSON.parse(hcNode ? hcNode.textContent || '[]' : '[]');
    var PAPER = {};
    (OPTS.papers || []).forEach(function (p) { PAPER[p.v] = p; });

    /* bill designs (same keys as select_bill_receipt/layouts.py DESIGNS):
       key -> [name, receipt text, chalan text] */
    var DESIGNS = {
        old: ['Old', 'The boxed bill as before: customer box, item grid, totals table.', 'The boxed chalan as before: customer box, driver box, item grid, total qty.'],
        'new': ['New', 'Clean invoice: details in two columns, ruled item list, totals and PAID / DUE stamp.', 'Clean chalan: details in two columns, driver line, ruled item list and quantity totals.'],
        minimal: ['Minimal', 'Only black hairlines and white space: no boxes, no colour bands.', 'Only black hairlines and white space: no boxes, no colour bands.'],
        boxed: ['Boxed Grid', 'Every part in a full black grid: details, items, payments and totals.', 'Every part in a full black grid: details, driver, items and quantity totals.'],
        band: ['Bold Band', 'A solid colour band with the copy name on top, coloured item header.', 'A solid colour band with the copy name on top, coloured item header.'],
        thermal: ['Thermal', 'Narrow slip look in typewriter letters, centred on the page.', 'Narrow slip look in typewriter letters, centred on the page.'],
        card: ['Modern Card', 'Details, items and totals in rounded black-framed cards.', 'Details, items and quantity totals in rounded black-framed cards.'],
        ledger: ['Ledger', 'Classic account book: serif letters, column rules, double lines.', 'Classic account book: serif letters, column rules, double lines.'],
        twocol: ['Two Column', 'Customer details in a side panel on the left, items and totals on the right.', 'Customer and chalan details in a side panel on the left, items on the right.'],
        stripe: ['Zebra Stripe', 'Dark item header and grey striped rows, easy to follow line by line.', 'Dark item header and grey striped rows, easy to follow line by line.'],
        elegant: ['Elegant', 'Centred title, thick top / bottom rules (book-table look), no row lines.', 'Centred title, thick top / bottom rules (book-table look), no row lines.'],
        corporate: ['Corporate', 'Colour side bar, titled sections and a framed totals box.', 'Colour side bar, titled sections and a framed totals box.']
    };
    function designOk(v) { return Object.prototype.hasOwnProperty.call(DESIGNS, v); }

    var S = {
        doc: 'receipt',
        custom: [],
        selected: { receipt: '', chalan: '' },
        formats: { receipt: '', chalan: '' },
        sample: {},
        styles: { receipt: 'old', chalan: 'old' },   // bill design per document: old / new / other DESIGNS key
        header: '',      // company header design ('' = as the template says)
        headerColor: '', // company header colour ('' = the template's colour)
        org: {},         // company details for the header previews
        open: null,      // key of the card in the Adjust panel
        edit: null       // {layout_id, base_preset}
    };

    /* ---------------- helpers ---------------- */
    function esc(s) {
        return String(s === undefined || s === null ? '' : s).replace(/[&<>"']/g, function (c) {
            return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
        });
    }
    function org() { return $('#id_org').val(); }
    function cfgOf(key) {
        var p = PRESETS.filter(function (x) { return x.key === key; })[0];
        if (p) return { name: p.name, config: $.extend({}, p.config), preset: p.id, own: false };
        var c = S.custom.filter(function (x) { return x.key === key; })[0];
        if (c) return { name: c.name, config: $.extend({}, c.config), preset: c.base_preset, own: true, id: c.id };
        return null;
    }
    function docWord() { return S.doc === 'chalan' ? 'CHALAN' : 'BILL'; }
    function toast(kind, msg) { if (w.toastr) w.toastr[kind](msg); }

    function meta(c) {
        var code = { body: 'barcode in bill', header: 'barcode top', bottom_right: 'barcode bottom right', bottom_left: 'barcode bottom left', none: 'no barcode' }[c.code] || '';
        var bits = [c.paper === 'Letter' ? 'Letter' : c.paper];
        if (c.pad && c.pad !== 'none') bits.push('pad space');
        if (!c.letterhead) bits.push('no letterhead');
        if (parseFloat(c.scale) && parseFloat(c.scale) !== 100) bits.push(c.scale + '%');
        bits.push(code);
        return bits.join(' · ');
    }

    /* ---------------- mini page preview ---------------- */
    function mini(c, big) {
        var p = PAPER[c.paper] || { w: 210, h: 297 };
        var W = big ? 230 : 112, H = Math.round(W * p.h / p.w), k = W / p.w;
        var pt = (c.pad === 'top' || c.pad === 'both') ? (+c.pad_top || 0) : 0;
        var pb = (c.pad === 'bottom' || c.pad === 'both') ? (+c.pad_bottom || 0) : 0;
        var mt = Math.max(2, ((+c.mt || 0) + pt) * k), mb = Math.max(2, ((+c.mb || 0) + pb) * k);
        var ml = Math.max(2, (+c.ml || 0) * k), mr = Math.max(2, (+c.mr || 0) * k);
        var code = '<span class="rm-code"></span>';
        var lhOn = c.letterhead === true || c.letterhead === 'true';
        var ftOn = c.footer === true || c.footer === 'true';
        var wantCode = c.code === 'header' && !lhOn ? 'body' : c.code;

        var lh = lhOn ? (wantCode === 'header'
            ? '<div class="rm-lhrow"><div class="rm-b rm-b-lh">LETTERHEAD</div>' + code + '</div>'
            : '<div class="rm-b rm-b-lh">LETTERHEAD</div>') : '';
        var ft = ftOn ? '<div class="rm-b rm-b-ft">FOOTER</div>' : '';
        var body = '<div class="rm-b rm-b-body">' + docWord() + (wantCode === 'body' ? code : '') + '</div>';
        var cr = (wantCode === 'bottom_right' || wantCode === 'bottom_left')
            ? '<div class="rm-coderow' + (wantCode === 'bottom_left' ? ' rm-left' : '') + '"><span class="rm-line"></span>' + code + '</div>' : '';
        var push = '<div style="margin-top:auto"></div>';
        var inner;
        if (c.order === 'body_lh_ft') inner = body + cr + (lh || ft ? push : '') + lh + ft;
        else if (c.order === 'lh_ft_body') inner = lh + ft + body + cr;
        else inner = lh + body + cr + ft;

        var pads = '';
        if (pt) pads += '<div class="rm-b rm-b-pad" style="top:2px;height:' + Math.max(6, pt * k - 3) + 'px">PAD</div>';
        if (pb) pads += '<div class="rm-b rm-b-pad" style="bottom:2px;height:' + Math.max(6, pb * k - 3) + 'px">PAD</div>';
        var sc = parseFloat(c.scale) && parseFloat(c.scale) !== 100 ? '<span class="rm-scale">' + esc(c.scale) + '%</span>' : '';
        return '<div class="rm-mini' + (big ? ' rm-mini-lg' : '') + '" style="height:' + H + 'px;padding:' + mt + 'px ' + mr + 'px ' + mb + 'px ' + ml + 'px">' +
            pads + '<div class="rm-mini-in">' + inner + '</div>' + sc + '</div>';
    }

    /* ---------------- gallery ---------------- */
    function card(key, name, desc, c, own) {
        var used = S.selected[S.doc] === key;
        var h = '<div class="rm-item" data-key="' + esc(key) + '">' +
            '<div class="rm-card' + (used ? ' is-used' : '') + (S.open === key ? ' is-open' : '') + '" data-act="open" title="Click to adjust and use">' +
            '<span class="rm-check"><i class="bx bx-check"></i></span>' + mini(c) +
            '<div class="rm-name">' + esc(name) + '</div>' +
            (desc ? '<div class="rm-desc">' + esc(desc) + '</div>' : '<div class="rm-desc"></div>') +
            '<div class="rm-meta">' + esc(meta(c)) + '</div></div>' +
            '<div class="rm-links">';
        if (own) {
            h += '<button type="button" class="rm-link" data-act="edit"><i class="bx bxs-pencil"></i>Edit</button>' +
                '<button type="button" class="rm-link rm-danger" data-act="remove"><i class="bx bxs-trash"></i>Remove</button>';
        } else {
            h += '<button type="button" class="rm-link" data-act="copy"><i class="bx bxs-copy"></i>Customize a copy</button>';
        }
        return h + '</div></div>';
    }

    function render() {
        $('#rm-ready').html(PRESETS.map(function (p) { return card(p.key, p.name, p.desc, p.config, false); }).join(''));
        $('#rm-own').html(S.custom.length
            ? S.custom.map(function (c) { return card(c.key, c.name, '', c.config, true); }).join('')
            : '<div class="rm-empty">No own template yet. Use <b>Customize a copy</b> on a ready-made one, or <b>New template</b>.</div>');
        var cur = cfgOf(S.selected[S.doc]);
        $('#rm-inuse').html('In use for <b>' + (S.doc === 'chalan' ? 'Delivery Chalan' : 'Bill Receipt') + '</b>: <b>' + esc(cur ? cur.name : 'Classic') + '</b>');

        // bill design (Bill Receipt: Old / New / ... Receipt, Delivery Chalan: Old / New / ... Chalan)
        var isCh = S.doc === 'chalan', cur_st = designOk(S.styles[S.doc]) ? S.styles[S.doc] : 'old';
        var word = isCh ? ' Chalan' : ' Receipt';
        $('#rm-design').show();
        $('#rm-design .rm-eyebrow').text(isCh ? 'Chalan design' : 'Receipt design');
        $('#rm-design .rm-sub').text(isCh
            ? 'How the delivery chalan itself looks. All show the same data; the template below still sets paper, letterhead, footer and pad space.'
            : 'How the bill itself looks. All show the same data; the template below still sets paper, letterhead, footer and pad space.');
        $('.rm-dcard').each(function () {
            var $c = $(this), st = $c.data('style'), d = DESIGNS[st] || DESIGNS.old;
            $c.toggleClass('is-used', st === cur_st);
            $c.find('.rm-dtext strong').text(d[0] + word);
            $c.find('.rm-dtext small').text(isCh ? d[2] : d[1]);
        });
        $('#rm-inuse').append(' &middot; <b>' + esc((DESIGNS[cur_st] || DESIGNS.old)[0] + word) + '</b>');

        // company header design
        renderHeaders();
        var hdName = headerName(S.header);
        $('#rm-inuse').append(' &middot; Header: <b>' + esc(hdName || 'as the template') + '</b>');
        $('#f_header_hint').toggle(!!S.header);

        // choosing a template here also makes the pad format the one in use (no format select any more)
        $('#rm-note').hide().text('');
        if (S.open) openAdjust(S.open, true);
    }

    function load() {
        var o = org();
        if (!o) return;
        $.getJSON(URLS.list, { org_filter: o }).done(function (r) {
            if (!r.success) { toast('warning', r.errmsg || 'Could not load templates'); return; }
            S.custom = r.custom || [];
            S.selected = r.selected || S.selected;
            S.formats = r.formats || S.formats;
            S.sample = r.sample || {};
            var rs = r.styles || { receipt: r.style, chalan: 'old' };
            S.styles = { receipt: designOk(rs.receipt) ? rs.receipt : 'old', chalan: designOk(rs.chalan) ? rs.chalan : 'old' };
            S.header = r.header || '';
            S.headerColor = r.header_color || '';
            S.org = r.org || {};
            if (S.open && !cfgOf(S.open)) S.open = null;
            render();
            // format selects show what is saved
            if (S.formats.receipt) $('#bill_receipt').val(S.formats.receipt);
            if (S.formats.chalan) $('#deliver_chalan').val(S.formats.chalan);
        });
    }

    /* ---------------- header (letterhead) designs ----------------
       Each card shows the real letterhead (tbox_receipt.css + tbr_headers.css)
       with this company's details, scaled down: what you see is what prints. */
    var ICON = {
        pin: '<path d="M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
        phone: '<path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z"/>',
        mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
        web: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
        fax: '<path d="M7 9V3h10v6"/><rect x="3" y="9" width="18" height="9" rx="2"/><path d="M7 14h10v7H7z"/>'
    };
    function icon(n) {
        return '<svg class="tbr-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (ICON[n] || '') + '</svg>';
    }
    function clean(v) {
        v = (v === null || v === undefined) ? '' : String(v).trim();
        return (v === 'None' || v === 'null' || v === 'undefined') ? '' : v;
    }
    function initials(name) {
        var parts = clean(name).replace(/\./g, ' ').split(/\s+/).filter(function (p) { return p && !/^m\/s$/i.test(p); });
        return (parts.slice(0, 2).map(function (p) { return p.charAt(0); }).join('') || 'T').toUpperCase();
    }
    function mixTint(hex, a) {
        var m = /^#?([0-9a-f]{6})$/i.exec(hex || '');
        if (!m) return '#f1f5f4';
        var n = parseInt(m[1], 16), r = n >> 16, g = (n >> 8) & 255, b = n & 255;
        var f = function (v) { return Math.round(v * a + 255 * (1 - a)); };
        return 'rgb(' + f(r) + ',' + f(g) + ',' + f(b) + ')';
    }
    function headerName(key) {
        var h = HEADERS.filter(function (x) { return x.v === key; })[0];
        return h ? h.t : '';
    }
    function templateCfg() {
        var cur = cfgOf(S.selected[S.doc]) || cfgOf('preset:classic') || { config: OPTS.defaults || {} };
        return cur.config || {};
    }

    function letterhead(style) {
        var o = S.org || {}, c = templateCfg();
        var accent = S.headerColor || (/^#[0-9a-f]{6}$/i.test(c.accent || '') ? c.accent : '#1f2937');
        var name = clean(o.org_name) || $('#id_org option:selected').text().trim() || 'Your Company Name';
        var logo = clean(o.org_logo);
        var logoHtml = logo
            ? '<img alt="logo" src="' + esc(logo) + '" data-ini="' + esc(initials(name)) + '">'
            : '<div class="tbr-lh-ini">' + esc(initials(name)) + '</div>';
        var addr = clean(o.address) || 'Company address';
        var parts = [];
        var hot = [o.phone, o.hotline].map(clean).filter(Boolean).join(', ');
        parts.push(['phone', hot || '01XXXXXXXXX']);
        if (clean(o.email)) parts.push(['mail', clean(o.email)]);
        if (clean(o.website)) parts.push(['web', clean(o.website)]);
        if (clean(o.fax)) parts.push(['fax', 'Fax ' + clean(o.fax)]);
        var note = clean(c.header_note);
        var title = S.doc === 'chalan' ? 'Delivery Chalan' : 'Bill Receipt';
        var sub = S.doc === 'chalan' ? '' : 'Invoice';
        return '<div class="tbr-sheet rm-hsheet" style="--tbr-accent:' + accent + ';--tbr-tint:' + mixTint(accent, 0.08) + ';--tbr-tint2:' + mixTint(accent, 0.16) + '">' +
            '<div class="tbr-lh tbr-lh--' + esc(style) + '">' +
            '<div class="tbr-lh-logo">' + logoHtml + '</div>' +
            '<div class="tbr-lh-org">' +
            '<div class="tbr-lh-name">' + esc(name) + '</div>' +
            '<div class="tbr-lh-note"' + (note ? '' : ' style="display:none"') + '>' + esc(note) + '</div>' +
            '<div class="tbr-lh-line"><span class="tbr-wrap">' + icon('pin') + esc(addr) + '</span></div>' +
            '<div class="tbr-lh-line">' + parts.map(function (p) { return '<span>' + icon(p[0]) + esc(p[1]) + '</span>'; }).join('') + '</div>' +
            '</div>' +
            '<div class="tbr-lh-side"><div class="tbr-lh-doc"><div class="tbr-lh-doc-t">' + esc(title) + '</div>' +
            (sub ? '<div class="tbr-lh-doc-s">' + esc(sub) + '</div>' : '') + '</div><div class="tbr-lh-code"></div></div>' +
            '</div><div class="tbr-lh-rule" data-hs="' + esc(style) + '"></div></div>';
    }

    function renderHeaders() {
        var $g = $('#rm-hgrid');
        if (!$g.length) return;
        var tplStyle = templateCfg().header_style || 'tbox';
        var cards = [{ v: '', t: 'As the template says', desc: 'No own header: each template uses its own letterhead style (now: ' + (headerName(tplStyle) || 'Classic TBOX') + ').', show: tplStyle }]
            .concat(HEADERS.map(function (h) { return { v: h.v, t: h.t, desc: h.desc, show: h.v }; }));
        $g.html(cards.map(function (h, i) {
            var used = (S.header || '') === h.v;
            return '<button type="button" class="rm-hcard' + (used ? ' is-used' : '') + '" data-hd="' + esc(h.v) + '" title="Click to use this header">' +
                '<span class="rm-hprev">' + letterhead(h.show) + '</span>' +
                '<span class="rm-htext"><strong>' + (h.v ? (i) + '. ' : '') + esc(h.t) + '</strong><small>' + esc(h.desc) + '</small></span>' +
                '<span class="rm-dcheck"><i class="bx bx-check"></i></span></button>';
        }).join(''));
        // colour swatches
        var tplAcc = /^#[0-9a-f]{6}$/i.test(templateCfg().accent || '') ? templateCfg().accent : '#1f2937';
        $('#rm-hsw').html('<button type="button" class="rm-hsw-b rm-hsw-def' + (!S.headerColor ? ' is-on' : '') + '" data-c="" title="Template colour" style="--c:' + esc(tplAcc) + '"></button>' +
            HCOLORS.map(function (c) {
                return '<button type="button" class="rm-hsw-b' + (S.headerColor === c.v ? ' is-on' : '') + '" data-c="' + esc(c.v) + '" title="' + esc(c.t) + '" style="--c:' + esc(c.v) + '"></button>';
            }).join(''));
        $('#rm-hcustom').val(S.headerColor || tplAcc);
        $g.find('.tbr-lh-logo img').on('load', fitHeaders).on('error', function () {
            $(this).replaceWith($('<div class="tbr-lh-ini"></div>').text($(this).attr('data-ini') || ''));
            fitHeaders();
        });
        fitHeaders();
    }

    function fitHeaders() {
        $('#rm-hgrid .rm-hprev').each(function () {
            var box = this, sh = box.firstChild;
            if (!sh || !box.clientWidth) return;
            var k = box.clientWidth / sh.offsetWidth;
            sh.style.transform = 'scale(' + k + ')';
            box.style.height = Math.ceil(sh.offsetHeight * k) + 'px';
        });
    }
    $(w).on('resize', function () { clearTimeout(fitHeaders.t); fitHeaders.t = setTimeout(fitHeaders, 120); });

    $root.on('click', '.rm-hcard', function () {
        var hd = String($(this).data('hd') || '');
        if (hd === (S.header || '')) return;
        $.ajax({ url: URLS.header, method: 'POST', headers: { 'X-CSRFToken': CSRF }, data: { org: org(), design: hd } })
            .done(function (r) {
                if (r.success) { S.header = hd; render(); toast('success', r.msg); $('#id_org').trigger('change'); } else toast('warning', r.errmsg);
            })
            .fail(function () { toast('warning', 'Could not save the header design'); });
    });

    function saveColor(col) {
        if (col === (S.headerColor || '')) return;
        $.ajax({ url: URLS.header, method: 'POST', headers: { 'X-CSRFToken': CSRF }, data: { org: org(), color: col } })
            .done(function (r) {
                if (r.success) { S.headerColor = col; render(); toast('success', r.msg); } else toast('warning', r.errmsg);
            })
            .fail(function () { toast('warning', 'Could not save the header colour'); });
    }
    $root.on('click', '.rm-hsw-b', function () { saveColor(String($(this).data('c') || '').toLowerCase()); });
    $root.on('change', '#rm-hcustom', function () { saveColor(String(this.value || '').toLowerCase()); });

    $('#rm-hd-preview').on('click', function () {
        var c = $.extend({}, templateCfg());
        if (S.header) c.header_style = S.header;
        if (S.headerColor) c.accent = S.headerColor;
        c.header_preview = true;
        preview(c);
    });

    /* ---------------- adjust panel ---------------- */
    function padFields(prefix) {
        var mode = $('#' + prefix + 'pad').val();
        $('#' + prefix + 'pad_top').closest('.rm-col-sm').toggle(mode === 'top' || mode === 'both');
        $('#' + prefix + 'pad_bottom').closest('.rm-col-sm').toggle(mode === 'bottom' || mode === 'both');
    }

    function adjustCfg() {
        var it = cfgOf(S.open);
        if (!it) return null;
        var c = it.config;
        c.pad = $('#a_pad').val();
        c.pad_top = +$('#a_pad_top').val() || 0;
        c.pad_bottom = +$('#a_pad_bottom').val() || 0;
        if (c.pad === 'top' || c.pad === 'both') { if (!c.pad_top) c.pad_top = 30; } else c.pad_top = 0;
        if (c.pad === 'bottom' || c.pad === 'both') { if (!c.pad_bottom) c.pad_bottom = 15; } else c.pad_bottom = 0;
        c.code = $('#a_code').val();
        return c;
    }

    function openAdjust(key, keepValues) {
        var it = cfgOf(key);
        if (!it) return;
        S.open = key;
        $('.rm-card').removeClass('is-open');
        $('.rm-item[data-key="' + key.replace(/"/g, '') + '"] .rm-card').addClass('is-open');
        $('#a_title').text('Adjust “' + it.name + '”');
        if (!keepValues) {
            $('#a_pad').val(it.config.pad || 'none');
            $('#a_pad_top').val(it.config.pad_top || 30);
            $('#a_pad_bottom').val(it.config.pad_bottom || 15);
            $('#a_code').val(it.config.code || 'body');
        }
        padFields('a_');
        $('#a_prev').html(mini(adjustCfg()));
        $('#rm-adjust').addClass('show');
    }

    function changed(a, b) {
        return ['pad', 'pad_top', 'pad_bottom', 'code'].some(function (k) { return String(a[k] || 0) !== String(b[k] || 0); });
    }

    function useKey(key, msg) {
        return $.ajax({
            url: URLS.select, method: 'POST', headers: { 'X-CSRFToken': CSRF },
            data: { org: org(), doc: S.doc, key: key }
        }).done(function (r) {
            if (r.success) { toast('success', msg || r.msg); $('#id_org').trigger('change'); } else toast('warning', r.errmsg);
        });
    }

    function saveLayout(data) {
        data.org = org();
        data.config = JSON.stringify(data.config);
        return $.ajax({ url: URLS.save, method: 'POST', headers: { 'X-CSRFToken': CSRF }, data: data })
            .done(function (r) {
                if (r.success) { toast('success', r.msg); $('#id_org').trigger('change'); } else toast('warning', r.errmsg);
            });
    }

    function preview(c) {
        var o = org(), s = S.sample || {};
        var lay = encodeURIComponent(JSON.stringify(c));
        if (typeof w.modal_lg !== 'function') { toast('warning', 'Preview window is not available on this page.'); return; }
        if (S.doc === 'chalan') {
            if (!s.chalan_id) { toast('info', 'No delivery chalan yet for this organization to preview with.'); return; }
            w.modal_lg('Chalan preview', URLS.chalan + '?id=' + s.chalan_inv_id + '&org_id=' + o + '&chalan_id=' + s.chalan_id + '&layout=' + lay);
        } else {
            if (!s.inv_id) { toast('info', 'No bill yet for this organization to preview with.'); return; }
            w.modal_lg('Bill preview', URLS.receipt + '?id=' + s.inv_id + '&org_id=' + o + '&layout=' + lay);
        }
    }

    /* ---------------- edit form ---------------- */
    var F = ['paper', 'order', 'header_style', 'header_note', 'footer_text', 'mt', 'mr', 'mb', 'ml', 'pad', 'pad_top', 'pad_bottom', 'code', 'scale', 'accent'];

    function formCfg() {
        var c = {};
        F.forEach(function (k) { c[k] = $('#f_' + k).val(); });
        ['mt', 'mr', 'mb', 'ml', 'pad_top', 'pad_bottom', 'scale'].forEach(function (k) { c[k] = parseFloat(c[k]) || 0; });
        if (!c.scale) c.scale = 100;
        if (c.pad === 'none' || c.pad === 'bottom') c.pad_top = 0;
        if (c.pad === 'none' || c.pad === 'top') c.pad_bottom = 0;
        c.letterhead = $('#f_letterhead').is(':checked');
        c.footer = $('#f_footer').is(':checked');
        return c;
    }

    function openEdit(title, name, c, layoutId, base) {
        S.edit = { layout_id: layoutId || '', base_preset: base || '' };
        $('#e_title').text(title);
        $('#f_name').val(name);
        F.forEach(function (k) { $('#f_' + k).val(c[k] === undefined ? '' : c[k]); });
        if (!c.pad_top) $('#f_pad_top').val(30);
        if (!c.pad_bottom) $('#f_pad_bottom').val(15);
        $('#f_letterhead').prop('checked', c.letterhead === true || c.letterhead === 'true');
        $('#f_footer').prop('checked', c.footer === true || c.footer === 'true');
        refreshEdit();
        $('#rm-adjust').removeClass('show');
        S.open = null;
        $('.rm-card').removeClass('is-open');
        $('#rm-edit').addClass('show');
        var top = $('#rm-edit').offset().top - 90;
        $('html, body').animate({ scrollTop: top }, 250);
        $('#f_name').trigger('focus');
    }

    function refreshEdit() {
        padFields('f_');
        $('#f_header_style').closest('.rm-col').toggle($('#f_letterhead').is(':checked'));
        $('#e_prev').html(mini(formCfg(), true));
    }

    function saveEdit(useIt) {
        var name = $.trim($('#f_name').val());
        if (!name) { toast('warning', 'Please give the template a name'); $('#f_name').trigger('focus'); return; }
        saveLayout({
            layout_id: S.edit.layout_id, base_preset: S.edit.base_preset, name: name,
            config: formCfg(), use_for: useIt ? S.doc : ''
        }).done(function (r) { if (r.success) $('#rm-edit').removeClass('show'); });
    }

    /* ---------------- events ---------------- */
    $root.on('click', '.rm-seg button', function () {
        S.doc = $(this).data('doc');
        $('.rm-seg button').removeClass('active');
        $(this).addClass('active');
        S.open = null;
        $('#rm-adjust').removeClass('show');
        render();
    });

    $root.on('click', '.rm-dcard', function () {
        var st = $(this).data('style');
        var doc = S.doc;
        if (st === S.styles[doc]) return;
        $.ajax({ url: URLS.style, method: 'POST', headers: { 'X-CSRFToken': CSRF }, data: { org: org(), style: st, doc: doc } })
            .done(function (r) {
                if (r.success) { S.styles[doc] = st; render(); toast('success', r.msg); $('#id_org').trigger('change'); } else toast('warning', r.errmsg);
            });
    });

    $root.on('click', '[data-act]', function (e) {
        var act = $(this).data('act');
        var key = $(this).closest('.rm-item').data('key');
        var it = cfgOf(key);
        if (!it) return;
        e.stopPropagation();
        if (act === 'open') {
            openAdjust(key);
            $('html, body').animate({ scrollTop: $('#rm-adjust').offset().top - 140 }, 250);
        } else if (act === 'copy') {
            openEdit('Customize a copy of “' + it.name + '”', it.name + ' (copy)', it.config, '', it.preset);
        } else if (act === 'edit') {
            openEdit('Edit “' + it.name + '”', it.name, it.config, it.id, it.preset);
        } else if (act === 'remove') {
            if (!w.confirm('Remove the template "' + it.name + '"?')) return;
            $.ajax({ url: URLS.del, method: 'POST', headers: { 'X-CSRFToken': CSRF }, data: { org: org(), layout_id: it.id } })
                .done(function (r) { if (r.success) { toast('success', r.msg); if (S.open === key) { S.open = null; $('#rm-adjust').removeClass('show'); } load(); } else toast('warning', r.errmsg); });
        }
    });

    $('#a_pad, #a_pad_top, #a_pad_bottom, #a_code').on('input change', function () {
        padFields('a_');
        var c = adjustCfg();
        if (c) $('#a_prev').html(mini(c));
    });
    $('#a_cancel').on('click', function () { S.open = null; $('#rm-adjust').removeClass('show'); $('.rm-card').removeClass('is-open'); });
    $('#a_preview').on('click', function () { var c = adjustCfg(); if (c) preview(c); });
    $('#a_save').on('click', function () {
        var it = cfgOf(S.open), c = adjustCfg();
        if (!it || !c) return;
        if (!changed(c, it.config)) { useKey(S.open, '“' + it.name + '” is in use now'); return; }
        if (it.own) {
            saveLayout({ layout_id: it.id, base_preset: it.preset || '', name: it.name, config: c, use_for: S.doc });
        } else {
            saveLayout({ base_preset: it.preset, name: it.name + ' (adjusted)', config: c, use_for: S.doc });
        }
    });

    $('#rm-new').on('click', function () {
        var c = $.extend({}, (PRESETS[0] || {}).config || OPTS.defaults || {});
        openEdit('New template', 'My template', c, '', 'classic');
    });
    $('#rm-edit').on('input change', 'input, select, textarea', refreshEdit);
    $('#e_cancel').on('click', function () { $('#rm-edit').removeClass('show'); });
    $('#e_preview').on('click', function () { preview(formCfg()); });
    $('#e_save').on('click', function () { saveEdit(false); });
    $('#e_use').on('click', function () { saveEdit(true); });

    $('#id_org').on('change', load);
    load();

    w.RM_reload = load;
})(jQuery, window, document);
