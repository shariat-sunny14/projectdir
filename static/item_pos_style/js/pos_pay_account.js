/*
 * pos_pay_account.js — Billing "Bank Name" becomes an account dropdown by Pay Mode.
 *
 *   Cheque / Debit Card / Credit Card / Bank Deposit (2, 3, 4, 9) -> bank accounts of Banks Setup
 *   Bkash / Nagad / Upay / UCash (5, 6, 7, 8)                      -> mobile banking accounts of that provider
 *
 * A <select id="pay_account_id" name="pay_account_id"> is put next to the old #bank_name box. When the pay mode
 * has accounts set up, the select is shown and #bank_name is filled with the picked account's name (so receipts and
 * old reports keep showing the bank name). When nothing is set up for that pay mode, the old free-text box stays.
 * Multi payment rows (board / sanitary) carry the account id in multi_pay_account[].
 */
(function ($) {
    'use strict';
    if (!$ || window.PosPayAccount) { return; }

    var URL = '/get_pay_accounts/';
    var BANK = ['2', '3', '4', '9'];
    var MOBILE = ['5', '6', '7', '8'];
    var cache = {};
    var lastKind = 'cash';

    function kindOf(mode) {
        mode = String(mode || '').trim();
        if (BANK.indexOf(mode) >= 0) { return 'bank'; }
        if (MOBILE.indexOf(mode) >= 0) { return 'mobile'; }
        return 'cash';
    }

    function ensureSelect() {
        var $sel = $('#pay_account_id');
        if ($sel.length) { return $sel; }
        var $txt = $('#bank_name');
        if (!$txt.length) { return $(); }
        $sel = $('<select id="pay_account_id" name="pay_account_id" class="form-select pos_inputbox" style="display:none;"></select>');
        $txt.after($sel);
        return $sel;
    }

    function syncName() {
        var $sel = $('#pay_account_id');
        if (!$sel.length || !$sel.data('on')) { return; }
        $('#bank_name').val($sel.val() ? $.trim($sel.find('option:selected').text()) : '');
    }

    function render(kind, list) {
        var $sel = ensureSelect();
        if (!$sel.length) { return; }
        var $txt = $('#bank_name');
        lastKind = kind;
        $sel.empty();
        if (kind === 'cash' || !list || !list.length) {
            // nothing set up for this pay mode: keep the old free-text Bank Name
            $sel.hide().val('').data('on', false);
            $txt.show();
            return;
        }
        $sel.append($('<option value="">').text(kind === 'bank' ? 'Select Bank Account' : 'Select Mobile Banking Account'));
        $.each(list, function (i, a) {
            $sel.append($('<option>').val(a.id).text(a.label));
        });
        if (list.length === 1) { $sel.val(String(list[0].id)); }
        $txt.hide();
        $sel.show().data('on', true);
        syncName();
    }

    function load() {
        var mode = $('#pay_mode').val();
        var kind = kindOf(mode);
        var org = $('#id_org').val();
        var branch = $('#id_branchs').val() || '';
        if (kind === 'cash' || !org) { render('cash', []); return; }
        var key = org + '|' + branch + '|' + mode;
        if (cache[key]) { render(kind, cache[key]); return; }
        $.getJSON(URL, { org_id: org, branch_id: branch, pay_mode: mode }).done(function (d) {
            cache[key] = (d && d.accounts) || [];
            if ($('#pay_mode').val() === mode) { render(kind, cache[key]); }
        }).fail(function () {
            render('cash', []);
        });
    }

    // + (add payment row): an account must be picked when the pay mode has accounts set up
    document.addEventListener('click', function (e) {
        var btn = e.target && e.target.closest ? e.target.closest('#addMultiPay') : null;
        if (!btn) { return; }
        var $sel = $('#pay_account_id');
        if ($sel.length && $sel.data('on') && !$sel.val()) {
            e.preventDefault();
            e.stopPropagation();
            if (window.toastr) { toastr.warning(lastKind === 'bank' ? 'Bank Name e Bank Account select korun.' : 'Bank Name e Mobile Banking Account select korun.'); }
            $sel.focus();
        }
    }, true);

    $(document).on('change', '#pay_mode, #id_org, #id_branchs', load);
    $(document).on('change', '#pay_account_id', syncName);
    // form reset (after save / Clear): pay mode goes back to Cash
    $(document).on('reset', 'form', function () { setTimeout(load, 0); });
    $(function () { load(); });

    window.PosPayAccount = { reload: function () { cache = {}; load(); } };
})(window.jQuery);
