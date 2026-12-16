# -*- coding: utf-8 -*-
"""Feature Doc seed: Billing Operation module (stock, opening stock, GRN, expense, chalan, carrying cost)."""

DOCS = [
    # ------------------------------------------------------------------ Stock List
    {
        'link': '/stock_list_service/',
        'title': 'How to Check Stock List (কীভাবে স্টক লিস্ট দেখবেন)',
        'description': 'স্টোর অনুযায়ী প্রতিটি আইটেমের বর্তমান স্টক (পরিমাণ), দাম ও মোট মূল্য দেখা যায় এবং স্টক রিপোর্ট প্রিন্ট করা যায়।',
        'purpose': 'কোন স্টোরে কোন আইটেম কত পরিমাণ আছে তা জানা, কম স্টক চিহ্নিত করা এবং স্টকের মোট মূল্য দেখা।',
        'who_can_use': 'Store Keeper, Branch Manager, Admin',
        'steps': (
            'Step 1: Billing Operation > Stock Services > Stock List এ ক্লিক করুন।\n'
            'Step 2: Organization, Branch ও Store সিলেক্ট করুন।\n'
            'Step 3: প্রয়োজনে আইটেমের নাম/কোড দিয়ে সার্চ করুন।\n'
            'Step 4: রিপোর্ট প্রিন্ট করতে Report/Print বাটনে ক্লিক করুন।'
        ),
        'required_fields': 'Organization\nStore',
        'validation_rules': 'নিজের প্রতিষ্ঠানের এবং অ্যাক্সেস দেওয়া স্টোরের স্টকই দেখা যায়।',
        'permissions': '"Stock List" পেজ অ্যাক্সেস এবং User Setup > Store Access এ স্টোর দেওয়া থাকতে হবে।',
        'common_mistakes': 'ভুল Store সিলেক্ট করে স্টক কম/বেশি মনে করা।',
        'troubleshooting': 'স্টক না মিললে Item Wise Stock Details দেখে কোন লেনদেনে (বিল, চালান, GRN, ট্রান্সফার, রিকন্সিলিয়েশন) পরিবর্তন হয়েছে তা মিলিয়ে নিন। প্রয়োজনে Stock Reconciliation করুন।',
        'tips': 'মাসে অন্তত একবার ফিজিক্যাল স্টকের সাথে মিলিয়ে দেখুন।',
        'faq': 'Q: Board Store এ বিল করার পর স্টক কমেনি কেন?\nA: Board Store এ ডেলিভারি চালান করার পর স্টক কমে।',
        'important_notes': 'Opening Stock, GRN, Local Purchase, Manual Return শুধু Approve হলে স্টকে যোগ হয়।',
    },
    # ------------------------------------------------------------------ Item Wise Stock Details
    {
        'link': '/item_wise_stock_report_view/',
        'title': 'How to See Item Wise Stock Details (আইটেম অনুযায়ী স্টকের বিস্তারিত)',
        'description': 'একটি আইটেমের স্টক কোথা থেকে এসেছে এবং কোথায় গেছে (Opening Stock, GRN, Local Purchase, বিক্রি/চালান, রিটার্ন, ট্রান্সফার, রিকন্সিলিয়েশন) তারিখ অনুযায়ী বিস্তারিত দেখা যায়।',
        'purpose': 'স্টকের গরমিল খুঁজে বের করা এবং প্রতিটি আইটেমের আসা-যাওয়ার পূর্ণ হিসাব দেখা।',
        'who_can_use': 'Store Keeper, Branch Manager, Accounts, Admin',
        'steps': (
            'Step 1: Billing Operation > Stock Services > Item Wise Stock Details এ ক্লিক করুন।\n'
            'Step 2: Organization, Store ও আইটেম সিলেক্ট করুন।\n'
            'Step 3: তারিখের রেঞ্জ দিয়ে Search করুন।\n'
            'Step 4: প্রতিটি লেনদেনের ইন/আউট ও চলতি ব্যালেন্স দেখুন; প্রয়োজনে প্রিন্ট করুন।'
        ),
        'required_fields': 'Store\nItem',
        'validation_rules': '',
        'permissions': '"Item Wise Stock Details" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'তারিখের রেঞ্জ ছোট রেখে Opening ব্যালেন্স না বোঝা।',
        'troubleshooting': 'কোনো লাইন না দেখালে আইটেম ঐ স্টোরে কখনো আসেনি কিনা দেখুন।',
        'tips': 'Stock List এ সংখ্যা সন্দেহজনক হলে প্রথমে এই রিপোর্ট দেখুন।',
        'faq': '',
        'important_notes': '',
    },
    # ------------------------------------------------------------------ Stock Reconciliation
    {
        'link': '/stock_reconciliation_service/',
        'title': 'How to Do Stock Reconciliation (কীভাবে স্টক রিকন্সিলিয়েশন করবেন)',
        'description': 'সিস্টেমের স্টক ও ফিজিক্যাল স্টকের পার্থক্য ঠিক করতে আইটেম অনুযায়ী স্টক যোগ (Add), বিয়োগ (Subtract), নষ্ট (Damaged) বা মেয়াদোত্তীর্ণ (Expiry Stock Out) হিসাবে সমন্বয় করা হয়। প্রতিটি আইটেমের আলাদা টাইপ দেওয়া যায়; ভিন্ন টাইপ থাকলে পুরো রিকন্সিলিয়েশন "Mixed" হিসাবে দেখায়।',
        'purpose': 'স্টক সঠিক রাখা এবং নষ্ট/মেয়াদোত্তীর্ণ মালের হিসাব আলাদা করে রাখা।',
        'who_can_use': 'Store Keeper, Branch Manager, Admin',
        'steps': (
            'Step 1: Billing Operation > Stock Services > Stock Reconciliation এ ক্লিক করুন (লিস্ট পেজ খুলবে)।\n'
            'Step 2: নতুন করতে Add বাটনে ক্লিক করুন।\n'
            'Step 3: Organization, Branch ও Store সিলেক্ট করুন।\n'
            'Step 4: আইটেম সার্চ করে যোগ করুন; প্রতিটি আইটেমে Reconciliation Type (Add / Subtract / Damaged / Expiry Stock Out) ও Qty দিন।\n'
            'Step 5: Description লিখুন।\n'
            'Step 6: Save করুন (Draft থাকবে)। অনুমতি থাকলে Approve করুন; Approve করলে স্টক পরিবর্তন হবে।'
        ),
        'required_fields': 'Organization\nBranch\nStore\nItem\nReconciliation Type (প্রতিটি আইটেমে)\nQty',
        'validation_rules': (
            'প্রতিটি আইটেমে Reconciliation Type সিলেক্ট বাধ্যতামূলক।\n'
            'Qty অবশ্যই ০ এর বেশি হতে হবে।\n'
            'Subtract, Damaged ও Expiry এর মোট পরিমাণ বর্তমান স্টকের বেশি হতে পারবে না (একই আইটেম দুই লাইনে থাকলে যোগ করে চেক হয়)। Add এর ক্ষেত্রে সীমা নেই।\n'
            'Approve হয়ে গেলে আর এডিট/আইটেম ডিলিট করা যাবে না: "Already Approved!"।'
        ),
        'permissions': '"Stock Reconciliation" পেজ অ্যাক্সেস লাগবে। Approve করতে Stock Configuration এর "Stock Recon Approve Button" লাগবে।',
        'common_mistakes': 'ভুল টাইপ দেওয়া (যেমন নষ্ট মালকে Subtract)।\nভুল Store সিলেক্ট করা।',
        'troubleshooting': 'Approve বাটন না দেখালে Admin কে Stock Recon Approve Button অ্যাক্সেস দিতে বলুন।',
        'tips': 'নষ্ট ও মেয়াদোত্তীর্ণ মাল আলাদা টাইপে দিলে রিপোর্টে লসের কারণ পরিষ্কার বোঝা যায়।',
        'faq': 'Q: Save করলেই কি স্টক বদলায়?\nA: না, Approve করার পর স্টক বদলায়।',
        'important_notes': 'রিকন্সিলিয়েশন অনুমোদনের পর নোটিফিকেশন যায় এবং Item Wise Stock Details এ লেনদেন দেখা যায়।',
    },
    # ------------------------------------------------------------------ Item Barcode
    {
        'link': '/item_wise_barcode_services/',
        'title': 'How to Print Item Barcodes (কীভাবে আইটেমের বারকোড প্রিন্ট করবেন)',
        'description': 'আইটেম অনুযায়ী বারকোড লেবেল তৈরি ও একসাথে অনেকগুলো (Bulk) প্রিন্ট করা যায়। লেবেলে আইটেমের নাম, কোড ও দাম থাকে।',
        'purpose': 'বিলিংয়ের সময় বারকোড স্ক্যান করে দ্রুত আইটেম যোগ করা।',
        'who_can_use': 'Store Keeper, Admin',
        'steps': (
            'Step 1: Billing Operation > Stock Services > Item Barcode এ ক্লিক করুন।\n'
            'Step 2: Organization ও আইটেম সার্চ করে সিলেক্ট করুন।\n'
            'Step 3: কতগুলো লেবেল লাগবে সেই সংখ্যা দিন।\n'
            'Step 4: Generate/Print বাটনে ক্লিক করে বারকোড প্রিন্ট করুন।'
        ),
        'required_fields': 'Item\nLabel Qty',
        'validation_rules': '',
        'permissions': '"Item Barcode" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'প্রিন্টারের লেবেল সাইজ ঠিক না করে প্রিন্ট করা।',
        'troubleshooting': 'বারকোড স্ক্যান না হলে প্রিন্ট কোয়ালিটি ও স্ক্যানারের সেটিং দেখুন।',
        'tips': 'নতুন মাল GRN করার পরই বারকোড প্রিন্ট করে লাগিয়ে রাখুন।',
        'faq': '',
        'important_notes': '',
    },
    # ------------------------------------------------------------------ Opening Stock
    {
        'link': '/opening_stock/',
        'title': 'How to Manage Opening Stock List (ওপেনিং স্টক লিস্ট কীভাবে ব্যবহার করবেন)',
        'description': 'সফটওয়্যার চালুর সময় বা নতুন স্টোরে যে প্রারম্ভিক স্টক দেওয়া হয়েছে তার তালিকা। এখান থেকে দেখা, এডিট, Approve, Unapprove, Delete ও রিপোর্ট প্রিন্ট করা যায়।',
        'purpose': 'প্রারম্ভিক স্টক সঠিকভাবে এন্ট্রি ও অনুমোদন করা, যাতে পরবর্তী সব হিসাব সঠিক থাকে।',
        'who_can_use': 'Store Keeper, Branch Manager, Admin',
        'steps': (
            'Step 1: Billing Operation > Opening Stock > Opening Stock List এ ক্লিক করুন।\n'
            'Step 2: তারিখ/স্টোর দিয়ে ফিল্টার করুন।\n'
            'Step 3: Edit দিয়ে Draft এন্ট্রি সংশোধন করুন এবং অনুমতি থাকলে Approve করুন।\n'
            'Step 4: ভুল Approve হলে Unapprove করুন, প্রয়োজনে Delete করুন।\n'
            'Step 5: Report বাটনে ক্লিক করে প্রিন্ট করুন।'
        ),
        'required_fields': '',
        'validation_rules': (
            'Approve হওয়া ওপেনিং স্টকের আইটেম ডিলিট করা যাবে না; আগে Unapprove করতে হবে।\n'
            'ইতিমধ্যে Unapproved হলে আবার Unapprove হবে না।\n'
            'Unapprove/Delete করলে ঐ স্টক স্টোর থেকে বাদ হয়ে যায়।'
        ),
        'permissions': '"Opening Stock List" পেজ অ্যাক্সেস। Approve: "Opening Stock Approve Button"; Delete: "Opening Stock Delete Button Access"; Unapprove: "Opening Stock Unapproved Button Access"।',
        'common_mistakes': 'আইটেমের পরিমাণ এন্ট্রি করে Approve করতে ভুলে যাওয়া, ফলে স্টকে দেখা যায় না।',
        'troubleshooting': 'Delete/Unapprove বাটন না দেখালে Admin থেকে Stock Configuration অ্যাক্সেস নিন।',
        'tips': 'Approve করার আগে রিপোর্ট প্রিন্ট করে ফিজিক্যাল স্টকের সাথে মিলিয়ে নিন।',
        'faq': 'Q: ওপেনিং স্টক কতবার দেওয়া যায়?\nA: একই স্টোরে একই আইটেম একবারই ওপেনিং স্টকে দেওয়া যায়; পরে মাল আসলে GRN/Local Purchase ব্যবহার করুন।',
        'important_notes': '',
    },
    {
        'link': '/add_opening_stock_service/',
        'title': 'How to Add New Opening Stock (কীভাবে নতুন ওপেনিং স্টক যোগ করবেন)',
        'description': 'একটি স্টোরে আইটেমগুলোর প্রারম্ভিক পরিমাণ, ক্রয়মূল্য, ব্যাচ নম্বর ও মেয়াদের তারিখ সহ ওপেনিং স্টক এন্ট্রি করা হয়।',
        'purpose': 'সফটওয়্যার চালুর দিনে দোকানে থাকা মাল সিস্টেমে তোলা।',
        'who_can_use': 'Store Keeper, Branch Manager, Admin',
        'steps': (
            'Step 1: Billing Operation > Opening Stock > Add New Opening Stock এ ক্লিক করুন।\n'
            'Step 2: Organization, Branch ও Current Store সিলেক্ট করুন।\n'
            'Step 3: আইটেম সার্চ করে যোগ করুন।\n'
            'Step 4: প্রতিটি আইটেমে Qty, Price, Batch No (প্রয়োজনে Auto Batch) ও Expiry Date দিন।\n'
            'Step 5: Save করুন। অনুমতি থাকলে Approve টিক দিয়ে সেভ করলে সাথে সাথে স্টকে যোগ হবে।'
        ),
        'required_fields': 'Organization\nBranch\nCurrent Store\nItem\nQty\nPrice',
        'validation_rules': 'একই স্টোরে একই আইটেম আগে থেকে ওপেনিং স্টকে থাকলে আবার যোগ করা যাবে না: "This Item already exists in this Store"।',
        'permissions': '"Add New Opening Stock" পেজ অ্যাক্সেস; Approve করতে "Opening Stock Approve Button"।',
        'common_mistakes': 'ভুল Store সিলেক্ট করা।\nক্রয়মূল্য না দেওয়া, ফলে প্রফিট রিপোর্ট ভুল আসে।',
        'troubleshooting': '"already exists" মেসেজ আসলে Opening Stock List থেকে পুরনো এন্ট্রি এডিট করুন।',
        'tips': 'অনেক আইটেম থাকলে স্টোর অনুযায়ী ভাগ করে এন্ট্রি দিন।',
        'faq': '',
        'important_notes': 'Approve না হওয়া পর্যন্ত ওপেনিং স্টক বিলিংয়ে ব্যবহারযোগ্য নয়।',
    },
    # ------------------------------------------------------------------ GRN (Without PO)
    {
        'link': '/stock_receive_without_grn_list/',
        'title': 'How to Manage GRN List (গুডস রিসিভ নোট লিস্ট কীভাবে ব্যবহার করবেন)',
        'description': 'সাপ্লায়ার থেকে আসা মালের রিসিভ (GRN, Purchase Order ছাড়া) তালিকা। এখান থেকে GRN দেখা, এডিট, Approve, Unapprove, Delete, রিটার্ন ও প্রিন্ট করা যায়।',
        'purpose': 'সাপ্লায়ার থেকে কেনা মাল স্টকে তোলা এবং সাপ্লায়ারের পাওনা (Due) হিসাব রাখা।',
        'who_can_use': 'Store Keeper, Purchase Officer, Branch Manager, Admin',
        'steps': (
            'Step 1: Billing Operation > Without GRN > Good Receive Note Without (GRN) List এ ক্লিক করুন।\n'
            'Step 2: তারিখ/সাপ্লায়ার দিয়ে GRN খুঁজুন।\n'
            'Step 3: Draft GRN এডিট করে Approve করুন (অনুমতি থাকলে)।\n'
            'Step 4: ভুল হলে Unapprove বা Delete করুন।\n'
            'Step 5: Report বাটনে প্রিন্ট করুন।'
        ),
        'required_fields': '',
        'validation_rules': (
            'যে GRN থেকে মাল রিটার্ন করা হয়েছে সেটি Delete বা Unapprove করা যাবে না।\n'
            'Approve হওয়া GRN এর আইটেম ডিলিট করা যাবে না; আগে Unapprove করুন।\n'
            'ইতিমধ্যে Unapproved GRN আবার Unapprove হবে না।'
        ),
        'permissions': 'পেজ অ্যাক্সেস ছাড়াও Approve: "GRN Approve Button", Delete: "GRN Delete Button Access", Unapprove: "GRN Unapproved Button Access"।',
        'common_mistakes': 'GRN Approve না করে রেখে দেওয়া, ফলে স্টক ও সাপ্লায়ার Due দেখায় না।',
        'troubleshooting': 'Delete করতে না পারলে দেখুন GRN থেকে রিটার্ন হয়েছে কিনা।',
        'tips': 'সাপ্লায়ারের ইনভয়েস নম্বর GRN এ লিখে রাখুন, পরে মেলাতে সুবিধা হয়।',
        'faq': '',
        'important_notes': 'Approve হওয়া GRN এর টাকা Supplier Client Payments থেকে পরিশোধ করা হয়।',
    },
    {
        'link': '/add_receive_stock_withoutgrn/',
        'title': 'How to Add a New GRN (কীভাবে নতুন GRN এন্ট্রি করবেন)',
        'description': 'সাপ্লায়ার থেকে আসা মাল আইটেম, পরিমাণ, বোনাস পরিমাণ, ক্রয়মূল্য, ডিসকাউন্ট %, ব্যাচ ও মেয়াদসহ স্টকে রিসিভ করা হয়। প্রতিটি লাইনে আলাদা স্টোর দেওয়া যায়। প্রয়োজনে ঐ সময়েই সাপ্লায়ারকে টাকা দেওয়া যায়।',
        'purpose': 'ক্রয় করা মাল সঠিক দামে স্টকে তোলা এবং সাপ্লায়ারের হিসাব আপডেট করা।',
        'who_can_use': 'Store Keeper, Purchase Officer, Branch Manager',
        'steps': (
            'Step 1: Billing Operation > Without GRN > Add New Good Receive Note Without (GRN) এ ক্লিক করুন।\n'
            'Step 2: Organization, Branch, Supplier ও Current Store সিলেক্ট করুন।\n'
            'Step 3: আইটেম সার্চ করে যোগ করুন।\n'
            'Step 4: প্রতিটি আইটেমে Qty, Bonus Qty, Price, Discount %, Batch No ও Expiry Date দিন।\n'
            'Step 5: প্রয়োজনে Pay Amount ও Pay Mode দিন।\n'
            'Step 6: Save করুন; অনুমতি থাকলে Approve করে সেভ করলে সাথে সাথে স্টকে যোগ হবে।'
        ),
        'required_fields': 'Organization\nBranch\nSupplier\nCurrent Store\nItem\nQty\nPrice\nBatch No (প্রতিষ্ঠানে Batch বাধ্যতামূলক হলে)',
        'validation_rules': (
            'কমপক্ষে ১টি আইটেম লাগবে: "Add Atleast 1 (One) Item First"।\n'
            'Supplier সিলেক্ট বাধ্যতামূলক।\n'
            'Current Store ও প্রতিটি লাইনের Store ঠিক থাকতে হবে।\n'
            'প্রতিষ্ঠানে "GRN without batch" বন্ধ থাকলে প্রতিটি আইটেমে Batch No বাধ্যতামূলক।'
        ),
        'permissions': '"Add New Good Receive Note Without (GRN)" পেজ অ্যাক্সেস; বিলিং ফর্ম থেকে "Good Rec. Note (GRN) Button Access"।',
        'common_mistakes': 'বোনাস পরিমাণ Qty তে যোগ করে দেওয়া।\nভুল সাপ্লায়ার সিলেক্ট করা।',
        'troubleshooting': 'Batch এর এরর এলে Batch No দিন অথবা Auto Batch ব্যবহার করুন।\nCash Session বাধ্যতামূলক হলে দিন Close থাকলে সেভ হবে না।',
        'tips': 'আইটেমের ক্রয়মূল্য ঠিক দিলে প্রফিট ও ফিক্সড অ্যাসেট রিপোর্ট সঠিক আসে।',
        'faq': 'Q: GRN এবং Purchase Order এর পার্থক্য কী?\nA: Purchase Order হলো অর্ডার/চাহিদাপত্র; GRN হলো সরাসরি মাল রিসিভ (PO ছাড়া)।',
        'important_notes': '',
    },
    {
        'link': '/grn_app_details_report_services/',
        'title': 'GRN Approved Details Report (অনুমোদিত GRN এর বিস্তারিত রিপোর্ট)',
        'description': 'নির্দিষ্ট সময়ে অনুমোদিত (Approved) সব GRN এর আইটেম অনুযায়ী বিস্তারিত তথ্য (সাপ্লায়ার, আইটেম, পরিমাণ, দাম, মোট টাকা) দেখা ও প্রিন্ট করা যায়।',
        'purpose': 'ক্রয়ের বিস্তারিত হিসাব যাচাই ও অডিট করা।',
        'who_can_use': 'Purchase Officer, Accounts, Branch Manager, Admin',
        'steps': 'Step 1: Billing Operation > Without GRN > GRN Details Approved Details Report এ ক্লিক করুন।\nStep 2: Organization, তারিখের রেঞ্জ ও প্রয়োজনে Supplier সিলেক্ট করুন।\nStep 3: Search করুন এবং Print দিন।',
        'required_fields': 'From Date\nTo Date',
        'validation_rules': 'শুধু Approved GRN রিপোর্টে আসে।',
        'permissions': 'রিপোর্ট পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'Draft GRN রিপোর্টে খোঁজা।',
        'troubleshooting': 'GRN না দেখালে সেটি Approve হয়েছে কিনা দেখুন।',
        'tips': 'মাসিক ক্রয় হিসাবের জন্য Summary রিপোর্টের সাথে মিলিয়ে নিন।',
        'faq': '',
        'important_notes': '',
    },
    {
        'link': '/grn_app_summary_report_services/',
        'title': 'GRN Approved Summary Report (অনুমোদিত GRN এর সারাংশ রিপোর্ট)',
        'description': 'নির্দিষ্ট সময়ে অনুমোদিত GRN গুলোর GRN অনুযায়ী সারাংশ (মোট টাকা, পরিশোধ, বকেয়া) দেখা ও প্রিন্ট করা যায়।',
        'purpose': 'সংক্ষেপে মোট ক্রয় ও সাপ্লায়ারের পাওনা জানা।',
        'who_can_use': 'Purchase Officer, Accounts, Branch Manager, Admin',
        'steps': 'Step 1: Billing Operation > Without GRN > GRN Details Approved Summary Report এ ক্লিক করুন।\nStep 2: Organization ও তারিখের রেঞ্জ দিন।\nStep 3: Search করুন এবং Print দিন।',
        'required_fields': 'From Date\nTo Date',
        'validation_rules': 'শুধু Approved GRN রিপোর্টে আসে।',
        'permissions': 'রিপোর্ট পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '',
        'troubleshooting': '',
        'tips': '',
        'faq': '',
        'important_notes': '',
    },
    # ------------------------------------------------------------------ Without GRN Return
    {
        'link': '/without_grn_returned_list/',
        'title': 'How to Return Items to Supplier from GRN (কীভাবে GRN এর মাল সাপ্লায়ারকে ফেরত দেবেন)',
        'description': 'অনুমোদিত GRN থেকে নষ্ট, ভুল বা অতিরিক্ত মাল সাপ্লায়ারকে ফেরত দেওয়া এবং ফেরতের তালিকা দেখা যায়।',
        'purpose': 'সাপ্লায়ারকে ফেরত দেওয়া মাল স্টক থেকে বাদ দেওয়া এবং সাপ্লায়ারের পাওনা কমানো।',
        'who_can_use': 'Store Keeper, Purchase Officer, Branch Manager',
        'steps': (
            'Step 1: Billing Operation > Without GRN Return > Without GRN Return List এ ক্লিক করুন।\n'
            'Step 2: যে GRN থেকে ফেরত দেবেন সেটি খুঁজে Return বাটনে ক্লিক করুন।\n'
            'Step 3: প্রতিটি আইটেমের ফেরতের পরিমাণ ও স্টোর দিন।\n'
            'Step 4: Submit করুন।'
        ),
        'required_fields': 'GRN\nReturn Qty\nStore',
        'validation_rules': 'প্রতিটি লাইনের Store তথ্য থাকতে হবে।\nফেরতের পরিমাণ রিসিভ পরিমাণের বেশি হতে পারবে না।',
        'permissions': '"Without GRN Return List" পেজ অ্যাক্সেস; বিলিং ফর্ম থেকে "GRN Return Button Access"।',
        'common_mistakes': 'ভুল স্টোর থেকে ফেরত দেওয়া।',
        'troubleshooting': 'GRN তালিকায় না এলে GRN Approve হয়েছে কিনা দেখুন।',
        'tips': '',
        'faq': 'Q: ফেরতের পর GRN Delete করা যায়?\nA: না, ফেরত হওয়া GRN Delete বা Unapprove করা যায় না।',
        'important_notes': '',
    },
    # ------------------------------------------------------------------ Others Expense
    {
        'link': '/rent_others_expense_list/',
        'title': 'How to Add and Manage Others Expense (কীভাবে অন্যান্য খরচ যোগ ও পরিচালনা করবেন)',
        'description': 'দোকান ভাড়া, বিদ্যুৎ বিল, চা-নাস্তা, পরিবহন ইত্যাদি দৈনন্দিন খরচ এন্ট্রি, এডিট, ডিলিট ও তালিকা দেখা যায়। বিলের সাথে নেওয়া Carrying + Lifting Cost ও এখানে দেখা যায়।',
        'purpose': 'সব খরচ এক জায়গায় রাখা, যাতে ক্যাশ অন হ্যান্ড, Day Close ও Profit & Loss রিপোর্ট সঠিক থাকে।',
        'who_can_use': 'Cashier, Branch Manager, Accounts',
        'steps': (
            'Step 1: Billing Operation > Others Expense > Others Expense List এ ক্লিক করুন।\n'
            'Step 2: Add Expense বাটনে ক্লিক করুন।\n'
            'Step 3: Organization/Branch, তারিখ, খরচের কারণ (Reason), টাকা ও Pay Mode দিন।\n'
            'Step 4: Save করুন।\n'
            'Step 5: ভুল হলে লিস্ট থেকে Edit বা Delete করুন।'
        ),
        'required_fields': 'Expense Reason\nAmount\nDate\nPay Mode',
        'validation_rules': (
            'Amount সঠিক সংখ্যা ও ০ এর বেশি হতে হবে, Reason খালি রাখা যাবে না।\n'
            'বাতিল হওয়া খরচ পরিবর্তন করা যায় না।\n'
            'কোনো ইনভয়েসের সাথে যুক্ত খরচ (Carrying Cost) এখান থেকে নয়, ঐ ইনভয়েস থেকে পরিবর্তন করতে হবে।\n'
            'যে দিনের Day Close হয়ে গেছে সেই দিনের খরচ এডিট/ডিলিট করা যাবে না; আগে Accounts > Day Close থেকে দিনটি Reopen করুন।'
        ),
        'permissions': '"Others Expense List" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'ভুল তারিখে খরচ এন্ট্রি করা।\nকারণ অস্পষ্ট লেখা।',
        'troubleshooting': 'এডিট করতে না দিলে মেসেজে কারণ দেখুন (Day Close, ইনভয়েসের খরচ ইত্যাদি)।',
        'tips': 'একই ধরনের খরচে একই Reason নাম ব্যবহার করুন, Expense Register রিপোর্টে সহজে দেখা যায়।',
        'faq': 'Q: খরচ এডিট করলে ক্যাশ কি ঠিক হয়?\nA: হ্যাঁ, ঐ তারিখের Cash on Hand স্বয়ংক্রিয়ভাবে সমন্বয় হয়।',
        'important_notes': '',
    },
    # ------------------------------------------------------------------ Delivery Chalan
    {
        'link': '/delivery_chalan_services/',
        'title': 'How to Create a Delivery Chalan (কীভাবে ডেলিভারি চালান করবেন)',
        'description': 'বিক্রি হওয়া মাল গ্রাহককে ডেলিভারি দেওয়ার জন্য ইনভয়েস থেকে চালান তৈরি করা হয়। আংশিক ডেলিভারি (কয়েক বারে) করা যায়। এছাড়া ইনভয়েস ছাড়া Manual Delivery Chalan (Draft, Save, Approve) তৈরি করা যায়। চালান করার সময় স্টোর থেকে স্টক কমে।',
        'purpose': 'কোন বিলের কতটুকু মাল ডেলিভারি হয়েছে ও কতটুকু বাকি তা ট্র্যাক করা এবং স্টক সঠিক রাখা।',
        'who_can_use': 'Store Keeper, Delivery Man, Branch Manager',
        'steps': (
            'Step 1: Billing Operation > Delivery Chalan > Delivery Chalan List এ ক্লিক করুন।\n'
            'Step 2: ইনভয়েস খুঁজে Delivery/Update বাটনে ক্লিক করুন।\n'
            'Step 3: প্রতিটি আইটেমে কত পরিমাণ এখন ডেলিভারি হবে (Delivery Qty) ও স্টোর দিন।\n'
            'Step 4: Driver/ঠিকানা তথ্য প্রয়োজনে দিন এবং Save করুন।\n'
            'Step 5: চালান প্রিন্ট করুন।\n'
            'Step 6 (Manual Chalan): Manual Delivery Chalan থেকে আইটেম যোগ করে Draft রাখুন বা Save করুন; Approve না হলে Approval Pending লিস্টে যাবে।'
        ),
        'required_fields': 'Invoice\nDelivery Qty\nStore',
        'validation_rules': (
            'ডেলিভারির পরিমাণ বাকি (Pending) পরিমাণের বেশি হতে পারবে না।\n'
            'সব আইটেম আগেই ডেলিভারি হয়ে গেলে বা Qty 0 হলে সেভ হবে না।\n'
            'Modified Item ইনভয়েসে ডেলিভারি পরিমাণ বিক্রির পরিমাণের বেশি হলে আগে ডেলিভারি ইতিহাস মুছে নতুন চালান করতে হবে।'
        ),
        'permissions': '"Delivery Chalan List" পেজ অ্যাক্সেস; বিলিং ফর্ম থেকে "Delivery Chalan Button Access"। Manual চালানের জন্য "Manual Chalan Approve & Print Access Btn", "Approve Pending List Btn Access", "Manual Delivery Chalan UnAppr. Btn Access"।',
        'common_mistakes': 'ভুল স্টোর থেকে ডেলিভারি দেওয়া।\nপুরো মাল না দিয়েও পুরো পরিমাণ লিখে দেওয়া।',
        'troubleshooting': 'স্টক কম থাকলে চালান আটকালে আগে GRN/Store Transfer দিয়ে স্টক আনুন।\nভুল চালানের আইটেম ডিলিট করে আবার দিন।',
        'tips': 'আংশিক ডেলিভারির ক্ষেত্রে প্রতিবার আলাদা চালান প্রিন্ট করে গ্রাহকের স্বাক্ষর নিন।',
        'faq': 'Q: Grocery/Pharmacy বিলেও কি চালান লাগে?\nA: না, ঐ টেমপ্লেটে বিল সেভের সময়ই স্টক কমে। চালান মূলত Board Store এর জন্য।',
        'important_notes': '',
    },
    {
        'link': '/pending_approval_manual_chalan/',
        'title': 'How to Approve Pending Manual Chalan (কীভাবে অপেক্ষমান ম্যানুয়াল চালান অনুমোদন করবেন)',
        'description': 'যেসব Manual Delivery Chalan এখনো অনুমোদিত হয়নি তাদের তালিকা। এখান থেকে চালান দেখে Approve ও Print করা অথবা অনুমোদিত চালান Unapprove করা যায়।',
        'purpose': 'ইনভয়েস ছাড়া বের হওয়া মালের উপর ম্যানেজারের নিয়ন্ত্রণ রাখা।',
        'who_can_use': 'Branch Manager, Admin',
        'steps': (
            'Step 1: Billing Operation > Delivery Chalan > Approval Pending Manual Chalan List এ ক্লিক করুন।\n'
            'Step 2: চালান খুলে আইটেম ও পরিমাণ যাচাই করুন।\n'
            'Step 3: Approve & Print বাটনে ক্লিক করুন।\n'
            'Step 4: ভুল অনুমোদন হলে Unapprove করুন (ডেলিভারি বিবরণ থাকলেই কেবল সম্ভব)।'
        ),
        'required_fields': '',
        'validation_rules': 'ইতিমধ্যে Unapproved চালান আবার Unapprove হবে না।\nযে চালানে কোনো ডেলিভারি বিবরণ নেই তা Unapprove করা যায় না।',
        'permissions': '"Approval Pending Manual Chalan List" পেজ, "Approve Pending List Btn Access", "Manual Chalan Approve & Print Access Btn" এবং Unapprove এর জন্য "Manual Delivery Chalan UnAppr. Btn Access" / "UnApprove Chalan List Btn Access"।',
        'common_mistakes': 'যাচাই না করে Approve করা।',
        'troubleshooting': 'বাটন না দেখালে উপরের Button Access গুলো চেক করুন।',
        'tips': '',
        'faq': '',
        'important_notes': '',
    },
    # ------------------------------------------------------------------ Stock Configuration
    {
        'link': 'GRNAPPROVEBTN',
        'title': 'Stock Configuration Button Access (স্টক অনুমোদন ও ডিলিট বাটন অ্যাক্সেস)',
        'description': 'Stock Configuration টাইপের ফিচারগুলো পেজ নয়, বাটনের অনুমতি: Stock Recon Approve Button, Opening Stock Approve Button, Opening Stock Delete Button Access, Opening Stock Unapproved Button Access, GRN Approve Button, GRN Delete Button Access এবং GRN Unapproved Button Access।',
        'purpose': 'স্টক বাড়ানো/কমানোর মতো সংবেদনশীল কাজ (Approve, Unapprove, Delete) শুধু দায়িত্বপ্রাপ্ত ইউজারকে দেওয়া।',
        'who_can_use': 'Admin, Super Admin',
        'navigation': 'Security Access Control > Security Setup > User Setup & Access > Access',
        'steps': 'Step 1: User Setup & Access এ গিয়ে ইউজারের Access খুলুন।\nStep 2: Billing Operation > Stock Configuration অংশে প্রয়োজনীয় বাটন টিক দিন।\nStep 3: Save করুন।',
        'required_fields': '',
        'validation_rules': 'অ্যাক্সেস না থাকলে সংশ্লিষ্ট পেজে Approve/Delete/Unapprove বাটন দেখা যায় না এবং সার্ভারও কাজটি আটকে দেয়।',
        'permissions': 'User Setup & Access পেজের অনুমতি থাকা Admin।',
        'common_mistakes': 'সব ইউজারকে Delete/Unapprove অ্যাক্সেস দেওয়া।',
        'troubleshooting': '',
        'tips': 'Approve ও Delete আলাদা ব্যক্তিকে দিলে নিয়ন্ত্রণ ভালো থাকে।',
        'faq': '',
        'important_notes': '',
    },
    # ------------------------------------------------------------------ Carrying Cost
    {
        'link': '/carrying_cost_payment_services/',
        'title': 'How to Pay Carrying Cost (কীভাবে ক্যারিং কস্ট পরিশোধ করবেন)',
        'description': 'মাল পরিবহনের জন্য গাড়ি/ড্রাইভারকে দেওয়া ক্যারিং কস্ট (ভাড়া) এন্ট্রি, এডিট, ডিলিট ও তালিকা দেখা যায়।',
        'purpose': 'পরিবহন খরচ আলাদা করে রাখা এবং ক্যাশ ও Day Close হিসাব সঠিক রাখা।',
        'who_can_use': 'Cashier, Branch Manager, Accounts',
        'steps': (
            'Step 1: Billing Operation > Carrying Cost Pay Manager > Carrying Cost Pay Services এ ক্লিক করুন।\n'
            'Step 2: Add/Pay বাটনে ক্লিক করুন।\n'
            'Step 3: তারিখ, Driver/বিবরণ (Descriptions), টাকা ও Pay Mode দিন।\n'
            'Step 4: Save করুন। ভুল হলে লিস্ট থেকে Edit/Delete করুন।'
        ),
        'required_fields': 'Bill Date\nDescriptions\nAmount\nPay Mode',
        'validation_rules': (
            'Amount সঠিক সংখ্যা হতে হবে, Descriptions খালি রাখা যাবে না, তারিখ YYYY-MM-DD ফরম্যাটে।\n'
            'Day Close হয়ে যাওয়া দিনের পেমেন্ট এডিট/ডিলিট করা যাবে না।\n'
            'বাতিল পেমেন্ট পরিবর্তন করা যাবে না।'
        ),
        'permissions': '"Carrying Cost Pay Services" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'বিলের সাথে নেওয়া Carrying Cost আবার এখানে আলাদা করে দেওয়া (ডাবল হয়ে যায়)।',
        'troubleshooting': 'ডিলিট আটকালে ঐ দিনের Day Close অবস্থা দেখুন।',
        'tips': '',
        'faq': '',
        'important_notes': '',
    },
]
