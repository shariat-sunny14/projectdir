# -*- coding: utf-8 -*-
"""Feature Doc seed: Reports Bank, Purchase Inventory, Supplier, Bank Statements, Local Purchase,
Manual Return Receive, Payment / Collection Managements, Service Charge, Store Transfer."""


def _report(link, title_en, title_bn, what, purpose, filters='From Date\nTo Date\nOrganization\nBranch', who='Branch Manager, Accounts, Admin',
            tips='', faq='', notes='', perm=None):
    """Report page er jonno ek-i dhoroner doc (filter -> search -> print)."""
    return {
        'link': link,
        'title': '%s (%s)' % (title_en, title_bn),
        'description': what,
        'purpose': purpose,
        'who_can_use': who,
        'steps': (
            'Step 1: মেনু থেকে রিপোর্ট পেজটি খুলুন।\n'
            'Step 2: Organization, Branch ও তারিখের রেঞ্জ (From Date - To Date) সিলেক্ট করুন।\n'
            'Step 3: প্রয়োজনে অন্যান্য ফিল্টার (যেমন Store, Customer, Supplier, User, Pay Mode) দিন।\n'
            'Step 4: Search / Show বাটনে ক্লিক করুন।\n'
            'Step 5: Summary ও Details দেখুন এবং Print বাটনে ক্লিক করে প্রিন্ট বা PDF করুন।'
        ),
        'required_fields': filters,
        'validation_rules': 'নিজের প্রতিষ্ঠান/ব্রাঞ্চের তথ্যই দেখা যায় (Super Admin সব প্রতিষ্ঠান দেখতে পারেন)। বাতিল (Cancel) বিল আলাদাভাবে হিসাব হয়।',
        'permissions': perm or 'এই রিপোর্ট পেজের অ্যাক্সেস User Setup & Access থেকে দেওয়া থাকতে হবে।',
        'common_mistakes': 'ভুল তারিখ বা ভুল ব্রাঞ্চ সিলেক্ট করে টাকা কম/বেশি মনে করা।',
        'troubleshooting': 'রিপোর্টে তথ্য না আসলে তারিখের রেঞ্জ বড় করুন এবং ফিল্টার খালি করে আবার দেখুন।',
        'tips': tips,
        'faq': faq,
        'important_notes': notes,
    }


