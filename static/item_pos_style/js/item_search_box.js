/*
 * item_search_box.js — the billing page's premium item search bar (amber/teal frame,
 * Bangla placeholder) for other pages that use the same #positem_name markup,
 * e.g. the Manual Delivery Chalan add / edit pages. Style only: no behaviour changes.
 * (Same rules as pos_history.js; that file stays on the billing pages.)
 */
(function () {
    'use strict';
    function css() {
        if (document.getElementById('pos-history-css') || document.getElementById('item-search-box-css')) { return; }
        var st = document.createElement('style');
        st.id = 'item-search-box-css';
        st.textContent = [
            /* ---------- item search box ---------- */
            /* frame: amber -> teal gradient border, warm white inside */
            'body .item_search-body:has(#positem_name), body .block_body .tb-pos .item_search-body:has(#positem_name){' +
                'height:50px !important;border:2px solid transparent !important;border-radius:14px !important;overflow:visible;' +
                'background:linear-gradient(#fffdf5,#fffdf5) padding-box,linear-gradient(100deg,#f5b93b 0%,#f2d472 45%,#5ec7b6 100%) border-box !important;' +
                'box-shadow:0 8px 22px -14px rgba(180,120,0,.55),0 0 0 4px rgba(245,185,59,.12) !important;transition:box-shadow .15s;}',
            'body .item_search-body:has(#positem_name:focus), body .block_body .tb-pos .item_search-body:has(#positem_name:focus){' +
                'background:linear-gradient(#fff,#fff) padding-box,linear-gradient(100deg,#0f766e 0%,#14b8a6 60%,#f5b93b 100%) border-box !important;' +
                'box-shadow:0 10px 26px -14px rgba(15,118,110,.6),0 0 0 4px rgba(20,184,166,.16) !important;}',
            /* left icon block */
            'body .item_search-body:has(#positem_name) .search-icon, body .block_body .tb-pos .item_search-body:has(#positem_name) .search-icon{' +
                'width:50px !important;border-radius:12px 0 0 12px !important;background:linear-gradient(160deg,#fbbf24,#f59e0b) !important;' +
                'display:flex !important;align-items:center;justify-content:center;transition:background .15s;}',
            'body .item_search-body:has(#positem_name) .search-icon i{color:#fff !important;font-size:22px !important;margin:0 !important;}',
            'body .item_search-body:has(#positem_name:focus) .search-icon, body .block_body .tb-pos .item_search-body:has(#positem_name:focus) .search-icon{background:linear-gradient(160deg,#14a394,#0f5f58) !important;}',
            /* the input */
            'body #positem_name, body .block_body .tb-pos .item_search-body #positem_name.pos_searchBox{' +
                'background:transparent !important;color:#10201d !important;font-size:15.5px !important;font-weight:600 !important;letter-spacing:.01em;' +
                'padding:0 16px !important;border:0 !important;box-shadow:none !important;outline:none !important;}',
            'body #positem_name:focus, body .block_body .tb-pos .item_search-body #positem_name.pos_searchBox:focus{background:transparent !important;}',
            'body #positem_name::placeholder{color:#a07a12 !important;font-weight:500 !important;opacity:1;}',
            'body #positem_name:focus::placeholder{color:#94a3b8 !important;}',
            /* mic block on the right */
            'body .item_search-body:has(#positem_name) .speech-icon{background:transparent !important;border-left:1px solid rgba(245,185,59,.35) !important;border-radius:0 12px 12px 0 !important;}',
            'body .item_search-body:has(#positem_name) .speech-icon:hover{background:#fff4d6 !important;}'
        ].join('\n');
        document.head.appendChild(st);
    }

    function prettySearchBox() {
        var i = document.getElementById('positem_name');
        if (!i) { return; }
        var ph = String(i.getAttribute('placeholder') || '');
        if (/^search\.*$/i.test(ph) || /^search item by name/i.test(ph)) {
            i.setAttribute('placeholder', 'আইটেম খুঁজুন: নাম / আইটেম নম্বর / বারকোড স্ক্যান করুন...');
        }
    }

    function init() { css(); prettySearchBox(); }
    if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', init); } else { init(); }
})();
