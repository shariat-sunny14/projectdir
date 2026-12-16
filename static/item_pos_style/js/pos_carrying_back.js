/* Refund screen: give the buyer's carrying cost back to the customer (typed by hand).
 * After an invoice is searched, /refund_amount_details_view/ also sends carrying_charged / carrying_back / carrying_available.
 * The amount typed here is sent as carrying_back with the refund. The server takes it off the bill (a minus buyer carrying
 * row) and it is paid back together with the refund amount, so "Pay Amt" may go up to (refundable + carrying ferot).
 */
(function ($) {
    'use strict';
    if (!$ || window.PosCarryingBack) { return; }
    window.PosCarryingBack = true;

    function num(v) { v = parseFloat(v); return isNaN(v) ? 0 : v; }
    var available = 0;

    function css() {
        var st = document.createElement('style');
        st.textContent = [
            '#pos-cc-back{display:none;align-items:center;flex-wrap:wrap;gap:8px;margin:8px 15px;padding:8px 12px;border:1px solid #bfdbfe;border-radius:10px;background:#eff6ff;font-size:13px;color:#1e3a8a;font-weight:600;}',
            '#pos-cc-back input{width:110px;height:32px;text-align:center;}',
            '#pos-cc-back .cc-note{font-weight:500;color:#1e40af;}',
            '#pos-cc-back .cc-total{margin-left:auto;font-weight:700;}'
        ].join('\n');
        document.head.appendChild(st);
    }

    // refundable for the bill after the carrying cost typed here comes off it
    function refundable() {
        var due = num($('[name="total_due_amount_ref"]').val());
        return Math.max(-(due - num($('#pos_carrying_back').val())), 0);
    }

    function setMax() {
        if (!(available > 0)) { return; }
        $('#total_payment_amt_ref').attr('max', refundable());
    }

    function sync(fill) {
        var $in = $('#pos_carrying_back');
        var v = num($in.val());
        if (v < 0) { v = 0; $in.val(0); }
        if (v > available) { v = available; $in.val(available); }
        var max = refundable();
        if (fill) {
            // carrying amount changed: put the full refundable into Pay Amt (cashier can still lower it)
            $('#total_payment_amt_ref').val(max).trigger('input');
            if ($('#pay_Collection_mode_ref').length && v > 0) { $('#pay_Collection_mode_ref').val('3').trigger('change'); }
        }
        setMax();
        $('#pos-cc-back .cc-total').text(v > 0 ? ('Refund hobe max: ' + max.toFixed(0) + ' Tk (carrying ' + v.toFixed(0) + ' Tk soho)') : '');
    }

    function load(resp) {
        var $box = $('#pos-cc-back');
        available = 0;
        $('#pos_carrying_back').val(0);
        $box.hide();
        var p = resp && resp.payments_amt && resp.payments_amt[0];
        if (!p || !(num(p.carrying_available) > 0)) { return; }
        available = num(p.carrying_available);
        $box.find('.cc-note').text('(Bill e buyer carrying ' + num(p.carrying_charged).toFixed(0) + ' Tk, age ferot ' +
            num(p.carrying_back).toFixed(0) + ' Tk, ekhon ferot deya jabe max ' + available.toFixed(0) + ' Tk)');
        $('#pos_carrying_back').attr('max', available);
        $box.css('display', 'flex');
        sync(false);
    }

    $(function () {
        var $form = $('#ref_amt_form');
        if (!$form.length || $('#pos-cc-back').length) { return; }
        css();
        var $box = $('<div id="pos-cc-back"><span>Carrying Cost Buyer ferot:</span>' +
            '<input type="number" step="1" min="0" class="form-control pos_inputbox" id="pos_carrying_back" name="carrying_back" value="0">' +
            '<span>Tk</span><span class="cc-note"></span><span class="cc-total"></span></div>');
        var $anchor = $('#pay_mode_ref').closest('table');
        if ($anchor.length) { $anchor.after($box); } else { $form.append($box); }
        $box.on('input change', '#pos_carrying_back', function () { sync(true); });
        // the page resets Pay Amt's max to |due| on every input: put the carrying part back on top (runs after it)
        $(document).on('input change focus', '#total_payment_amt_ref', setMax);
        // the calc button fills Pay Amt with |due|: add the carrying part when some is being given back
        $(document).on('click', 'button[onclick^="payRefcalcFun"]', function () {
            if (num($('#pos_carrying_back').val()) > 0) { $('#total_payment_amt_ref').val(refundable()).trigger('input'); }
        });
        $(document).ajaxSuccess(function (e, xhr, settings) {
            if (settings && settings.url && settings.url.indexOf('/refund_amount_details_view/') !== -1) {
                load(xhr.responseJSON || (function () { try { return JSON.parse(xhr.responseText); } catch (er) { return null; } })());
            }
        });
    });
})(window.jQuery);