DOCS = [
    # ================================================================== Reports Bank
    _report('/sales_report_services/', 'Sales Report', 'বিক্রয় রিপোর্ট',
            'নির্দিষ্ট সময়ে মোট বিক্রি, আইটেম অনুযায়ী বিক্রি, ডিসকাউন্ট, ভ্যাট, বাতিল ও নিট বিক্রি দেখা যায়। Summary ও Details দুই ধরনের রিপোর্ট আছে।',
            'দৈনিক/মাসিক বিক্রির অবস্থা জানা এবং কোন আইটেম বেশি বিক্রি হচ্ছে তা বোঝা।',
            perm='"Sales Report" পেজ অ্যাক্সেস; বিলিং ফর্ম থেকে "Sales Report Button Access"।'),
    _report('/collections_reports/', 'Collections Report', 'কালেকশন রিপোর্ট',
            'নির্দিষ্ট সময়ে বিল থেকে কত টাকা কোন পে-মোডে (Cash, bKash, Nagad, Card, Bank ইত্যাদি) আদায় হয়েছে, বকেয়া আদায়, রিফান্ড, খরচ ও নিট কালেকশন দেখা যায়।',
            'দিন শেষে ক্যাশ ও অন্যান্য মাধ্যমে আদায় মিলিয়ে দেখা।',
            perm='"Collections Report" পেজ অ্যাক্সেস; বিলিং ফর্ম থেকে "Collection Report Button Access"।',
            tips='Day Close করার আগে এই রিপোর্ট দেখে ক্যাশের সাথে মিলিয়ে নিন।'),
    _report('/due_reports/', 'Due Reports', 'বকেয়া রিপোর্ট',
            'কোন গ্রাহকের কোন ইনভয়েসে কত টাকা বকেয়া আছে তা দেখা যায় (নিবন্ধিত ও অনিবন্ধিত উভয় গ্রাহক)।',
            'বকেয়া আদায়ের তালিকা তৈরি ও ফলো-আপ করা।',
            perm='"Due Reports" পেজ অ্যাক্সেস; বিলিং ফর্ম থেকে "Due Report Button Access"।'),
    _report('/sales_due_collection_report/', 'Sales Due Collection Report', 'বিক্রয় বকেয়া আদায় রিপোর্ট',
            'নির্দিষ্ট সময়ে আগের বিলের বকেয়া থেকে কত টাকা আদায় হয়েছে তা বিল ও গ্রাহক অনুযায়ী দেখা যায়।',
            'বকেয়া আদায়ের অগ্রগতি পর্যবেক্ষণ করা।'),
    _report('/billing_report_dashboard_manager/', 'Billing Reports Dashboard', 'বিলিং রিপোর্ট ড্যাশবোর্ড',
            'এক পেজে বিক্রি, কালেকশন, বকেয়া, রিফান্ড, খরচ ও পে-মোড অনুযায়ী হিসাবের সারাংশ কার্ড ও টেবিল আকারে দেখা যায় এবং বিস্তারিত রিপোর্টে যাওয়া যায়।',
            'ম্যানেজারকে এক নজরে ব্যবসার অবস্থা দেখানো।'),
    _report('/seven_days_billing_status_view/', 'Seven Days Collections Status', 'সাত দিনের কালেকশন অবস্থা',
            'শেষ সাত দিনের প্রতিদিনের বিক্রি, কালেকশন, বকেয়া ও খরচ পাশাপাশি দেখা যায়।',
            'সাপ্তাহিক প্রবণতা বোঝা এবং কোন দিন কম/বেশি বিক্রি হয়েছে তা চিহ্নিত করা।'),
    _report('/billing_report_group_details/', 'Collections, Payment and Bank Info Details', 'কালেকশন, পেমেন্ট ও ব্যাংক তথ্যের বিস্তারিত',
            'নির্দিষ্ট সময়ের সব টাকা আসা-যাওয়া গ্রুপ আকারে দেখা যায়: বিল কালেকশন, সাপ্লায়ার পেমেন্ট, রেজিস্টার্ড ক্লায়েন্ট পেমেন্ট, বেতন ও লোন, অন্যান্য খরচ, ক্যারিং কস্ট, ইনভয়েস ছাড়া কালেকশন এবং ব্যাংক জমা। প্রতিটি গ্রুপে ক্লিক করে বিস্তারিত দেখা যায়।',
            'ক্যাশ ও ব্যাংকের পূর্ণ হিসাব এক জায়গায় দেখা।',
            perm='"Collections/Payment and Bank Info Details" পেজ অ্যাক্সেস; বিলিং ফর্ম থেকে "Collections/Payment and Bank Info Details Access"।'),
    _report('/item_consumption_report/', 'Consumption Report', 'আইটেম কনজাম্পশন রিপোর্ট',
            'নির্দিষ্ট সময়ে কোন আইটেম কত পরিমাণ ব্যবহার/বিক্রি হয়েছে তা Summary ও Details আকারে দেখা যায়।',
            'চাহিদা অনুযায়ী ক্রয় পরিকল্পনা করা।', filters='From Date\nTo Date\nOrganization\nStore'),
    _report('/re_order_item_list/', 'Re-Order Item List', 'রি-অর্ডার আইটেম তালিকা',
            'যেসব আইটেমের স্টক Item Setup এ দেওয়া Re-Order Qty এর সমান বা কম হয়ে গেছে তাদের তালিকা দেখা যায়।',
            'স্টক শেষ হওয়ার আগে সময়মতো মাল অর্ডার করা।', filters='Organization\nStore',
            tips='এই তালিকা থেকে সরাসরি Purchase Order তৈরি করা যায়।',
            notes='Item Setup এ Re-Order Qty না দিলে আইটেম এই তালিকায় আসে না।'),

    # ================================================================== Purchase Inventory
    {
        'link': '/add_purchase_order/',
        'title': 'How to Create a Purchase Order (কীভাবে পারচেজ অর্ডার তৈরি করবেন)',
        'description': 'সাপ্লায়ার বা যার কাছে চাহিদা পাঠানো হবে (Requisition To) তার জন্য আইটেম, পরিমাণ ও দামসহ পারচেজ অর্ডার/চাহিদাপত্র তৈরি করা হয়। Re-Order তালিকা থেকেও আইটেম আনা যায়।',
        'purpose': 'মাল কেনার আগে লিখিত অর্ডার দেওয়া এবং পরে রিসিভের সাথে মিলিয়ে দেখা।',
        'who_can_use': 'Purchase Officer, Store Keeper, Branch Manager',
        'steps': (
            'Step 1: Purchase Inventory > Purchase Requisition > Add New Purchase Order এ ক্লিক করুন।\n'
            'Step 2: Organization, Branch ও Requisition To (সাপ্লায়ার) সিলেক্ট করুন।\n'
            'Step 3: আইটেম সার্চ করে বা Re-Order তালিকা থেকে যোগ করুন।\n'
            'Step 4: প্রতিটি আইটেমের Qty ও Price দিন।\n'
            'Step 5: Save করুন; অনুমতি থাকলে Approve করুন।'
        ),
        'required_fields': 'Organization\nBranch\nRequisition To\nItem\nQty',
        'validation_rules': 'Requisition To সিলেক্ট না করলে সেভ হবে না।\nApprove হওয়া PO আর এডিট করা যায় না: "Already Approved!"।',
        'permissions': '"Add New Purchase Order" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'PO করেই স্টক বেড়েছে ভাবা; PO Receive না করা পর্যন্ত স্টক বাড়ে না।',
        'troubleshooting': '',
        'tips': 'Proposal Report প্রিন্ট করে সাপ্লায়ারকে পাঠান।',
        'faq': '',
        'important_notes': '',
    },
    {
        'link': '/purchase_order_list/',
        'title': 'How to Manage Purchase Order List (পারচেজ অর্ডার লিস্ট কীভাবে ব্যবহার করবেন)',
        'description': 'তৈরি হওয়া সব পারচেজ অর্ডার দেখা, এডিট, আইটেম ডিলিট, Approve ও Proposal Report প্রিন্ট করা যায়।',
        'purpose': 'অর্ডারের অবস্থা ট্র্যাক করা।',
        'who_can_use': 'Purchase Officer, Branch Manager, Admin',
        'steps': 'Step 1: Purchase Inventory > Purchase Requisition > Purchase Order List এ ক্লিক করুন।\nStep 2: তারিখ/সাপ্লায়ার দিয়ে PO খুঁজুন।\nStep 3: Edit দিয়ে সংশোধন বা Approve করুন।\nStep 4: Report দিয়ে প্রিন্ট করুন।',
        'required_fields': '',
        'validation_rules': 'Approve হওয়া PO এডিট করা যায় না।',
        'permissions': '"Purchase Order List" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/purchase_order_receive_list/',
        'title': 'How to Receive Purchase Order Items (কীভাবে পারচেজ অর্ডারের মাল রিসিভ করবেন)',
        'description': 'অনুমোদিত পারচেজ অর্ডারের বিপরীতে আসা মাল স্টোরে রিসিভ করা হয়। রিসিভ অনুমোদন হলে স্টক বাড়ে।',
        'purpose': 'অর্ডার অনুযায়ী মাল এসেছে কিনা মিলিয়ে স্টকে তোলা।',
        'who_can_use': 'Store Keeper, Purchase Officer',
        'steps': 'Step 1: Purchase Inventory > Purchase Requisition > Purchase Order Receive List এ ক্লিক করুন।\nStep 2: PO তালিকা থেকে অর্ডার সিলেক্ট করুন।\nStep 3: Store সিলেক্ট করে প্রতিটি আইটেমের রিসিভ পরিমাণ দিন।\nStep 4: Save/Approve করুন এবং রিপোর্ট প্রিন্ট করুন।',
        'required_fields': 'Purchase Order\nStore\nReceive Qty',
        'validation_rules': 'একবার Receive Approve হয়ে গেলে আবার পরিবর্তন করা যায় না: "Already PO Receive Approved!"।',
        'permissions': '"Purchase Order Receive List" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'ভুল স্টোরে রিসিভ করা।', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/purchase_order_return_list/',
        'title': 'How to Return Purchase Order Items (কীভাবে পারচেজ অর্ডারের মাল ফেরত দেবেন)',
        'description': 'রিসিভ হওয়া পারচেজ অর্ডারের মাল (নষ্ট/ভুল) সাপ্লায়ারকে ফেরত দেওয়া হয়। ফেরত অনুমোদন হলে স্টক কমে।',
        'purpose': 'ফেরত মালের হিসাব রাখা ও স্টক সঠিক রাখা।',
        'who_can_use': 'Store Keeper, Purchase Officer',
        'steps': 'Step 1: Purchase Inventory > Purchase Return & Receive > Purchase Return List এ ক্লিক করুন।\nStep 2: PO সিলেক্ট করুন।\nStep 3: প্রতিটি আইটেমের ফেরতের পরিমাণ দিন।\nStep 4: Save/Approve করুন।',
        'required_fields': 'Purchase Order\nStore\nReturn Qty',
        'validation_rules': 'ফেরত Approve হলে আর পরিবর্তন করা যায় না: "Already PO Returned Approved!"।',
        'permissions': '"Purchase Return List" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/po_return_receive_list/',
        'title': 'How to Receive Returned PO Items Back (ফেরত দেওয়া PO মাল আবার রিসিভ)',
        'description': 'সাপ্লায়ারকে ফেরত দেওয়া মাল বদলে/ঠিক করে আবার আসলে তা স্টোরে রিসিভ করা হয়।',
        'purpose': 'ফেরত-বদলি মাল স্টকে ফিরিয়ে আনা।',
        'who_can_use': 'Store Keeper, Purchase Officer',
        'steps': 'Step 1: Purchase Inventory > Purchase Return & Receive > Purchase Return Receive List এ ক্লিক করুন।\nStep 2: ফেরত হওয়া PO সিলেক্ট করুন।\nStep 3: রিসিভ পরিমাণ দিন।\nStep 4: Save/Approve করুন।',
        'required_fields': 'Purchase Order\nStore\nReceive Qty',
        'validation_rules': 'Approve হলে আর পরিবর্তন করা যায় না: "Already PO Return Receive Approved!"।',
        'permissions': '"Purchase Return Receive List" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },

    # ================================================================== Supplier Management
    {
        'link': '/supplier_opening_balance/',
        'title': 'How to Enter Supplier Opening Balance (কীভাবে সাপ্লায়ারের ওপেনিং ব্যালেন্স দেবেন)',
        'description': 'সফটওয়্যার চালুর আগে থেকে সাপ্লায়ারের কাছে যে টাকা পাওনা/দেনা আছে তা ওপেনিং ব্যালেন্স হিসাবে এন্ট্রি ও ডিলিট করা যায়।',
        'purpose': 'সাপ্লায়ারের লেজার শুরু থেকেই সঠিক রাখা।',
        'who_can_use': 'Accounts, Branch Manager, Admin',
        'steps': 'Step 1: Supplier Management > Suppliers Management > Supplier Opening Balance এ ক্লিক করুন।\nStep 2: Organization, Branch ও Supplier সিলেক্ট করুন।\nStep 3: টাকার পরিমাণ ও তারিখ দিন।\nStep 4: Save করুন।',
        'required_fields': 'Organization\nBranch\nSupplier\nAmount',
        'validation_rules': 'Organization, Branch ও Supplier সঠিক হতে হবে।',
        'permissions': '"Supplier Opening Balance" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'একই ব্যালেন্স দুইবার এন্ট্রি দেওয়া।',
        'troubleshooting': 'ভুল হলে লিস্ট থেকে Delete করে আবার দিন।',
        'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/supplier_client_payments_services/',
        'title': 'How to Pay Suppliers (কীভাবে সাপ্লায়ারকে টাকা পরিশোধ করবেন)',
        'description': 'সাপ্লায়ারের অনুমোদিত GRN গুলোর বকেয়া দেখে নির্দিষ্ট GRN এর বিপরীতে বা মোট টাকা পরিশোধ করা যায়। এক বা একাধিক পে-মোডে (Cash, Bank, bKash ইত্যাদি) টাকা দেওয়া যায়।',
        'purpose': 'সাপ্লায়ারের দেনা পরিশোধ ও কোন GRN এর টাকা দেওয়া হয়েছে তা হিসাব রাখা।',
        'who_can_use': 'Accounts, Cashier, Branch Manager',
        'steps': (
            'Step 1: Supplier Management > Suppliers Management > Supplier Client Payments এ ক্লিক করুন।\n'
            'Step 2: Organization, Branch ও Supplier সিলেক্ট করুন; বকেয়া GRN তালিকা আসবে।\n'
            'Step 3: যে GRN গুলোর টাকা দেবেন সেগুলো টিক দিয়ে প্রতিটির টাকা লিখুন।\n'
            'Step 4: মোট Pay Amount ও Pay Mode দিন (প্রয়োজনে একাধিক পে-মোড)।\n'
            'Step 5: Save করুন।'
        ),
        'required_fields': 'Organization\nBranch\nSupplier\nPay Amount\nPay Mode',
        'validation_rules': (
            'Pay Amount সঠিক সংখ্যা ও ০ এর বেশি হতে হবে।\n'
            'কোনো GRN এর পেমেন্ট তার বকেয়ার বেশি হতে পারবে না।\n'
            'টিক দেওয়া GRN গুলোর মোট টাকা Pay Amount এর সমান হতে হবে।\n'
            'Cash পেমেন্ট ব্রাঞ্চের Cash on Hand এর বেশি হতে পারবে না; বাকি টাকা অন্য পে-মোডে দিন।'
        ),
        'permissions': '"Supplier Client Payments" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'GRN টিক দিয়ে টাকা না লেখা।\nক্যাশে যথেষ্ট টাকা না থাকা।',
        'troubleshooting': '"GRN payment rows do not match" আসলে পেজ রিলোড করে আবার দিন।',
        'tips': 'পেমেন্টের আগে Suppliers Ledger Report দেখে বকেয়া নিশ্চিত হন।',
        'faq': '', 'important_notes': '',
    },
    _report('/suppliers_ledger_report_lists/', 'Suppliers Ledger Report', 'সাপ্লায়ার লেজার রিপোর্ট',
            'প্রতিটি সাপ্লায়ারের ওপেনিং ব্যালেন্স, GRN (ক্রয়), রিটার্ন, পেমেন্ট ও চলতি বকেয়া সারাংশ এবং বিস্তারিত লেজার আকারে দেখা যায়।',
            'কোন সাপ্লায়ারকে কত টাকা দিতে হবে তা জানা।', filters='Organization\nBranch\nSupplier\nFrom Date\nTo Date'),

    # ================================================================== Bank Statements
    {
        'link': '/bank_statement_list/',
        'title': 'How to Enter Bank Deposit / Withdraw (কীভাবে ব্যাংক জমা/উত্তোলন এন্ট্রি দেবেন)',
        'description': 'প্রতিষ্ঠানের ক্যাশ থেকে ব্যাংকে জমা বা ব্যাংক থেকে উত্তোলনের হিসাব এন্ট্রি, এডিট, ডিলিট এবং তালিকা দেখা যায়। দিন অনুযায়ী Cash on Hand ও দেখা যায়।',
        'purpose': 'ক্যাশ ও ব্যাংকের হিসাব আলাদা ও সঠিক রাখা।',
        'who_can_use': 'Accounts, Branch Manager, Cashier',
        'steps': 'Step 1: Bank Statements > Bank Services > Bank Statements এ ক্লিক করুন।\nStep 2: Add বাটনে ক্লিক করুন।\nStep 3: Organization, Branch, Bank, ধরন (Deposit/Withdraw), টাকা, Pay Method, তারিখ ও কারণ দিন।\nStep 4: Save করুন। ভুল হলে Edit/Delete করুন।',
        'required_fields': 'Organization\nBranch\nBank\nType\nAmount\nDate',
        'validation_rules': (
            'ক্যাশ থেকে জমা দিলে টাকা ব্রাঞ্চের Cash on Hand এর বেশি হতে পারবে না।\n'
            'টাকা সঠিক সংখ্যা হতে হবে এবং তারিখ YYYY-MM-DD ফরম্যাটে।\n'
            'Day Close হয়ে যাওয়া দিনের এন্ট্রি এডিট/ডিলিট করা যায় না, অথবা Day Close হওয়া দিনে নতুন তারিখ দেওয়া যায় না।'
        ),
        'permissions': '"Bank Statements" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'Day Close এ ব্যাংক জমা দেওয়ার পর আবার এখানে একই জমা এন্ট্রি দেওয়া (ডাবল হয়)।',
        'troubleshooting': 'ক্যাশ অপর্যাপ্ত মেসেজ আসলে আগে দিনের কালেকশন ঠিকমতো এন্ট্রি হয়েছে কিনা দেখুন।',
        'tips': '', 'faq': '',
        'important_notes': 'Day Close করার সময় দেওয়া ব্যাংক জমাও এই তালিকায় স্বয়ংক্রিয়ভাবে যোগ হয়।',
    },
    {
        'link': '/deposit_in_branch_statement_list/',
        'title': 'How to Send Cash to Main Branch (কীভাবে মেইন ব্রাঞ্চে টাকা জমা পাঠাবেন)',
        'description': 'সাব ব্রাঞ্চের ক্যাশ থেকে মেইন ব্রাঞ্চে টাকা জমা পাঠানোর এন্ট্রি দেওয়া ও তালিকা দেখা যায়। মেইন ব্রাঞ্চ পরে এই জমা রিসিভ করে।',
        'purpose': 'ব্রাঞ্চগুলোর মধ্যে নগদ টাকা স্থানান্তরের হিসাব রাখা।',
        'who_can_use': 'Branch Manager, Cashier (Sub Branch)',
        'steps': 'Step 1: Bank Statements > Bank Services > Deposited at Main Branch এ ক্লিক করুন।\nStep 2: Add বাটনে ক্লিক করুন।\nStep 3: Sub Branch (যেখান থেকে যাচ্ছে), Main Branch, টাকা, Pay Method, তারিখ ও কারণ দিন।\nStep 4: Save করুন।',
        'required_fields': 'Organization\nSub Branch\nMain Branch\nAmount\nDate',
        'validation_rules': 'Sub Branch ও Main Branch একই হতে পারবে না।\nক্যাশ থেকে পাঠালে টাকা সাব ব্রাঞ্চের Cash on Hand এর বেশি হতে পারবে না।',
        'permissions': '"Deposited at Main Branch" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '',
        'tips': 'Day Close এর সময় "Main Branch Deposit" ঘরে টাকা দিলেও এই জমা তৈরি হয়।',
        'faq': '', 'important_notes': '',
    },
    {
        'link': '/deposit_rec_in_branch_statement_list/',
        'title': 'How to Receive Branch Deposits (কীভাবে ব্রাঞ্চ থেকে আসা জমা রিসিভ করবেন)',
        'description': 'সাব ব্রাঞ্চ থেকে পাঠানো যে জমা এখনো রিসিভ হয়নি (Pending) তার তালিকা দেখে মেইন ব্রাঞ্চে রিসিভ করা যায় এবং রিসিভের তালিকা দেখা যায়।',
        'purpose': 'সাব ব্রাঞ্চ থেকে পাঠানো টাকা মেইন ব্রাঞ্চের ক্যাশে সঠিকভাবে তোলা।',
        'who_can_use': 'Branch Manager, Cashier (Main Branch)',
        'steps': 'Step 1: Bank Statements > Bank Services > Deposit received at Sub Branch এ ক্লিক করুন।\nStep 2: Pending জমার তালিকা দেখুন।\nStep 3: প্রাপ্ত জমার Receive বাটনে ক্লিক করে প্রাপ্ত টাকার পরিমাণ দিন।\nStep 4: Save করুন।',
        'required_fields': 'Deposit\nReceived Amount',
        'validation_rules': 'প্রাপ্ত টাকা ০ এর বেশি হতে হবে।\nইতিমধ্যে রিসিভ হওয়া জমা আবার রিসিভ করা যায় না।\nঅন্য ব্রাঞ্চে পাঠানো জমা এই ব্রাঞ্চ রিসিভ করতে পারে না।',
        'permissions': '"Deposit received at Sub Branch" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },

    # ================================================================== Local Purchase
    {
        'link': '/receive_stock_local_purchase/',
        'title': 'How to Receive Local Purchase (কীভাবে লোকাল পারচেজ রিসিভ করবেন)',
        'description': 'নিবন্ধিত গ্রাহক/স্থানীয় বিক্রেতার কাছ থেকে কেনা মাল (Local Purchase) আইটেম, পরিমাণ, দাম ও ব্যাচসহ স্টকে রিসিভ করা হয়। প্রয়োজনে সাথে সাথে টাকা পরিশোধ করা যায়।',
        'purpose': 'স্থানীয়ভাবে কেনা মাল স্টকে তোলা এবং বিক্রেতার পাওনা হিসাব রাখা।',
        'who_can_use': 'Store Keeper, Purchase Officer, Branch Manager',
        'steps': (
            'Step 1: Local Purchase Management > Local Purchase > Receive Local Purchase এ ক্লিক করুন।\n'
            'Step 2: Organization, Branch, Store ও Registered Client (বিক্রেতা) সিলেক্ট করুন।\n'
            'Step 3: আইটেম যোগ করে Qty, Price, Batch ও Expiry দিন।\n'
            'Step 4: প্রয়োজনে Pay Amount ও Pay Mode দিন।\n'
            'Step 5: Save করুন। অনুমোদনের পর স্টকে যোগ হবে।'
        ),
        'required_fields': 'Organization\nBranch\nStore\nRegistered Client\nItem\nQty\nPrice',
        'validation_rules': 'Registered Client সিলেক্ট বাধ্যতামূলক: "Registrations Client Not Found... Please Choose First"।\nApprove হওয়া LP এডিট করা যায় না।',
        'permissions': '"Receive Local Purchase" পেজ অ্যাক্সেস; বিলিং ফর্ম থেকে "Local Purchase (LP) Receive Button Access"।',
        'common_mistakes': 'বিক্রেতাকে আগে Customer Registration এ নিবন্ধন না করা।',
        'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/local_purchase_list_service/',
        'title': 'How to Manage Local Purchase List (লোকাল পারচেজ লিস্ট কীভাবে ব্যবহার করবেন)',
        'description': 'সব লোকাল পারচেজ দেখা, এডিট, Unapprove, Delete ও রিপোর্ট প্রিন্ট করা যায়।',
        'purpose': 'লোকাল পারচেজের অবস্থা ট্র্যাক ও ভুল সংশোধন করা।',
        'who_can_use': 'Purchase Officer, Branch Manager, Admin',
        'steps': 'Step 1: Local Purchase Management > Local Purchase > Local Purchase List এ ক্লিক করুন।\nStep 2: তারিখ/বিক্রেতা দিয়ে খুঁজুন।\nStep 3: Edit, Unapprove, Delete বা Report করুন।',
        'required_fields': '',
        'validation_rules': 'যে LP থেকে মাল ফেরত দেওয়া হয়েছে তা Delete বা Unapprove করা যায় না।\nApprove হওয়া LP এর আইটেম ডিলিট করতে আগে Unapprove করুন।',
        'permissions': '"Local Purchase List" পেজ; Delete: "Local Purchase Detele Btn Access"; Unapprove: "Local Purchase Unapproved Btn Access"।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/local_purchase_approval_list/',
        'title': 'How to Approve Local Purchase (কীভাবে লোকাল পারচেজ অনুমোদন করবেন)',
        'description': 'অনুমোদনের অপেক্ষায় থাকা লোকাল পারচেজের তালিকা দেখে যাচাই করে Approve করা যায়। Approve করলে মাল স্টকে যোগ হয়।',
        'purpose': 'স্থানীয় ক্রয়ের উপর ম্যানেজারের নিয়ন্ত্রণ রাখা।',
        'who_can_use': 'Branch Manager, Admin',
        'steps': 'Step 1: Local Purchase Management > Local Purchase > Local Purchase Approval এ ক্লিক করুন।\nStep 2: LP খুলে আইটেম ও দাম যাচাই করুন।\nStep 3: Approve করুন।',
        'required_fields': '',
        'validation_rules': 'একবার Approve হলে আবার Approve করা যায় না: "Already Approved!"।',
        'permissions': '"Local Purchase Approval" পেজ এবং "Local Purchase Approval Access" বাটন অ্যাক্সেস।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    _report('/lp_org_wise_details_reports/', 'Local Purchase Details Report', 'লোকাল পারচেজ বিস্তারিত রিপোর্ট',
            'প্রতিষ্ঠান অনুযায়ী নির্দিষ্ট সময়ের লোকাল পারচেজের আইটেম, পরিমাণ, দাম, পরিশোধ ও বকেয়া বিস্তারিত দেখা যায়।',
            'স্থানীয় ক্রয়ের হিসাব যাচাই করা।'),
    {
        'link': '/local_purchase_return_list/',
        'title': 'How to Return Local Purchase Items (কীভাবে লোকাল পারচেজের মাল ফেরত দেবেন)',
        'description': 'লোকাল পারচেজ থেকে কেনা মাল বিক্রেতাকে ফেরত দেওয়া এবং ফেরতের তালিকা দেখা যায়।',
        'purpose': 'ফেরত মাল স্টক থেকে বাদ দেওয়া ও বিক্রেতার হিসাব ঠিক রাখা।',
        'who_can_use': 'Store Keeper, Purchase Officer',
        'steps': 'Step 1: Local Purchase Management > Local Purchase Return > Local Purchase Return List এ ক্লিক করুন।\nStep 2: যে LP থেকে ফেরত দেবেন তা সিলেক্ট করুন।\nStep 3: আইটেমের ফেরতের পরিমাণ দিন।\nStep 4: Save করুন।',
        'required_fields': 'Local Purchase\nReturn Qty',
        'validation_rules': 'ফেরতের পরিমাণ LP থেকে কেনা অবশিষ্ট পরিমাণের বেশি হতে পারবে না।',
        'permissions': '"Local Purchase Return List" পেজ; বিলিং ফর্ম থেকে "Local Purchase (LP) Return Button Access"।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },

    # ================================================================== Manual Return Receive
    {
        'link': '/receive_new_manual_return/',
        'title': 'How to Receive Manual Return (কীভাবে ম্যানুয়াল রিটার্ন রিসিভ করবেন)',
        'description': 'ইনভয়েস ছাড়া (ম্যানুয়ালি) নিবন্ধিত গ্রাহকের কাছ থেকে ফেরত আসা মাল স্টোরে রিসিভ করা হয়। অনুমোদনের পর স্টকে যোগ হয়।',
        'purpose': 'বিলের সাথে যুক্ত নয় এমন ফেরত মালের হিসাব রাখা।',
        'who_can_use': 'Store Keeper, Branch Manager',
        'steps': 'Step 1: Manual Return Receive Management > Manual Return Receive > Receive New Manual Return এ ক্লিক করুন।\nStep 2: Organization, Branch, Store ও Registered Client সিলেক্ট করুন।\nStep 3: আইটেম যোগ করে Qty ও Price দিন।\nStep 4: Save করুন; অনুমতি থাকলে Approve করুন।',
        'required_fields': 'Organization\nBranch\nStore\nRegistered Client\nItem\nQty',
        'validation_rules': 'Registered Client সিলেক্ট বাধ্যতামূলক।\nApprove হলে আর এডিট বা আইটেম ডিলিট করা যায় না।',
        'permissions': '"Receive New Manual Return" পেজ; Approve: "Manual Return Rec. Approve Button"; বিলিং ফর্ম থেকে "Manually Item Ret. Rec. Button Access"।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/manual_return_receive_service/',
        'title': 'How to Manage Manual Return Receive List (ম্যানুয়াল রিটার্ন লিস্ট কীভাবে ব্যবহার করবেন)',
        'description': 'সব ম্যানুয়াল রিটার্ন রিসিভ দেখা, এডিট, Approve ও রিপোর্ট প্রিন্ট করা যায়।',
        'purpose': 'ফেরত মালের অবস্থা ট্র্যাক করা।',
        'who_can_use': 'Store Keeper, Branch Manager, Admin',
        'steps': 'Step 1: Manual Return Receive Management > Manual Return Receive > Manual Return Receive List এ ক্লিক করুন।\nStep 2: তারিখ দিয়ে খুঁজুন।\nStep 3: Edit/Approve/Report করুন।',
        'required_fields': '',
        'validation_rules': 'Approve হওয়া রিটার্ন এডিট করা যায় না।',
        'permissions': '"Manual Return Receive List" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },

    # ================================================================== Payment Managements
    {
        'link': '/opening_balance_manager_services/',
        'title': 'How to Enter Registered Client Opening Balance (কীভাবে নিবন্ধিত গ্রাহকের ওপেনিং ব্যালেন্স দেবেন)',
        'description': 'সফটওয়্যার চালুর আগে থেকে নিবন্ধিত গ্রাহকের যে বকেয়া/পাওনা আছে তা ওপেনিং ব্যালেন্স হিসাবে এন্ট্রি ও ডিলিট করা যায়।',
        'purpose': 'গ্রাহকের লেজার ও বকেয়া রিপোর্ট শুরু থেকেই সঠিক রাখা।',
        'who_can_use': 'Accounts, Branch Manager, Admin',
        'steps': 'Step 1: Payment Managements > Payment Management > Add New Reg. Opening Balance এ ক্লিক করুন।\nStep 2: গ্রাহক সার্চ করে সিলেক্ট করুন।\nStep 3: টাকার পরিমাণ ও তারিখ দিন।\nStep 4: Save করুন।',
        'required_fields': 'Organization\nRegistered Client\nAmount',
        'validation_rules': 'Organization ও Registration সঠিক হতে হবে।',
        'permissions': '"Add New Reg. Opening Balance" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': 'ভুল হলে তালিকা থেকে Delete করে আবার দিন।', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/reg_clients_payment_services/',
        'title': 'How to Pay Registered Clients (কীভাবে নিবন্ধিত গ্রাহককে টাকা পরিশোধ করবেন)',
        'description': 'নিবন্ধিত গ্রাহক/বিক্রেতার কাছ থেকে করা লোকাল পারচেজের (LP) বকেয়া দেখে নির্দিষ্ট LP এর বিপরীতে বা মোট টাকা পরিশোধ করা যায়।',
        'purpose': 'স্থানীয় বিক্রেতার পাওনা পরিশোধ ও হিসাব রাখা।',
        'who_can_use': 'Accounts, Cashier, Branch Manager',
        'steps': (
            'Step 1: Payment Managements > Payment Management > Reg. Clients Payment এ ক্লিক করুন।\n'
            'Step 2: Organization, Branch ও Registered Client সিলেক্ট করুন; বকেয়া LP তালিকা আসবে।\n'
            'Step 3: যে LP গুলোর টাকা দেবেন সেগুলো টিক দিয়ে টাকা লিখুন।\n'
            'Step 4: মোট Pay Amount ও Pay Mode দিন।\n'
            'Step 5: Save করুন।'
        ),
        'required_fields': 'Organization\nBranch\nRegistered Client\nPay Amount\nPay Mode',
        'validation_rules': (
            'Pay Amount ০ এর বেশি হতে হবে।\n'
            'কোনো LP এর পেমেন্ট তার বকেয়ার বেশি হতে পারবে না; টিক দেওয়া LP গুলোর মোট Pay Amount এর সমান হতে হবে।\n'
            'Cash পেমেন্ট Cash on Hand এর বেশি হতে পারবে না।\n'
            'শুধু শেষ ১ মাসের পেমেন্ট ডিলিট করা যায়।'
        ),
        'permissions': '"Reg. Clients Payment" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '"LP payment list is not complete" আসলে পেজ রিলোড করুন।', 'tips': '', 'faq': '', 'important_notes': '',
    },

    # ================================================================== Collection Managements
    {
        'link': '/reg_clients_collections_services/',
        'title': 'How to Collect Due from Registered Clients (কীভাবে নিবন্ধিত গ্রাহকের বকেয়া আদায় করবেন)',
        'description': 'একজন নিবন্ধিত গ্রাহকের সব বকেয়া ইনভয়েস একসাথে দেখে মোট টাকা আদায় করা যায়; টাকা পুরনো ইনভয়েস থেকে ক্রমানুসারে সমন্বয় হয়। গ্রাহক যদি সাপ্লায়ারও হন, তার GRN পাওনার সাথে সমন্বয় করার সুবিধাও আছে।',
        'purpose': 'অনেক ইনভয়েসের বকেয়া এক এন্ট্রিতে আদায় করা।',
        'who_can_use': 'Cashier, Accounts, Branch Manager',
        'steps': (
            'Step 1: Collection Managements > Collection Management > Reg. Clients Collections এ ক্লিক করুন।\n'
            'Step 2: Organization, Branch ও গ্রাহক সিলেক্ট করুন; বকেয়া ইনভয়েসের তালিকা ও মোট বকেয়া আসবে।\n'
            'Step 3: আদায়ের টাকা ও Pay Mode দিন (প্রয়োজনে একাধিক পে-মোড)।\n'
            'Step 4: সাপ্লায়ারের GRN এর সাথে সমন্বয় করলে Supplier সিলেক্ট করে GRN টিক দিন।\n'
            'Step 5: Save করুন।'
        ),
        'required_fields': 'Organization\nBranch\nRegistered Client\nCollection Amount\nPay Mode',
        'validation_rules': 'Collection Amount ০ এর বেশি হতে হবে।\nGRN টিক দিলে Supplier সিলেক্ট বাধ্যতামূলক, একই GRN দুইবার টিক দেওয়া যাবে না এবং GRN এর বকেয়ার বেশি দেওয়া যাবে না।\nRefund দিয়ে সাপ্লায়ার GRN পরিশোধ করা যায় না।',
        'permissions': '"Reg. Clients Collections" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/without_inv_collection_services/',
        'title': 'How to Take Collection Without Invoice (কীভাবে ইনভয়েস ছাড়া কালেকশন নেবেন)',
        'description': 'কোনো ইনভয়েসের সাথে যুক্ত নয় এমন টাকা গ্রহণ (যেমন অগ্রিম, অন্যান্য আয়) বা ফেরত এন্ট্রি দেওয়া যায়।',
        'purpose': 'বিল ছাড়া আসা টাকার হিসাব ক্যাশ ও রিপোর্টে রাখা।',
        'who_can_use': 'Cashier, Accounts, Branch Manager',
        'steps': 'Step 1: Collection Managements > Collection Management > Without Invoice Collections এ ক্লিক করুন।\nStep 2: গ্রাহক/বিবরণ, টাকা ও Pay Mode দিন (প্রয়োজনে একাধিক)।\nStep 3: Save করুন।',
        'required_fields': 'Collection Amount\nPay Mode',
        'validation_rules': 'টাকার পরিমাণ দিতে হবে।\nফেরতের ক্ষেত্রে Cash অংশ Cash on Hand এর বেশি হতে পারবে না।\nশুধু আজকের তারিখের এন্ট্রি ডিলিট করা যায়।',
        'permissions': '"Without Invoice Collections" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '"Pay mode rows do not match" আসলে পেজ রিলোড করুন।', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/lists_of_without_invoice_collections/',
        'title': 'Without Invoice Collection List (ইনভয়েস ছাড়া কালেকশনের তালিকা)',
        'description': 'ইনভয়েস ছাড়া নেওয়া সব কালেকশন তারিখ অনুযায়ী দেখা ও আজকের এন্ট্রি ডিলিট করা যায়।',
        'purpose': 'ইনভয়েস ছাড়া কালেকশনের হিসাব যাচাই করা।',
        'who_can_use': 'Cashier, Accounts, Branch Manager',
        'steps': 'Step 1: Collection Managements > Collection Management > Without Invoice Collection Lists এ ক্লিক করুন।\nStep 2: তারিখ দিয়ে খুঁজুন।\nStep 3: প্রয়োজনে আজকের ভুল এন্ট্রি Delete করুন।',
        'required_fields': 'From Date\nTo Date',
        'validation_rules': 'শুধু আজকের তারিখের কালেকশন ডিলিট করা যায়: "Only Present Date Collection Transaction Can Be Deleted"।',
        'permissions': '"Without Invoice Collection Lists" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },

    # ================================================================== Service Charge
    {
        'link': '/service_charge_payment/',
        'title': 'How to Pay Software Service Charge (কীভাবে সফটওয়্যার সার্ভিস চার্জ পরিশোধ করবেন)',
        'description': 'প্রতিষ্ঠানের মাসিক সফটওয়্যার সার্ভিস চার্জ মাস অনুযায়ী (আংশিক বা পূর্ণ) পরিশোধ এন্ট্রি, রিসিট প্রিন্ট এবং Software Admin কর্তৃক অনুমোদন (Approve) করা হয়। কোন মাস পরিশোধ হয়েছে ও কত বাকি তা দেখা যায়।',
        'purpose': 'সার্ভিস চার্জ সময়মতো পরিশোধ করা; বকেয়া থাকলে লগইন বন্ধ হয়ে যেতে পারে।',
        'who_can_use': 'Admin (প্রতিষ্ঠান), Super Admin (অনুমোদন)',
        'steps': (
            'Step 1: Service Charge Payment > Service Charge Pay > Add Service Charge Payment এ ক্লিক করুন।\n'
            'Step 2: Organization ও Service Year সিলেক্ট করুন; পরিশোধিত ও বাকি মাস দেখা যাবে।\n'
            'Step 3: পরিশোধ করতে চাওয়া মাসগুলো সিলেক্ট করুন এবং Pay Amount ও Pay Mode দিন।\n'
            'Step 4: Save করুন এবং রিসিট প্রিন্ট করুন।\n'
            'Step 5: Super Admin তালিকা থেকে পেমেন্ট Approve করবেন (একসাথে অনেকগুলোও করা যায়)।'
        ),
        'required_fields': 'Organization\nService Year\nMonth\nPay Amount',
        'validation_rules': (
            'Pay Amount ০ এর বেশি হতে হবে এবং মোট বকেয়ার বেশি হতে পারবে না।\n'
            'পুরো পরিশোধিত মাস আবার পরিশোধ করা যায় না।\n'
            'Approve হওয়া পেমেন্ট ডিলিট করা যায় না।'
        ),
        'permissions': '"Add Service Charge Payment" পেজ অ্যাক্সেস; Approve শুধু Super Admin।',
        'common_mistakes': 'পেমেন্ট এন্ট্রি দিয়ে অনুমোদনের জন্য Software Admin কে না জানানো।',
        'troubleshooting': 'লগইনে "Missing approved or passed service charge" আসলে বকেয়া মাস পরিশোধ করে Approve করিয়ে নিন।',
        'tips': '', 'faq': '', 'important_notes': '',
    },

    # ================================================================== Store Transfer
    {
        'link': '/add_new_store_transfer_services/',
        'title': 'How to Transfer Stock Between Stores (কীভাবে এক স্টোর থেকে অন্য স্টোরে মাল পাঠাবেন)',
        'description': 'এক স্টোর থেকে অন্য স্টোরে (একই বা ভিন্ন ব্রাঞ্চে) আইটেম ও পরিমাণসহ মাল স্থানান্তর করা হয়। Approve হলে উৎস স্টোর থেকে স্টক কমে এবং গন্তব্য স্টোরে বাড়ে।',
        'purpose': 'গোডাউন থেকে শোরুম বা এক ব্রাঞ্চ থেকে আরেক ব্রাঞ্চে মাল পাঠানোর হিসাব রাখা।',
        'who_can_use': 'Store Keeper, Branch Manager',
        'steps': 'Step 1: Store Transfer Services > Store Transfer > Add New Store Transfer এ ক্লিক করুন।\nStep 2: From Store ও To Store সিলেক্ট করুন।\nStep 3: আইটেম যোগ করে পরিমাণ দিন।\nStep 4: Save করুন; অনুমতি থাকলে Approve করুন।',
        'required_fields': 'Organization\nFrom Store\nTo Store\nItem\nQty',
        'validation_rules': 'Approve হওয়া ট্রান্সফার এডিট বা আইটেম ডিলিট করা যায় না: "Already Approved!"।\nউৎস স্টোরে পর্যাপ্ত স্টক থাকতে হবে।',
        'permissions': '"Add New Store Transfer" পেজ; Approve: "Store Transfer Approve Button"; বিলিং ফর্ম থেকে "Store Transfer Button Access"।',
        'common_mistakes': 'From ও To স্টোর উল্টো সিলেক্ট করা।', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/stock_store_transfer_list_services/',
        'title': 'How to Manage Store Transfer List (স্টোর ট্রান্সফার লিস্ট কীভাবে ব্যবহার করবেন)',
        'description': 'সব স্টোর ট্রান্সফার দেখা, এডিট, Approve ও রিপোর্ট প্রিন্ট করা যায়।',
        'purpose': 'স্থানান্তরের অবস্থা ট্র্যাক করা।',
        'who_can_use': 'Store Keeper, Branch Manager, Admin',
        'steps': 'Step 1: Store Transfer Services > Store Transfer > Store Transfer List এ ক্লিক করুন।\nStep 2: তারিখ দিয়ে খুঁজুন।\nStep 3: Edit দিয়ে Draft ট্রান্সফার সংশোধন/Approve করুন এবং Report প্রিন্ট করুন।',
        'required_fields': '',
        'validation_rules': 'Approve হওয়া ট্রান্সফার এডিট করা যায় না।',
        'permissions': '"Store Transfer List" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
]
