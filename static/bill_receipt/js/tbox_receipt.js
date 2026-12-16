/* =====================================================================
   TBOX bill receipt / delivery chalan page
   ---------------------------------------------------------------------
   Puts the page's own bill markup (#outprint / .receipt-body, NOT
   changed) on a real paper sheet that follows the print template chosen
   in Print Settings > Select Bill Receipt:
       paper size, margins, pre-printed pad space (top / bottom),
       letterhead on/off + style, your footer on/off, top-to-bottom
       order, barcode position, print size %.
   The SAME sheet is
       - shown in the window (scaled to fit),
       - printed (hidden iframe + @page size/margins, "Page X of Y"),
       - saved as PDF: the print document is made into a real PDF by the
         Edge / Chrome print engine on the server (select_bill_receipt/
         pdf.py), so the PDF is the printed page: vector text, letterhead,
         signature, footer, page numbers.  A PDF always has the letterhead
         (a PDF has no pre-printed pad).  Only if the server can't, the
         page is drawn in the browser (html2canvas) and cut into pages.
   Bill numbers, payments and balances come from the page as before.
   ===================================================================== */
(function (w, d) {
    'use strict';

    var SOFTWARE_BY = 'Software By: TBOX (Pvt) Ltd, Software Contact: +8801309-994317';
    var PX_MM = 96 / 25.4;

    /* small line icons for the letterhead / footer (inline SVG prints sharp) */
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

    var PAPER = { A4: [210, 297], A5: [148, 210], Letter: [216, 279], Legal: [216, 356] };

    /* fonts the user can pick (the page normally gets this list from the server: layouts.FONTS) */
    var FONTS = [
        { v: 'default', t: 'Default', css: '' },
        { v: 'segoe', t: 'Segoe UI', css: '"Segoe UI", Arial, sans-serif' },
        { v: 'arial', t: 'Arial', css: 'Arial, Helvetica, "Liberation Sans", sans-serif' },
        { v: 'calibri', t: 'Calibri', css: 'Calibri, Carlito, Arial, sans-serif' },
        { v: 'tahoma', t: 'Tahoma', css: 'Tahoma, Verdana, "DejaVu Sans", sans-serif' },
        { v: 'verdana', t: 'Verdana', css: 'Verdana, Geneva, "DejaVu Sans", sans-serif' },
        { v: 'trebuchet', t: 'Trebuchet MS', css: '"Trebuchet MS", Arial, sans-serif' },
        { v: 'times', t: 'Times New Roman', css: '"Times New Roman", Times, "Liberation Serif", serif' },
        { v: 'georgia', t: 'Georgia', css: 'Georgia, "Times New Roman", serif' },
        { v: 'cambria', t: 'Cambria', css: 'Cambria, Caladea, Georgia, serif' },
        { v: 'courier', t: 'Courier New', css: '"Courier New", Courier, "Liberation Mono", monospace' }
    ];
    var FONT_SIZES = [80, 85, 90, 95, 100, 105, 110, 115, 120, 125, 130];
    /* bill designs (same list as select_bill_receipt/layouts.py DESIGNS):
       'old' = the bill as the page has it, every other one = the New layout
       (.tbr-nr, same data) with its own look: .tbr-st-<key> in tbr_styles.css */
    var DESIGNS = [
        ['old', 'Old'], ['new', 'New'], ['minimal', 'Minimal'], ['boxed', 'Boxed Grid'],
        ['band', 'Bold Band'], ['thermal', 'Thermal'], ['card', 'Modern Card'], ['ledger', 'Ledger'],
        ['twocol', 'Two Column'], ['stripe', 'Zebra Stripe'], ['elegant', 'Elegant'], ['corporate', 'Corporate']
    ];
    function designOk(v) { return DESIGNS.some(function (d) { return d[0] === v; }); }
    var SIGN_MIN = -15, SIGN_MAX = 150, SIGN_STEP = 5;

    var DEF = {
        paper: 'A4', order: 'lh_body_ft', letterhead: true, header_style: 'tbox', header_note: '',
        footer: true, footer_text: '', mt: 8, mr: 8, mb: 12, ml: 8, pad: 'none', pad_top: 0,
        pad_bottom: 0, code: 'body', scale: 100, accent: '#1f2937', name: 'Classic', key: 'preset:classic'
    };

    /* ---------------- helpers ---------------- */
    function clean(v) {
        v = (v === null || v === undefined) ? '' : String(v).trim();
        return (v === 'None' || v === 'null' || v === 'undefined') ? '' : v;
    }
    function joinClean(list, sep) { return list.map(clean).filter(Boolean).join(sep || ', '); }
    function num(v, def) { v = parseFloat(v); return isNaN(v) ? def : v; }
    function el(tag, cls, text) {
        var e = d.createElement(tag);
        if (cls) e.className = cls;
        if (text !== undefined && text !== null) e.textContent = text;
        return e;
    }
    function esc(s) {
        return String(s).replace(/[&<>"']/g, function (c) {
            return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
        });
    }
    function cssStr(s) {
        return '"' + String(s).replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/[\r\n]+/g, ' ') + '"';
    }
    function initials(name) {
        var parts = clean(name).replace(/\./g, ' ').split(/\s+/).filter(function (p) { return p && !/^m\/s$/i.test(p); });
        return (parts.slice(0, 2).map(function (p) { return p.charAt(0); }).join('') || 'T').toUpperCase();
    }
    function nowText() {
        var n = new Date(), p = function (v) { return String(v).padStart(2, '0'); };
        var h = n.getHours(), ap = h >= 12 ? 'PM' : 'AM';
        h = h % 12 || 12;
        return p(n.getDate()) + '-' + p(n.getMonth() + 1) + '-' + n.getFullYear() + ', ' + p(h) + ':' + p(n.getMinutes()) + ' ' + ap;
    }
    function toast(kind, msg) {
        if (w.toastr && w.toastr[kind]) w.toastr[kind](msg); else if (w.console) console.log(msg);
    }

    /* accent colour mixed with white (works in print, PDF and html2canvas) */
    function mix(hex, a) {
        var m = /^#?([0-9a-f]{6})$/i.exec(hex || '');
        if (!m) return '#f1f5f4';
        var n = parseInt(m[1], 16), r = n >> 16, g = (n >> 8) & 255, b = n & 255;
        var f = function (v) { return Math.round(v * a + 255 * (1 - a)); };
        return 'rgb(' + f(r) + ',' + f(g) + ',' + f(b) + ')';
    }

    function normalize(c) {
        c = (c && typeof c === 'object') ? c : {};
        var o = {};
        for (var k in DEF) o[k] = (c[k] === undefined || c[k] === null || c[k] === '') ? DEF[k] : c[k];
        o.header_note = clean(c.header_note);
        o.footer_text = clean(c.footer_text);
        if (!PAPER[o.paper]) o.paper = 'A4';
        o.paper_w = PAPER[o.paper][0];
        o.paper_h = PAPER[o.paper][1];
        ['mt', 'mr', 'mb', 'ml', 'pad_top', 'pad_bottom'].forEach(function (k2) { o[k2] = Math.max(0, num(o[k2], DEF[k2])); });
        if (o.pad === 'none' || o.pad === 'bottom') o.pad_top = 0;
        if (o.pad === 'none' || o.pad === 'top') o.pad_bottom = 0;
        o.scale = Math.min(140, Math.max(50, num(o.scale, 100))) / 100;
        o.letterhead = o.letterhead === true || o.letterhead === 'true' || o.letterhead === 1;
        o.footer = o.footer === true || o.footer === 'true' || o.footer === 1;
        // geometry (mm). bottom margin always keeps room for the print line
        o.top = o.mt + o.pad_top;
        o.mbx = Math.max(o.mb, 7);
        o.bottom = o.mbx + o.pad_bottom;
        o.cw = o.paper_w - o.ml - o.mr;               // printed content width
        o.ch = o.paper_h - o.top - o.bottom;          // printed content height (1 page)
        o.sheetW = o.cw / o.scale;                    // sheet width before zoom (CSS mm)
        o.sheetMinH = Math.max(o.ch / o.scale - 1.5, 10);
        return o;
    }

    /* ---------------- org info (one call per page) ---------------- */
    function loadOrg(cb) {
        if (w.__tbrOrg) { cb(w.__tbrOrg); return; }
        (w.__tbrOrgQ = w.__tbrOrgQ || []).push(cb);
        if (w.__tbrOrgQ.length > 1) return;
        var done = function (r) {
            w.__tbrOrg = r || {};
            var q = w.__tbrOrgQ; w.__tbrOrgQ = [];
            q.forEach(function (f) { try { f(w.__tbrOrg); } catch (e) { } });
        };
        try {
            var x = new XMLHttpRequest();
            x.open('GET', '/get_user_org_informations/', true);
            x.onload = function () { var r = {}; try { r = JSON.parse(x.responseText); } catch (e) { } done(r); };
            x.onerror = function () { done({}); };
            x.send();
        } catch (e) { done({}); }
    }

    function userName(o) { return joinClean([o && o.first_name, o && o.last_name], ' '); }

    /* =================================================================
       one bill window
       ================================================================= */
    function Receipt(root) {
        this.root = root;
        this.body = root.querySelector('.receipt-body');
        var data = root.querySelector('script.tbr-layout-data');
        var choices = root.querySelector('script.tbr-choices-data');
        try { this.raw = JSON.parse(data ? data.textContent : 'null'); } catch (e) { this.raw = null; }
        try { this.choices = JSON.parse(choices ? choices.textContent : '[]') || []; } catch (e) { this.choices = []; }
        this.title = root.getAttribute('data-tbr-title') || 'Bill Receipt';
        this.sub = root.getAttribute('data-tbr-sub') || '';
        this.codeValue = clean(root.getAttribute('data-tbr-code'));
        this.fileName = clean(root.getAttribute('data-tbr-file')) || 'Receipt';
        this.doc = root.getAttribute('data-tbr-doc') === 'chalan' ? 'chalan' : 'receipt';
        // bill design: 'old' or 'new' (Old / New Receipt, Old / New Chalan), set in Print Settings
        this.style = (this.raw && designOk(this.raw.style)) ? this.raw.style : 'old';
        // the user's own Footer on / off (saved for this user; shown at once from this browser's copy)
        this.ftOverride = null;
        try { var lf = w.localStorage && w.localStorage.getItem('tbr-footer-' + this.doc); if (lf === '1' || lf === '0') this.ftOverride = lf === '1'; } catch (e) { }
        // the user's own template / design / font / signature (saved on the server for this user)
        var pd = root.querySelector('script.tbr-prefs-data'), allPrefs = null;
        try { allPrefs = JSON.parse(pd ? pd.textContent : 'null'); } catch (e) { allPrefs = null; }
        this.fonts = (allPrefs && allPrefs.fonts) || FONTS;
        // header design / colour: the user's own pick in this window ('' = the company's)
        this.headers = (allPrefs && allPrefs.headers) || [];
        this.colors = (allPrefs && allPrefs.colors) || [];
        this.hdPick = '';
        this.hdColor = '';
        this.look = { font_family: 'default', font_size: 100, sign_offset: 0 };
        this.org = this.withBranch(w.__tbrOrg || {});
        this.build();
        if (allPrefs && allPrefs[this.doc]) this.usePrefs(allPrefs[this.doc], true);
        this.apply(this.withFooter(this.raw));
        this.bind();
        if (!(allPrefs && allPrefs[this.doc])) this.loadFooterPref();   // page had no prefs: ask the server
        var self = this;
        loadOrg(function (o) { self.org = self.withBranch(o); self.fillOrg(); self.fit(); });
        this.loadSign();     // bill / chalan creator's digital signature (User Setup)
    }

    /* ---------------- digital signatures: who made this bill / chalan + who prints it ----------------
       User Setup > Digital Signature. The images (PNG data-url) go just above the
       SIGNATURE line (not the Customer Signature), so window, Print and Save PDF all show them.
       Same user made it and prints it: one SIGNATURE block (as before).
       Two different users: two blocks, CREATED BY (maker) and PRINTED BY (the signed-in user). */
    function signOk(v) { return /^data:image\//.test(v || ''); }
    Receipt.prototype.loadSign = function () {
        if (!this.hasSign || !this.codeValue) return;
        var self = this;
        try {
            var x = new XMLHttpRequest();
            x.open('GET', '/bill_creator_signature/?doc=' + this.doc + '&code=' + encodeURIComponent(this.codeValue), true);
            x.setRequestHeader('X-Requested-With', 'XMLHttpRequest');
            x.onload = function () {
                var r = {}; try { r = JSON.parse(x.responseText); } catch (e) { return; }
                if (r) self.putSigns(r);
            };
            x.send();
        } catch (e) { }
    };
    Receipt.prototype.signBox = function () {
        var boxes = this.signRow.querySelectorAll('.signature');
        for (var i = boxes.length - 1; i >= 0; i--) {
            if (!/customer|receiv/i.test(txt(boxes[i]))) return boxes[i];
        }
        return null;
    };
    Receipt.prototype.putSigns = function (r) {
        var box = this.signBox();
        if (!box || box.getAttribute('data-tbr-signed')) return;
        box.setAttribute('data-tbr-signed', '1');
        var cr = { id: r.creator_id ? String(r.creator_id) : '', name: clean(r.name), sign: signOk(r.sign) ? r.sign : '' };
        var p = r.printer || null;
        var pr = p ? { id: p.id ? String(p.id) : '', name: clean(p.name), sign: signOk(p.sign) ? p.sign : '' } : null;
        var two = !!(pr && pr.id && cr.id && pr.id !== cr.id);
        if (!two) {
            // one user (or the maker is not known): one SIGNATURE block
            var one = cr.id ? cr : (pr || cr);
            if (one.sign) this.signImg(box, one.sign, one.name);
            return;
        }
        var box2 = box.cloneNode(true);
        box.parentNode.insertBefore(box2, box.nextSibling);
        this.signLabel(box, 'Created By', cr.name);
        this.signLabel(box2, 'Printed By', pr.name);
        if (cr.sign) this.signImg(box, cr.sign, cr.name);
        if (pr.sign) this.signImg(box2, pr.sign, pr.name);
        var host = box.parentNode, all = host.querySelectorAll('.signature');
        if (all.length >= 3) for (var i = 0; i < all.length; i++) all[i].style.width = '30%';
        // Customer Signature: an empty name line, so every signature line stays on one level
        for (var k = 0; k < all.length; k++) {
            var sc = all[k].querySelector('section');
            if (sc && !sc.querySelector('.tbr-sign-who')) this.signLabelPad(sc);
        }
        host.style.justifyContent = 'space-between';
        host.style.alignItems = 'flex-end';
        host.style.gap = '4mm';
        this.fit();
    };
    Receipt.prototype.signLabel = function (box, title, name) {
        var sec = box.querySelector('section');
        if (!sec) return;
        var sp = sec.querySelector('span') || sec;
        sp.textContent = title;
        var old = sec.querySelector('.tbr-sign-who');
        if (old) old.parentNode.removeChild(old);
        if (name) {
            var who = el('div', 'tbr-sign-who', name);
            who.setAttribute('style', 'text-transform:none;letter-spacing:0;font-weight:600;font-size:.95em;line-height:1.3;');
            sec.appendChild(who);
        }
    };
    Receipt.prototype.signLabelPad = function (sec) {
        var who = el('div', 'tbr-sign-who', '\u00a0');
        who.setAttribute('style', 'font-size:.95em;line-height:1.3;');
        sec.appendChild(who);
    };
    Receipt.prototype.signImg = function (box, src, name) {
        var old = box.querySelector('.tbr-sign-img');
        if (old) old.parentNode.removeChild(old);
        var img = el('img', 'tbr-sign-img');
        img.alt = name ? name + ' signature' : 'signature';
        img.src = src;
        img.setAttribute('style', 'display:block;max-height:15mm;max-width:85%;width:auto;height:auto;margin:0 auto 0.8mm;object-fit:contain;');
        box.insertBefore(img, box.firstChild);
        // keep the signature lines on one level when only one has an image
        if (box.parentNode && box.parentNode.style) box.parentNode.style.alignItems = 'flex-end';
        var self = this;
        img.onload = function () { self.fit(); };
    };

    Receipt.prototype.build = function () {
        var body = this.body;
        // old letterhead block (if a template still has it) is not used any more
        var oldHead = body.querySelector('.header-body');
        if (oldHead) oldHead.parentNode.removeChild(oldHead);

        this.stage = el('div', 'tbr-stage');
        this.paper = el('div', 'tbr-paper');
        this.sheet = el('div', 'tbr-sheet');
        this.bodyWrap = el('div', 'tbr-body');
        body.parentNode.insertBefore(this.stage, body);
        this.bodyWrap.appendChild(body);
        // New Receipt (same data, clean invoice look)
        this.nr = el('div', 'tbr-nr');
        var nrTop = el('div', 'tbr-nr-top');
        this.nrPill = el('span', 'tbr-nr-pill');
        var nrCodeBox = el('div', 'tbr-nr-codebox');
        this.nrCode = el('div', 'tbr-nr-code');
        nrCodeBox.appendChild(this.nrCode);
        if (this.codeValue) nrCodeBox.appendChild(el('div', 'tbr-nr-codecap', this.codeValue));
        nrTop.appendChild(this.nrPill); nrTop.appendChild(nrCodeBox);
        this.nrMain = el('div', 'tbr-nr-main');
        this.nr.appendChild(nrTop); this.nr.appendChild(this.nrMain);
        this.bodyWrap.appendChild(this.nr);
        this.stage.appendChild(this.paper);
        this.paper.appendChild(this.sheet);

        // letterhead
        this.lh = el('div', 'tbr-lh');
        this.lhLogo = el('div', 'tbr-lh-logo');
        var org = el('div', 'tbr-lh-org');
        this.lhName = el('div', 'tbr-lh-name');
        this.lhNote = el('div', 'tbr-lh-note');
        this.lhAddr = el('div', 'tbr-lh-line');
        this.lhContact = el('div', 'tbr-lh-line');
        org.appendChild(this.lhName); org.appendChild(this.lhNote); org.appendChild(this.lhAddr); org.appendChild(this.lhContact);
        var side = el('div', 'tbr-lh-side');
        this.lhPill = el('div', 'tbr-lh-doc');
        this.lhCode = el('div', 'tbr-lh-code');
        this.lhBranch = el('div', 'tbr-lh-branch');      // which branch this bill / chalan belongs to
        side.appendChild(this.lhPill); side.appendChild(this.lhBranch); side.appendChild(this.lhCode);
        this.lh.appendChild(this.lhLogo); this.lh.appendChild(org); this.lh.appendChild(side);
        this.lhRule = el('div', 'tbr-lh-rule');

        // your footer
        this.ft = el('div', 'tbr-ft');
        this.ftText = el('div', 'tbr-ft-text');
        this.ftContact = el('div', 'tbr-ft-contact');
        this.ft.appendChild(this.ftText); this.ft.appendChild(this.ftContact);

        this.codeRow = el('div', 'tbr-coderow');
        this.grow = el('div', 'tbr-grow');

        // the signature line(s) of the bill sit at the bottom, just above the footer
        this.signRow = el('div', 'tbr-signrow');
        var sig = body.querySelector('.signature');
        if (sig) {
            var host = sig.parentNode;               // the row that holds the signature box(es)
            if (host && host !== body && body.contains(host)) this.signRow.appendChild(host);
        }
        this.hasSign = !!this.signRow.firstChild;

        // screen only: pad space + print line
        this.padTop = el('div', 'tbr-padzone tbr-padzone--top', 'PRE-PRINTED PAD');
        this.padBottom = el('div', 'tbr-padzone tbr-padzone--bottom', 'PRE-PRINTED PAD');
        this.pline = el('div', 'tbr-pline');
        this.paper.appendChild(this.padTop); this.paper.appendChild(this.padBottom); this.paper.appendChild(this.pline);

        // Paid / Due status of the Old Receipt: a coloured stamp like the New Receipt
        this.watchStamp();

        // barcode: the bill's own one (receipt) or a new one (chalan)
        this.codeImg = body.querySelector('img[jsbarcode-value], .barcodeImg img');
        this.codeHome = this.codeImg ? this.codeImg.parentNode : null;
    };

    /* #duePaidStatus gets is-paid (green) / is-due (red); the page fills its text later */
    Receipt.prototype.watchStamp = function () {
        var st = this.body.querySelector('#duePaidStatus');
        if (!st) return;
        var mark = function () {
            var t = txt(st);
            st.classList.add('tbr-stamp');
            st.classList.toggle('is-due', /due/i.test(t));
            st.classList.toggle('is-paid', !/due/i.test(t) && /paid/i.test(t));
            st.classList.toggle('is-empty', !t);
        };
        mark();
        if (w.MutationObserver) new MutationObserver(mark).observe(st, { childList: true, characterData: true, subtree: true });
    };

    Receipt.prototype.ensureCode = function () {
        if (this.codeImg || !this.codeValue) return this.codeImg;
        var img = el('img');
        img.id = 'tbr-code-' + Math.random().toString(36).slice(2, 8);
        img.setAttribute('jsbarcode-value', this.codeValue);
        try {
            if (w.JsBarcode) w.JsBarcode(img, this.codeValue, { format: 'CODE128', lineColor: '#000', width: 1, height: 28, displayValue: false, margin: 0 });
        } catch (e) { }
        this.codeImg = img;
        return img;
    };

    Receipt.prototype.apply = function (raw) {
        var c = this.cfg = normalize(raw);
        // the user's own header design / colour (Header button), over the company's
        this.hdBase = { style: c.header_style || 'tbox', accent: c.accent };
        if (this.hdPick) c.header_style = this.hdPick;
        if (this.hdColor) c.accent = this.hdColor;
        var s = this.sheet, self = this;
        s.style.setProperty('--tbr-accent', c.accent);
        s.style.setProperty('--tbr-tint', mix(c.accent, 0.08));
        s.style.setProperty('--tbr-tint2', mix(c.accent, 0.16));
        this.lh.className = 'tbr-lh tbr-lh--' + (c.header_style || 'tbox');
        // header design (Print Settings > Header design): the rule under it follows the design (tbr_headers.css)
        this.lhRule.setAttribute('data-hs', c.header_style || 'tbox');

        // ---- top to bottom ----
        while (s.firstChild) s.removeChild(s.firstChild);
        var lhOn = c.letterhead, ftOn = c.footer;
        this.ft.classList.toggle('tbr-ft--top', c.order === 'lh_ft_body');
        var add = function (n) { s.appendChild(n); };
        var addLh = function () { if (lhOn) { add(self.lh); add(self.lhRule); } };
        var addFt = function () { if (ftOn) add(self.ft); };
        var addSign = function () { if (self.hasSign) add(self.signRow); };
        if (c.order === 'body_lh_ft') {
            add(this.bodyWrap); add(this.codeRow); add(this.grow); addSign(); addLh(); addFt();
            if (lhOn) { s.removeChild(this.lhRule); s.insertBefore(this.lhRule, this.lh); this.lhRule.classList.add('tbr-lh-rule--top'); }
        } else if (c.order === 'lh_ft_body') {
            addLh(); addFt(); add(this.bodyWrap); add(this.codeRow); add(this.grow); addSign();
            this.lhRule.classList.remove('tbr-lh-rule--top');
        } else {
            addLh(); add(this.bodyWrap); add(this.codeRow); add(this.grow); addSign(); addFt();
            this.lhRule.classList.remove('tbr-lh-rule--top');
        }

        // ---- barcode spot ----
        var img = this.codeImg;
        var want = c.code;
        if (want === 'header' && !lhOn) want = this.codeHome ? 'body' : 'bottom_right';
        if (want !== 'body' && want !== 'none') img = this.ensureCode();
        this.codeRow.className = 'tbr-coderow';
        this.codeRow.style.display = 'none';
        if (img) {
            img.classList.remove('tbr-code-off');
            if (want === 'header') {
                this.lhCode.appendChild(img);
            } else if (want === 'bottom_right' || want === 'bottom_left') {
                this.codeRow.className = 'tbr-coderow tbr-coderow--' + want;
                this.codeRow.style.display = '';
                this.codeRow.appendChild(img);
            } else if (this.codeHome) {
                this.codeHome.appendChild(img);
                if (want === 'none') img.classList.add('tbr-code-off');
            } else if (img.parentNode) {
                img.parentNode.removeChild(img);
            }
        }

        // ---- Old / New design (receipt and chalan) ----
        var isNew = this.style !== 'old';
        s.classList.toggle('tbr-new', isNew);
        // the other designs: the New layout with its own look (tbr_styles.css)
        var self3 = this;
        DESIGNS.forEach(function (d) { s.classList.toggle('tbr-st-' + d[0], isNew && d[0] !== 'new' && d[0] === self3.style); });
        s.setAttribute('data-tbr-design', this.style);
        if (isNew) {
            this.renderNew();
            this.watchNew();
            if (img && want === 'body' && img.parentNode === this.codeHome) this.nrCode.appendChild(img);
        }

        // ---- the user's font, text size and signature position ----
        this.applyLook();

        // ---- sizes ----
        s.style.width = c.sheetW + 'mm';
        s.style.minHeight = c.sheetMinH + 'mm';
        s.style.zoom = c.scale;

        var p = this.paper;
        p.style.width = c.paper_w + 'mm';
        p.style.minHeight = c.paper_h + 'mm';
        p.style.padding = c.top + 'mm ' + c.mr + 'mm ' + c.bottom + 'mm ' + c.ml + 'mm';
        this.padTop.style.display = c.pad_top > 0 ? '' : 'none';
        this.padTop.style.height = c.pad_top + 'mm';
        this.padBottom.style.display = c.pad_bottom > 0 ? '' : 'none';
        this.padBottom.style.height = c.pad_bottom + 'mm';
        this.pline.style.left = c.ml + 'mm';
        this.pline.style.right = c.mr + 'mm';
        this.pline.style.bottom = (c.pad_bottom + 2.5) + 'mm';
        this.pline.style.fontSize = (c.paper_w < 180 ? 5.6 : 7.5) + 'pt';

        this.fillOrg();
        this.syncSelect();
        this.syncFooter();
        this.fit();
        var self2 = this;
        setTimeout(function () { self2.fit(); }, 60);       // fonts / zoom settled: line up the Address label again
    };

    /* ---------------- New Receipt: the same bill, clean invoice look ----------------
       Built from the Old Receipt on the page (it stays there, hidden), so every
       value is the very same: customer, items, totals, payments, in words,
       remarks.  Values the page fills in later (balance, due status ...) are
       picked up by watching the old bill. */
    function txt(e) { return e ? e.textContent.replace(/\s+/g, ' ').trim() : ''; }
    function pairsOf(table) {
        var out = [], rows = table ? table.rows : [];
        for (var i = 0; i < rows.length; i++) {
            var c = rows[i].cells;
            if (c.length < 2) continue;
            out.push([txt(c[0]).replace(/\s*:\s*$/, ''), txt(c[c.length - 1])]);
        }
        return out;
    }
    var NR_KEEP = /^(customer'?s?|mobile|inv\.?\s*no|inv\.?\s*date|chalan\s*no|chalan\s*date)$/i;
    function kvHtml(list, cls) {
        var h = '';
        list.forEach(function (p) {
            if (!p[1] && !NR_KEEP.test(p[0])) return;            // empty field: not printed
            h += '<dt>' + esc(p[0].replace(/^customer'?s$/i, 'Customer')) + '</dt><dd>' + esc(p[1] || '—') + '</dd>';
        });
        return h ? '<dl class="tbr-nr-kv ' + (cls || '') + '">' + h + '</dl>' : '';
    }
    /* New Receipt customer box: every field of an Old Receipt column, in its order */
    function kvAllHtml(list, cls) {
        var h = '';
        list.forEach(function (p) {
            h += '<dt>' + esc(p[0].replace(/^customer'?s$/i, 'Customer')) + '</dt><dd' + (p[1] ? '' : ' class="is-empty"') + '>' + esc(p[1] || '') + '</dd>';
        });
        return '<dl class="tbr-nr-kv ' + (cls || '') + '">' + h + '</dl>';
    }
    function tableHtml(t, cls, numberRows) {
        if (!t) return '';
        var heads = [], i, j;
        var ths = t.tHead ? t.tHead.rows[0] : null;
        if (ths) for (i = 0; i < ths.cells.length; i++) heads.push(txt(ths.cells[i]));
        var align = heads.map(function (hd) {
            if (/^(sl|#|no\.?)$/i.test(hd)) return 'c';
            if (/qty|quantity|mode|date|type/i.test(hd)) return 'c';
            if (/rate|dis|amt|amount|total|price|vat|tax/i.test(hd)) return 'r';
            return 'l';
        });
        var h = '<table class="' + cls + '"><thead><tr>' + heads.map(function (hd, k) {
            return '<th class="a-' + align[k] + '">' + esc(hd) + '</th>';
        }).join('') + '</tr></thead><tbody>';
        var n = 0, bodies = t.tBodies;
        for (i = 0; i < bodies.length; i++) {
            for (j = 0; j < bodies[i].rows.length; j++) {
                var r = bodies[i].rows[j], cells = r.cells;
                if (!cells.length || r.style.display === 'none') continue;
                if (cells.length === 1) {
                    var one = txt(cells[0]);
                    h += '<tr class="is-sec"><td colspan="' + Math.max(heads.length, 1) + '">' + esc(one === '-' ? '—' : one.replace(/^-+\s*|\s*-+$/g, '')) + '</td></tr>';
                    continue;
                }
                n++;
                h += '<tr>';
                for (var k = 0; k < cells.length; k++) {
                    var v = txt(cells[k]);
                    if (k === 0 && numberRows && !v) v = String(n);
                    h += '<td class="a-' + (align[k] || 'l') + '"' + (cells[k].colSpan > 1 ? ' colspan="' + cells[k].colSpan + '"' : '') + '>' + esc(v) + '</td>';
                }
                h += '</tr>';
            }
        }
        return h + '</tbody></table>';
    }
    function amount(v) { var n = parseFloat(String(v).replace(/[^0-9.\-]/g, '')); return isNaN(n) ? 0 : n; }

    Receipt.prototype.renderNew = function () {
        if (this.doc === 'chalan') return this.renderNewChalan();
        var b = this.body, i;
        this.nrPill.textContent = txt(b.querySelector('.receipt-name')) || 'Customer Copy';

        // customer / invoice details: the same 3 columns and the same order as the Old Receipt
        // (Customer, House, Road, Sector, Address | Gender, Mobile, Area, Floor, Side Off./Fact. |
        //  Inv. No, Inv. Date, Emer. Per, Emer. Ph., Order No.) - every field, also an empty one
        var info = b.querySelectorAll('.customer_info1'), cols = [];
        for (i = 0; i < info.length; i++) {
            var pr = pairsOf(info[i]).filter(function (p) { return p[0]; });
            if (pr.length) cols.push(pr);
        }
        var h = '<div class="tbr-nr-info tbr-nr-info--cols" style="grid-template-columns:' +
            cols.map(function (c, k) { return k === cols.length - 1 && cols.length > 1 ? 'minmax(0,1.05fr)' : 'minmax(0,1fr)'; }).join(' ') + ';">' +
            cols.map(function (c, k) {
                return kvAllHtml(c, k === cols.length - 1 && cols.length > 1 ? 'tbr-nr-kv--r' : '');
            }).join('');
        // full width rows under the 3 columns (Address), same as the Old Receipt
        var full = b.querySelectorAll('.customer_info_full'), fp = [];
        for (i = 0; i < full.length; i++) fp = fp.concat(pairsOf(full[i]).filter(function (p) { return p[0]; }));
        if (fp.length) h += kvAllHtml(fp, 'tbr-nr-kv--full');
        h += '</div>';

        // items
        h += tableHtml(b.querySelector('#receipt-items') || b.querySelector('.sales_info'), 'tbr-nr-items', true);
        // item return: returned items in their own table under the sold items
        var retT = b.querySelector('#receipt-return-items');
        if (retT) {
            h += '<div class="tbr-nr-ret-h" style="margin:2.5mm 0 1mm;font-weight:800;letter-spacing:.04em;color:#b42318;">RETURN ITEMS</div>';
            h += tableHtml(retT, 'tbr-nr-items tbr-nr-ret', true);
        }

        // stamp + in words | totals
        var st = txt(b.querySelector('#duePaidStatus'));
        var stCls = /due/i.test(st) ? 'is-due' : (/paid/i.test(st) ? 'is-paid' : '');
        var words = '', notes = [];
        var spans = b.querySelectorAll('span'), host = null;
        for (i = 0; i < spans.length; i++) if (/^in\s*word/i.test(txt(spans[i]))) { host = spans[i].parentNode; break; }
        if (host) {
            for (i = 0; i < host.children.length; i++) {
                var t = txt(host.children[i]);
                if (!t) continue;
                if (/^in\s*word/i.test(t)) words = t.replace(/^in\s*words?\s*:\s*/i, '');
                else if (!/^note\s*:?$/i.test(t)) notes.push(t);
            }
        }
        // payments
        var tables = b.querySelectorAll('table'), pay = null;
        for (i = 0; i < tables.length; i++) {
            var th = tables[i].querySelector('thead th');
            if (th && /pay\s*date/i.test(txt(th))) { pay = tables[i]; break; }
        }
        var rem = txt(b.querySelector('#remarks'));

        // left: stamp, in words, payments, notes, remarks | right: totals
        h += '<div class="tbr-nr-sum"><div class="tbr-nr-sum-l">';
        if (st) h += '<div class="tbr-nr-stamp ' + stCls + '">' + esc(st) + '</div>';
        if (words) h += '<div class="tbr-nr-words"><span>In words:</span> ' + esc(words) + '</div>';
        h += tableHtml(pay, 'tbr-nr-pay', false);
        h += '<div class="tbr-nr-notes">' + notes.map(function (n2) {
            return '<div' + (/[\u0980-\u09FF]/.test(n2) && n2.length < 40 ? ' class="is-thanks"' : '') + '>' + esc(n2) + '</div>';
        }).join('') + '<div class="tbr-nr-rem"><b>Remarks:</b> ' + esc(rem) + '</div></div>';
        h += '</div>';
        var tot = pairsOf(b.querySelector('.payment-table'));
        if (tot.length) {
            h += '<table class="tbr-nr-tot"><tbody>' + tot.map(function (p) {
                var c = '';
                if (/net\s*total/i.test(p[0])) c = 'is-strong is-rule';
                else if (/net\s*paid/i.test(p[0])) c = 'is-strong';
                else if (/due\s*amt/i.test(p[0])) c = 'is-strong' + (amount(p[1]) > 0 ? ' is-due' : '');
                else if (/total\s*balance/i.test(p[0])) c = 'is-total';
                return '<tr class="' + c + '"><td>' + esc(p[0]) + '</td><td>' + esc(p[1]) + '</td></tr>';
            }).join('') + '</tbody></table>';
        }
        h += '</div>';

        this.nrMain.innerHTML = h;
        this.alignNrFull();
    };
    /* Old Receipt: the full width Address label ends where the first column's labels end */
    Receipt.prototype.alignOldFull = function () {
        var b = this.body;
        if (!b) return;
        var full = b.querySelector('.customer_info_full td'), first = b.querySelector('.customer_info1 td');
        if (!full || !first) return;
        full.style.removeProperty('width');
        var w = first.offsetWidth;
        if (w) full.style.setProperty('width', w + 'px', 'important');
    };
    /* the Address label column lines up with the first column's labels */
    Receipt.prototype.alignNrFull = function () {
        var m = this.nrMain;
        if (!m) return;
        var full = m.querySelector('.tbr-nr-kv--full'), first = m.querySelector('.tbr-nr-info--cols > .tbr-nr-kv:not(.tbr-nr-kv--full)');
        if (!full || !first) return;
        var dt = first.querySelector('dt');
        if (dt && dt.offsetWidth) full.style.gridTemplateColumns = dt.offsetWidth + 'px minmax(0, 1fr)';
    };

    /* ---------------- New Chalan: the same delivery chalan, clean look ----------------
       Built from the Old Chalan on the page (board / with header / modified
       items / pasting chalan): customer + chalan details, driver, items,
       quantity totals, carrying cost and remarks. */
    function findTd(root, re) {
        var tds = root.querySelectorAll('td');
        for (var i = 0; i < tds.length; i++) if (re.test(txt(tds[i]))) return tds[i];
        return null;
    }
    function upTo(e, cls, stop) {
        while (e && e !== stop) { if (e.classList && e.classList.contains(cls)) return e; e = e.parentNode; }
        return null;
    }

    Receipt.prototype.renderNewChalan = function () {
        var b = this.body, i;
        this.nrPill.textContent = txt(b.querySelector('.receipt-name')) || 'Chalan Copy';
        var docName = b.querySelectorAll('.receipt-name');
        docName = docName.length > 1 ? txt(docName[1]) : '';

        // customer / chalan details (same boxes as the old chalan)
        var info = b.querySelectorAll('.customer_info1'), left = [], right = [];
        for (i = 0; i < info.length; i++) {
            var pr = pairsOf(info[i]);
            if (info.length > 1 && i === info.length - 1) right = right.concat(pr); else left = left.concat(pr);
        }
        var shown = left.filter(function (p) { return p[1] || NR_KEEP.test(p[0]); }).length;
        var h = '';
        if (docName && !/^delivery\s*chalan$/i.test(docName)) {
            h += '<div class="tbr-nr-docname" style="font-weight:800;letter-spacing:.06em;text-transform:uppercase;color:var(--tbr-accent);margin:0 0 1.5mm;">' + esc(docName) + '</div>';
        }
        h += '<div class="tbr-nr-info">' + kvHtml(left, shown > 5 ? 'tbr-nr-kv--2' : '') + kvHtml(right, 'tbr-nr-kv--r') + '</div>';

        // driver (name + mobile) in one line
        var dTd = findTd(b, /^driver\s*name\s*:?$/i), drv = [];
        var dBox = dTd ? upTo(dTd, 'lh-1', b) : null;
        if (dBox) {
            var dt = dBox.querySelectorAll('table');
            for (i = 0; i < dt.length; i++) pairsOf(dt[i]).forEach(function (p) {
                if (p[1]) drv.push([/^mobile$/i.test(p[0]) ? 'Driver Mobile' : p[0], p[1]]);
            });
        }
        if (drv.length) {
            h += '<div class="tbr-nr-drv" style="display:flex;flex-wrap:wrap;gap:1mm 7mm;margin:0 0 2.5mm;padding:1.4mm 2mm;background:var(--tbr-tint);border-radius:1mm;">' +
                drv.map(function (p) { return '<span><span class="tbr-nr-drv-l" style="color:#64748b;">' + esc(p[0]) + ':</span> <b>' + esc(p[1]) + '</b></span>'; }).join('') + '</div>';
        }

        // items
        var items = b.querySelector('#chalan-receipt') || b.querySelector('.sales_info');
        h += tableHtml(items, 'tbr-nr-items', true);

        // quantity totals (the table right under the items) + carrying cost
        var tot = [];
        var nx = items ? items.nextElementSibling : null;
        while (nx && nx.tagName !== 'TABLE') nx = nx.nextElementSibling;
        if (nx) pairsOf(nx).forEach(function (p) { if (p[0]) tot.push(p); });
        var cTd = findTd(b, /^carrying/i);
        var cBox = cTd ? upTo(cTd, 'lh-1', b) : null;
        if (cBox) {
            var ct = cBox.querySelectorAll('table');
            var cv = ct.length > 1 ? txt(ct[ct.length - 1]) : '';
            tot.push([txt(cTd).replace(/\s*:\s*$/, ''), cv || '0']);
        }

        // remarks + manual chalan mark
        var rem = '', manual = false, spans = b.querySelectorAll('span');
        for (i = 0; i < spans.length; i++) {
            var t = txt(spans[i]);
            if (!rem && /^\*+\s*remarks\s*:/i.test(t)) rem = t.replace(/^\*+\s*remarks\s*:\s*/i, '');
            if (/^manual\s*chalan$/i.test(t)) manual = true;
        }

        h += '<div class="tbr-nr-sum"><div class="tbr-nr-sum-l">';
        if (manual) h += '<div class="tbr-nr-stamp">Manual Chalan</div>';
        h += '<div class="tbr-nr-notes"><div class="tbr-nr-rem"><b>Remarks:</b> ' + esc(rem) + '</div></div>';
        h += '</div>';
        if (tot.length) {
            h += '<table class="tbr-nr-tot"><tbody>' + tot.map(function (p, k) {
                var c = '';
                if (/^total\s*qty/i.test(p[0])) c = 'is-strong is-rule';
                else if (/carrying/i.test(p[0])) c = 'is-total';
                return '<tr class="' + c + '"><td>' + esc(p[0]) + '</td><td>' + esc(p[1]) + '</td></tr>';
            }).join('') + '</tbody></table>';
        }
        h += '</div>';

        this.nrMain.innerHTML = h;
    };

    Receipt.prototype.watchNew = function () {
        var self = this;
        if (!w.MutationObserver || this.nrObs) return;
        var t = null;
        this.nrObs = new MutationObserver(function () {
            if (!self.sheet.classList.contains('tbr-new')) return;
            clearTimeout(t);
            t = setTimeout(function () { self.renderNew(); self.fit(); }, 80);
        });
        this.nrObs.observe(this.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['value', 'style'] });
    };

    /* the bill's own branch: its address / phone / email / fax / website / hotline / logo
       (from {% tbr_branch_json %} in the bill template) replace the company's; an empty
       branch field keeps the company value. */
    Receipt.prototype.withBranch = function (org) {
        var b = this.branchInfo;
        if (b === undefined) {
            var el = this.root.querySelector('script.tbr-branch-data');
            try { b = JSON.parse(el ? el.textContent : 'null') || null; } catch (e) { b = null; }
            this.branchInfo = b;
        }
        var o = {}, k;
        for (k in (org || {})) { if (Object.prototype.hasOwnProperty.call(org, k)) o[k] = org[k]; }
        if (!b) return o;
        ['address', 'phone', 'hotline', 'email', 'fax', 'website'].forEach(function (f) {
            if (clean(b[f])) o[f] = b[f];
        });
        if (clean(b.branch_logo)) o.org_logo = b.branch_logo;
        return o;
    };

    Receipt.prototype.fillOrg = function () {
        var o = this.org || {}, c = this.cfg || normalize(null);
        var name = clean(o.org_name);
        this.lhName.textContent = name;
        this.lhNote.textContent = c.header_note;
        this.lhNote.style.display = c.header_note ? '' : 'none';

        // logo or initials
        var logo = clean(o.org_logo);
        this.lhLogo.innerHTML = '';
        if (logo) {
            var img = el('img');
            img.alt = 'logo';
            img.src = logo;
            var box = this.lhLogo, self = this;
            img.onerror = function () { box.innerHTML = ''; box.appendChild(el('div', 'tbr-lh-ini', initials(name))); };
            box.appendChild(img);
        } else {
            this.lhLogo.appendChild(el('div', 'tbr-lh-ini', initials(name)));
        }

        var addr = clean(o.address);
        this.lhAddr.innerHTML = addr ? '<span class="tbr-wrap">' + icon('pin') + esc(addr) + '</span>' : '';
        this.lhAddr.style.display = addr ? '' : 'none';
        var parts = [];
        var hot = joinClean([o.phone, o.hotline]);
        if (hot) parts.push(['phone', hot]);
        if (clean(o.email)) parts.push(['mail', clean(o.email)]);
        if (clean(o.website)) parts.push(['web', clean(o.website)]);
        if (clean(o.fax)) parts.push(['fax', 'Fax ' + clean(o.fax)]);
        this.lhContact.innerHTML = parts.map(function (p) {
            return '<span>' + icon(p[0]) + esc(p[1]) + '</span>';
        }).join('');
        this.lhContact.style.display = parts.length ? '' : 'none';
        var bn = clean(this.branchInfo && this.branchInfo.branch_name);
        this.lhBranch.innerHTML = bn ? icon('pin') + '<span>' + esc(bn) + '</span>' : '';
        this.lhBranch.style.display = bn ? '' : 'none';
        this.lhPill.innerHTML = '<div class="tbr-lh-doc-t">' + esc(this.title) + '</div>' + (this.sub ? '<div class="tbr-lh-doc-s">' + esc(this.sub) + '</div>' : '');

        // footer
        this.ftText.textContent = c.footer_text;
        this.ftText.style.display = c.footer_text ? '' : 'none';
        var fparts = [];
        if (addr) fparts.push(['pin', addr]);
        if (hot) fparts.push(['phone', hot]);
        if (clean(o.email)) fparts.push(['mail', clean(o.email)]);
        if (clean(o.website)) fparts.push(['web', clean(o.website)]);
        this.ftContact.innerHTML = fparts.map(function (t) { return '<span>' + icon(t[0]) + esc(t[1]) + '</span>'; }).join('');

        // print line (screen copy of what @page prints)
        var by = userName(o);
        this.pline.innerHTML = '<span>' + esc(SOFTWARE_BY + '   |   ' + (by ? 'Printed By: ' + by + '   |   ' : '') + 'Printed on: ' + nowText()) +
            '</span><span>Page 1 of 1</span>';
    };

    /* scale the paper to the window width (screen only) */
    Receipt.prototype.fit = function () {
        var st = this.stage, p = this.paper;
        if (!st || !p) return;
        if (this.style !== 'old' && this.doc !== 'chalan') this.alignNrFull();
        else this.alignOldFull();
        p.style.zoom = 1;
        var avail = st.clientWidth - 28;
        var need = p.offsetWidth;
        if (avail > 50 && need > 0) p.style.zoom = Math.min(1, avail / need);
    };

    Receipt.prototype.syncSelect = function () {
        var sel = this.select;
        if (!sel) return;
        var key = (this.raw && this.raw.key) || '';
        if (key && sel.value !== key) sel.value = key;
    };
    /* template config + the user's Footer choice */
    Receipt.prototype.withFooter = function (raw) {
        if (this.ftOverride === null || this.ftOverride === undefined) return raw;
        return Object.assign({}, raw || {}, { footer: this.ftOverride });
    };
    /* the user's saved settings -> this window.  first: before the first apply() */
    Receipt.prototype.usePrefs = function (p, first) {
        if (!p) return;
        var raw = this.raw || {};
        // template: the user's own pick, unless the address asked for one (Print Settings "Preview")
        if (p.layout && !raw.override && p.layout !== raw.key) {
            var pick = this.choices.filter(function (c) { return c.key === p.layout; })[0];
            if (pick) this.raw = Object.assign({}, pick.config, { key: pick.key, name: pick.name, style: raw.style });
        }
        if (designOk(p.style)) this.style = p.style;
        this.hdPick = p.header ? String(p.header) : '';
        this.hdColor = /^#[0-9a-f]{6}$/i.test(p.header_color || '') ? p.header_color : '';
        // footer: the user's saved choice; none saved -> as the template says
        this.ftOverride = (p.footer === true || p.footer === false) ? p.footer : null;
        try {
            if (w.localStorage) {
                if (this.ftOverride === null) w.localStorage.removeItem('tbr-footer-' + this.doc);
                else w.localStorage.setItem('tbr-footer-' + this.doc, this.ftOverride ? '1' : '0');
            }
        } catch (e) { }
        this.look = {
            font_family: this.fontCss(p.font_family) !== null ? p.font_family : 'default',
            font_size: FONT_SIZES.indexOf(parseInt(p.font_size, 10)) >= 0 ? parseInt(p.font_size, 10) : 100,
            sign_offset: Math.max(SIGN_MIN, Math.min(SIGN_MAX, parseInt(p.sign_offset, 10) || 0))
        };
        if (!first) {
            if (this.styleSel) this.styleSel.value = this.style;
            this.apply(this.withFooter(this.raw));
            if (this.syncHeader) this.syncHeader();
        }
    };
    /* no prefs on the page (rendered without the signed-in user): ask the server once */
    Receipt.prototype.loadFooterPref = function () {
        var self = this;
        try {
            var x = new XMLHttpRequest();
            x.open('GET', '/receipt_print_pref/?doc=' + this.doc, true);
            x.setRequestHeader('X-Requested-With', 'XMLHttpRequest');
            x.onload = function () {
                var r = {}; try { r = JSON.parse(x.responseText); } catch (e) { return; }
                if (!r || !r.success) return;
                self.usePrefs(r, false);
            };
            x.send();
        } catch (e) { }
    };
    /* save some of the user's settings: {footer: true, layout: 'preset:x', style: 'new', font_size: 110 ...} */
    Receipt.prototype.savePref = function (vals) {
        if ('footer' in vals) {
            try { if (w.localStorage) w.localStorage.setItem('tbr-footer-' + this.doc, vals.footer ? '1' : '0'); } catch (e) { }
        }
        try {
            var fd = new FormData();
            fd.append('doc', this.doc);
            for (var k in vals) {
                if (!vals.hasOwnProperty(k)) continue;
                var v = vals[k];
                fd.append(k, typeof v === 'boolean' ? (v ? '1' : '0') : String(v));
            }
            var x = new XMLHttpRequest();
            x.open('POST', '/receipt_print_pref/', true);
            x.setRequestHeader('X-CSRFToken', csrfToken());
            x.setRequestHeader('X-Requested-With', 'XMLHttpRequest');
            x.onload = function () { if (x.status >= 400) toast('warning', 'Could not save your print setting'); };
            x.send(fd);
        } catch (e) { }
    };
    Receipt.prototype.saveFooterPref = function (on) { this.savePref({ footer: !!on }); };
    /* css font list of a font key; '' for the default font, null when unknown */
    Receipt.prototype.fontCss = function (key) {
        var f = (this.fonts || FONTS).filter(function (x) { return x.v === key; })[0];
        return f ? (f.css || '') : null;
    };
    /* font, text size and signature position on the sheet (the same sheet is printed / saved as PDF) */
    Receipt.prototype.applyLook = function () {
        var L = this.look || {}, s = this.sheet;
        var css = this.fontCss(L.font_family) || '';
        if (css) { s.style.setProperty('--tbr-font', css); s.classList.add('tbr-font-on'); }
        else { s.style.removeProperty('--tbr-font'); s.classList.remove('tbr-font-on'); }
        // text size: the bill is drawn bigger / smaller, it still fills the same width
        var z = (L.font_size || 100) / 100;
        this.bodyWrap.style.zoom = z === 1 ? '' : String(z);
        // signature: + mm up from the page bottom, - mm down
        var off = L.sign_offset || 0, sr = this.signRow;
        sr.style.marginBottom = off > 0 ? off + 'mm' : '';
        sr.style.position = off < 0 ? 'relative' : '';
        sr.style.top = off < 0 ? (-off) + 'mm' : '';
        this.syncLook();
    };
    Receipt.prototype.syncLook = function () {
        var L = this.look || {}, r = this.root;
        var ff = r.querySelector('.tbr-font-family'), fs = r.querySelector('.tbr-font-size'), sv = r.querySelector('.tbr-sign-val');
        if (ff && ff.value !== L.font_family) ff.value = L.font_family || 'default';
        if (fs && fs.value !== String(L.font_size)) fs.value = String(L.font_size || 100);
        if (sv) {
            var off = L.sign_offset || 0;
            sv.textContent = off === 0 ? 'Bottom' : (off > 0 ? '\u25B2 ' + off + ' mm' : '\u25BC ' + (-off) + ' mm');
        }
        var up = r.querySelector('.tbr-sign-up'), dn = r.querySelector('.tbr-sign-down');
        if (up) up.disabled = (L.sign_offset || 0) >= SIGN_MAX;
        if (dn) dn.disabled = (L.sign_offset || 0) <= SIGN_MIN;
        var fu = r.querySelector('.tbr-fs-up'), fdn = r.querySelector('.tbr-fs-down');
        if (fu) fu.disabled = (L.font_size || 100) >= FONT_SIZES[FONT_SIZES.length - 1];
        if (fdn) fdn.disabled = (L.font_size || 100) <= FONT_SIZES[0];
    };
    /* change some of font_family / font_size / sign_offset, show it and save it for the user */
    Receipt.prototype.setLook = function (vals, delay) {
        var self = this;
        this.look = Object.assign({}, this.look, vals);
        this.applyLook();
        this.fit();
        this.lookPending = Object.assign(this.lookPending || {}, vals);
        clearTimeout(this.lookT);
        this.lookT = setTimeout(function () {
            var send = self.lookPending; self.lookPending = null;
            if (send) self.savePref(send);
        }, delay || 0);
    };
    Receipt.prototype.syncFooter = function () {
        if (this.ftToggle && this.cfg) this.ftToggle.checked = !!this.cfg.footer;
    };

    Receipt.prototype.bind = function () {
        var self = this, r = this.root;
        var pb = r.querySelector('#receipt_print, .tbr-print');
        var db = r.querySelector('#pdf_receipt, .tbr-pdf');
        if (pb) pb.addEventListener('click', function (e) { e.preventDefault(); self.print(); });
        if (db) db.addEventListener('click', function (e) { e.preventDefault(); self.pdf(db); });

        // template switch (this print only, nothing saved)
        var sel = this.select = r.querySelector('.tbr-tpl-select');
        if (sel) {
            if (!this.choices.length && this.raw) this.choices = [{ key: this.raw.key, name: this.raw.name, config: this.raw }];
            var own = this.choices.filter(function (c) { return c.own; });
            var ready = this.choices.filter(function (c) { return !c.own; });
            var html = '';
            var opt = function (c) { return '<option value="' + esc(c.key) + '">' + esc(c.name) + '</option>'; };
            if (own.length) html += '<optgroup label="Your templates">' + own.map(opt).join('') + '</optgroup>';
            if (ready.length) html += '<optgroup label="Ready-made">' + ready.map(opt).join('') + '</optgroup>';
            sel.innerHTML = html;
            this.syncSelect();
            sel.addEventListener('change', function () {
                var pick = self.choices.filter(function (c) { return c.key === sel.value; })[0];
                if (!pick) return;
                self.raw = Object.assign({}, pick.config, { key: pick.key, name: pick.name, style: (self.raw || {}).style });
                self.apply(self.withFooter(self.raw));
                self.savePref({ layout: pick.key });     // used for this user next time
            });
        }

        // Old / New design for this print (Old / New Receipt, Old / New Chalan)
        var sty = this.styleSel = r.querySelector('.tbr-style-select');
        if (sty) {
            var word = this.doc === 'chalan' ? ' Chalan' : ' Receipt';
            sty.innerHTML = DESIGNS.map(function (d) {
                return '<option value="' + d[0] + '">' + esc(d[1] + word) + '</option>';
            }).join('');
            if (this.doc === 'chalan') {
                sty.title = 'Chalan design for this print (saved for you). Set the company default in Print Settings - Select Bill Receipt (Delivery Chalan tab).';
            }
            sty.value = this.style;
            sty.addEventListener('change', function () {
                self.style = designOk(sty.value) ? sty.value : 'old';
                self.apply(self.withFooter(self.raw));
                self.savePref({ style: self.style });     // used for this user next time
            });
        }

        // footer on / off for this print (window, Print and Save PDF)
        var ft = this.ftToggle = r.querySelector('.tbr-ft-toggle');
        if (ft) {
            this.syncFooter();
            ft.addEventListener('change', function () {
                self.ftOverride = ft.checked;
                self.apply(self.withFooter(self.raw));
                self.saveFooterPref(ft.checked);       // stays like this for this user next time
            });
        }

        // Style: font, text size, signature up / down (saved for this user)
        this.bindLook();

        // Header: design + colour (saved for this user)
        this.bindHeader();

        // the window is often still hidden while this runs: fit when it shows / resizes
        if (w.ResizeObserver) {
            this.ro = new ResizeObserver(function () { self.fit(); });
            this.ro.observe(this.stage);
        }
        w.addEventListener('resize', function () { self.fit(); });
        var css = this.root.querySelector('link[href*="tbox_receipt.css"]');
        if (css) css.addEventListener('load', function () { self.fit(); });
        setTimeout(function () { self.fit(); }, 350);
        setTimeout(function () { self.fit(); }, 1200);
    };

    /* ---------------- Header button: design + colour of the letterhead ---------------- */
    Receipt.prototype.bindHeader = function () {
        var self = this, r = this.root;
        var btn = r.querySelector('.tbr-hd-btn'), pop = r.querySelector('.tbr-hd-pop');
        if (!btn || !pop) return;
        var sel = pop.querySelector('.tbr-hd-select'), sw = pop.querySelector('.tbr-hd-swatches');
        var custom = pop.querySelector('.tbr-hd-custom');
        if (!this.headers.length) { btn.style.display = 'none'; return; }
        var nameOf = function (k) { var h = self.headers.filter(function (x) { return x.v === k; })[0]; return h ? h.t : 'Classic TBOX'; };
        var fill = function () {
            var base = (self.hdBase && self.hdBase.style) || 'tbox';
            sel.innerHTML = '<option value="">Company default (' + esc(nameOf(base)) + ')</option>' +
                self.headers.map(function (h, i) { return '<option value="' + esc(h.v) + '">' + (i + 1) + '. ' + esc(h.t) + '</option>'; }).join('');
            sel.value = self.hdPick || '';
            var cur = (self.cfg && self.cfg.accent || '').toLowerCase();
            sw.innerHTML = '<button type="button" class="tbr-hd-sw tbr-hd-sw--def' + (!self.hdColor ? ' is-on' : '') + '" data-c="" title="Company colour" style="--c:' + esc((self.hdBase && self.hdBase.accent) || '#1f2937') + '"></button>' +
                self.colors.map(function (c) {
                    return '<button type="button" class="tbr-hd-sw' + (self.hdColor && c.v === cur ? ' is-on' : '') + '" data-c="' + esc(c.v) + '" title="' + esc(c.t) + '" style="--c:' + esc(c.v) + '"></button>';
                }).join('');
            if (custom) custom.value = cur || '#1f2937';
            btn.style.setProperty('--c', cur || '#1f2937');
        };
        this.syncHeader = fill;
        var setHd = function (vals) {
            if ('header' in vals) self.hdPick = vals.header;
            if ('header_color' in vals) self.hdColor = vals.header_color;
            self.apply(self.withFooter(self.raw));
            fill();
            self.savePref(vals);
        };
        sel.addEventListener('change', function () { setHd({ header: sel.value }); });
        sw.addEventListener('click', function (e) {
            var b = e.target.closest('.tbr-hd-sw');
            if (b) setHd({ header_color: b.getAttribute('data-c') || '' });
        });
        if (custom) custom.addEventListener('change', function () { setHd({ header_color: custom.value.toLowerCase() }); });
        var rs = pop.querySelector('.tbr-hd-reset');
        if (rs) rs.addEventListener('click', function () { setHd({ header: '', header_color: '' }); });
        var open = function (yes) {
            pop.hidden = !yes;
            btn.setAttribute('aria-expanded', yes ? 'true' : 'false');
            btn.classList.toggle('is-open', yes);
            if (yes) fill();
        };
        btn.addEventListener('click', function (e) { e.preventDefault(); open(pop.hidden); });
        d.addEventListener('mousedown', function (e) {
            if (!pop.hidden && !pop.contains(e.target) && !btn.contains(e.target)) open(false);
        });
        d.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !pop.hidden) open(false); });
        fill();
    };

    Receipt.prototype.bindLook = function () {
        var self = this, r = this.root;
        var btn = r.querySelector('.tbr-look-btn'), pop = r.querySelector('.tbr-look-pop:not(.tbr-hd-pop)');   // not the Header panel
        if (!btn || !pop) return;
        var ff = r.querySelector('.tbr-font-family'), fs = r.querySelector('.tbr-font-size');
        if (ff) {
            ff.innerHTML = (this.fonts || FONTS).map(function (f) {
                return '<option value="' + esc(f.v) + '"' + (f.css ? ' style="font-family:' + esc(f.css) + '"' : '') + '>' + esc(f.t) + '</option>';
            }).join('');
            ff.addEventListener('change', function () { self.setLook({ font_family: ff.value }); });
        }
        if (fs) {
            fs.innerHTML = FONT_SIZES.map(function (n) {
                return '<option value="' + n + '">' + n + '%' + (n === 100 ? ' (default)' : '') + '</option>';
            }).join('');
            fs.addEventListener('change', function () { self.setLook({ font_size: parseInt(fs.value, 10) || 100 }); });
        }
        var stepFs = function (dir) {
            var k = FONT_SIZES.indexOf(self.look.font_size || 100) + dir;
            if (k >= 0 && k < FONT_SIZES.length) self.setLook({ font_size: FONT_SIZES[k] }, 400);
        };
        var stepSign = function (dir) {
            var v = Math.max(SIGN_MIN, Math.min(SIGN_MAX, (self.look.sign_offset || 0) + dir * SIGN_STEP));
            self.setLook({ sign_offset: v }, 500);
        };
        var on = function (sel, fn) { var b = r.querySelector(sel); if (b) b.addEventListener('click', function (e) { e.preventDefault(); fn(); }); };
        on('.tbr-fs-up', function () { stepFs(1); });
        on('.tbr-fs-down', function () { stepFs(-1); });
        on('.tbr-sign-up', function () { stepSign(1); });
        on('.tbr-sign-down', function () { stepSign(-1); });
        on('.tbr-look-reset:not(.tbr-hd-reset)', function () { self.setLook({ font_family: 'default', font_size: 100, sign_offset: 0 }); });

        var open = function (yes) {
            pop.hidden = !yes;
            btn.setAttribute('aria-expanded', yes ? 'true' : 'false');
            btn.classList.toggle('is-open', yes);
        };
        btn.addEventListener('click', function (e) { e.preventDefault(); open(pop.hidden); });
        d.addEventListener('mousedown', function (e) {
            if (!pop.hidden && !pop.contains(e.target) && !btn.contains(e.target)) open(false);
        });
        d.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !pop.hidden) open(false); });
        this.syncLook();
    };

    /* ---------------- the print document (print + PDF use it) ---------------- */
    Receipt.prototype.styles = function () {
        var out = [];
        var nodes = d.querySelectorAll('link[rel~="stylesheet"], style');
        for (var i = 0; i < nodes.length; i++) {
            var n = nodes[i];
            if (n.id === 'tb-pagebox-style') continue;   // report @page rules
            if (n.tagName === 'LINK') {
                // css of this site only (icon fonts from a CDN are not used on the bill)
                if (!n.href || n.href.indexOf(location.protocol + '//' + location.host + '/') !== 0) continue;
                out.push('<link rel="stylesheet" href="' + esc(n.href) + '">');
            } else {
                out.push('<style>' + n.textContent + '</style>');
            }
        }
        return out.join('\n');
    };

    Receipt.prototype.sheetHtml = function (forPdf) {
        var c = this.cfg;
        var clone = this.sheet.cloneNode(true);
        clone.style.zoom = forPdf ? 1 : c.scale;
        clone.style.width = c.sheetW + 'mm';
        clone.style.minHeight = c.sheetMinH + 'mm';
        // barcode / logo images keep their src (data: url / same site)
        return clone.outerHTML;
    };

    Receipt.prototype.pageCss = function () {
        var c = this.cfg, o = this.org || {};
        var by = userName(o);
        var mid = (by ? 'Printed By: ' + by + '  |  ' : '') + 'Printed on: ' + nowText();
        var box = 'font-family: "Segoe UI", Arial, sans-serif; font-size: ' + (c.paper_w < 180 ? 5.6 : 7.5) + 'pt; color: #6b7280; vertical-align: bottom; padding-bottom: ' + (c.pad_bottom + 2.5) + 'mm;';
        return '@page { size: ' + c.paper_w + 'mm ' + c.paper_h + 'mm; margin: ' + c.top + 'mm ' + c.mr + 'mm ' + c.bottom + 'mm ' + c.ml + 'mm;' +
            ' @top-left { content: none; } @top-center { content: none; } @top-right { content: none; }' +
            ' @bottom-left { content: ' + cssStr(SOFTWARE_BY + '   |   ' + mid) + '; ' + box + ' text-align: left; white-space: nowrap; }' +
            ' @bottom-center { content: none; }' +
            ' @bottom-right { content: "Page " counter(page) " of " counter(pages); ' + box + ' text-align: right; white-space: nowrap; }' +
            ' }\nhtml, body { margin: 0 !important; padding: 0 !important; background: #fff !important; }';
    };

    Receipt.prototype.docHtml = function (forPdf) {
        var base = location.protocol + '//' + location.host + '/';
        return '<!DOCTYPE html><html><head><meta charset="utf-8"><base href="' + esc(base) + '"><title>' + esc(this.fileName) + '</title>' +
            this.styles() + '<style>' + (forPdf ? 'html, body { margin: 0 !important; padding: 0 !important; background: #fff !important; }' : this.pageCss()) + '</style>' +
            '</head><body class="tbr-print-body' + (forPdf ? ' tbr-pdf-body' : '') + '">' + this.sheetHtml(forPdf) + '</body></html>';
    };

    /* write html into a hidden iframe and wait for css, fonts and images */
    function openFrame(html, widthPx, cb) {
        var f = d.createElement('iframe');
        f.setAttribute('aria-hidden', 'true');
        f.style.cssText = 'position:fixed;left:-30000px;top:0;border:0;background:#fff;' +
            'width:' + Math.ceil(widthPx || 900) + 'px;height:1200px;';
        d.body.appendChild(f);
        var fw = f.contentWindow, fd = fw.document;
        fd.open(); fd.write(html); fd.close();
        var t0 = Date.now();
        (function wait() {
            var ok = true;
            var links = fd.querySelectorAll('link[rel~="stylesheet"]');
            for (var i = 0; i < links.length; i++) {
                var l = links[i];
                try { if (!l.sheet && !l.__tbrErr) ok = false; } catch (e) { }
                if (!l.__tbrBound) { l.__tbrBound = true; l.addEventListener('error', function () { this.__tbrErr = true; }); }
            }
            var imgs = fd.images;
            for (var j = 0; j < imgs.length; j++) if (!imgs[j].complete) ok = false;
            if (!ok && Date.now() - t0 < 5000) { setTimeout(wait, 80); return; }
            var go = function () { setTimeout(function () { cb(f, fw, fd); }, 60); };
            try { (fd.fonts && fd.fonts.ready) ? fd.fonts.ready.then(go, go) : go(); } catch (e) { go(); }
        })();
        return f;
    }

    Receipt.prototype.print = function () {
        var self = this, c = this.cfg;
        loadOrg(function (o) {
            self.org = self.withBranch(o);
            openFrame(self.docHtml(false), c.paper_w * PX_MM, function (f, fw) {
                var gone = false;
                var remove = function () { if (gone) return; gone = true; setTimeout(function () { if (f.parentNode) f.parentNode.removeChild(f); }, 500); };
                fw.addEventListener('afterprint', remove);
                try { fw.focus(); fw.print(); } catch (e) { toast('warning', 'Print failed: ' + e.message); }
                setTimeout(remove, 60000);
            });
        });
    };

    /* ---------------- Save PDF ---------------- */

    /* A PDF has no pre-printed pad: it always gets the letterhead (and the
       footer when the pad had a printed footer), without the blank pad space.
       Runs fn with that layout on the sheet, then puts the window back
       (all in one go, nothing flickers). */
    Receipt.prototype.withPdfLayout = function (fn) {
        var c = this.cfg, raw = this.withFooter(this.raw);
        if (c.letterhead && !c.pad_top && !c.pad_bottom) return fn(c);
        var p = {}, k;
        for (k in (raw || {})) p[k] = raw[k];
        p.letterhead = true;
        if (c.pad_bottom > 0 && this.ftOverride !== false) p.footer = true;   // unless footer was switched off
        p.pad = 'none'; p.pad_top = 0; p.pad_bottom = 0;
        this.apply(p);
        try { return fn(this.cfg); } finally { this.apply(raw); }
    };

    /* where a page may end: under a row / block, but never through a word,
       a pill or a picture of the column beside it */
    function breakPoints(sheet) {
        var top = sheet.getBoundingClientRect().top;
        var list = [], atoms = [], i, r;
        var nodes = sheet.querySelectorAll('tr, .tbr-lh-rule, .tbr-ft, .tbr-coderow, .signature, .rec-type, .lh-1, section, .tbr-body > *, .tbr-nr-main > *, .tbr-nr-top');
        for (i = 0; i < nodes.length; i++) {
            r = nodes[i].getBoundingClientRect();
            if (r.height > 0) list.push(Math.round(r.bottom - top));
        }
        var all = sheet.querySelectorAll('*');
        for (i = 0; i < all.length; i++) {
            var e = all[i];
            if (e.childElementCount && !/^(IMG|SVG|svg|CANVAS)$/.test(e.tagName) && !e.classList.contains('paid-due-status')) continue;
            r = e.getBoundingClientRect();
            if (r.height > 0 && r.width > 0) atoms.push([r.top - top, r.bottom - top]);
        }
        var safe = list.filter(function (y) {
            for (var k = 0; k < atoms.length; k++) if (atoms[k][0] < y - 1.5 && atoms[k][1] > y + 1.5) return false;
            return true;
        });
        var uniq = function (a) { a.sort(function (x, y) { return x - y; }); return a.filter(function (v, k) { return !k || v !== a[k - 1]; }); };
        return { safe: uniq(safe), any: uniq(list) };
    }

    function csrfToken() {
        var m = d.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        if (m) return decodeURIComponent(m[1]);
        var i = d.querySelector('input[name="csrfmiddlewaretoken"]');
        return i ? i.value : '';
    }

    /* Save PDF: the print document rendered by Chromium on the server
       (same as Print: vector text, header, footer, page numbers).
       Falls back to the in-browser PDF when the server can't. */
    Receipt.prototype.pdf = function (btn) {
        var self = this;
        if (btn) btn.classList.add('tbr-busy');
        loadOrg(function (o) {
            self.org = self.withBranch(o);
            var fd = new FormData();
            fd.append('html', self.withPdfLayout(function () { return self.docHtml(false); }));
            fd.append('name', self.fileName);
            var x = new XMLHttpRequest();
            x.open('POST', '/receipt_pdf/', true);
            x.setRequestHeader('X-CSRFToken', csrfToken());
            x.responseType = 'blob';
            x.onload = function () {
                var type = (x.getResponseHeader('Content-Type') || '');
                if (x.status === 200 && type.indexOf('application/pdf') === 0) {
                    var url = URL.createObjectURL(x.response);
                    var a = d.createElement('a');
                    a.href = url;
                    a.download = self.fileName.replace(/[\\/:*?"<>|]+/g, ' ').trim() + '.pdf';
                    d.body.appendChild(a); a.click();
                    setTimeout(function () { URL.revokeObjectURL(url); a.parentNode.removeChild(a); }, 1500);
                    if (btn) btn.classList.remove('tbr-busy');
                } else {
                    if (x.status === 501 && !w.__tbrPdfWarned) {
                        w.__tbrPdfWarned = true;
                        toast('info', 'The server could not make the PDF (no Microsoft Edge / Google Chrome found). Using the browser PDF now.');
                    }
                    self.pdfBrowser(btn);
                }
            };
            x.onerror = function () { self.pdfBrowser(btn); };
            x.send(fd);
        });
    };

    /* ---- browser PDF (only when the server can't): html2canvas ----
       html2canvas draws every cell's own border and does not know the
       "collapsed border" rules of a table (a row with border-style: hidden
       hides the lines of its cells; Bootstrap's .table gives every cell a
       bottom line).  That gave the extra grid lines in the customer box and
       the lines through "Due ...".  So, in the PDF copy only, every table's
       borders are worked out like the browser does and written as plain
       borders (each line once) before the picture is taken. */
    var B_RANK = { double: 8, solid: 7, dashed: 6, dotted: 5, ridge: 4, outset: 3, groove: 2, inset: 1 };
    var SIDE = ['top', 'right', 'bottom', 'left'];

    function bOf(cs, side, prio) {
        var st = cs.getPropertyValue('border-' + side + '-style');
        return { s: st, w: parseFloat(cs.getPropertyValue('border-' + side + '-width')) || 0, c: cs.getPropertyValue('border-' + side + '-color'), p: prio };
    }
    function winner(list) {
        var best = null, i, b;
        for (i = 0; i < list.length; i++) if (list[i] && list[i].s === 'hidden') return null;
        for (i = 0; i < list.length; i++) {
            b = list[i];
            if (!b || b.s === 'none' || b.w <= 0) continue;
            if (!best || b.w > best.w ||
                (b.w === best.w && ((B_RANK[b.s] || 0) > (B_RANK[best.s] || 0) ||
                    ((B_RANK[b.s] || 0) === (B_RANK[best.s] || 0) && b.p > best.p)))) best = b;
        }
        return best;
    }

    function flattenTable(t, fw) {
        var gcs = function (e) { return fw.getComputedStyle(e); };
        var tcs = gcs(t);
        if (tcs.borderCollapse !== 'collapse') return null;
        var rows = [], i, j;
        for (i = 0; i < t.rows.length; i++) if (gcs(t.rows[i]).display !== 'none') rows.push(t.rows[i]);
        if (!rows.length) return null;
        // grid of cells (rowspan / colspan)
        var grid = [], cells = [], ncol = 0;
        rows.forEach(function (row, r) {
            grid[r] = grid[r] || [];
            var c = 0;
            for (var k = 0; k < row.cells.length; k++) {
                var cell = row.cells[k];
                if (gcs(cell).display === 'none') continue;
                while (grid[r][c]) c++;
                var rs = Math.max(1, Math.min(cell.rowSpan || 1, rows.length - r)), cs = Math.max(1, cell.colSpan || 1);
                var info = { el: cell, r0: r, c0: c, r1: r + rs - 1, c1: c + cs - 1, cs: gcs(cell) };
                for (var y = r; y < r + rs; y++) { grid[y] = grid[y] || []; for (var x = c; x < c + cs; x++) grid[y][x] = info; }
                cells.push(info);
                c += cs;
                ncol = Math.max(ncol, c);
            }
        });
        var rowCs = rows.map(gcs);
        var grp = rows.map(function (r) { return r.parentNode; });
        var grpCs = grp.map(function (g) { return g && g !== t ? gcs(g) : null; });
        var rowEnd = grid.map(function (g) { var e = 0; for (var x = 0; x < g.length; x++) if (g[x]) e = x + 1; return e; });
        var at = function (r, c) { return (grid[r] && grid[r][c]) || null; };

        // horizontal line y (above row y), column x
        var hEdge = function (y, x) {
            var up = y > 0 ? at(y - 1, x) : null, dn = y < rows.length ? at(y, x) : null;
            if (up && dn && up === dn) return undefined;                 // inside a rowspan
            var l = [];
            if (up) l.push(bOf(up.cs, 'bottom', 4), bOf(rowCs[y - 1], 'bottom', 3));
            if (dn) l.push(bOf(dn.cs, 'top', 4), bOf(rowCs[y], 'top', 3));
            if (up && (!dn || grp[y - 1] !== grp[y]) && grpCs[y - 1]) l.push(bOf(grpCs[y - 1], 'bottom', 2));
            if (dn && (!up || grp[y - 1] !== grp[y]) && grpCs[y]) l.push(bOf(grpCs[y], 'top', 2));
            if (!up) l.push(bOf(tcs, 'top', 1));
            if (!dn) l.push(bOf(tcs, 'bottom', 1));
            return winner(l);
        };
        // vertical line x (left of column x), row y
        var vEdge = function (y, x) {
            var lf = x > 0 ? at(y, x - 1) : null, rt = at(y, x);
            if (lf && rt && lf === rt) return undefined;                 // inside a colspan
            var l = [];
            if (lf) l.push(bOf(lf.cs, 'right', 4));
            if (rt) l.push(bOf(rt.cs, 'left', 4));
            if (!lf || x >= rowEnd[y]) {
                l.push(bOf(rowCs[y], !lf ? 'left' : 'right', 3));
                if (grpCs[y]) l.push(bOf(grpCs[y], !lf ? 'left' : 'right', 2));
                l.push(bOf(tcs, !lf ? 'left' : 'right', 1));
            }
            return winner(l);
        };
        var firstOf = function (list) {         // a line made of several pieces: show it if any piece shows
            for (var q = 0; q < list.length; q++) if (list[q]) return list[q];
            return null;
        };

        // each line is drawn once: top / left by the cell itself, bottom / right only on the outside
        var jobs = cells.map(function (ci) {
            var top = [], bot = [], lef = [], rig = [], x, y;
            for (x = ci.c0; x <= ci.c1; x++) { top.push(hEdge(ci.r0, x)); if (!at(ci.r1 + 1, x)) bot.push(hEdge(ci.r1 + 1, x)); }
            for (y = ci.r0; y <= ci.r1; y++) { lef.push(vEdge(y, ci.c0)); if (!at(y, ci.c1 + 1)) rig.push(vEdge(y, ci.c1 + 1)); }
            return { el: ci.el, b: [firstOf(top), firstOf(rig), firstOf(bot), firstOf(lef)] };
        });
        return { t: t, rows: rows, groups: grp, jobs: jobs };
    }

    function flattenBorders(sheet, fw) {
        var tables = sheet.querySelectorAll('table'), plans = [], i;
        for (i = 0; i < tables.length; i++) {             // read everything first ...
            try { var pl = flattenTable(tables[i], fw); if (pl) plans.push(pl); } catch (e) { }
        }
        var none = function (e) { if (e && e.style) e.style.setProperty('border', '0 none transparent', 'important'); };
        plans.forEach(function (pl) {                      // ... then write
            pl.t.style.setProperty('border-collapse', 'separate', 'important');
            pl.t.style.setProperty('border-spacing', '0', 'important');
            none(pl.t);
            pl.rows.forEach(none);
            pl.groups.forEach(function (g) { if (g !== pl.t) none(g); });
            pl.jobs.forEach(function (j) {
                for (var k = 0; k < 4; k++) {
                    var b = j.b[k];
                    j.el.style.setProperty('border-' + SIDE[k], b ? (b.w + 'px ' + b.s + ' ' + b.c) : '0 none transparent', 'important');
                }
                j.el.style.setProperty('box-shadow', 'none', 'important');
            });
        });
    }

    Receipt.prototype.pdfBrowser = function (btn) {
        var self = this;
        var JsPDF = (w.jspdf && w.jspdf.jsPDF) || w.jsPDF;
        if (!w.html2canvas || !JsPDF) { toast('warning', 'PDF tools are not loaded. Please reload the page.'); return; }
        if (btn) btn.classList.add('tbr-busy');
        var done = function () { if (btn) btn.classList.remove('tbr-busy'); };

        loadOrg(function (o) {
            self.org = self.withBranch(o);
            var c, html = self.withPdfLayout(function (pc) { c = pc; return self.docHtml(true); });
            openFrame(html, c.sheetW * PX_MM + 2, function (f, fw, fd) {
                var sheet = fd.querySelector('.tbr-sheet');
                try { flattenBorders(sheet, fw); } catch (e) { }
                var cssW = sheet.offsetWidth, cssH = sheet.offsetHeight;
                f.style.height = Math.ceil(cssH + 20) + 'px';
                var breaks = breakPoints(sheet);
                w.html2canvas(sheet, { scale: 2, backgroundColor: '#ffffff', useCORS: true, logging: false, windowWidth: Math.ceil(cssW + 2), windowHeight: Math.ceil(cssH + 20) })
                    .then(function (canvas) {
                        var k = canvas.width / cssW;                // canvas px per css px
                        var mmPerCss = c.cw / cssW;                 // paper mm per css px
                        var pageCss = c.ch / mmPerCss;              // css px that fit on one page

                        // cut into pages at row / block ends
                        var pages = [], y = 0;
                        while (y < cssH - 2) {
                            var lim = y + pageCss, end = cssH;
                            if (lim < cssH - 2) {
                                end = 0;
                                [breaks.safe, breaks.any].forEach(function (b) {
                                    if (end) return;
                                    for (var i = 0; i < b.length; i++) if (b[i] > y + 30 && b[i] <= lim) end = b[i];
                                });
                                if (!end) end = Math.floor(lim);
                            }
                            pages.push([y, end]);
                            y = end;
                        }

                        var fmt = { A4: 'a4', A5: 'a5', Letter: 'letter', Legal: 'legal' }[c.paper] || 'a4';
                        var pdf = new JsPDF({ orientation: 'portrait', unit: 'mm', format: fmt });
                        var by = userName(o), when = nowText();
                        var n = pages.length;
                        pages.forEach(function (pg, idx) {
                            if (idx) pdf.addPage(fmt, 'portrait');
                            var sy = Math.round(pg[0] * k), sh = Math.max(1, Math.round((pg[1] - pg[0]) * k));
                            var part = d.createElement('canvas');
                            part.width = canvas.width; part.height = sh;
                            var ctx = part.getContext('2d');
                            ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, part.width, part.height);
                            ctx.drawImage(canvas, 0, sy, canvas.width, sh, 0, 0, canvas.width, sh);
                            pdf.addImage(part.toDataURL('image/png'), 'PNG', c.ml, c.top, c.cw, sh / k * mmPerCss, undefined, 'FAST');

                            // print line, the same as on paper
                            var fy = c.paper_h - c.pad_bottom - 2.8;
                            pdf.setFont('helvetica', 'normal');
                            pdf.setFontSize(c.paper_w < 180 ? 5.2 : 7);
                            pdf.setTextColor(107, 114, 128);
                            pdf.text(SOFTWARE_BY + '   |   ' + (by ? 'Printed By: ' + by + '   |   ' : '') + 'Printed on: ' + when, c.ml, fy);
                            pdf.text('Page ' + (idx + 1) + ' of ' + n, c.paper_w - c.mr, fy, { align: 'right' });
                        });
                        pdf.save(self.fileName.replace(/[\\/:*?"<>|]+/g, ' ').trim() + '.pdf');
                    })
                    .catch(function (e) { toast('warning', 'PDF failed: ' + (e && e.message ? e.message : e)); })
                    .then(function () { done(); if (f.parentNode) f.parentNode.removeChild(f); });
            });
        });
    };

    /* ---------------- public ---------------- */
    w.TboxReceipt = {
        normalize: normalize,
        mount: function (root) {
            if (!root || root.__tbr) return root && root.__tbr;
            if (!root.querySelector('.receipt-body')) return null;
            root.__tbr = new Receipt(root);
            return root.__tbr;
        },
        /* mount the newest bill window on the page (the one just loaded) */
        mountLast: function () {
            var all = d.querySelectorAll('.tbr-root');
            for (var i = all.length - 1; i >= 0; i--) {
                if (!all[i].__tbr) return this.mount(all[i]);
            }
            return null;
        }
    };
})(window, document);
