/* =====================================================================
   Statistics Dashboard - "Business Pulse"
   One request -> statistics_dashboard:get_dashboard_data -> all widgets.
   Needs: jQuery, jQuery UI datepicker, Chart.js v4 (all in main_base).
   ===================================================================== */
(function ($) {
    'use strict';

    var root = document.getElementById('sdRoot');
    if (!root || typeof Chart === 'undefined') return;

    var URL_DATA = root.dataset.url;
    var URL_BRANCH = root.dataset.branchUrl;
    var IS_STAFF = root.dataset.staff === '1';

    /* ---------- palette (validated: lightness, chroma, CVD separation) ---------- */
    var C = {
        teal: '#00897b', amber: '#d38b1f', blue: '#3b6fd8', rose: '#c2416b',
        violet: '#7c5cc4', green: '#5b8c2a', gray: '#94a3a0'
    };
    var CAT = [C.teal, C.amber, C.blue, C.rose, C.violet, C.green, C.gray];
    var css = getComputedStyle(root);
    var INK = (css.getPropertyValue('--sd-ink') || '#10201d').trim();
    var MUTED = (css.getPropertyValue('--sd-muted') || '#6b7c78').trim();
    var GRID = (css.getPropertyValue('--sd-soft') || '#edf3f1').trim();
    var SURFACE = (css.getPropertyValue('--sd-card') || '#ffffff').trim();

    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.font.size = 11.5;
    Chart.defaults.color = MUTED;

    /* ---------- formatting ---------- */
    function n2(v) { return Number(v || 0).toLocaleString('en-IN', { maximumFractionDigits: 2, minimumFractionDigits: 0 }); }
    function tk(v) { return '৳ ' + n2(Math.round(Number(v || 0))); }
    function tkFull(v) { return '৳ ' + Number(v || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
    function short(v) {
        var a = Math.abs(v), s = v < 0 ? '-' : '';
        if (a >= 1e7) return s + (a / 1e7).toFixed(a >= 1e8 ? 0 : 1) + ' Cr';
        if (a >= 1e5) return s + (a / 1e5).toFixed(a >= 1e6 ? 0 : 1) + ' L';
        if (a >= 1e3) return s + (a / 1e3).toFixed(a >= 1e4 ? 0 : 1) + 'K';
        return s + Math.round(a);
    }
    function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
    function pad(x) { return (x < 10 ? '0' : '') + x; }
    function ymd(d) { return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); }
    function hexA(hex, a) {
        var h = hex.replace('#', ''); var r = parseInt(h.substr(0, 2), 16), g = parseInt(h.substr(2, 2), 16), b = parseInt(h.substr(4, 2), 16);
        return 'rgba(' + r + ',' + g + ',' + b + ',' + a + ')';
    }
    function delta(el, chg, invert) {
        var $e = $(el);
        if (chg === null || chg === undefined) { $e.attr('class', 'sd-delta flat').text('new').attr('title', 'No data in the previous period'); return; }
        var up = chg > 0, flat = Math.abs(chg) < 0.05;
        var good = invert ? !up : up;
        $e.attr('class', 'sd-delta ' + (flat ? 'flat' : (good ? 'up' : 'down')))
            .text((flat ? '' : (up ? '▲ ' : '▼ ')) + Math.abs(chg).toFixed(1) + '%')
            .attr('title', 'vs previous ' + (state.data ? state.data.range.days : '') + ' days');
    }

    /* ---------- chart helpers ---------- */
    var charts = {};
    function draw(id, cfg) {
        if (charts[id]) charts[id].destroy();
        var cv = document.getElementById(id);
        if (!cv) return null;
        cfg.options = cfg.options || {};
        cfg.options.plugins = cfg.options.plugins || {};
        if (cfg.options.plugins.datalabels === undefined) cfg.options.plugins.datalabels = { display: false };
        cfg.options.maintainAspectRatio = false;
        cfg.options.responsive = true;
        charts[id] = new Chart(cv.getContext('2d'), cfg);
        return charts[id];
    }
    function empty(id, msg) {
        if (charts[id]) { charts[id].destroy(); delete charts[id]; }
        var cv = document.getElementById(id);
        var box = cv.parentNode;
        $(box).find('.sd-empty').remove();
        $(cv).hide();
        $(box).append('<div class="sd-empty"><div><i class="bx bx-bar-chart-alt-2"></i>' + esc(msg || 'No data for this period') + '</div></div>');
    }
    function ready(id) {
        var cv = document.getElementById(id);
        $(cv).show();
        $(cv.parentNode).find('.sd-empty').remove();
    }
    var tooltip = {
        backgroundColor: '#10201d', titleColor: '#fff', bodyColor: '#e6efed', padding: 10, cornerRadius: 8,
        boxPadding: 4, usePointStyle: true,
        callbacks: { label: function (c) { return ' ' + c.dataset.label + ': ' + tkFull(c.parsed.y != null ? c.parsed.y : c.parsed); } }
    };
    function axisY(money) {
        return {
            beginAtZero: true, border: { display: false }, grid: { color: GRID },
            ticks: { maxTicksLimit: 5, callback: function (v) { return money ? short(v) : v; } }
        };
    }
    var axisX = { grid: { display: false }, border: { color: GRID }, ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: 10 } };

    /* ---------- state ---------- */
    var state = { data: null, trendView: 'money', itemView: 'amount', xhr: null };

    /* ---------- dates + quick ranges ---------- */
    function setRange(r) {
        var t = new Date(), f = new Date(), e = new Date();
        if (r === '7d') f.setDate(t.getDate() - 6);
        else if (r === '30d') f.setDate(t.getDate() - 29);
        else if (r === 'month') f = new Date(t.getFullYear(), t.getMonth(), 1);
        else if (r === 'lmonth') { f = new Date(t.getFullYear(), t.getMonth() - 1, 1); e = new Date(t.getFullYear(), t.getMonth(), 0); }
        else if (r === 'year') f = new Date(t.getFullYear(), 0, 1);
        $('#static_start').datepicker('setDate', f);
        $('#static_end').datepicker('setDate', e);
    }
    $('#static_start, #static_end').datepicker({ dateFormat: 'yy-mm-dd', changeMonth: true, changeYear: true, maxDate: new Date() });
    setRange('today');

    $('#sdChips').on('click', 'button', function () {
        $('#sdChips button').removeClass('is-on'); $(this).addClass('is-on');
        setRange($(this).data('r')); load();
    });
    $('#static_start, #static_end').on('change', function () { $('#sdChips button').removeClass('is-on'); load(); });

    /* ---------- org -> branch ---------- */
    function loadBranches() {
        $.get(URL_BRANCH, { org_id: $('#id_filter_org').val() }, function (res) {
            var $b = $('#id_filter_branch').empty();
            var list = (res && res.branch_list) || [];
            if (IS_STAFF && list.length > 1) $b.append('<option value="all">All branches</option>');
            list.forEach(function (b) { $b.append($('<option>', { value: b.branch_id, text: b.branch_name })); });
            if (!list.length) $b.append('<option value="">No branch</option>');
            else $b.val(list[0].branch_id);
            load();
        });
    }
    $('#id_filter_org').on('change', loadBranches);
    $('#id_filter_branch').on('change', load);
    $('#sdRefresh').on('click', load);
    $('#sdPrint').on('click', function () { window.print(); });

    /* ---------- load ---------- */
    var timer = null;
    function load() {
        clearTimeout(timer);
        timer = setTimeout(doLoad, 120);
    }
    function doLoad() {
        var b = $('#id_filter_branch').val();
        if (!b) return;
        if (state.xhr) state.xhr.abort();
        $('#sdLoading').addClass('on'); $('#sdError').prop('hidden', true);
        state.xhr = $.ajax({
            url: URL_DATA, method: 'GET', dataType: 'json',
            data: { org_id: $('#id_filter_org').val(), branch_id: b, start_from: $('#static_start').val(), end_from: $('#static_end').val() },
            success: function (d) { state.data = d; render(d); },
            error: function (x, s) {
                if (s === 'abort') return;
                var m = (x.responseJSON && x.responseJSON.error) || 'Could not load the dashboard.';
                $('#sdError').text(m).prop('hidden', false);
            },
            complete: function (x, s) { if (s !== 'abort') $('#sdLoading').removeClass('on'); }
        });
    }

    /* ======================================================================
       RENDER
       ====================================================================== */
    function render(d) {
        var k = d.kpi, r = d.range;
        var fmtD = function (s) { var p = s.split('-'); return new Date(+p[0], +p[1] - 1, +p[2]).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }); };
        $('#sdRangeText').text((r.from === r.to ? fmtD(r.from) : fmtD(r.from) + ' – ' + fmtD(r.to)) +
            ' · ' + r.days + ' day' + (r.days > 1 ? 's' : '') + ' · ' + $('#id_filter_branch option:selected').text() +
            ' · compared with ' + fmtD(r.prev_from) + (r.prev_from === r.prev_to ? '' : ' – ' + fmtD(r.prev_to)));
        $('#heroDue').text(tk(k.closing_due));
        $('#heroRate').text(k.coll_rate == null ? '–' : k.coll_rate + '%').attr('title', 'Net collection ÷ (sales − cancel)');

        renderKpis(d);
        renderTrend();
        renderMix(d);
        renderDue(d);
        renderItems();
        renderCategories(d);
        renderHeat(d);
        renderFlow(d);
        renderCash(d);
        renderStock(d);
        renderExpense(d);
        renderBranches(d);
        renderCustomers(d);
    }

    function spark(id, data, color, fill) {
        draw(id, {
            type: 'line',
            data: { labels: data.map(function (_, i) { return i; }), datasets: [{ data: data, borderColor: color, borderWidth: 2, pointRadius: 0, tension: .35, fill: fill !== false, backgroundColor: hexA(color, .12) }] },
            options: { plugins: { legend: { display: false }, tooltip: { enabled: false } }, scales: { x: { display: false }, y: { display: false, beginAtZero: true } }, animation: { duration: 500 } }
        });
    }

    function renderKpis(d) {
        var k = d.kpi, t = d.trend;
        $('#kSales').text(tk(k.sales));
        $('#kSalesSub').html('Cancel/return ' + tk(k.cancel) + ' · Disc. ' + tk(k.discount));
        delta('#dSales', k.sales_chg);
        spark('spSales', t.sales, C.teal);

        $('#kColl').text(tk(k.net_coll));
        $('#kCollSub').html('Collected ' + tk(k.total_coll) + ' · Refund ' + tk(k.refund));
        delta('#dColl', k.net_coll_chg);
        spark('spColl', t.net_coll, C.blue);

        $('#kBills').text(n2(k.bills));
        $('#kBillsSub').html('Avg. bill ' + tk(k.avg_bill) + (k.best_day ? ' · Best ' + esc(k.best_day.label) : ''));
        delta('#dBills', k.bills_chg);
        spark('spBills', t.bills, C.violet);

        $('#kDue').text(tk(k.closing_due));
        $('#kDueSub').html('Opening ' + tk(k.opening_due) + ' · New ' + tk(k.new_due));
        var dc = k.opening_due ? (k.closing_due - k.opening_due) / Math.abs(k.opening_due) * 100 : null;
        delta('#dDue', dc === null ? null : Math.round(dc * 10) / 10, true);
        spark('spDue', t.due, C.rose);

        $('#kProfit').text(k.margin == null ? '–' : tk(k.gross_profit));
        $('#kProfitSub').html(k.margin == null ? 'No purchase rate on sold items' :
            'Margin <b>' + k.margin + '%</b> · on ' + k.profit_coverage + '% of sales');
        $('#mProfit').css('width', Math.max(0, Math.min(100, k.margin || 0)) + '%');

        var s = d.stock;
        $('#kStock').text(tk(s.value));
        $('#kStockSub').text(n2(s.in_stock_items) + ' of ' + n2(s.items) + ' items in stock');
        $('#kStockPills').html(
            (s.out_count ? '<span class="sd-pill out"><i class="bx bx-error-circle"></i>' + s.out_count + ' out</span>' : '') +
            (s.low_count ? '<span class="sd-pill low"><i class="bx bx-down-arrow-circle"></i>' + s.low_count + ' low</span>' : '') +
            (!s.out_count && !s.low_count ? '<span class="sd-pill ok"><i class="bx bx-check-circle"></i>All healthy</span>' : ''));
    }

    function renderTrend() {
        var d = state.data, t = d.trend;
        $('#trendSub').text((d.range.monthly ? 'Monthly' : 'Daily') + ' trend for the selected period');
        var has = t.sales.some(Boolean) || t.net_coll.some(Boolean);
        if (!has && !t.bills.some(Boolean)) { empty('cTrend'); $('#trendFoot').empty(); return; }
        ready('cTrend');
        var single = t.labels.length === 1;
        var ds;
        if (state.trendView === 'bills') {
            ds = [{ type: 'bar', label: 'Bills', data: t.bills, backgroundColor: C.violet, borderRadius: 4, maxBarThickness: 26 }];
        } else if (single) {
            ds = [
                { type: 'bar', label: 'Sales', data: t.sales, backgroundColor: C.teal, borderRadius: 4, maxBarThickness: 60 },
                { type: 'bar', label: 'Net collection', data: t.net_coll, backgroundColor: C.blue, borderRadius: 4, maxBarThickness: 60 }
            ];
        } else {
            ds = [
                { type: 'line', label: 'Sales', data: t.sales, borderColor: C.teal, backgroundColor: hexA(C.teal, .10), fill: true, borderWidth: 2, tension: .35, pointRadius: 0, pointHoverRadius: 5, pointHoverBorderColor: SURFACE, pointHoverBorderWidth: 2 },
                { type: 'line', label: 'Net collection', data: t.net_coll, borderColor: C.blue, backgroundColor: 'transparent', borderWidth: 2, tension: .35, pointRadius: 0, pointHoverRadius: 5, pointHoverBorderColor: SURFACE, pointHoverBorderWidth: 2, borderDash: [5, 4] }
            ];
        }
        var bills = state.trendView === 'bills';
        draw('cTrend', {
            data: { labels: t.labels, datasets: ds },
            options: {
                interaction: { mode: 'index', intersect: false },
                plugins: {
                    legend: { position: 'top', align: 'end', labels: { usePointStyle: true, boxWidth: 8, color: INK } },
                    tooltip: $.extend(true, {}, tooltip, bills ? { callbacks: { label: function (c) { return ' Bills: ' + c.parsed.y; } } } : {})
                },
                scales: { x: axisX, y: axisY(!bills) }
            }
        });
        var tot = function (a) { return a.reduce(function (s, v) { return s + v; }, 0); };
        $('#trendFoot').html('<span>Sales <b>' + tk(tot(t.sales)) + '</b></span><span>Net collection <b>' + tk(tot(t.net_coll)) +
            '</b></span><span>Cancel <b>' + tk(tot(t.cancel)) + '</b></span><span>Refund <b>' + tk(tot(t.refund)) + '</b></span>');
    }
    $('#trendSeg').on('click', 'button', function () {
        $('#trendSeg button').removeClass('is-on'); $(this).addClass('is-on');
        state.trendView = $(this).data('v'); if (state.data) renderTrend();
    });

    function renderMix(d) {
        var m = d.collection_mix;
        var parts = [
            { l: 'Collected at sale', v: m.coll_at_sale, c: C.teal },
            { l: 'Due collection (this period bills)', v: m.due_coll, c: C.blue },
            { l: 'Previous due collection', v: m.prev_due_coll, c: C.amber }
        ];
        var total = parts.reduce(function (s, p) { return s + p.v; }, 0);
        if (total <= 0) { empty('cMix', 'No collection in this period'); $('#mixCenter').empty(); }
        else {
            ready('cMix');
            draw('cMix', {
                type: 'doughnut',
                data: { labels: parts.map(function (p) { return p.l; }), datasets: [{ data: parts.map(function (p) { return p.v; }), backgroundColor: parts.map(function (p) { return p.c; }), borderColor: SURFACE, borderWidth: 2, hoverOffset: 6 }] },
                options: {
                    cutout: '70%',
                    plugins: {
                        legend: { position: 'bottom', labels: { usePointStyle: true, boxWidth: 8, color: INK, padding: 10 } },
                        tooltip: $.extend(true, {}, tooltip, { callbacks: { label: function (c) { return ' ' + c.label + ': ' + tkFull(c.parsed) + ' (' + (c.parsed / total * 100).toFixed(1) + '%)'; } } })
                    }
                }
            });
            $('#mixCenter').html('<div style="margin-top:-38px"><b>' + short(total) + '</b><span>collected</span>' +
                (m.refund ? '<span style="display:block;text-transform:none;letter-spacing:0">− ' + short(m.refund) + ' refund</span>' : '') + '</div>');
        }
        var pk = d.pay_kind, kinds = [['Cash', pk.cash, C.teal], ['Mobile bank', pk.mobile, C.rose], ['Bank / card', pk.bank, C.blue]];
        var max = Math.max.apply(null, kinds.map(function (x) { return Math.abs(x[1]); }).concat([1]));
        var html = kinds.map(function (x) {
            return '<div class="sd-split-row"><span>' + x[0] + '</span><div class="bar"><i style="width:' + (Math.abs(x[1]) / max * 100) + '%;background:' + x[2] + '"></i></div><b>' + tk(x[1]) + '</b></div>';
        }).join('');
        if (d.pay_modes.length) html += '<div class="sd-split-modes">' + d.pay_modes.map(function (p) { return '<span>' + esc(p.mode) + ' ' + short(p.amount) + '</span>'; }).join('') + '</div>';
        $('#payKind').html(html);
    }

    function renderDue(d) {
        var t = d.trend, k = d.kpi;
        ready('cDue');
        var single = t.labels.length === 1;
        draw('cDue', {
            type: single ? 'bar' : 'line',
            data: { labels: t.labels, datasets: [{ label: 'Due', data: t.due, borderColor: C.rose, backgroundColor: single ? C.rose : hexA(C.rose, .12), fill: !single, borderWidth: 2, tension: .3, pointRadius: 0, pointHoverRadius: 5, borderRadius: 4, maxBarThickness: 60 }] },
            options: { interaction: { mode: 'index', intersect: false }, plugins: { legend: { display: false }, tooltip: tooltip }, scales: { x: axisX, y: $.extend(axisY(true), { beginAtZero: false }) } }
        });
        $('#dueBridge').html(
            '<div><span>Opening</span><b>' + short(k.opening_due) + '</b></div>' +
            '<div><span>+ Sales − cancel</span><b>' + short(k.sales - k.cancel) + '</b></div>' +
            '<div><span>− Net coll. − adj.</span><b>' + short(k.net_coll + k.adjust) + '</b></div>' +
            '<div><span>= Closing</span><b>' + short(k.closing_due) + '</b></div>');

        var a = d.aging, labels = ['0–30 days', '31–60 days', '61–90 days', '90+ days'], vals = [a['0-30'], a['31-60'], a['61-90'], a['90+']];
        $('#agingSub').text(d.due_bill_count + ' unpaid bill' + (d.due_bill_count === 1 ? '' : 's') + ' on the end date');
        if (!vals.some(function (v) { return v > 0; })) empty('cAging', 'No unpaid bills 🎉');
        else {
            ready('cAging');
            /* sequential: one hue, light -> dark as the due gets older */
            draw('cAging', {
                type: 'bar',
                data: { labels: labels, datasets: [{ label: 'Due', data: vals, backgroundColor: ['#f2b8c6', '#e07896', '#c2416b', '#7d1d3f'], borderRadius: 4, maxBarThickness: 46 }] },
                options: {
                    plugins: {
                        legend: { display: false }, tooltip: tooltip,
                        datalabels: { display: true, anchor: 'end', align: 'end', color: INK, font: { weight: 700, size: 11 }, formatter: function (v) { return v ? short(v) : ''; } }
                    },
                    layout: { padding: { top: 18 } },
                    scales: { x: axisX, y: axisY(true) }
                }
            });
        }

        var $l = $('#topDue').empty();
        if (!d.top_due.length) $l.append('<li class="sd-empty" style="display:block">No customer due 🎉</li>');
        d.top_due.forEach(function (c, i) {
            $l.append('<li><span class="sd-rank">' + (i + 1) + '</span><div class="who"><strong>' + esc(c.name) + '</strong><small>' +
                esc(c.mobile || '—') + ' · ' + c.bills + ' bill' + (c.bills > 1 ? 's' : '') + ' · since ' + esc(c.oldest) + '</small></div><b class="sd-due-badge">' + tk(c.due) + '</b></li>');
        });
    }

    function renderItems() {
        var items = (state.data.top_items || []).slice();
        if (!items.length) { empty('cItems', 'No item sold in this period'); return; }
        ready('cItems');
        var byQty = state.itemView === 'qty';
        items.sort(function (a, b) { return byQty ? b.qty - a.qty : b.amount - a.amount; });
        draw('cItems', {
            type: 'bar',
            data: {
                labels: items.map(function (i) { return i.name.length > 22 ? i.name.slice(0, 21) + '…' : i.name; }),
                datasets: [{ label: byQty ? 'Qty' : 'Amount', data: items.map(function (i) { return byQty ? i.qty : i.amount; }), backgroundColor: byQty ? C.violet : C.teal, borderRadius: 4, barThickness: 14 }]
            },
            options: {
                indexAxis: 'y',
                plugins: {
                    legend: { display: false },
                    tooltip: $.extend(true, {}, tooltip, {
                        callbacks: {
                            title: function (c) { return items[c[0].dataIndex].name; },
                            label: function (c) {
                                var it = items[c.dataIndex];
                                return [' Amount: ' + tkFull(it.amount), ' Qty: ' + n2(it.qty) + ' ' + (it.uom || ''), ' Est. profit: ' + tkFull(it.profit)];
                            }
                        }
                    }),
                    datalabels: { display: true, anchor: 'end', align: 'end', color: INK, font: { size: 10.5, weight: 600 }, formatter: function (v) { return byQty ? n2(v) : short(v); } }
                },
                layout: { padding: { right: 36 } },
                scales: { x: $.extend(axisY(!byQty), { display: false }), y: { grid: { display: false }, border: { display: false }, ticks: { color: INK } } }
            }
        });
    }
    $('#itemSeg').on('click', 'button', function () {
        $('#itemSeg button').removeClass('is-on'); $(this).addClass('is-on');
        state.itemView = $(this).data('v'); if (state.data) renderItems();
    });

    function renderCategories(d) {
        var cats = d.categories, total = cats.reduce(function (s, c) { return s + c.amount; }, 0);
        if (total <= 0) { empty('cCat', 'No item sales'); $('#catCenter, #catLegend').empty(); return; }
        ready('cCat');
        draw('cCat', {
            type: 'doughnut',
            data: { labels: cats.map(function (c) { return c.name; }), datasets: [{ data: cats.map(function (c) { return c.amount; }), backgroundColor: cats.map(function (c, i) { return c.name === 'Others' ? C.gray : CAT[i % 6]; }), borderColor: SURFACE, borderWidth: 2, hoverOffset: 6 }] },
            options: { cutout: '68%', plugins: { legend: { display: false }, tooltip: $.extend(true, {}, tooltip, { callbacks: { label: function (c) { return ' ' + c.label + ': ' + tkFull(c.parsed) + ' (' + (c.parsed / total * 100).toFixed(1) + '%)'; } } }) } }
        });
        $('#catCenter').html('<div><b>' + cats.length + '</b><span>categor' + (cats.length > 1 ? 'ies' : 'y') + '</span></div>');
        $('#catLegend').html(cats.map(function (c, i) {
            return '<li><i style="background:' + (c.name === 'Others' ? C.gray : CAT[i % 6]) + '"></i><span>' + esc(c.name) + '</span><b>' + short(c.amount) + '</b><em>' + (c.amount / total * 100).toFixed(1) + '%</em></li>';
        }).join(''));
    }

    var DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
    function renderHeat(d) {
        var h = d.heatmap, max = 0, total = 0, best = null;
        h.forEach(function (row, di) { row.forEach(function (v, hi) { total += v; if (v > max) { max = v; best = [di, hi]; } }); });
        var ramp = ['#d7efe9', '#9fd8cd', '#4fb3a4', '#00897b', '#064e47'];
        var html = '<div></div>';
        for (var x = 0; x < 24; x++) html += '<div class="h">' + (x % 3 === 0 ? x : '') + '</div>';
        // Bangladesh week starts on Saturday
        [5, 6, 0, 1, 2, 3, 4].forEach(function (di) {
            html += '<div class="d">' + DAYS[di] + '</div>';
            for (var hi = 0; hi < 24; hi++) {
                var v = h[di][hi];
                var bg = v ? ramp[Math.min(4, Math.floor(v / max * 4.999))] : '';
                html += '<div class="c" data-t="' + DAYS[di] + ' ' + hr(hi) + '–' + hr(hi + 1) + ' · ' + v + ' bill' + (v === 1 ? '' : 's') + '"' + (bg ? ' style="background:' + bg + '"' : '') + '></div>';
            }
        });
        $('#heat').html(html);
        $('#heatNote').html(total ? 'Busiest: <b>' + DAYS[best[0]] + ', ' + hr(best[1]) + '–' + hr(best[1] + 1) + '</b> with ' + max + ' bill' + (max > 1 ? 's' : '') + '.' : 'No bills in this period.');
    }
    function hr(x) { x = x % 24; var ap = x < 12 ? 'am' : 'pm'; var v = x % 12 || 12; return v + ap; }
    var $tip = $('<div class="sd-tip" hidden></div>').appendTo('body');
    $('#heat').on('mousemove', '.c', function (e) { $tip.text($(this).data('t')).prop('hidden', false).css({ left: e.clientX + 12, top: e.clientY + 12 }); })
        .on('mouseleave', '.c', function () { $tip.prop('hidden', true); });

    function renderFlow(d) {
        var t = d.trend;
        var has = t.sales.some(Boolean) || t.purchase.some(Boolean) || t.expense.some(Boolean);
        if (!has) empty('cFlow');
        else {
            ready('cFlow');
            draw('cFlow', {
                type: 'bar',
                data: {
                    labels: t.labels, datasets: [
                        { label: 'Sales', data: t.sales, backgroundColor: C.teal, borderRadius: 4, maxBarThickness: 22, borderColor: SURFACE, borderWidth: { left: 1, right: 1 } },
                        { label: 'Purchase', data: t.purchase, backgroundColor: C.amber, borderRadius: 4, maxBarThickness: 22, borderColor: SURFACE, borderWidth: { left: 1, right: 1 } },
                        { label: 'Expense', data: t.expense, backgroundColor: C.rose, borderRadius: 4, maxBarThickness: 22, borderColor: SURFACE, borderWidth: { left: 1, right: 1 } }
                    ]
                },
                options: { interaction: { mode: 'index', intersect: false }, plugins: { legend: { position: 'top', align: 'end', labels: { usePointStyle: true, boxWidth: 8, color: INK } }, tooltip: tooltip }, scales: { x: axisX, y: axisY(true) } }
            });
        }
        var p = d.purchase;
        $('#flowStats').html(
            '<div><span>Purchase (GRN)</span><b>' + tk(p.grn) + '</b></div>' +
            '<div><span>Local purchase</span><b>' + tk(p.lp) + '</b></div>' +
            '<div><span>Other expense</span><b>' + tk(d.expense.total) + '</b></div>' +
            '<div><span>VAT collected</span><b>' + tk(d.kpi.vat) + '</b></div>');
    }

    function renderCash(d) {
        var cf = d.cash_flow, tot = cf.total_in + cf.total_out || 1;
        function group(title, rows, total, colors) {
            return '<div class="sd-cash-group"><h4>' + title + '<b>' + tk(total) + '</b></h4>' +
                rows.map(function (r, i) { return '<div class="sd-cash-row"><span><i style="display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:6px;background:' + colors[i] + '"></i>' + esc(r.name) + '</span><b>' + tk(r.amount) + '</b></div>'; }).join('') + '</div>';
        }
        var inC = [C.teal, C.blue, C.green], outC = [C.rose, C.amber, C.violet];
        var bar = '<div class="sd-cash-bar">' +
            cf['in'].map(function (r, i) { return r.amount > 0 ? '<i title="' + esc(r.name) + '" style="width:' + (r.amount / tot * 100) + '%;background:' + inC[i] + '"></i>' : ''; }).join('') +
            cf.out.map(function (r, i) { return r.amount > 0 ? '<i title="' + esc(r.name) + '" style="width:' + (r.amount / tot * 100) + '%;background:' + outC[i] + '"></i>' : ''; }).join('') + '</div>';
        $('#cashFlow').html(bar + group('Money in', cf['in'], cf.total_in, inC) + group('Money out', cf.out, cf.total_out, outC) +
            '<div class="sd-cash-net ' + (cf.net >= 0 ? 'pos' : 'neg') + '"><span>' + (cf.net >= 0 ? 'Net inflow' : 'Net outflow') + '</span><b>' + tk(Math.abs(cf.net)) + '</b></div>');
    }

    function renderStock(d) {
        var s = d.stock, $a = $('#stockAlerts').empty();
        if (!s.alerts.length) $a.append('<li class="ok-msg"><i class="bx bx-check-shield" style="font-size:20px"></i><span>No stock alert. Every item with a re-order level is above it.</span></li>');
        s.alerts.forEach(function (it) {
            var out = it.level === 'out';
            $a.append('<li><span class="sd-pill ' + it.level + '"><i class="bx ' + (out ? 'bx-error-circle' : 'bx-down-arrow-circle') + '"></i>' + (out ? 'Out' : 'Low') + '</span>' +
                '<div style="min-width:0"><strong>' + esc(it.name) + '</strong><small>' + (it.reorder ? 'Re-order level ' + n2(it.reorder) : 'No re-order level') + '</small></div>' +
                '<b>' + n2(it.qty) + ' ' + esc(it.uom) + '</b></li>');
        });
        var stores = s.stores;
        if (!stores.length) { empty('cStores', 'No store stock'); return; }
        ready('cStores');
        draw('cStores', {
            type: 'bar',
            data: { labels: stores.map(function (x) { return x.name; }), datasets: [{ label: 'Stock value', data: stores.map(function (x) { return x.value; }), backgroundColor: C.teal, borderRadius: 4, maxBarThickness: 40 }] },
            options: {
                plugins: {
                    legend: { display: false },
                    tooltip: $.extend(true, {}, tooltip, { callbacks: { label: function (c) { var x = stores[c.dataIndex]; return [' Value: ' + tkFull(x.value), ' Qty: ' + n2(x.qty)]; } } }),
                    datalabels: { display: true, anchor: 'end', align: 'end', color: INK, font: { size: 10.5, weight: 600 }, formatter: function (v) { return short(v); } }
                },
                layout: { padding: { top: 18 } },
                scales: { x: axisX, y: axisY(true) }
            }
        });
    }

    function renderExpense(d) {
        var heads = d.expense.heads;
        $('#expSub').text('Other expenses this period · ' + tk(d.expense.total));
        if (!heads.length) { empty('cExp', 'No expense in this period'); return; }
        ready('cExp');
        draw('cExp', {
            type: 'bar',
            data: { labels: heads.map(function (h) { return h.name.length > 20 ? h.name.slice(0, 19) + '…' : h.name; }), datasets: [{ label: 'Expense', data: heads.map(function (h) { return h.amount; }), backgroundColor: heads.map(function (h) { return h.name === 'Others' ? C.gray : C.rose; }), borderRadius: 4, barThickness: 14 }] },
            options: {
                indexAxis: 'y',
                plugins: { legend: { display: false }, tooltip: $.extend(true, {}, tooltip, { callbacks: { title: function (c) { return heads[c[0].dataIndex].name; }, label: function (c) { return ' ' + tkFull(c.parsed.x); } } }),
                    datalabels: { display: true, anchor: 'end', align: 'end', color: INK, font: { size: 10.5, weight: 600 }, formatter: function (v) { return short(v); } } },
                layout: { padding: { right: 36 } },
                scales: { x: { display: false, beginAtZero: true }, y: { grid: { display: false }, border: { display: false }, ticks: { color: INK } } }
            }
        });
    }

    function renderBranches(d) {
        var b = d.branches || [];
        if (b.length < 2) { $('#branchRow').prop('hidden', true); if (charts.cBranch) { charts.cBranch.destroy(); delete charts.cBranch; } return; }
        $('#branchRow').prop('hidden', false);
        ready('cBranch');
        draw('cBranch', {
            type: 'bar',
            data: {
                labels: b.map(function (x) { return x.branch; }), datasets: [
                    { label: 'Sales', data: b.map(function (x) { return x.sales; }), backgroundColor: C.teal, borderRadius: 4, maxBarThickness: 34 },
                    { label: 'Net collection', data: b.map(function (x) { return x.net_coll; }), backgroundColor: C.blue, borderRadius: 4, maxBarThickness: 34 },
                    { label: 'Due (end date)', data: b.map(function (x) { return x.due; }), backgroundColor: C.rose, borderRadius: 4, maxBarThickness: 34 }
                ]
            },
            options: { interaction: { mode: 'index', intersect: false }, plugins: { legend: { position: 'top', align: 'end', labels: { usePointStyle: true, boxWidth: 8, color: INK } }, tooltip: tooltip }, scales: { x: axisX, y: axisY(true) } }
        });
    }

    function renderCustomers(d) {
        var $t = $('#topCust').empty();
        if (!d.top_customers.length) { $t.append('<tr><td colspan="8" class="sd-empty" style="height:80px">No named customer bills in this period</td></tr>'); return; }
        d.top_customers.forEach(function (c, i) {
            var share = c.sales > 0 ? Math.max(0, Math.min(100, c.paid / c.sales * 100)) : 0;
            $t.append('<tr><td><span class="sd-rank">' + (i + 1) + '</span></td><td><strong>' + esc(c.name) + '</strong></td><td>' + esc(c.mobile || '—') + '</td>' +
                '<td class="r">' + c.bills + '</td><td class="r"><strong>' + tkFull(c.sales) + '</strong></td><td class="r">' + tkFull(c.paid) + '</td>' +
                '<td class="r">' + (c.due >= 0.5 ? '<span class="sd-due-badge">' + tkFull(c.due) + '</span>' : '—') + '</td>' +
                '<td><div class="sd-paid" title="' + share.toFixed(0) + '% paid"><i style="width:' + share + '%"></i></div></td></tr>');
        });
    }

    /* ---------- go ---------- */
    loadBranches();
})(jQuery);
