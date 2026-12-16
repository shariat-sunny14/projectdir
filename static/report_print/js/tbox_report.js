/* =====================================================================
   TBOX report layout (shared)  -  tbox_report.js
   ---------------------------------------------------------------------
   1) TboxReport : printable HTML report pages (the ones with #outprint).
      Arranges the existing header pieces (logo, .com-name, address,
      email, hotline, title ...) into the letterhead, adds the per-page
      print footer ("Page X of Y") and a signature line.
      Nothing is renamed or removed: the same elements are only moved,
      so every page script that fills .com-name etc. keeps working.
   2) TboxPdf    : the same letterhead / footer for jsPDF + autoTable
      reports (PDF buttons).
   ===================================================================== */
(function (w, d) {
    'use strict';

    var SOFTWARE_BY = 'Software By: TBOX (Pvt) Ltd, Contact: +8801309-994317';

    /* ---------------- org / user info (shared, loaded once) ---------------- */
    var ORG = null, ORG_CBS = [], ORG_LOADING = false, LOGO_DATA = null;

    function clean(v) {
        v = (v === null || v === undefined) ? '' : String(v).trim();
        return (v === 'None' || v === 'null' || v === 'undefined') ? '' : v;
    }

    function joinClean(list, sep) {
        return list.map(clean).filter(Boolean).join(sep || ', ');
    }

    function loadOrg(cb) {
        if (ORG) { if (cb) cb(ORG); return; }
        if (cb) ORG_CBS.push(cb);
        if (ORG_LOADING) return;
        ORG_LOADING = true;
        var done = function (data) {
            ORG = data || {};
            var cbs = ORG_CBS; ORG_CBS = [];
            cbs.forEach(function (f) { try { f(ORG); } catch (e) { } });
            if (ORG.org_logo) loadLogoData(ORG.org_logo);
        };
        try {
            var x = new XMLHttpRequest();
            x.open('GET', '/get_user_org_informations/', true);
            x.onload = function () {
                var r = {};
                try { r = JSON.parse(x.responseText); } catch (e) { }
                done(r);
            };
            x.onerror = function () { done({}); };
            x.send();
        } catch (e) { done({}); }
    }

    function loadLogoData(url, cb) {
        var img = new Image();
        img.onload = function () {
            try {
                var c = d.createElement('canvas');
                c.width = img.naturalWidth; c.height = img.naturalHeight;
                c.getContext('2d').drawImage(img, 0, 0);
                LOGO_DATA = { data: c.toDataURL('image/png'), w: img.naturalWidth, h: img.naturalHeight };
            } catch (e) { LOGO_DATA = null; }
            if (cb) cb(LOGO_DATA);
        };
        img.onerror = function () { if (cb) cb(null); };
        img.src = url;
    }

    function userName(info) {
        info = info || ORG || {};
        return joinClean([info.first_name, info.last_name], ' ');
    }

    function initials(name) {
        var parts = clean(name).replace(/\./g, ' ').split(/\s+/).filter(Boolean);
        return (parts.slice(0, 2).map(function (p) { return p.charAt(0); }).join('') || 'T').toUpperCase();
    }

    function nowText() {
        var n = new Date();
        var p = function (v) { return String(v).padStart(2, '0'); };
        var h = n.getHours(), ap = h >= 12 ? 'PM' : 'AM';
        h = h % 12 || 12;
        return p(n.getDate()) + '-' + p(n.getMonth() + 1) + '-' + n.getFullYear() + ', ' + p(h) + ':' + p(n.getMinutes()) + ' ' + ap;
    }

    /* =====================================================================
       1) HTML report pages
       ===================================================================== */

    /* Chrome / Edge 131+ draw @page margin boxes: real per-page footer
       with "Page X of Y". Older browsers keep the in-page footer line. */
    function supportsPageBoxes() {
        var m = navigator.userAgent.match(/Chrom(?:e|ium)\/(\d+)/);
        return !!(m && parseInt(m[1], 10) >= 131);
    }

    function cssStr(s) {
        return '"' + String(s).replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/[\r\n]+/g, ' ') + '"';
    }

    function setPageFooter() {
        if (!supportsPageBoxes()) return;
        d.documentElement.classList.add('tb-pagebox');
        var st = d.getElementById('tb-pagebox-style');
        if (!st) {
            st = d.createElement('style');
            st.id = 'tb-pagebox-style';
            (d.head || d.documentElement).appendChild(st);
        }
        var by = userName();
        var mid = (by ? 'Printed By: ' + by + '  |  ' : '') + 'Printed on: ' + nowText();
        var box = 'font-family: "Segoe UI", Arial, sans-serif; font-size: 7.5pt; color: #6b7280; vertical-align: top; padding-top: 3mm;';
        st.textContent =
            '@page { margin: 10mm 8mm 14mm 8mm;' +
            ' @bottom-left { content: ' + cssStr(SOFTWARE_BY) + '; ' + box + ' text-align: left; }' +
            ' @bottom-center { content: ' + cssStr(mid) + '; ' + box + ' text-align: center; }' +
            ' @bottom-right { content: "Page " counter(page) " of " counter(pages); ' + box + ' text-align: right; }' +
            ' }';
    }

    function fillLegacyFooter() {
        var by = userName();
        if (!by) return;
        var spans = d.querySelectorAll('.footer .printed-by-name');
        for (var i = 0; i < spans.length; i++) {
            if (!clean(spans[i].textContent)) spans[i].textContent = by;
        }
    }

    function hasAny(el, sel) { return !!(el.matches && el.matches(sel)) || !!el.querySelector(sel); }

    var ORG_PARTS = '.com-name, .com-address-name, .email-address-name, .website-name, .com-hotline-name, .com-fax-name';

    function tidyLetterhead() {
        var lh = d.querySelector('.tb-lh');
        if (!lh) return;
        // hide "LABEL:" + value pairs whose value is empty
        var pairs = [
            ['.com-address-title', '.com-address-name'],
            ['.email-address-title', '.email-address-name'],
            ['.website-title', '.website-name'],
            ['.com-hotline-title', '.com-hotline-name'],
            ['.com-fax-title', '.com-fax-name']
        ];
        var org = lh.querySelector('.tb-lh-org');
        if (org) {
            pairs.forEach(function (p) {
                var vals = org.querySelectorAll(p[1]);
                for (var i = 0; i < vals.length; i++) {
                    var v = vals[i];
                    var txt = clean(v.textContent).replace(/^[\s,]+|[\s,]+$/g, '');
                    var empty = !txt || txt === 'None' || /^(None[\s,]*)+$/.test(txt);
                    v.classList.toggle('tb-empty', empty);
                    var t = v.previousElementSibling;
                    if (t && t.matches(p[0])) t.classList.toggle('tb-empty', empty);
                }
            });
        }
        // logo: show the initials circle when there is no picture
        var logoBox = lh.querySelector('.tb-lh-logo');
        if (logoBox) {
            var img = logoBox.querySelector('img');
            var src = img ? clean(img.getAttribute('src')) : '';
            var ok = img && src && !img.dataset.tbBroken;
            if (img) img.style.setProperty('display', ok ? 'block' : 'none', 'important');
            var ini = logoBox.querySelector('.tb-lh-initials');
            var nm = lh.querySelector('.com-name');
            if (!ok) {
                if (!ini) { ini = d.createElement('div'); ini.className = 'tb-lh-initials'; logoBox.appendChild(ini); }
                ini.textContent = initials(nm ? nm.textContent : (ORG && ORG.org_name));
                ini.style.display = '';
            } else if (ini) {
                ini.style.display = 'none';
            }
        }
    }

    function addLabel(center, text) {
        if (center.querySelector('.tb-k')) return;
        var k = d.createElement('span');
        k.className = 'tb-k';
        k.textContent = text;
        center.insertBefore(k, center.firstChild);
    }

    function enhanceLegacy() {
        var op = d.getElementById('outprint');
        if (!op || op.querySelector('.tb-lh')) return false;
        var centers = [].slice.call(op.querySelectorAll('center'));
        var nameEl = op.querySelector('.com-name');
        if (!centers.length && !nameEl) return false;

        var lh = d.createElement('div'); lh.className = 'tb-lh';
        var logo = d.createElement('div'); logo.className = 'tb-lh-logo';
        var org = d.createElement('div'); org.className = 'tb-lh-org';
        var pill = d.createElement('div'); pill.className = 'tb-lh-pill';
        var rule = d.createElement('div'); rule.className = 'tb-lh-rule';
        var info = d.createElement('div'); info.className = 'tb-lh-info';
        lh.appendChild(logo); lh.appendChild(org); lh.appendChild(pill);

        // logo: reuse the page's own <img class="com-receipt-logo"> when it has one
        var img = op.querySelector('img.com-receipt-logo');
        if (!img) {
            img = d.createElement('img');
            img.className = 'tb-lh-img';
            img.alt = 'logo';
        }
        img.addEventListener('error', function () { img.dataset.tbBroken = '1'; tidyLetterhead(); });
        img.addEventListener('load', function () { delete img.dataset.tbBroken; tidyLetterhead(); });
        logo.appendChild(img);
        var oldLogo = op.querySelector('.receipt-logo');
        if (oldLogo) oldLogo.style.display = 'none';

        // sort the header rows
        var orgRows = [], rest = [];
        centers.forEach(function (c) { (hasAny(c, ORG_PARTS) ? orgRows : rest).push(c); });
        var title = rest.length ? rest.pop() : null;

        orgRows.forEach(function (c) { org.appendChild(c); });
        if (nameEl && !org.contains(nameEl)) org.insertBefore(nameEl, org.firstChild);

        if (title) {
            pill.appendChild(title);
        } else {
            pill.style.display = 'none';
        }
        // rows that are empty now may be filled later by the page script;
        // tidyInfo() hides them until they get text
        rest.forEach(function (c) {
            if (c.querySelector('.start_from-title, .end_from-title, .start_end_date')) addLabel(c, 'Period:');
            info.appendChild(c);
        });

        var host = op.querySelector('section') || op;
        host.insertBefore(lh, host.firstChild);
        lh.parentNode.insertBefore(rule, lh.nextSibling);
        rule.parentNode.insertBefore(info, rule.nextSibling);

        var oldTable = host.querySelector(':scope > table');
        if (oldTable && !clean(oldTable.textContent)) oldTable.classList.add('tb-lh-old');

        // the thin <hr> under the old header is replaced by the thick rule
        var sec = op.closest('section');
        var nx = sec ? sec.nextElementSibling : null;
        if (nx && nx.tagName === 'HR') nx.classList.add('tb-lh-oldhr');

        // empty info-bar rows: hide until they get text
        tidyInfo();

        // logo fallback: the organization's own logo
        loadOrg(function (o) {
            if (!clean(img.getAttribute('src')) && o.org_logo) img.setAttribute('src', o.org_logo);
            tidyLetterhead();
        });

        // page scripts fill the header after their AJAX call returns
        if (w.MutationObserver) {
            var t = null;
            var mo = new MutationObserver(function () {
                clearTimeout(t);
                t = setTimeout(function () { tidyLetterhead(); tidyInfo(); }, 60);
            });
            mo.observe(op, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['src'] });
        }
        tidyLetterhead();
        return true;
    }

    /* ---------------- document reports (GRN, Opening Stock, LP, PO ...) ----------------
       - barcode moves under the title pill (no more overlap with the title / Print button)
       - readonly inputs inside the report table become plain text (no boxes, aligned cells)
       - numbers formatted (10.0 -> 10, 4500.0 -> 4,500.00 for price/amount), "None" -> "-"
       The inputs stay in the page (hidden), so the page's own Calculate() still works. */
    var NUM_COL = /(qty|quantity|price|rate|amt|amount|total|cost|dis|vat|tax|value)/i;
    var MONEY_COL = /(price|rate|amt|amount|total|cost|value)/i;

    function fmtNum(v, money) {
        var n = parseFloat(v);
        if (!isFinite(n)) return v;
        return n.toLocaleString('en-US', {
            minimumFractionDigits: money && Math.round(n) !== n ? 2 : 0,
            maximumFractionDigits: 2
        });
    }

    function cleanVal(v) {
        v = (v == null ? '' : String(v)).trim();
        return (v === '' || /^(none|null|undefined|nan)$/i.test(v)) ? '' : v;
    }

    function headerTexts(table) {
        var ths = table.querySelectorAll('thead tr:last-child > th, thead tr:last-child > td');
        var out = [], i = 0;
        [].forEach.call(ths, function (th) {
            var span = parseInt(th.getAttribute('colspan') || '1', 10) || 1;
            for (var k = 0; k < span; k++) out[i++] = clean(th.textContent);
        });
        return out;
    }

    // value shown for one cell of the page's table
    function cellText(td, isNum, money) {
        var inputs = [].filter.call(td.querySelectorAll('input, textarea, select'), function (el) {
            return el.type !== 'hidden';
        });
        var txt;
        if (inputs.length) {
            txt = inputs.map(function (el) {
                var v = cleanVal(el.value);
                return isNum && v !== '' ? fmtNum(v, money) : v;
            }).filter(Boolean).join(' ');
        } else {
            txt = clean(td.textContent);
            if (/^(none|null|undefined|nan)$/i.test(txt)) txt = '';
            else if (isNum && /^-?[\d,]+(\.\d+)?$/.test(txt)) txt = fmtNum(txt.replace(/,/g, ''), money);
        }
        return txt;
    }

    // Build a brand new, clean table from the page's table (the page's own CSS can't reach it).
    // The original table stays in the page, hidden, so the page's scripts keep working.
    function renderCleanTable(orig) {
        var heads = headerTexts(orig);
        if (!heads.length) return;
        var t = d.createElement('table');
        t.className = 'tb-clean';
        var numCols = heads.map(function (h) { return NUM_COL.test(h) && !/no\b|batch|name|date|sl\b/i.test(h); });
        var moneyCols = heads.map(function (h) { return MONEY_COL.test(h) && !/qty/i.test(h); });
        var textCols = heads.map(function (h) { return /name|description|particular|remarks/i.test(h); });

        var thead = d.createElement('thead'), htr = d.createElement('tr');
        heads.forEach(function (h, i) {
            var th = d.createElement('th');
            th.textContent = h;
            if (numCols[i]) th.className = 'tb-num';
            else if (textCols[i]) th.className = 'tb-text';
            htr.appendChild(th);
        });
        thead.appendChild(htr); t.appendChild(thead);

        var tbody = d.createElement('tbody'), tfoot = d.createElement('tfoot');
        var rows = orig.querySelectorAll('tbody > tr, tfoot > tr');
        var serial = 0;
        [].forEach.call(rows, function (tr) {
            if (tr.closest('table') !== orig) return;
            if (getComputedStyle(tr).display === 'none') return;
            var cells = [].slice.call(tr.children);
            if (!cells.length) return;
            var first = cells[0];
            var span0 = parseInt(first.getAttribute('colspan') || '1', 10) || 1;
            // total rows: one wide label cell + value
            if (span0 > 1) {
                var label = clean(first.textContent);
                var pct = /percen|\(%\)|%/i.test(label);
                var rest = cells.slice(1).map(function (td) { var v = cellText(td, true, !pct); return pct && v && v.indexOf('%') < 0 ? v + ' %' : v; });
                if (!label && !rest.join('')) return;
                var ftr = d.createElement('tr'); ftr.className = 'tb-total-row';
                var l = d.createElement('td'); l.colSpan = Math.max(1, heads.length - Math.max(1, rest.length));
                l.className = 'tb-total-label'; l.textContent = label; ftr.appendChild(l);
                (rest.length ? rest : ['']).forEach(function (v) {
                    var c = d.createElement('td'); c.className = 'tb-num tb-total-val'; c.textContent = v; ftr.appendChild(c);
                });
                tfoot.appendChild(ftr);
                return;
            }
            var row = d.createElement('tr'), col = 0, any = false;
            cells.forEach(function (td) {
                var span = parseInt(td.getAttribute('colspan') || '1', 10) || 1;
                var i = col; col += span;
                var v = cellText(td, numCols[i], moneyCols[i]);
                if (i === 0 && /^sl/i.test(heads[0] || '')) v = v || String(serial + 1);
                if (v) any = true;
                var c = d.createElement('td');
                if (span > 1) c.colSpan = span;
                c.textContent = v || '-';
                if (numCols[i]) c.className = 'tb-num';
                else if (textCols[i]) c.className = 'tb-text';
                row.appendChild(c);
            });
            if (!any) return;
            serial++;
            tbody.appendChild(row);
        });
        while (tfoot.firstChild) tbody.appendChild(tfoot.firstChild);
        t.appendChild(tbody);

        var old = orig.__tbClean;
        if (old && old.parentNode) old.parentNode.replaceChild(t, old);
        else orig.parentNode.insertBefore(t, orig);
        orig.__tbClean = t;
        orig.classList.add('tb-orig-hidden');
    }

    function tidyDocTables() {
        var main = d.querySelector('main');
        if (!main) return;
        [].forEach.call(main.querySelectorAll('table'), function (table) {
            if (table.closest('#outprint') || table.classList.contains('tb-clean')) return;
            // data-tb-keep: page keeps its own table (multi-row header / rowspan), only the letterhead is shared
            if (table.hasAttribute('data-tb-keep')) return;
            if (!table.querySelector('thead')) return;
            try { renderCleanTable(table); } catch (e) { }
            if (!table.__tbWatch && w.MutationObserver) {
                // page scripts fill totals later: re-render when the original changes
                var tm = null;
                table.__tbWatch = new MutationObserver(function () {
                    clearTimeout(tm); tm = setTimeout(function () { renderCleanTable(table); }, 50);
                });
                table.__tbWatch.observe(table, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['value'] });
            }
        });
    }

    function moveBarcode() {
        var bc = d.querySelector('main .barcodeImg');
        var pill = d.querySelector('.tb-lh-pill');
        if (!bc || !pill || bc.closest('.tb-lh')) return;
        var right = d.createElement('div');
        right.className = 'tb-lh-right';
        pill.parentNode.insertBefore(right, pill);
        right.appendChild(pill);
        bc.classList.add('tb-lh-barcode');
        right.appendChild(bc);
    }

    // old pages have their own fixed "Signature" line: hide it, the shared signature row is used
    function hideLegacySignature() {
        [].forEach.call(d.querySelectorAll('main section, body > section'), function (sec) {
            if (sec.classList.contains('tb-sign') || sec.querySelector('table')) return;
            if (/^signature$/i.test(clean(sec.textContent))) sec.classList.add('tb-legacy-sign');
        });
    }

    function tidyDocReport() {
        try { hideLegacySignature(); } catch (e) { }
        try { moveBarcode(); } catch (e) { }
        try { tidyDocTables(); } catch (e) { }
    }

    function tidyInfo() {
        var info = d.querySelector('.tb-lh-info');
        if (!info) return;
        var any = false;
        [].forEach.call(info.children, function (c) {
            var txt = clean(c.textContent.replace(/(Period:|Branch:|\bto\b|-{2,})/g, ''));
            c.style.display = txt ? '' : 'none';
            if (txt) any = true;
        });
        info.style.display = any ? '' : 'none';
    }

    function addSignature(target, labels) {
        if (!target || target.querySelector('.tb-sign')) return;
        var s = d.createElement('div');
        s.className = 'tb-sign tb-print-only';
        (labels || ['Prepared By', 'Checked By', 'Authorized Signature']).forEach(function (l) {
            var x = d.createElement('div'); x.textContent = l; s.appendChild(x);
        });
        target.appendChild(s);
    }

    function beforePrint() {
        try { tidyDocTables(); } catch (e) { }
        setPageFooter();
        fillLegacyFooter();
        tidyLetterhead();
        tidyInfo();
    }

    var TboxReport = {
        loadOrg: loadOrg,
        enhance: enhanceLegacy,
        signature: addSignature,
        pageFooter: setPageFooter,
        /* call on any page that should print with the shared footer */
        init: function (opt) {
            opt = opt || {};
            if (opt.bodyClass !== false) d.body.classList.add('tb-report');
            loadOrg(function () { setPageFooter(); });
            setPageFooter();
            w.addEventListener('beforeprint', beforePrint);
            if (w.matchMedia) {
                var mq = w.matchMedia('print');
                if (mq.addListener) mq.addListener(function (e) { if (e.matches) beforePrint(); });
            }
        }
    };

    function autoStart() {
        // standalone report pages are marked by the include (data-tb-report on <script>)
        if (!d.querySelector('script[data-tb-report="auto"]')) return;
        // the print button swaps <body> for <main>; keep our stylesheet in <head>
        var css = d.querySelector('link[href*="report_print/css/tbox_report.css"]');
        if (css && d.head && css.parentNode !== d.head) d.head.appendChild(css);
        TboxReport.init();
        enhanceLegacy();
        tidyDocReport();
        // page scripts (Calculate, barcode) may run after us: tidy once more when the page is fully loaded
        w.addEventListener('load', function () { tidyDocReport(); });
        addSignature(d.querySelector('main') || d.body);
    }

    if (d.readyState === 'loading') d.addEventListener('DOMContentLoaded', autoStart);
    else autoStart();

    /* =====================================================================
       2) jsPDF reports
       ===================================================================== */
    var INK = [31, 41, 55], MUT = [75, 85, 99], SOFT = [107, 114, 128],
        LINE = [201, 209, 219], LINE2 = [227, 232, 238], HEAD = [238, 242, 246],
        ZEBRA = [247, 249, 251], BAR = [242, 245, 248];

    function pages(doc) {
        return doc.internal.getNumberOfPages ? doc.internal.getNumberOfPages() : doc.getNumberOfPages();
    }

    function font(doc, style, size, color) {
        doc.setFont('helvetica', style || 'normal');
        if (size) doc.setFontSize(size);
        if (color) doc.setTextColor(color[0], color[1], color[2]);
    }

    /* "LABEL: value" with the label in small bold caps; returns end x */
    function kv(doc, x, y, label, value, size) {
        size = size || 7.6;
        font(doc, 'bold', size - 0.6, INK);
        var lab = label.toUpperCase() + ':';
        doc.text(lab, x, y);
        var lx = x + doc.getTextWidth(lab) + 1.2;
        font(doc, 'normal', size, MUT);
        doc.text(value, lx, y);
        return lx + doc.getTextWidth(value);
    }

    /*
      TboxPdf.header(doc, info, {
          title: 'Collection Report',
          sub:   'From 01-11-2026 To 24-11-2026',   // second line in the pill (optional)
          bar:   [['Branch', 'Main'], ['Period', '...']] // info bar (optional)
      }) -> y where the table can start
    */
    function pdfHeader(doc, info, o) {
        info = info || ORG || {};
        o = o || {};
        var W = doc.internal.pageSize.getWidth ? doc.internal.pageSize.getWidth() : doc.internal.pageSize.width;
        var M = 10, top = 8, logoS = 18;

        // title pill (right)
        var title = clean(o.title) || 'Report', sub = clean(o.sub);
        font(doc, 'bold', 11.5);
        var tw = doc.getTextWidth(title);
        font(doc, 'bold', 7.8);
        var sw = sub ? doc.getTextWidth(sub) : 0;
        var pw = Math.min(Math.max(tw, sw) + 16, W * 0.42), ph = sub ? 14 : 10;
        var px = W - M - pw, py = top + 2;
        doc.setDrawColor(INK[0], INK[1], INK[2]);
        doc.setLineWidth(0.45);
        doc.roundedRect(px, py, pw, ph, ph / 2, ph / 2, 'S');
        font(doc, 'bold', 11.5, INK);
        doc.text(title, px + pw / 2, py + (sub ? 5.8 : 6.4), { align: 'center' });
        if (sub) {
            font(doc, 'bold', 7.8, MUT);
            doc.text(sub, px + pw / 2, py + 10.6, { align: 'center' });
        }

        // logo (left)
        var lx = M, tx = M + logoS + 4;
        if (LOGO_DATA && LOGO_DATA.data) {
            var r = Math.min(logoS / LOGO_DATA.w, logoS / LOGO_DATA.h);
            var iw = LOGO_DATA.w * r, ih = LOGO_DATA.h * r;
            try { doc.addImage(LOGO_DATA.data, 'PNG', lx + (logoS - iw) / 2, top + (logoS - ih) / 2, iw, ih); } catch (e) { }
        } else {
            doc.setDrawColor(INK[0], INK[1], INK[2]);
            doc.setLineWidth(0.5);
            doc.circle(lx + logoS / 2, top + logoS / 2, logoS / 2 - 0.5, 'S');
            font(doc, 'bold', 12, INK);
            doc.text(initials(info.org_name), lx + logoS / 2, top + logoS / 2 + 1.6, { align: 'center' });
        }

        // company block
        var maxW = px - tx - 4, y = top + 5;
        font(doc, 'bold', 15, INK);
        var nameLines = doc.splitTextToSize(clean(info.org_name) || '', maxW);
        doc.text(nameLines, tx, y);
        y += 5.6 * nameLines.length - 0.6;

        var addr = clean(info.address);
        if (addr) {
            font(doc, 'normal', 7.6);
            var al = doc.splitTextToSize(addr, maxW - 18);
            kv(doc, tx, y, 'Address', al[0]);
            for (var i = 1; i < al.length; i++) { y += 3.6; font(doc, 'normal', 7.6, MUT); doc.text(al[i], tx + 14.5, y); }
            y += 3.9;
        }
        var hot = joinClean([info.phone, info.hotline]);
        var line = [];
        if (hot) line.push(['Hotline', hot]);
        if (clean(info.email)) line.push(['Email', clean(info.email)]);
        if (clean(info.website)) line.push(['Web', clean(info.website)]);
        if (clean(info.fax)) line.push(['Fax', clean(info.fax)]);
        var x = tx;
        line.forEach(function (p) {
            font(doc, 'normal', 7.6);
            var need = doc.getTextWidth(p[0].toUpperCase() + ': ' + p[1]) + 4;
            if (x > tx && x + need > tx + maxW) { x = tx; y += 3.9; }
            x = kv(doc, x, y, p[0], p[1]) + 4;
        });
        if (line.length) y += 1;

        // thick rule
        var ry = Math.max(y + 2, top + logoS + 3, py + ph + 3);
        doc.setDrawColor(INK[0], INK[1], INK[2]);
        doc.setLineWidth(0.9);
        doc.line(M, ry, W - M, ry);
        y = ry + 3;

        // info bar
        var bar = (o.bar || []).filter(function (b) { return b && clean(b[1]); });
        if (bar.length) {
            doc.setFillColor(BAR[0], BAR[1], BAR[2]);
            doc.setDrawColor(LINE2[0], LINE2[1], LINE2[2]);
            doc.setLineWidth(0.25);
            doc.roundedRect(M, y, W - 2 * M, 7.5, 2, 2, 'FD');
            var bx = M + 5;
            bar.forEach(function (b) { bx = kv(doc, bx, y + 4.9, b[0], clean(b[1]), 8) + 9; });
            y += 7.5 + 3;
        }
        return y;
    }

    function pdfFooter(doc, info) {
        info = info || ORG || {};
        var n = pages(doc);
        var W = doc.internal.pageSize.getWidth ? doc.internal.pageSize.getWidth() : doc.internal.pageSize.width;
        var H = doc.internal.pageSize.getHeight ? doc.internal.pageSize.getHeight() : doc.internal.pageSize.height;
        var by = userName(info), when = nowText();
        for (var i = 1; i <= n; i++) {
            doc.setPage(i);
            doc.setDrawColor(LINE[0], LINE[1], LINE[2]);
            doc.setLineWidth(0.25);
            doc.line(10, H - 10, W - 10, H - 10);
            font(doc, 'normal', 7, SOFT);
            doc.text(SOFTWARE_BY, 10, H - 6);
            doc.text((by ? 'Printed By: ' + by + '   |   ' : '') + 'Printed on: ' + when, W / 2, H - 6, { align: 'center' });
            font(doc, 'bold', 7, SOFT);
            doc.text('Page ' + i + ' of ' + n, W - 10, H - 6, { align: 'right' });
        }
    }

    function lastY(doc) {
        if (doc.lastAutoTable && doc.lastAutoTable.finalY) return doc.lastAutoTable.finalY;
        if (doc.autoTable && doc.autoTable.previous && doc.autoTable.previous.finalY) return doc.autoTable.previous.finalY;
        return 40;
    }

    function pdfSignature(doc, labels) {
        labels = labels || ['Prepared By', 'Checked By', 'Authorized Signature'];
        var W = doc.internal.pageSize.getWidth ? doc.internal.pageSize.getWidth() : doc.internal.pageSize.width;
        var H = doc.internal.pageSize.getHeight ? doc.internal.pageSize.getHeight() : doc.internal.pageSize.height;
        doc.setPage(pages(doc));
        var y = lastY(doc) + 24;
        if (y > H - 16) { doc.addPage(); y = 36; }
        var M = 14, lw = 52, gap = (W - 2 * M - lw * labels.length) / Math.max(labels.length - 1, 1);
        doc.setDrawColor(INK[0], INK[1], INK[2]);
        doc.setLineWidth(0.3);
        labels.forEach(function (l, i) {
            var x = M + i * (lw + gap);
            doc.line(x, y, x + lw, y);
            font(doc, 'bold', 8, INK);
            doc.text(l, x + lw / 2, y + 4, { align: 'center' });
        });
    }

    /* doc.autoTable with the shared look; page options (html, body,
       columnStyles, didParseCell ...) are kept */
    function pdfTable(doc, opts) {
        opts = opts || {};
        var o = {};
        for (var k in opts) if (Object.prototype.hasOwnProperty.call(opts, k)) o[k] = opts[k];
        var fs = (opts.styles && opts.styles.fontSize) || 8;
        ['theme', 'headStyles', 'alternateRowStyles', 'bodyStyles', 'tableHeight', 'scale', 'didDrawPage'].forEach(function (k2) { delete o[k2]; });
        o.theme = 'grid';
        o.styles = {
            font: 'helvetica', fontSize: fs, textColor: INK, lineColor: LINE, lineWidth: 0.1,
            cellPadding: (opts.styles && opts.styles.cellPadding !== undefined) ? opts.styles.cellPadding : 1.8,
            valign: 'middle', overflow: 'linebreak'
        };
        if (opts.styles && opts.styles.halign) o.styles.halign = opts.styles.halign;
        o.headStyles = { fillColor: HEAD, textColor: INK, fontStyle: 'bold', halign: 'center', valign: 'middle', lineColor: LINE, lineWidth: 0.15, fontSize: Math.max(fs - 0.5, 6.5) };
        o.bodyStyles = { fillColor: [255, 255, 255] };
        o.alternateRowStyles = { fillColor: ZEBRA };
        o.showHead = 'everyPage';
        o.margin = opts.margin || { top: 12, left: 10, right: 10, bottom: 16 };
        if (opts.didDrawPage && opts.keepDidDrawPage) o.didDrawPage = opts.didDrawPage;
        doc.autoTable(o);
        return lastY(doc);
    }

    function pdfOpen(doc) {
        var url = doc.output('datauristring');
        var win = w.open();
        if (!win) { alert('Please allow pop-ups to view the PDF.'); return; }
        win.document.write('<iframe width="100%" height="100%" frameborder="0" src="' + url + '" marginwidth="0" marginheight="0" style="padding:0;border:0;position:fixed;inset:0;"></iframe>');
        win.document.close();
    }

    /* one-call helper: header, table, signature, footer, open */
    function pdfReport(doc, info, o) {
        info = info || ORG || {};
        var y = pdfHeader(doc, info, o);
        var t = o.table || {};
        t.startY = y;
        pdfTable(doc, t);
        if (o.signature !== false) pdfSignature(doc, o.signatureLabels);
        pdfFooter(doc, info);
        if (o.open !== false) w.TboxPdf.open(doc);
        return doc;
    }

    w.TboxReport = TboxReport;
    w.TboxPdf = {
        loadOrg: loadOrg,
        header: pdfHeader,
        table: pdfTable,
        footer: pdfFooter,
        signature: pdfSignature,
        open: pdfOpen,
        report: pdfReport,
        clean: clean
    };

    // warm up the org info + logo so the first PDF already has the logo
    loadOrg();
})(window, document);
