/*
 * pay_account.js — Due Collection / Refund: "Bank Name" becomes an account dropdown by Pay Mode.
 *
 *   Cheque / Debit Card / Credit Card / Bank Deposit (2, 3, 4, 9) -> bank accounts of Banks Setup
 *   Bkash / Nagad / Upay / UCash (5, 6, 7, 8)                      -> mobile banking accounts of that provider
 *
 * First pay row:  Due Collection posts pay_account_id, Refund posts pay_account_id_ref.
 * Multi pay mode lines (multi_paymode.js): every line posts extra_pay_account[] / ref_extra_pay_account[]
 * (empty when the line has no account), so the server can match it to the line.
 * When a pay mode has no account set up, the old free-text Bank Name box stays.
 */
(function ($) {
    'use strict';
    if (!$ || window.DuePayAccount) { return; }

    var URL = '/get_pay_accounts/';
    var BANK = ['2', '3', '4', '9'];
    var MOBILE = ['5', '6', '7', '8'];
    var cache = {};

    var FORMS = [
        { form: '#due_ref_form', mode: '#pay_mode', text: '#bank_name', sel: 'pay_account_id', org: '#id_org_id_due', branch: '#id_branch_id_due', p: '', amt: 'total_payment_amt' },
        { form: '#ref_amt_form', mode: '#pay_mode_ref', text: '#bank_name_ref', sel: 'pay_account_id_ref', org: '#id_org_id', branch: '#id_branch_id', p: 'ref_', amt: 'total_payment_amt_ref' }
    ];

    function kindOf(mode) {
        mode = String(mode || '').trim();
        if (BANK.indexOf(mode) >= 0) { return 'bank'; }
        if (MOBILE.indexOf(mode) >= 0) { return 'mobile'; }
        return 'cash';
    }

    function fetch(org, branch, mode, done) {
        var key = org + '|' + branch + '|' + mode;
        if (cache[key]) { done(cache[key]); return; }
        $.getJSON(URL, { org_id: org, branch_id: branch, pay_mode: mode }).done(function (d) {
            cache[key] = (d && d.accounts) || [];
            done(cache[key]);
        }).fail(function () { done([]); });
    }

    function syncText($sel, $txt) {
        if (!$sel.data('on')) { return; }
        $txt.val($sel.val() ? $.trim($sel.find('option:selected').text()) : '');
    }

    /* fill one select ($sel) next to its text box ($txt) for this pay mode */
    function fill($sel, $txt, mode, org, branch) {
        var kind = kindOf(mode);
        var keep = $sel.val();
        function off() {
            $sel.empty().append('<option value=""></option>').val('').hide().data('on', false);
            $txt.show();
        }
        if (kind === 'cash') { off(); return; }
        if (!org || String(org) === '0') { org = ''; }   // server uses the user's own org until the invoice is searched
        fetch(org, branch || '', mode, function (list) {
            if (!list.length) { off(); return; }
            $sel.empty().append($('<option value="">').text(kind === 'bank' ? 'Select Bank Account' : 'Select Mobile Banking Account'));
            $.each(list, function (i, a) { $sel.append($('<option>').val(a.id).text(a.label)); });
            if (keep && $sel.find('option[value="' + keep + '"]').length) { $sel.val(keep); }
            else if (list.length === 1) { $sel.val(String(list[0].id)); }
            $txt.hide();
            $sel.show().data('on', true);
            syncText($sel, $txt);
        });
    }

    function newSelect(name, extraCls) {
        return $('<select class="form-select pos_inputbox ' + (extraCls || '') + '" style="display:none;"></select>').attr('name', name)
            .append('<option value=""></option>');
    }

    function setup(cfg) {
        var $form = $(cfg.form);
        if (!$form.length || $form.data('payacc')) { return; }
        $form.data('payacc', true);
        var $txt = $form.find(cfg.text).first();
        if (!$txt.length) { return; }
        var $sel = newSelect(cfg.sel).attr('id', cfg.sel);
        $txt.after($sel);

        function org() { return $form.find(cfg.org).val() || $(cfg.org).val(); }
        function branch() { return $form.find(cfg.branch).val() || $(cfg.branch).val(); }

        function loadMain() { fill($sel, $txt, $form.find(cfg.mode).val(), org(), branch()); }

        function prepRow($tr) {
            if ($tr.data('payacc')) { return; }
            var $btxt = $tr.find('input[name="' + cfg.p + 'extra_bank_name[]"]');
            if (!$btxt.length) { return; }
            $tr.data('payacc', true);
            var $rsel = newSelect(cfg.p + 'extra_pay_account[]', 'mpm-acc');
            $btxt.after($rsel);
            loadRow($tr);
        }
        function loadRow($tr) {
            var $btxt = $tr.find('input[name="' + cfg.p + 'extra_bank_name[]"]');
            var $rsel = $tr.find('select.mpm-acc');
            if ($btxt.length && $rsel.length) { fill($rsel, $btxt, $tr.find('.mpm-mode').val(), org(), branch()); }
        }
        function loadAll() {
            loadMain();
            $form.find('tr').each(function () { if ($(this).data('payacc')) { loadRow($(this)); } });
        }

        $form.on('change', cfg.mode, loadMain);
        $sel.on('change', function () { syncText($sel, $txt); });
        $form.on('change', '.mpm-mode', function () { loadRow($(this).closest('tr')); });
        $form.on('change', 'select.mpm-acc', function () {
            var $tr = $(this).closest('tr');
            syncText($(this), $tr.find('input[name="' + cfg.p + 'extra_bank_name[]"]'));
        });
        $form.on('reset', function () { setTimeout(loadAll, 0); });

        // multi pay mode lines are added by multi_paymode.js: give each one its account select
        new MutationObserver(function () {
            $form.find('input[name="' + cfg.p + 'extra_bank_name[]"]').each(function () { prepRow($(this).closest('tr')); });
        }).observe($form[0], { childList: true, subtree: true });

        // org / branch are filled after the invoice search (ajax): refresh the lists then
        $(document).ajaxComplete(function (e, xhr, opt) {
            if (opt && opt.url && opt.url.indexOf(URL) === 0) { return; }
            setTimeout(loadAll, 50);
        });

        // org / branch hidden boxes are filled by the search without a change event: watch them
        var lastOB = org() + '|' + branch();
        setInterval(function () {
            var ob = org() + '|' + branch();
            if (ob !== lastOB) { lastOB = ob; loadAll(); }
        }, 800);

        // pick an account before saving when the pay mode has accounts
        $form[0].addEventListener('submit', function (e) {
            var missing = null;
            $form.find('select[name="' + cfg.sel + '"], select.mpm-acc').each(function () {
                if ($(this).data('on') && !$(this).val()) { missing = $(this); return false; }
            });
            if (!missing) { return; }
            var $row = missing.closest('tr');
            var amtOk = missing.hasClass('mpm-acc') ? parseFloat($row.find('.mpm-amt').val()) > 0
                : parseFloat($form.find('[name="' + cfg.amt + '"]').val()) > 0;
            if (!amtOk) { return; }
            e.preventDefault();
            e.stopImmediatePropagation();
            if (window.toastr) { toastr.warning('Bank Name e Bank / Mobile Banking Account select korun.'); }
            missing.focus();
        }, true);

        loadAll();
    }

    $(function () { $.each(FORMS, function (i, cfg) { setup(cfg); }); });
    window.DuePayAccount = { reload: function () { cache = {}; } };
})(window.jQuery);
