/*
 * pay_layout.js — Due Collection / Refund: clear layout for one or more pay modes.
 *
 *   [1st Payment] card : Pay Mode, Collection Mode, Pay Amt ... + its CQ / Mobile / Reference / Bank Name
 *   [More Pay Modes]   : the Multi Pay Mode lines (multi_paymode.js)
 *   [Payment Summary]  : every line (mode, account, amount), total, max and what is left
 *   colourful Clear / Save & Print buttons
 *
 * Only moves and styles the existing elements: ids, names and the save logic stay the same.
 * Load after multi_paymode.js and pay_account.js.
 */
(function ($) {
    'use strict';
    if (!$ || window.DuePayLayout) { return; }

    var FORMS = [
        { form: '#due_ref_form', mode: 'pay_mode', amt: 'total_payment_amt', text: 'bank_name', acc: 'pay_account_id', due: 'total_due_amount', p: '', label: 'Collection', maxLabel: 'Due' },
        { form: '#ref_amt_form', mode: 'pay_mode_ref', amt: 'total_payment_amt_ref', text: 'bank_name_ref', acc: 'pay_account_id_ref', due: 'total_due_amount_ref', p: 'ref_', label: 'Refund', maxLabel: 'Refundable' }
    ];

    function num(v) { var n = parseFloat(v); return isNaN(n) ? 0 : n; }
    function fmt(n) { return (Math.round(n * 100) / 100).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
    function esc(s) { return $('<div>').text(s == null ? '' : String(s)).html(); }

    function css() {
        if (document.getElementById('pl-css')) { return; }
        var c =
            '.pl-card{border:1px solid #dbe7e4;border-radius:14px;background:#fff;margin:.4rem 0 .8rem;overflow:hidden;box-shadow:0 1px 2px rgba(15,23,42,.04)}' +
            '.pl-card>.pl-head{display:flex;align-items:center;gap:.6rem;padding:.55rem .9rem;background:linear-gradient(90deg,#f0fdfa,#fff);border-bottom:1px solid #e2efec}' +
            '.pl-no{width:26px;height:26px;border-radius:8px;display:grid;place-items:center;font-size:.78rem;font-weight:800;color:#fff;background:#0f766e}' +
            '.pl-title{font-size:.85rem;font-weight:700;color:#0f172a}' +
            '.pl-badge{margin-left:auto;display:inline-flex;gap:.4rem;align-items:center;font-size:.76rem;font-weight:600;color:#0f766e;background:#ccfbf1;padding:.2rem .65rem;border-radius:999px}' +
            '.pl-card>.pl-body{padding:.3rem .4rem .2rem}' +
            '.pl-card .mpm-box{margin:0!important;border:0!important;border-radius:0!important;background:transparent!important}' +
            '.pl-more>.pl-head .pl-no{background:#7c3aed}.pl-more>.pl-head{background:linear-gradient(90deg,#f5f3ff,#fff)}' +
            '.pl-more .mpm-title{display:none}.pl-more .mpm-head{justify-content:flex-end}' +
            '.pl-more .mpm-add{background:#7c3aed!important;color:#fff!important;border-color:#7c3aed!important;padding:.3rem .9rem!important}' +
            '.pl-more .mpm-table tbody tr{background:#faf9ff}' +
            '.pl-more .mpm-sum{display:none!important}' +
            '.pl-empty{font-size:.78rem;color:#64748b;padding:.2rem .5rem .5rem}' +
            '.pl-sum>.pl-head .pl-no{background:#f59e0b}.pl-sum>.pl-head{background:linear-gradient(90deg,#fffbeb,#fff)}' +
            '.pl-sum table{width:100%;font-size:.8rem;margin:0}' +
            '.pl-sum th{font-size:.68rem;text-transform:uppercase;letter-spacing:.05em;color:#64748b;font-weight:700;padding:.45rem .8rem!important;background:#f8fafc!important;border:0!important;text-align:left}' +
            '.pl-sum td{padding:.45rem .8rem!important;border:0!important;border-top:1px solid #f1f5f9!important;background:#fff!important;text-align:left}' +
            '.pl-sum .r{text-align:right!important;font-variant-numeric:tabular-nums}' +
            '.pl-sum .pl-mode{display:inline-block;padding:.12rem .55rem;border-radius:7px;font-weight:700;font-size:.74rem;color:#fff}' +
            '.pl-m1{background:#16a34a}.pl-m2,.pl-m3,.pl-m4,.pl-m9{background:#2563eb}.pl-m5{background:#e2136e}.pl-m6{background:#f26522}.pl-m7{background:#0a4ea3}.pl-m8{background:#6d28d9}' +
            '.pl-tot{display:flex;flex-wrap:wrap;gap:.6rem;justify-content:flex-end;padding:.6rem .8rem;border-top:1px solid #e2e8f0;background:#f8fafc}' +
            '.pl-chip{font-size:.78rem;padding:.3rem .7rem;border-radius:9px;background:#fff;border:1px solid #e2e8f0;color:#334155}' +
            '.pl-chip b{font-variant-numeric:tabular-nums;margin-left:.25rem}' +
            '.pl-chip.ok{border-color:#86efac;background:#f0fdf4;color:#166534}.pl-chip.bad{border-color:#fca5a5;background:#fef2f2;color:#b91c1c}' +
            '.pl-chip.main{background:#0f766e;border-color:#0f766e;color:#fff}' +
            '.pl-actions{display:flex!important;justify-content:flex-end;gap:.7rem;padding:.2rem 0 .4rem}' +
            '.pl-btn{width:auto!important;min-width:140px;height:44px;margin:0!important;border:0!important;border-radius:12px!important;font-size:.9rem!important;font-weight:700!important;' +
                'display:inline-flex!important;align-items:center;justify-content:center;gap:.45rem;padding:0 1.3rem!important;transition:transform .15s,box-shadow .15s}' +
            '.pl-btn:hover{transform:translateY(-1px)}' +
            '.pl-btn-save{background:linear-gradient(135deg,#0f766e,#14b8a6)!important;color:#fff!important;box-shadow:0 10px 20px -10px rgba(15,118,110,.8)}' +
            '.pl-btn-save:hover{box-shadow:0 14px 24px -10px rgba(15,118,110,.9)}' +
            '.pl-btn-save:disabled{opacity:.7}' +
            '.pl-btn-clear{background:#fff!important;color:#dc2626!important;border:1.5px solid #fca5a5!important}' +
            '.pl-btn-clear:hover{background:#fef2f2!important}';
        $('<style id="pl-css">').text(c).appendTo('head');
    }

    function head(no, title) {
        return $('<div class="pl-head"><span class="pl-no">' + no + '</span><span class="pl-title">' + title + '</span></div>');
    }

    function setup(cfg) {
        var $form = $(cfg.form);
        if (!$form.length || $form.data('pl')) { return; }
        var $mode = $form.find('[name="' + cfg.mode + '"]').first();
        var $amt = $form.find('[name="' + cfg.amt + '"]').first();
        var $text = $form.find('[name="' + cfg.text + '"]').first();
        if (!$mode.length || !$amt.length) { return; }
        $form.data('pl', true);

        var $main = $mode.closest('table.paymode_table');
        var $detail = $text.closest('table.paymode_table');
        var $box = $form.find('.mpm-box').first();

        // 1) first payment card: pay row + its CQ / Mobile / Reference / Bank Name
        var $first = $('<div class="pl-card pl-first"></div>').append(head('1', '1st Payment'));
        var $badge = $('<span class="pl-badge"></span>').appendTo($first.find('.pl-head'));
        var $fbody = $('<div class="pl-body"></div>').appendTo($first);
        $main.before($first);
        $fbody.append($main);
        if ($detail.length && $detail[0] !== $main[0]) { $fbody.append($detail); }

        // 2) more pay modes card
        var $more = null;
        if ($box.length) {
            $more = $('<div class="pl-card pl-more"></div>').append(head('+', 'More Pay Modes (' + cfg.label + ' in more than one mode)'));
            var $mbody = $('<div class="pl-body"></div>').appendTo($more);
            $first.after($more);
            $mbody.append($box);
            $mbody.append('<div class="pl-empty">Only one pay mode? Leave this empty. For bKash + Cash etc. press <b>+ Add Pay Mode</b>.</div>');
        }

        // 3) summary card
        var $sum = $('<div class="pl-card pl-sum"></div>').append(head('&Sigma;', cfg.label + ' Summary'));
        $sum.append('<div class="pl-body" style="padding:0"><table><thead><tr><th style="width:40px">#</th><th>Pay Mode</th><th>Account / Bank</th><th>Mobile / Ref</th><th class="r">Amount</th></tr></thead><tbody></tbody></table>' +
            '<div class="pl-tot"></div></div>');
        ($more || $first).after($sum);

        // 4) buttons
        var $save = $form.find('button[type="submit"]').first();
        var $clear = $form.find('button').filter(function () { return $.trim($(this).text()) === 'Clear'; }).first();
        $save.addClass('pl-btn pl-btn-save').removeClass('btn-success btn-xs col-sm-4');
        $clear.addClass('pl-btn pl-btn-clear').removeClass('btn-danger btn-xs col-sm-4 text-white');
        if ($save.length && !$save.find('i').length) { $save.prepend('<i class="bx bx-printer"></i>'); }
        if ($clear.length && !$clear.find('i').length) { $clear.prepend('<i class="bx bx-reset"></i>'); }
        $save.closest('td').addClass('pl-actions');

        function modeName($sel) { return $.trim($sel.find('option:selected').text()) || 'Cash'; }
        function accText($accSel, $txt) {
            if ($accSel.length && $accSel.data('on')) { return $accSel.val() ? $.trim($accSel.find('option:selected').text()) : '<span style="color:#dc2626">select account</span>'; }
            return $txt.length ? esc($txt.val()) : '';
        }
        function maxAmt() {
            var m = $amt.attr('max');
            if (m !== undefined && m !== '' && !isNaN(parseFloat(m))) { return Math.abs(num(m)); }
            return Math.abs(num($form.find('[name="' + cfg.due + '"]').val()));
        }

        function refresh() {
            var lines = [];
            var m1 = String($mode.val());
            lines.push({
                mode: m1, name: modeName($mode), amt: num($amt.val()),
                acc: m1 === '1' ? '' : accText($form.find('select[name="' + cfg.acc + '"]'), $text),
                ref: m1 === '1' ? '' : esc([$form.find('[name="pay_mob_number' + (cfg.p ? '_ref' : '') + '"]').val(), $form.find('[name="pay_reference' + (cfg.p ? '_ref' : '') + '"]').val()].filter(Boolean).join(' / '))
            });
            if ($box.length) {
                $box.find('tbody tr').each(function () {
                    var $tr = $(this), $m = $tr.find('.mpm-mode'), mv = String($m.val());
                    lines.push({
                        mode: mv, name: modeName($m), amt: num($tr.find('.mpm-amt').val()),
                        acc: mv === '1' ? '' : accText($tr.find('select.mpm-acc'), $tr.find('input[name="' + cfg.p + 'extra_bank_name[]"]')),
                        ref: mv === '1' ? '' : esc([$tr.find('input[name="' + cfg.p + 'extra_pay_mob_number[]"]').val(), $tr.find('input[name="' + cfg.p + 'extra_pay_reference[]"]').val()].filter(Boolean).join(' / '))
                    });
                });
                $more.find('.pl-empty').toggle($box.find('tbody tr').length === 0);
            }
            var tot = 0, html = '';
            $.each(lines, function (i, l) {
                tot += l.amt;
                html += '<tr><td>' + (i + 1) + '</td><td><span class="pl-mode pl-m' + esc(l.mode) + '">' + esc(l.name) + '</span></td>' +
                    '<td>' + (l.acc || '<span style="color:#94a3b8">-</span>') + '</td><td>' + (l.ref || '<span style="color:#94a3b8">-</span>') + '</td>' +
                    '<td class="r"><b>' + fmt(l.amt) + '</b></td></tr>';
            });
            $sum.find('tbody').html(html);
            var mx = maxAmt(), left = mx - tot, over = mx > 0 && tot > mx + 0.001;
            $sum.find('.pl-tot').html(
                '<span class="pl-chip">Pay modes<b>' + lines.length + '</b></span>' +
                '<span class="pl-chip">' + cfg.maxLabel + '<b>' + fmt(mx) + '</b></span>' +
                '<span class="pl-chip ' + (over ? 'bad' : (Math.abs(left) < 0.005 && mx > 0 ? 'ok' : '')) + '">' + (over ? 'Over by' : 'Left') + '<b>' + fmt(Math.abs(left)) + '</b></span>' +
                '<span class="pl-chip main">Total ' + cfg.label + '<b>' + fmt(tot) + '</b></span>');
            $badge.html(esc(modeName($mode)) + ' &middot; ' + fmt(num($amt.val())));
        }

        $form.on('input change', 'input, select', function () { setTimeout(refresh, 0); });
        $form.on('click', '.mpm-add, .mpm-del, .calcBtn', function () { setTimeout(refresh, 30); });
        setInterval(refresh, 1000);   // values filled by the invoice search / Calc without events
        refresh();
    }

    $(function () {
        css();
        // after multi_paymode.js / pay_account.js have built their parts
        setTimeout(function () { $.each(FORMS, function (i, cfg) { setup(cfg); }); }, 0);
    });
    window.DuePayLayout = true;
})(window.jQuery);
