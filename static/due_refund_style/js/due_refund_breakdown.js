/* Due / Refund page (due_refund_cancel_services): bill hisab at a glance + which way the money goes.
 *
 * After an invoice is searched on the "Due Collection" or "Refund" tab, a card shows:
 *     Sales bill - Return - Cancel = Net bill (Bill - Return)
 *     + VAT - Discount + Carrying cost (buyer) = NET PAYABLE
 *     Paid (collection + due collection + adjust) - already refunded = NET PAID
 *     => (Bill - Return) > Paid : DUE  -> Due Collection
 *        (Bill - Return) < Paid : REFUND -> Refund
 *        equal                  : clear
 * and, when the invoice is on the wrong tab, a button that opens the right tab with the same invoice.
 *
 * VISUAL ONLY: reads the JSON the page already gets (due_refund_details_view / refund_amount_details_view);
 * the Due / Refund amounts are the server's own (same numbers the save checks use). Nothing is posted.
 */
(function ($) {
    'use strict';
    if (!$ || window.DueRefundBreakdown) { return; }

    var TABS = {
        due: { pane: '#due_refund_collection', link: '#due_refund_col-tab', input: '#dueRef_searchID', btn: '#dueRef_searchBtn',
               status: '.due_ref_invoice_statusDtl', dueInput: 'input[name="total_due_amount"]' },
        refund: { pane: '#refund_amounts', link: '#refund_amounts-tab', input: '#refAmt_searchID', btn: '#refAmt_searchBtn',
                  status: '.ref_amt_invoice_statusDtl', dueInput: 'input[name="total_due_amount_ref"]' }
    };

    function num(v) { v = parseFloat(v); return isNaN(v) ? 0 : v; }
    function tk(v) {
        v = Math.round(num(v));
        return (v < 0 ? '-' : '') + Math.abs(v).toLocaleString('en-US');
    }

    function css() {
        if (document.getElementById('dr-bd-css')) { return; }
        var st = document.createElement('style');
        st.id = 'dr-bd-css';
        st.textContent = [
            '.dr-bd{margin:14px 0 4px;padding:12px 14px;border-radius:12px;background:#fff;border:1px solid #d9e4e0;box-shadow:0 1px 2px rgba(16,24,40,.05);font-variant-numeric:tabular-nums;}',
            '.dr-bd h3{margin:0 0 10px;font-size:12px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:#0f766e;}',
            '.dr-bd-grid{display:flex;gap:12px;align-items:stretch;flex-wrap:wrap;}',
            '.dr-bd-col{flex:1 1 230px;min-width:230px;border:1px solid #eef2f1;border-radius:10px;padding:6px 4px;background:#fbfdfc;}',
            '.dr-bd-col .cap{font-size:10.5px;font-weight:800;letter-spacing:.06em;text-transform:uppercase;color:#667085;padding:2px 10px 4px;}',
            '.dr-bd-line{display:flex;justify-content:space-between;padding:3px 10px;font-size:13px;color:#344054;}',
            '.dr-bd-line .k{font-weight:600;}',
            '.dr-bd-line .k small{font-weight:500;color:#667085;margin-left:4px;font-size:11px;}',
            '.dr-bd-line .v{font-weight:700;}',
            '.dr-bd-line.muted{color:#98a2b3;}',
            '.dr-bd-line.ret{color:#b42318;}',
            '.dr-bd-line.tot{margin-top:4px;padding-top:6px;border-top:1px dashed #cfd8d5;font-size:14px;color:#0f5132;}',
            '.dr-bd-res{flex:1 1 260px;min-width:260px;border-radius:10px;border:1px solid;padding:10px 14px;display:flex;flex-direction:column;justify-content:center;gap:4px;}',
            '.dr-bd-res .lbl{font-size:12.5px;font-weight:800;letter-spacing:.05em;text-transform:uppercase;}',
            '.dr-bd-res .amt{font-size:26px;font-weight:800;line-height:1.1;}',
            '.dr-bd-res .why{font-size:12px;font-weight:600;opacity:.9;}',
            '.dr-bd-res button{align-self:flex-start;margin-top:4px;border:0;border-radius:8px;padding:6px 12px;font-size:12.5px;font-weight:700;color:#fff;cursor:pointer;}',
            '.dr-bd-res.due{background:#fef3f2;border-color:#fda29b;color:#b42318;}',
            '.dr-bd-res.due button{background:#d92d20;}',
            '.dr-bd-res.refund{background:#fff6ed;border-color:#f9b27c;color:#b93815;}',
            '.dr-bd-res.refund button{background:#e04f16;}',
            '.dr-bd-res.clear{background:#ecfdf3;border-color:#75e0a7;color:#05603a;}'
        ].join('\n');
        document.head.appendChild(st);
    }

    function line(cls, key, hint, val) {
        return '<div class="dr-bd-line ' + cls + '"><span class="k">' + key + (hint ? '<small>' + hint + '</small>' : '') +
            '</span><span class="v">' + val + '</span></div>';
    }

    function box(tab) {
        var $pane = $(TABS[tab].pane);
        var $b = $pane.find('.dr-bd');
        if (!$b.length) {
            $b = $('<div class="dr-bd"></div>');
            // right above the "Bill Summary Status" cards
            var $anchor = $pane.find('.status_head').first().closest('section');
            if ($anchor.length) { $anchor.before($b); } else { $pane.prepend($b); }
        }
        return $b;
    }

    function openTab(tab, invNo) {
        var t = TABS[tab];
        var $link = $(t.link);
        try { if ($link.tab) { $link.tab('show'); } } catch (e) { /* no bootstrap tab plugin */ }
        $('#myTab .nav-link').removeClass('active');
        $link.addClass('active');
        $('#myTabContent > .tab-pane').removeClass('active show');
        $(t.pane).addClass('active show');
        try { localStorage.setItem('activeTab', t.pane); } catch (e) { /* ignore */ }
        if (invNo) {
            $(t.input).val(invNo);
            $(t.btn).trigger('click');
        }
        window.scrollTo({ top: 0, behavior: 'smooth' });
    }

    function render(tab, data) {
        if (!data || !data.payments_amt || !data.payments_amt.length) { return; }
        css();
        var pay = data.payments_amt[0];
        var invNo = (data.invoice_items && data.invoice_items[0]) ? (data.invoice_items[0].inv_no || data.invoice_items[0].inv_id) : '';

        var sales = 0, ret = 0, cancel = 0, vat = 0, disc = 0, carrying = 0;
        $.each(data.invoicedtl_data || [], function (_, it) {
            var tb = num(it.total_bill);
            if (it.is_return) { ret += -tb; } else { sales += tb; }
            cancel += num(it.cancel_bill);
            vat += num(it.vat_tax) - num(it.cancel_vat);
            disc += num(it.total_dis) - num(it.cancel_gross_dis);
            carrying = num(it.total_buyer_carrying);
        });

        var netBill = sales - ret - cancel;
        var payable = num(pay.grand_net_bill);
        var collected = num(pay.collection_amt_sum) + num(pay.due_collection_amt_sum) + num(pay.adjust_collection_amt);
        var refunded = num(pay.refund_amt_sum);
        var netPaid = num(pay.grand_net_coll);
        var due = Math.round(num(pay.net_due_amt));

        var c1 = '<div class="dr-bd-col"><div class="cap">Bill</div>' +
            line('', 'Sales Bill', 'bikri', tk(sales)) +
            line(ret > 0 ? 'ret' : 'muted', 'Return (−)', 'ferot item', ret > 0 ? '-' + tk(ret) : '0') +
            line(cancel > 0 ? 'ret' : 'muted', 'Cancel (−)', '', cancel > 0 ? '-' + tk(cancel) : '0') +
            line('tot', 'Net Bill', cancel > 0 ? 'Bill − Return − Cancel' : 'Bill − Return', tk(netBill)) + '</div>';
        var c2 = '<div class="dr-bd-col"><div class="cap">Payable</div>' +
            line('', 'Net Bill', '', tk(netBill)) +
            line(vat ? '' : 'muted', 'VAT (+)', '', tk(vat)) +
            line(disc ? '' : 'muted', 'Discount (−)', '', disc ? '-' + tk(disc) : '0') +
            line(carrying ? '' : 'muted', 'Carrying Cost (+)', 'buyer', tk(carrying)) +
            line('tot', 'Net Payable', '', tk(payable)) + '</div>';
        var c3 = '<div class="dr-bd-col"><div class="cap">Payment</div>' +
            line('', 'Collection', 'bill er somoy', tk(pay.collection_amt_sum)) +
            line(num(pay.due_collection_amt_sum) ? '' : 'muted', 'Due Collection (+)', '', tk(pay.due_collection_amt_sum)) +
            line(num(pay.adjust_collection_amt) ? '' : 'muted', 'Adjust (+)', '', tk(pay.adjust_collection_amt)) +
            line(refunded ? 'ret' : 'muted', 'Refunded (−)', 'ag e ferot', refunded ? '-' + tk(refunded) : '0') +
            line('tot', 'Net Paid', '', tk(netPaid)) + '</div>';

        var res, other = null;
        if (due > 0) {
            res = '<div class="dr-bd-res due"><span class="lbl">Due Collection korte hobe</span><span class="amt">৳ ' + tk(due) + '</span>' +
                '<span class="why">(Bill − Return) payment er cheye beshi: ' + tk(payable) + ' − ' + tk(netPaid) + ' = ' + tk(due) + ' Tk customer er kache baki.</span>';
            if (tab !== 'due') { other = 'due'; res += '<button type="button" class="dr-bd-go">Due Collection tab e jan →</button>'; }
            res += '</div>';
        } else if (due < 0) {
            res = '<div class="dr-bd-res refund"><span class="lbl">Refund korte hobe</span><span class="amt">৳ ' + tk(-due) + '</span>' +
                '<span class="why">Payment (Bill − Return) er cheye beshi: ' + tk(netPaid) + ' − ' + tk(payable) + ' = ' + tk(-due) + ' Tk customer ke ferot.</span>';
            if (tab !== 'refund') { other = 'refund'; res += '<button type="button" class="dr-bd-go">Refund tab e jan →</button>'; }
            res += '</div>';
        } else {
            res = '<div class="dr-bd-res clear"><span class="lbl">Hisab clear</span><span class="amt">৳ 0</span>' +
                '<span class="why">Payable = Paid. Kono due ba refund nei.</span></div>';
        }

        var $b = box(tab);
        $b.html('<h3>Bill Hisab — Invoice ' + $('<i>').text(String(invNo)).html() + '</h3><div class="dr-bd-grid">' + c1 + c2 + c3 + res + '</div>');
        if (other) { $b.find('.dr-bd-go').on('click', function () { openTab(other, invNo); }); }

        // the page adds the status class on every search without removing the old one: keep only the current one
        var $st = $(TABS[tab].status);
        $st.removeClass('no-due needs-refund has-due').addClass(due === 0 ? 'no-due' : (due < 0 ? 'needs-refund' : 'has-due'));
    }

    window.DueRefundBreakdown = { render: render, openTab: openTab };

    $(document).ajaxSuccess(function (e, xhr, settings) {
        var url = (settings && settings.url) || '';
        var tab = url.indexOf('/due_refund_details_view/') !== -1 ? 'due'
            : (url.indexOf('/refund_amount_details_view/') !== -1 ? 'refund' : null);
        if (!tab) { return; }
        var data = xhr.responseJSON;
        if (!data) { try { data = JSON.parse(xhr.responseText); } catch (err) { return; } }
        if (!data || data.msg || data.error) { $(TABS[tab].pane).find('.dr-bd').remove(); return; }
        render(tab, data);
    });
})(window.jQuery);
