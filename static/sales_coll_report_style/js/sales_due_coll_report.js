/* Sales / Due / Collection report renderer.
   Used by sales_due_coll_report.html (screen) and sales_due_coll_dtls_report.html (print).
   Data comes from /get_sales_due_collection_report/ (collection_report/sales_due_coll.py). */
(function (window) {
    'use strict';

    function esc(v) {
        return String(v == null ? '' : v)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }

    function money(v) {
        var n = Number(v) || 0;
        if (Math.abs(n) < 0.005) n = 0;
        return n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    }

    function cell(v, cls) {
        var n = Number(v) || 0;
        var c = 'sdc-num' + (cls ? ' ' + cls : '');
        if (Math.abs(n) < 0.005) return '<td class="' + c + ' sdc-zero">-</td>';
        if (n < 0) c += ' sdc-neg';
        return '<td class="' + c + '">' + money(n) + '</td>';
    }

    function dueCell(v) {
        var n = Number(v) || 0;
        if (Math.abs(n) < 0.005) return '<td class="sdc-num sdc-zero">0.00</td>';
        if (n < 0) return '<td class="sdc-num sdc-adv" title="Customer paid more than the bill (advance)">' + money(n) + '</td>';
        return '<td class="sdc-num sdc-due">' + money(n) + '</td>';
    }

    function summaryHtml(d) {
        var s = d.summary;
        var flow = [
            { label: 'Opening Due', sub: 'Due before ' + d.due_from, val: s.opening_due, cls: 'sdc-k-open' },
            { op: '+' },
            { label: 'Sales (Net Bill)', sub: s.bill_count + ' bill(s) in this period', val: s.sales, cls: 'sdc-k-sales' },
            { op: '−' },
            { label: 'Cancel / Return', sub: 'Saved in this period', val: s.cancel, cls: 'sdc-k-cancel' },
            { op: '−' },
            { label: 'Total Collection', sub: 'At sale + due collections', val: s.total_coll, cls: 'sdc-k-coll' },
            { op: '+' },
            { label: 'Refund', sub: 'Money given back', val: s.refund, cls: 'sdc-k-refund' }
        ];
        if (Math.abs(Number(s.adjust) || 0) >= 0.005) {
            flow.push({ op: '−' });
            flow.push({ label: 'Adjust', sub: 'Adjusted against bill', val: s.adjust, cls: 'sdc-k-cancel' });
        }
        flow.push({ op: '=' });
        flow.push({ label: 'Closing Due', sub: 'Total due on ' + d.due_to, val: s.closing_due, cls: 'sdc-k-close' });

        var h = '<div class="sdc-flow">';
        flow.forEach(function (f) {
            if (f.op) { h += '<div class="sdc-op">' + f.op + '</div>'; return; }
            h += '<div class="sdc-kpi ' + f.cls + '"><div class="sdc-kpi-label">' + esc(f.label) + '</div>' +
                '<div class="sdc-kpi-val">' + money(f.val) + '</div><div class="sdc-kpi-sub">' + esc(f.sub) + '</div></div>';
        });
        h += '</div>';

        h += '<div class="sdc-panels">';
        // sales
        h += '<div class="sdc-panel"><div class="sdc-panel-head"><i class="bx bx-receipt"></i> Sales of this period</div>' +
            '<table class="sdc-mini">' +
            '<tr><td>Item Amount</td><td>' + money(s.sales_amt) + '</td></tr>' +
            '<tr><td>(+) VAT / Tax</td><td>' + money(s.vat) + '</td></tr>' +
            '<tr><td>(+) Carrying Cost</td><td>' + money(s.carrying) + '</td></tr>' +
            '<tr><td>(−) Discount</td><td>' + money(s.discount) + '</td></tr>' +
            '<tr class="sdc-mini-total"><td>Net Bill (Sales)</td><td>' + money(s.sales) + '</td></tr>' +
            '<tr><td>(−) Cancel / Return of these bills</td><td>' + money(s.cancel_this_period) + '</td></tr>' +
            '<tr><td>(−) Collected against these bills</td><td>' + money(s.coll_at_sale + s.due_coll) + '</td></tr>' +
            '<tr><td>(+) Refund of these bills</td><td>' + money(s.refund_this_period) + '</td></tr>' +
            '<tr class="sdc-mini-total sdc-hl-due"><td>New Due from this period</td><td>' + money(s.new_due) + '</td></tr>' +
            '</table></div>';
        // collection
        h += '<div class="sdc-panel"><div class="sdc-panel-head"><i class="bx bx-wallet"></i> Collection in this period</div>' +
            '<table class="sdc-mini">' +
            '<tr><td>Collection at Sale <span class="sdc-tag">this period bills</span></td><td>' + money(s.coll_at_sale) + '</td></tr>' +
            '<tr><td>Due Collection <span class="sdc-tag">this period bills</span></td><td>' + money(s.due_coll) + '</td></tr>' +
            '<tr><td>Previous Due Collection <span class="sdc-tag sdc-tag-old">older bills</span></td><td>' + money(s.prev_due_coll) + '</td></tr>' +
            '<tr class="sdc-mini-total"><td>Total Collection</td><td>' + money(s.total_coll) + '</td></tr>' +
            '<tr><td>(−) Refund</td><td>' + money(s.refund) + '</td></tr>' +
            '<tr class="sdc-mini-total sdc-hl-coll"><td>Net Collection <span class="sdc-tag">= Collection Report</span></td><td>' + money(s.net_coll) + '</td></tr>' +
            '<tr><td class="sdc-indent">Cash</td><td>' + money(s.coll_cash) + '</td></tr>' +
            '<tr><td class="sdc-indent">Mobile Banking</td><td>' + money(s.coll_mobile) + '</td></tr>' +
            '<tr><td class="sdc-indent">Bank / Card / Cheque</td><td>' + money(s.coll_bank) + '</td></tr>' +
            '</table></div>';
        // due
        h += '<div class="sdc-panel"><div class="sdc-panel-head"><i class="bx bx-time-five"></i> Due position</div>' +
            '<table class="sdc-mini">' +
            '<tr><td>Opening Due <span class="sdc-tag sdc-tag-old">older bills</span></td><td>' + money(s.opening_due) + '</td></tr>' +
            '<tr><td>(−) Previous Due Collection</td><td>' + money(s.prev_due_coll) + '</td></tr>' +
            '<tr><td>(−) Cancel / Return of older bills</td><td>' + money(s.cancel_prev) + '</td></tr>' +
            '<tr><td>(+) Refund of older bills</td><td>' + money(s.refund_prev) + '</td></tr>' +
            '<tr class="sdc-mini-total"><td>Previous Due left</td><td>' + money(s.prev_due_left) + '</td></tr>' +
            '<tr><td>(+) New Due from this period</td><td>' + money(s.new_due) + '</td></tr>' +
            '<tr class="sdc-mini-total sdc-hl-due"><td>Closing Due</td><td>' + money(s.closing_due) + '</td></tr>' +
            '<tr><td colspan="2" class="sdc-note">' + esc(s.untouched_prev_count) + ' older bill(s) with due ' + money(s.untouched_prev_due) +
            ' had no activity in this period (inside Opening &amp; Closing Due, not listed below).</td></tr>' +
            '</table></div>';
        h += '</div>';

        if (Math.abs(Number(s.closing_check_diff) || 0) >= 0.01) {
            h += '<div class="sdc-warn">Check: invoice-wise closing due differs by ' + money(s.closing_check_diff) + '</div>';
        }
        return h;
    }

    function dayTable(d) {
        var rows = d.day_rows || [];
        var s = d.summary;
        var h = '<div class="sdc-table-wrap"><table class="sdc-table">' +
            '<thead><tr><th>SL</th><th>Date</th><th>Bills</th><th>Sales</th><th>Cancel / Return</th>' +
            '<th>Coll. at Sale</th><th>Due Coll.<small>this period bills</small></th><th>Prev. Due Coll.<small>older bills</small></th>' +
            '<th>Total Coll.</th><th>Refund</th><th>Net Coll.</th><th>Due at day end</th></tr></thead><tbody>';
        h += '<tr class="sdc-open-row"><td></td><td colspan="10">Opening Due (before ' + esc(d.due_from) + ')</td>' + dueCell(s.opening_due) + '</tr>';
        if (!rows.length) {
            h += '<tr><td colspan="12" class="sdc-empty">No sales or collection in this period</td></tr>';
        }
        rows.forEach(function (r, i) {
            h += '<tr><td class="sdc-c">' + (i + 1) + '</td><td class="sdc-c">' + esc(r.date) + '</td><td class="sdc-c">' + (r.bills || '-') + '</td>' +
                cell(r.sales) + cell(r.cancel) + cell(r.coll_at_sale) + cell(r.due_coll) + cell(r.prev_due_coll) +
                cell(r.total_coll, 'sdc-b') + cell(r.refund) + cell(r.net_coll, 'sdc-b') + dueCell(r.closing_due) + '</tr>';
        });
        h += '</tbody><tfoot><tr><td colspan="2">Total</td><td class="sdc-c">' + s.bill_count + '</td>' +
            cell(s.sales) + cell(s.cancel) + cell(s.coll_at_sale) + cell(s.due_coll) + cell(s.prev_due_coll) +
            cell(s.total_coll) + cell(s.refund) + cell(s.net_coll) + dueCell(s.closing_due) + '</tr></tfoot></table></div>';
        return h;
    }

    function periodTable(d) {
        var rows = d.period_rows || [];
        var t = d.period_total;
        var h = '<div class="sdc-table-wrap"><table class="sdc-table">' +
            '<thead><tr><th>SL</th><th>Invoice No</th><th>Date</th><th>Customer</th><th>Mobile</th>' +
            '<th>Item Amt.</th><th>C. Cost</th><th>Dis.</th><th>VAT</th><th>Net Bill</th><th>Cancel / Return</th>' +
            '<th>Coll. at Sale</th><th>Due Coll.</th><th>Refund</th><th>Due</th></tr></thead><tbody>';
        if (!rows.length) h += '<tr><td colspan="15" class="sdc-empty">No bill in this period</td></tr>';
        rows.forEach(function (r, i) {
            h += '<tr' + (r.is_cancel ? ' class="sdc-cancelled"' : '') + '><td class="sdc-c">' + (i + 1) + '</td>' +
                '<td class="sdc-c sdc-mono">' + esc(r.inv_no) + (r.is_cancel ? ' <span class="sdc-badge">Cancelled</span>' : '') + '</td>' +
                '<td class="sdc-c">' + esc(r.invoice_date) + '</td><td>' + esc(r.customer_name) + '</td><td class="sdc-c">' + esc(r.mobile_number) + '</td>' +
                cell(r.sales_amt) + cell(r.carrying) + cell(r.discount) + cell(r.vat) + cell(r.net_bill, 'sdc-b') + cell(r.cancel) +
                cell(r.coll_at_sale) + cell(r.due_coll) + cell(r.refund) + dueCell(r.closing_due) + '</tr>';
        });
        h += '</tbody><tfoot><tr><td colspan="5">Total (' + rows.length + ' bills)</td>' +
            cell(t.sales_amt) + cell(t.carrying) + cell(t.discount) + cell(t.vat) + cell(t.net_bill) + cell(t.cancel) +
            cell(t.coll_at_sale) + cell(t.due_coll) + cell(t.refund) + dueCell(t.closing_due) + '</tr></tfoot></table></div>';
        return h;
    }

    function prevTable(d) {
        var rows = d.prev_rows || [];
        var t = d.prev_total;
        var h = '<div class="sdc-table-wrap"><table class="sdc-table">' +
            '<thead><tr><th>SL</th><th>Invoice No</th><th>Bill Date</th><th>Customer</th><th>Mobile</th>' +
            '<th>Opening Due</th><th>Due Collection</th><th>Cancel / Return</th><th>Refund</th><th>Adjust</th><th>Due Now</th></tr></thead><tbody>';
        if (!rows.length) h += '<tr><td colspan="11" class="sdc-empty">No collection of older bills in this period</td></tr>';
        rows.forEach(function (r, i) {
            h += '<tr><td class="sdc-c">' + (i + 1) + '</td><td class="sdc-c sdc-mono">' + esc(r.inv_no) + '</td>' +
                '<td class="sdc-c">' + esc(r.invoice_date) + '</td><td>' + esc(r.customer_name) + '</td><td class="sdc-c">' + esc(r.mobile_number) + '</td>' +
                dueCell(r.opening_due) + cell(r.prev_due_coll, 'sdc-b') + cell(r.cancel) + cell(r.refund) + cell(r.adjust) + dueCell(r.closing_due) + '</tr>';
        });
        h += '</tbody><tfoot><tr><td colspan="5">Total (' + rows.length + ' bills)</td>' +
            dueCell(t.opening_due) + cell(t.prev_due_coll) + cell(t.cancel) + cell(t.refund) + cell(t.adjust) + dueCell(t.closing_due) + '</tr></tfoot></table></div>';
        return h;
    }

    window.SDCReport = {
        money: money,
        esc: esc,
        summaryHtml: summaryHtml,
        dayTable: dayTable,
        periodTable: periodTable,
        prevTable: prevTable
    };
})(window);
