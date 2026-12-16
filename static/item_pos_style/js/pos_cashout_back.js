/* Refund screen: give the bKash / Nagad / Upay / uCash cash out charge back to the customer.
 * After an invoice is searched, /pos_cashout_info/ tells how much charge the bill took and how much is still
 * returnable; the amount typed here is sent as cashout_back with the refund (saved on the refund payment row).
 */
(function ($) {
    'use strict';
    if (!$ || window.PosCashoutBack) { return; }
    window.PosCashoutBack = true;

    function num(v) { v = parseFloat(v); return isNaN(v) ? 0 : v; }
    var available = 0;

    function css() {
        var st = document.createElement('style');
        st.textContent = [
            '#pos-co-back{display:none;align-items:center;flex-wrap:wrap;gap:8px;margin:8px 15px;padding:8px 12px;border:1px solid #fed7aa;border-radius:10px;background:#fff7ed;font-size:13px;color:#9a3412;font-weight:600;}',
            '#pos-co-back input{width:110px;height:32px;text-align:center;}',
            '#pos-co-back .co-note{font-weight:500;color:#7c2d12;}',
            '#pos-co-back .co-total{margin-left:auto;font-weight:700;}'
        ].join('\n');
        document.head.appendChild(st);
    }

    function sync() {
        var $in = $('#pos_cashout_back');
        var v = num($in.val());
        if (v < 0) { v = 0; $in.val(0); }
        if (v > available) { v = available; $in.val(available); }
        // only the charge can be given back even when the bill has nothing to refund
        $('#total_payment_amt_ref').attr('min', v > 0 ? 0 : 1);
        var total = num($('#total_payment_amt_ref').val()) + v;
        $('#pos-co-back .co-total').text('Customer ke mot ferot: ' + total.toFixed(0) + ' Tk');
    }

    function load() {
        var invNo = String($('#refAmt_searchID').val() || '').trim();
        var $box = $('#pos-co-back');
        available = 0;
        $('#pos_cashout_back').val(0);
        $box.hide();
        if (!invNo) { return; }
        $.getJSON('/pos_cashout_info/', { inv_no: invNo }).done(function (r) {
            if (!r || !r.success || !(r.available > 0)) { sync(); return; }
            available = num(r.available);
            $box.find('.co-note').text('(Bill e nea hoyechilo ' + num(r.taken).toFixed(0) + ' Tk, age ferot ' + num(r.back).toFixed(0) +
                ' Tk, ekhon ferot deya jabe max ' + available.toFixed(0) + ' Tk)');
            $('#pos_cashout_back').attr('max', available);
            $box.css('display', 'flex');
            sync();
        });
    }

    $(function () {
        var $form = $('#ref_amt_form');
        if (!$form.length || $('#pos-co-back').length) { return; }
        css();
        var $box = $('<div id="pos-co-back"><span>Cash Out Charge ferot (bKash/Nagad):</span>' +
            '<input type="number" step="1" min="0" class="form-control pos_inputbox" id="pos_cashout_back" name="cashout_back" value="0">' +
            '<span>Tk</span><span class="co-note"></span><span class="co-total"></span></div>');
        var $anchor = $('#pay_mode_ref').closest('table');
        if ($anchor.length) { $anchor.after($box); } else { $form.append($box); }
        $box.on('input change', '#pos_cashout_back', sync);
        $(document).on('input change', '#total_payment_amt_ref', sync);
        $(document).ajaxSuccess(function (e, xhr, settings) {
            if (settings && settings.url && settings.url.indexOf('/refund_amount_details_view/') !== -1) { load(); }
        });
    });
})(window.jQuery);
