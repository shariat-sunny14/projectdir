/* Billing form extras
 *  1) "Load Inv." : type an inv_no, the old bill's items are put on the form as a NEW bill (customer info is entered new)
 *     (rows are added with the page's own addItemToTable(), then qty / rate / discount / return are set).
 *     Quotation List "Make Bill": /item_pos_billing/?quotation_id=.. -> quotation er item + client info diye notun bill
 *     (same addItemToTable() way; custom item / stock nai emon item load hoy na, toast e bole dey).
 *  2) Cash out charge for bKash / Nagad / Upay / uCash payments: manual Tk box next to Pay Mode.
 *     The Bill Summary shows "Cash Out Charge (+)" and the totals with the charge (display only; the bill itself is unchanged).
 *     Multi-payment pages: each payment row gets a hidden multi_cashout_charge[]; single-payment pages send cashout_charge.
 */
(function ($) {
    'use strict';
    if (!$ || window.PosExtras) { return; }

    var MFS = { '5': 'bKash', '6': 'Nagad', '7': 'Upay', '8': 'uCash' };

    function toast(kind, msg) { if (window.toastr) { toastr[kind](msg); } else { console.log(msg); } }
    function css() {
        if (document.getElementById('pos-extras-css')) { return; }
        var st = document.createElement('style');
        st.id = 'pos-extras-css';
        st.textContent = [
            '#pos-load-inv{display:flex;align-items:center;gap:8px;width:100%;margin:6px 0;padding:6px 10px;border:1px dashed #0f766e;border-radius:8px;background:#f0fdfa;}',
            '#pos-load-inv label{margin:0;font-weight:700;color:#0f766e;font-size:13px;white-space:nowrap;}',
            '#pos-load-inv input{max-width:260px;height:32px;}',
            '#pos-load-inv .btn{height:32px;padding:0 14px;}',
            '#pos-load-inv small{color:#64748b;}',
            '#pos-load-inv.is-mode{flex:1 1 220px;width:auto;min-width:200px;margin:0;padding:3px 3px 3px 10px;gap:6px;border:1px solid var(--tb-line,#dbe4e2);border-radius:10px;background:var(--tbc-f1f6f5,#f1f6f5);}',
            '#pos-load-inv.is-mode label{font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--tb-muted,#64748b);}',
            '#pos-load-inv.is-mode input{max-width:none;flex:1;min-width:0;height:30px;} #pos-load-inv.is-mode .btn{height:30px;} #pos-load-inv.is-mode small{display:none;}',
            '.pos-sec--search.has-loadinv{display:flex !important;align-items:stretch;gap:8px;}',
            '.pos-sec--search.has-loadinv > .col-sm-12{flex:1 1 auto;min-width:0;width:auto !important;}',
            '#pos-load-inv.is-side{order:99;flex:0 0 36%;max-width:36%;width:auto;margin:0 0 0 auto;padding:6px 8px 6px 12px;gap:6px;border:1px solid var(--tb-line,#dbe4e2);border-radius:var(--pos-radius,12px);background:var(--tb-surface,#fff);}',
            '#pos-load-inv.is-side label{font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--tb-muted,#64748b);}',
            '#pos-load-inv.is-side input{max-width:none;flex:1;min-width:0;height:34px;} #pos-load-inv.is-side .btn{height:34px;} #pos-load-inv.is-side small{display:none;}',
            '#pos-cashout{display:none;margin-top:4px;gap:6px;align-items:center;font-size:12px;font-weight:700;color:#9a3412;}',
            '#pos-cashout input{height:28px;font-size:12px;padding:2px 6px;}',
            '#pos-cashout .co-amt{width:100px;}',
            '.pos-co-tag{display:block;font-size:11px;color:#9a3412;font-weight:700;}'
        ].join('\n');
        document.head.appendChild(st);
    }

    /* ------------------------------------------------------------------ load invoice */
    function waitRow(itemId, before, cb) {
        var tries = 0;
        (function poll() {
            var $rows = $('#mytbody').children('tr').filter(function () {
                return $(this).find('input[name="item_id[]"]').val() === String(itemId);
            });
            if ($rows.length > before) { cb($rows.last()); return; }
            if (++tries > 50) { cb(null); return; }
            setTimeout(poll, 100);
        })();
    }

    function setVal($tr, name, v) {
        var $i = $tr.find('[name="' + name + '"]').first();
        if ($i.length) { $i.val(v).attr('data-manual', name === 'item_w_dis[]' ? '1' : $i.attr('data-manual')); }
    }

    // items: [{item_id, qty, rate, item_w_dis, is_return?, store_id?, item_name}] -> page er nijer addItemToTable() diye row
    function addItems(items, done) {
        var i = 0, missed = [];
        (function next() {
            if (i >= items.length) {
                if (typeof window.calc === 'function') { window.calc(); }
                done(missed);
                return;
            }
            var it = items[i++];
            var before = $('#mytbody').children('tr').filter(function () { return $(this).find('input[name="item_id[]"]').val() === String(it.item_id); }).length;
            window.addItemToTable(it.item_id);
            waitRow(it.item_id, before, function ($tr) {
                if (!$tr) { missed.push(it.item_name || it.item_id); next(); return; }
                setVal($tr, 'sales_qty[]', it.qty);
                setVal($tr, 'item_price[]', it.rate);
                setVal($tr, 'item_w_dis[]', it.item_w_dis || 0);
                if (it.is_return && window.PosReturn) { PosReturn.markReturn($tr[0], it.store_id); }
                if (typeof window.calc === 'function') { window.calc(); }
                next();
            });
        })();
    }

    /* ------------------------------------------------------------------ quotation -> bill */
    function quotationParam() {
        var m = /[?&]quotation_id=([^&#]+)/.exec(window.location.search || '');
        return m ? decodeURIComponent(m[1].replace(/\+/g, ' ')) : '';
    }
    function setSelect($s, v, cb) {
        v = String(v || '');
        if (!v || !$s.length || String($s.val()) === v || !$s.find('option[value="' + v + '"]').length) { cb(false); return; }
        $s.val(v).trigger('change');
        cb(true);
    }
    function loadQuotation(qid) {
        if (typeof window.addItemToTable !== 'function') { toast('error', 'Ei billing page e quotation load kora jacche na.'); return; }
        // URL theke param soriye dei: bill save er por reload hole abar load hobe na
        if (window.history && history.replaceState) {
            history.replaceState(null, '', window.location.pathname + window.location.hash);
        }
        $.getJSON('/quotation_to_bill/', { id: qid }).done(function (r) {
            if (!r || !r.success) { toast('error', (r && r.errmsg) || 'Quotation not found'); return; }
            var q = r.quotation || {};
            // org / branch quotation er motoi (option thakle), tarpor branch er data load howar jonno ektu wait
            setSelect($('#id_org'), q.org_id, function (orgChanged) {
                setTimeout(function () {
                    setSelect($('#id_branchs'), q.branch_id, function (brChanged) {
                        setTimeout(function () { fill(q, r); }, brChanged ? 900 : 0);
                    });
                }, orgChanged ? 1200 : 0);
            });
        }).fail(function () { toast('error', 'Quotation load korte problem hoyeche (network).'); });
    }
    function fill(q, r) {
        $('#mytbody').empty();
        // client info
        if (q.reg_id && $('#id_reg_id').length) {
            if ($('#id_register').length && !$('#id_register').is(':checked')) { $('#id_register').prop('checked', true).trigger('change'); }
            $('#id_reg_id').val(q.reg_id);
            if (typeof window.fetchAndDisplayClientsTrns === 'function') {
                try { window.fetchAndDisplayClientsTrns(q.reg_id, $('#id_org').val()); } catch (e) { /* ignore */ }
            }
        }
        if (q.customer_name) { $('#customer_name').val(q.customer_name); }
        if (q.mobile_number) { $('#mobile_number').val(q.mobile_number); }
        if (q.address) { $('#id_address').val(q.address); }
        if (q.remarks && $('#remarks').length) { $('#remarks').val(q.remarks); }

        addItems(r.items || [], function (missed) {
            // quotation er gross discount (Tk)
            if (q.gross_dis_amt > 0 && $('#discount_amt').length) {
                $('#discount_amt').val(q.gross_dis_amt).trigger('input').trigger('change');
                if (typeof window.calc === 'function') { window.calc(); }
            }
            var notes = [];
            if (missed.length) { notes.push('Stock / item na thakay load hoy nai: ' + missed.join(', ')); }
            if (r.skipped && r.skipped.length) { notes.push('Custom item (item setup e nai) billing e jay na: ' + r.skipped.join(', ')); }
            if (q.other_charge_amt > 0) { notes.push((q.other_charge_name || 'Other charge') + ' ' + q.other_charge_amt + ' Tk quotation e chilo, bill e dorkar hole alada kore jog korun.'); }
            if (notes.length) { toast('warning', notes.join('<br>')); }
            toast('success', 'Quotation ' + q.quotation_no + ' theke item + client info load holo. Check kore bill save korun.');
        });
    }

    function loadInvoice(invNo) {
        invNo = String(invNo || '').trim();
        if (!invNo) { toast('warning', 'Invoice No din.'); return; }
        if ($('#mytbody').children('tr').length && !window.confirm('Ekhon er item gulo muche, oi invoice er item load hobe. Thik ache?')) { return; }
        var $btn = $('#pos-load-inv .btn').prop('disabled', true).text('Loading...');
        $.getJSON('/pos_load_invoice/', { inv_no: invNo }).done(function (r) {
            if (!r || !r.success) { toast('error', (r && r.errmsg) || 'Invoice not found'); return; }
            $('#mytbody').empty();
            // only the items are taken from the old bill; customer info is entered fresh for the new bill
            if (typeof window.addItemToTable !== 'function') { toast('error', 'Ei page e item load kora jacche na.'); return; }
            addItems(r.items || [], function (missed) {
                $btn.prop('disabled', false).text('Load');
                if (missed.length) { toast('warning', 'Kichu item load hoy nai: ' + missed.join(', ')); }
                else { toast('success', 'Invoice ' + (r.invoice.inv_no || invNo) + ' er item load holo. Customer info notun kore din.'); }
            });
        }).fail(function () { toast('error', 'Network error'); }).always(function () {
            setTimeout(function () { $btn.prop('disabled', false).text('Load'); }, 6000);
        });
    }

    function buildLoadBar() {
        if ($('#pos-load-inv').length) { return; }
        if (!$('#id_register').length && !$('#POS-field').length) { return; }
        var $bar = $('<div id="pos-load-inv"><label for="pos_load_inv_no">Load Inv.:</label>' +
            '<input type="text" id="pos_load_inv_no" class="form-control pos_inputbox" placeholder="Invoice No (inv_no)" autocomplete="off">' +
            '<button type="button" class="btn btn-success text-white btn-xs">Load</button>' +
            '<small>Purono invoice er item diye notun bill</small></div>');
        // right side of the customer search row: search (left, smaller) | Load Inv. (right)
        var $sec = $('#reg_searchBody').closest('.pos-sec--search');
        var $radios = $('#id_register').closest('.radioBtnAlign');
        if ($sec.length) {
            $sec.addClass('has-loadinv').append($bar.addClass('is-side'));
        } else if ($radios.length) {
            $radios.parent().css({ display: 'flex', 'flex-wrap': 'nowrap', 'align-items': 'center', gap: '8px' });
            $radios.css('flex', '0 0 auto').after($bar.addClass('is-mode'));
        } else { $('#POS-field').first().before($bar); }
        $bar.on('click', '.btn', function () { loadInvoice($('#pos_load_inv_no').val()); });
        $bar.on('keydown', 'input', function (e) {
            if (e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); loadInvoice(this.value); return false; }
        });
    }

    /* ------------------------------------------------------------------ cash out charge */
    var multi = false;
    function curMode() { return String($('#pay_mode').val() || ''); }
    function payAmt() { return parseFloat($('#payment_amt').val()) || 0; }
    function num(v) { v = parseFloat(v); return isNaN(v) ? 0 : v; }
    function pendingCharge() { return MFS[curMode()] ? Math.max(0, num($('#pos-cashout .co-amt').val())) : 0; }

    function syncCashout() {
        var m = curMode(), $box = $('#pos-cashout');
        if (!MFS[m]) { $box.hide(); $box.find('.co-amt').val(''); }
        else { $box.css('display', 'flex'); $box.find('.co-name').text(MFS[m] + ' Cash Out'); }
        $('#pos_cashout_charge').val(pendingCharge());
        summary();
    }

    /* Bill Summary: "Cash Out Charge (+)" row, and Total Amount / Total Pay Amt / Due shown with the charge.
       Only the shown text changes: the hidden total_amount / receivable_amt / due_amount keep the bill values. */
    function summary() {
        if (!$('#pos-cashout').length || !$('#total_amount').length) { return; }
        var $row = $('#pos-co-sum-row');
        if (!$row.length) {
            var $src = $('#total_discount').closest('.row');
            if (!$src.length) { return; }
            $row = $src.clone();
            $row.attr('id', 'pos-co-sum-row').find('input').remove();
            $row.find('label').removeAttr('for').text('Cash Out Charge (+):');
            $row.find('span').attr('id', 'pos_co_sum').css('color', '#9a3412');
            $('#total_amount').closest('.row').before($row);
        }
        var rowsChg = 0;
        $('[name="multi_cashout_charge[]"]').each(function () { rowsChg += num($(this).val()); });
        var pend = pendingCharge();
        var totalChg = rowsChg + pend;
        // multi-payment: a charge counts as paid once its row is added; single payment: paid with the pay amount
        var paidChg = multi ? rowsChg : (payAmt() > 0 ? pend : 0);
        var payable = num($('[name="total_amount"]').first().val());
        var paid = num($('[name="receivable_amt"]').first().val());
        var due = num($('[name="due_amount"]').first().val());
        $('#pos_co_sum').text(totalChg.toFixed(0));
        $('#total_amount').text((payable + totalChg).toFixed(0));
        $('#receivable_amt').text((paid + paidChg).toFixed(0));
        $('#due_amount').text((due + totalChg - paidChg).toFixed(0));
    }

    function buildCashout() {
        var $pm = $('#pay_mode');
        if (!$pm.length || $('#pos-cashout').length) { return; }
        multi = $('#multiple_payment').length > 0;
        // single-payment pages that save one payment (grocery / pharmacy); the default page saves no payment row
        if (!multi && !$pm.closest('#Grocery-form').length) { return; }
        var $box = $('<div id="pos-cashout" title="Customer theke cash out er khoroj (bill er baire)">' +
            '<span class="co-name">Cash Out</span>' +
            '<input type="number" step="1" min="0" class="form-control co-amt" placeholder="0" title="Cash out charge (Tk)"><span>Tk</span></div>');
        $pm.parent().append($box);
        if (!multi) {
            var $form = $pm.closest('form');
            if (!$form.find('[name="cashout_charge"]').length) {
                $form.append('<input type="hidden" name="cashout_charge" id="pos_cashout_charge" value="0">');
            }
        }
        $pm.on('change', syncCashout);
        $(document).on('input keyup change', '#payment_amt', function () { setTimeout(summary, 0); });
        $box.on('input change', '.co-amt', syncCashout);
        syncCashout();

        if (multi) {
            // every new payment row gets its charge (0 for non mobile banking)
            var tb = document.querySelector('#multiple_payment tbody');
            if (tb && window.MutationObserver) {
                new MutationObserver(function (muts) {
                    var added = false;
                    muts.forEach(function (mu) {
                        $(mu.addedNodes).filter('tr').each(function () {
                            var $tr = $(this);
                            if ($tr.find('[name="multi_cashout_charge[]"]').length) { return; }
                            added = true;
                            var m = String($tr.find('[name="multi_pay_mode[]"]').val() || '');
                            var chg = MFS[m] ? pendingCharge() : 0;
                            var $amtTd = $tr.find('[name="multi_payment_amt[]"]').closest('td');
                            $amtTd.append('<input type="hidden" name="multi_cashout_charge[]" value="' + chg + '">');
                            if (chg > 0) { $amtTd.append('<span class="pos-co-tag">+ ' + chg + ' cash out</span>'); }
                        });
                    });
                    if (added) { $('#pos-cashout .co-amt').val(''); }
                    syncCashout();
                }).observe(tb, { childList: true });
            }
        }
    }

    window.PosExtras = { loadInvoice: loadInvoice, loadQuotation: loadQuotation, afterCalc: summary };

    $(function () {
        css();
        // after the page's own layout script has run
        setTimeout(function () { buildLoadBar(); buildCashout(); }, 400);
        // Quotation List theke "Make Bill": page er org / branch / item script ready hole load
        var qid = quotationParam();
        if (qid) { setTimeout(function () { loadQuotation(qid); }, 1000); }
        $(document).on('reset', '#pos-form, #Grocery-form', function () { setTimeout(syncCashout, 0); });
    });
})(window.jQuery);
