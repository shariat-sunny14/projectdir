# -*- coding: utf-8 -*-
"""Feature Doc seed: Billing module (Billing Service + Billing Configuration).

Each dict = one feature_documentation row. 'link' = feature_list.feature_page_link
(page link ba button access code) diye feature / type / module khuje neya hoy.
'navigation' na dile Module > Type > Feature naam diye nije toiri hoy.
"""

DOCS = [
    # ------------------------------------------------------------------ Add New Bill
    {
        'link': '/item_pos_billing/',
        'title': 'How to Create a New Bill (কীভাবে নতুন বিল তৈরি করবেন)',
        'description': 'বিলিং ফর্ম থেকে গ্রাহকের জন্য নতুন ইনভয়েস (বিল) তৈরি করা হয়। আইটেম সার্চ/বারকোড দিয়ে আইটেম যোগ, পরিমাণ ও দাম ঠিক করা, ডিসকাউন্ট ও ভ্যাট দেওয়া, এক বা একাধিক পে-মোডে (Cash, bKash, Nagad, Card, Bank ইত্যাদি) পেমেন্ট নেওয়া এবং সেভ করার পর রিসিট প্রিন্ট করা যায়। প্রতিষ্ঠানের টেমপ্লেট অনুযায়ী (Board / Grocery / Pharmacy / Sanitary) ফর্মের ডিজাইন আলাদা হয়।',
        'purpose': 'দ্রুত ও নির্ভুলভাবে বিক্রি রেকর্ড করা, গ্রাহকের কাছ থেকে টাকা গ্রহণ বা বকেয়া (Due) হিসাব রাখা এবং স্টক, ক্যাশ ও রিপোর্টে বিক্রির তথ্য স্বয়ংক্রিয়ভাবে যোগ করা।',
        'who_can_use': 'Cashier, Sales Man, Branch Manager, Admin',
        'steps': (
            'Step 1: Billing > Billing Service > Add New Bill এ ক্লিক করুন।\n'
            'Step 2: Organization, Branch এবং Cash Point / Store ঠিক আছে কিনা দেখুন (একাধিক Cash Point থাকলে নিজেরটা সিলেক্ট করুন)।\n'
            'Step 3: গ্রাহকের ধরন সিলেক্ট করুন: General, Register (নিবন্ধিত গ্রাহক), Non-Register অথবা B2B Client। Register/B2B হলে নাম বা মোবাইল দিয়ে সার্চ করে গ্রাহক সিলেক্ট করুন।\n'
            'Step 4: আইটেম সার্চ বক্সে নাম/কোড লিখুন অথবা বারকোড স্ক্যান করুন, তারপর আইটেম সিলেক্ট করুন।\n'
            'Step 5: প্রতিটি লাইনে Store, Qty, UoM ও Price ঠিক করুন; প্রয়োজনে আইটেম-ভিত্তিক ডিসকাউন্ট দিন।\n'
            'Step 6: ফেরত আসা মাল একই বিলে নিতে চাইলে সেই লাইনে Return টিক দিন (Return লাইনের পরিমাণ মাইনাস হিসাবে গণ্য হয় এবং স্টকে ফেরত যায়)।\n'
            'Step 7: নিচে Gross Discount, VAT/Tax, Carrying Cost (Buyer/Seller) ও Driver তথ্য প্রয়োজন অনুযায়ী দিন।\n'
            'Step 8: Payment অংশে Pay Mode ও টাকার পরিমাণ লিখুন। একাধিক পে-মোডে টাকা নিলে নতুন পেমেন্ট সারি যোগ করুন। bKash/Nagad হলে মোবাইল নম্বর ও রেফারেন্স দিন।\n'
            'Step 9: Save বাটনে ক্লিক করুন। সেভ হলে ইনভয়েস নম্বর তৈরি হবে এবং রিসিট প্রিন্ট অপশন আসবে।'
        ),
        'required_fields': 'Organization\nBranch\nCash Point / Store\nCustomer Type\nCustomer Name ও Mobile Number\nকমপক্ষে ১টি আইটেম\nQty\nPrice\nPay Mode (টাকা নিলে)',
        'validation_rules': (
            'কমপক্ষে একটি আইটেম যোগ না করলে বিল সেভ হবে না।\n'
            'ব্রাঞ্চে Negative Stock অনুমতি না থাকলে স্টকের চেয়ে বেশি পরিমাণ বিক্রি করা যাবে না; পুরো বিল বাতিল হয়ে যাবে।\n'
            'প্রতিষ্ঠানে Due অনুমতি বন্ধ থাকলে (Due collection Allow & Discount Policy) বকেয়া রেখে বিল করা যাবে না: "Due Payment Is Not Allowed!"\n'
            'Accounts এ Cash Session বাধ্যতামূলক হলে আগের দিন Day Close ও আজকের দিন Open না করে বিল করা যাবে না।\n'
            'একই বাটনে দুইবার ক্লিক করলে দ্বিতীয়বার সেভ আটকানো হয় (ডাবল বিল হবে না)।'
        ),
        'permissions': 'User Setup & Access থেকে "Add New Bill" পেজ ও "Billing Form Button Access" দেওয়া থাকতে হবে। Customer Reg., Delivery Chalan, Reward Point ইত্যাদি বাটন আলাদা Button Access দিয়ে নিয়ন্ত্রিত।',
        'common_mistakes': 'ভুল Store থেকে আইটেম বিক্রি করা।\nRegister গ্রাহক সিলেক্ট না করে General হিসাবে বিল করা, ফলে গ্রাহকের লেজারে বকেয়া দেখা যায় না।\nপেমেন্টের পরিমাণ না লিখে সেভ করা, ফলে পুরো টাকা Due হয়ে যায়।\nbKash/Card পেমেন্টকে Cash হিসাবে নেওয়া।',
        'troubleshooting': 'আইটেম সার্চে না আসলে Item Setup এ আইটেমটি Active আছে কিনা এবং ঐ Store এ স্টক আছে কিনা দেখুন।\n"Day not opened" বা অনুরূপ মেসেজ আসলে Accounts > Day Close থেকে দিন Open করুন।\nভুল পে-মোডে টাকা নিলে Billing > Payment Correction থেকে ঠিক করুন।\nবিল সেভ হওয়ার পর আইটেম বদলাতে Post Order Update ব্যবহার করুন।',
        'tips': 'ঘন ঘন বিক্রি হওয়া আইটেম Favorite এ রাখুন, এক ক্লিকে যোগ করা যাবে।\nবারকোড স্ক্যানার ব্যবহার করলে আইটেম সরাসরি লাইনে চলে আসে।\nRegister গ্রাহকের পূর্বের কেনাকাটার ইতিহাস Customer History বাটনে দেখা যায়।',
        'faq': 'Q: Board Store বিলে স্টক কখন কমে?\nA: Board Store এ মাল ডেলিভারি চালান (Delivery Chalan) করার সময় স্টক কমে। Grocery/Pharmacy বিলে সেভ করার সাথে সাথেই স্টক কমে।\nQ: একই বিলে দুই ধরনের পেমেন্ট নেওয়া যাবে?\nA: হ্যাঁ, একাধিক পেমেন্ট সারি যোগ করে Cash + bKash এভাবে নেওয়া যায়।\nQ: ফেরত মাল বিক্রির চেয়ে বেশি হলে কী হবে?\nA: পার্থক্যের টাকা স্বয়ংক্রিয়ভাবে Refund হিসাবে ক্যাশ থেকে ফেরত দেখানো হয়।',
        'important_notes': 'বিল সেভ হলে ক্যাশ, স্টক (টেমপ্লেট অনুযায়ী), কালেকশন রিপোর্ট ও Accounts লেজারে স্বয়ংক্রিয়ভাবে হিসাব যোগ হয়। বিল মুছে ফেলার কোনো অপশন নেই; ভুল হলে Cancel বা Post Order Update ব্যবহার করুন।',
    },
    # ------------------------------------------------------------------ Invoice List
    {
        'link': '/invoice_list/',
        'title': 'How to Use Invoice List (ইনভয়েস লিস্ট কীভাবে ব্যবহার করবেন)',
        'description': 'তৈরি হওয়া সব ইনভয়েস তারিখ, ইনভয়েস নম্বর, গ্রাহক বা মোবাইল নম্বর দিয়ে খুঁজে দেখা, রিসিট আবার প্রিন্ট করা এবং বিলের বিস্তারিত (আইটেম, পেমেন্ট, বকেয়া, বাতিল অবস্থা) দেখা যায়।',
        'purpose': 'পুরনো বিল দ্রুত খুঁজে বের করা, গ্রাহককে রিসিটের কপি দেওয়া এবং কোন বিলে বকেয়া বা বাতিল আছে তা পর্যবেক্ষণ করা।',
        'who_can_use': 'Cashier, Branch Manager, Accounts, Admin',
        'steps': (
            'Step 1: Billing > Billing Service > Invoice List এ ক্লিক করুন।\n'
            'Step 2: From Date ও To Date সিলেক্ট করুন (প্রয়োজনে Organization/Branch)।\n'
            'Step 3: সার্চ বক্সে ইনভয়েস নম্বর, গ্রাহকের নাম বা মোবাইল নম্বর লিখুন।\n'
            'Step 4: লিস্ট থেকে কাঙ্ক্ষিত ইনভয়েসের Print/View বাটনে ক্লিক করে রিসিট দেখুন বা প্রিন্ট করুন।'
        ),
        'required_fields': 'From Date\nTo Date',
        'validation_rules': 'নিজের Organization/Branch এর ইনভয়েসই শুধু দেখা যায় (Super Admin সব দেখতে পারেন)।',
        'permissions': '"Invoice List" পেজ অ্যাক্সেস লাগবে। বিলিং ফর্মের ভিতর থেকে দেখতে "Invoice List Button Access" লাগবে।',
        'common_mistakes': 'তারিখের রেঞ্জ ঠিক না করে সার্চ করা, ফলে ইনভয়েস পাওয়া যায় না।',
        'troubleshooting': 'ইনভয়েস না পেলে তারিখের রেঞ্জ বড় করুন এবং সঠিক Branch সিলেক্ট করা আছে কিনা দেখুন।',
        'tips': 'ইনভয়েস নম্বর জানা থাকলে সরাসরি নম্বর দিয়ে সার্চ করা সবচেয়ে দ্রুত।',
        'faq': 'Q: বাতিল (Cancel) বিল কি লিস্টে থাকে?\nA: হ্যাঁ, বাতিল চিহ্নসহ দেখা যায়।',
        'important_notes': 'Invoice List শুধু দেখা ও প্রিন্টের জন্য; বিল পরিবর্তন করতে Post Order Update এবং বাতিল/বকেয়া/রিফান্ডের জন্য Invoice Due Refund Cancel ব্যবহার করুন।',
    },
    # ------------------------------------------------------------------ Due / Refund / Cancel
    {
        'link': '/due_refund_cancel_services/',
        'title': 'How to Collect Due, Refund or Cancel an Invoice (কীভাবে বকেয়া আদায়, রিফান্ড ও ইনভয়েস বাতিল করবেন)',
        'description': 'একটি ইনভয়েসের বকেয়া টাকা আদায় (Due Collection), অতিরিক্ত টাকা ফেরত (Refund), পুরো ইনভয়েস বাতিল (Invoice Cancel) অথবা নির্দিষ্ট আইটেম বাতিল (Item Wise Cancel) এই পেজ থেকে করা হয়।',
        'purpose': 'বিক্রির পর গ্রাহকের বকেয়া আদায়, ফেরত মাল বা ভুল বিলের জন্য টাকা ফেরত এবং বাতিলের হিসাব সঠিকভাবে ক্যাশ, স্টক ও রিপোর্টে রাখা।',
        'who_can_use': 'Cashier, Branch Manager, Admin',
        'steps': (
            'Step 1: Billing > Billing Service > Invoice Due Refund Cancel এ ক্লিক করুন।\n'
            'Step 2: ইনভয়েস নম্বর/গ্রাহক দিয়ে ইনভয়েস খুঁজে বের করুন।\n'
            'Step 3: প্রয়োজনীয় অপশন বেছে নিন: Due Collection, Refund, Invoice Cancel অথবা Item Wise Cancel।\n'
            'Step 4 (Due Collection): Pay Mode ও আদায়ের পরিমাণ লিখুন (প্রয়োজনে একাধিক পে-মোড), তারপর Save করুন।\n'
            'Step 5 (Refund): Collection Mode "Refund" সিলেক্ট করে ফেরতের পরিমাণ লিখুন এবং Save করুন।\n'
            'Step 6 (Cancel): বাতিলের পরিমাণ ও কারণ (Cancel Reason) লিখে Save করুন। বাতিল হওয়া মাল স্টকে ফেরত যায়।'
        ),
        'required_fields': 'Invoice No\nPay Mode\nAmount\nCollection Mode (Refund এর ক্ষেত্রে "Refund")\nCancel Qty ও Cancel Reason (বাতিলের ক্ষেত্রে)',
        'validation_rules': (
            'পেমেন্টের পরিমাণ মাইনাস হতে পারবে না, খালি রাখা যাবে না।\n'
            'মোট আদায় বকেয়ার চেয়ে বেশি হতে পারবে না: "Total collection is more than the due"।\n'
            'যে ইনভয়েসে বকেয়া নেই সেখানে Due Collection হবে না: "This Invoice Has No Due"।\n'
            'যে ইনভয়েসে রিফান্ড পাওনা, সেখানে Due Collection না করে Refund করতে হবে।\n'
            'রিফান্ড শুধু Collection Mode "Refund" দিয়ে হবে এবং রিফান্ডযোগ্য টাকার বেশি হবে না।\n'
            'Carrying Cost ও Cash out charge ফেরত শুধু Refund মোডে এবং প্রাপ্য সীমার মধ্যে।'
        ),
        'permissions': '"Invoice Due Refund Cancel" পেজ অ্যাক্সেস এবং বিলিং ফর্ম থেকে ব্যবহারের জন্য "Cancel, Due Collection, Refund Button Access" লাগবে। ডিসকাউন্ট দিয়ে বকেয়া আদায় Due collection Allow & Discount Policy অনুযায়ী নিয়ন্ত্রিত।',
        'common_mistakes': 'রিফান্ডের সময় Collection Mode "Refund" সিলেক্ট না করা।\nবকেয়ার বেশি টাকা লিখে ফেলা।\nCancel Reason না লেখা।',
        'troubleshooting': 'Day Close হয়ে যাওয়া দিনে কাজ আটকালে Accounts > Day Close থেকে দিন Open/Reopen অবস্থা দেখুন।\nবাতিলের পর স্টক না বাড়লে Stock List এ সঠিক Store দেখুন।',
        'tips': 'অনেক ইনভয়েসের বকেয়া একসাথে আদায় করতে Collection Managements > Reg. Clients Collections ব্যবহার করুন।',
        'faq': 'Q: পুরো বিল না করে একটি আইটেম বাতিল করা যায়?\nA: হ্যাঁ, Item Wise Cancel দিয়ে নির্দিষ্ট আইটেমের নির্দিষ্ট পরিমাণ বাতিল করা যায়।\nQ: বাতিল করা বিল কি আবার চালু করা যায়?\nA: না, বাতিল স্থায়ী। প্রয়োজনে নতুন বিল করুন।',
        'important_notes': 'Due Collection, Refund ও Cancel সবই ক্যাশ অন হ্যান্ড, কালেকশন রিপোর্ট ও Accounts এ তাৎক্ষণিক প্রভাব ফেলে।',
    },
    # ------------------------------------------------------------------ Payment Correction
    {
        'link': '/payment_correction/',
        'title': 'How to Correct a Bill Payment (কীভাবে বিলের পেমেন্ট সংশোধন করবেন)',
        'description': 'ভুল পে-মোড বা ভুল টাকার পরিমাণে নেওয়া বিলের পেমেন্ট (Collection বা Due Collection) এই পেজ থেকে সংশোধন করা যায়। যেমন: গ্রাহক bKash এ দিয়েছেন কিন্তু Cash হিসাবে নেওয়া হয়েছে, অথবা ৫০ এর জায়গায় ৫০০ লেখা হয়েছে।',
        'purpose': 'বিল বাতিল না করেই পেমেন্টের ভুল ঠিক করা, যাতে ক্যাশ, Day Close, Cash Session, bKash/Card Verification ও সব রিপোর্ট সঠিক থাকে।',
        'who_can_use': 'Branch Manager, Accounts, Admin',
        'steps': (
            'Step 1: Billing > Billing Service > Payment Correction এ ক্লিক করুন।\n'
            'Step 2: তারিখ/ইনভয়েস নম্বর দিয়ে পেমেন্টটি খুঁজে বের করুন।\n'
            'Step 3: নতুন Pay Mode ও/অথবা নতুন Amount দিন।\n'
            'Step 4: কেন পরিবর্তন করছেন তা Reason ঘরে লিখুন (কমপক্ষে ৫ অক্ষর)।\n'
            'Step 5: Save করুন। পুরনো ও নতুন মান সহ পরিবর্তনের রেকর্ড সংরক্ষিত থাকবে।'
        ),
        'required_fields': 'Payment (ইনভয়েস)\nPay Mode\nAmount\nReason',
        'validation_rules': (
            'শুধু Collection ও Due Collection সংশোধন করা যায়; Refund বা Reward Point সমন্বয় নয়।\n'
            'বাতিল (Cancel) বিলের পেমেন্ট পরিবর্তন করা যায় না।\n'
            'Amount ০ এর বেশি হতে হবে এবং বিলের মোট টাকার চেয়ে বেশি পরিশোধ হবে না।\n'
            'Due অনুমতি না থাকলে টাকা কমিয়ে বিলকে বকেয়া করা যাবে না।\n'
            'কিছু পরিবর্তন না করলে সেভ হবে না: "Nothing was changed"।\n'
            'নিজের ব্রাঞ্চের পেমেন্টই শুধু সংশোধন করা যায়।'
        ),
        'permissions': '"Payment Correction" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'Reason সংক্ষেপে না লিখে খালি রাখা।\nভুল ইনভয়েসের পেমেন্ট সিলেক্ট করা।',
        'troubleshooting': 'পেমেন্ট খুঁজে না পেলে তারিখ দেখুন; ব্রাঞ্চের প্রথম Day Close এর আগের পেমেন্ট এখানে আসে না।',
        'tips': 'Day Close হয়ে যাওয়া দিনের পেমেন্টও দিন Reopen না করে এখান থেকে ঠিক করা যায়; Short/Over হিসাব স্বয়ংক্রিয়ভাবে নতুন করে হয়।',
        'faq': 'Q: সংশোধন করলে bKash Verification এর টিক কী হবে?\nA: ঐ পেমেন্টের Verification টিক তুলে নেওয়া হয়, আবার যাচাই করতে হবে।',
        'important_notes': 'প্রতিটি সংশোধন কে, কখন, পুরনো/নতুন মান ও কারণসহ সংরক্ষিত থাকে।',
    },
    # ------------------------------------------------------------------ Post Order Update
    {
        'link': '/post_order_update_services/',
        'title': 'How to Update a Saved Invoice (Post Order Update) (কীভাবে সেভ হওয়া ইনভয়েস আপডেট করবেন)',
        'description': 'সেভ হয়ে যাওয়া ইনভয়েসে আইটেম যোগ/বাদ, পরিমাণ বা দাম পরিবর্তন, ডিসকাউন্ট/ভ্যাট ও Carrying Cost পরিবর্তন এবং অতিরিক্ত পেমেন্ট যোগ করা যায়।',
        'purpose': 'বিল বাতিল করে নতুন বিল না করে, একই ইনভয়েস নম্বরে গ্রাহকের অর্ডার পরিবর্তন সঠিকভাবে রেকর্ড করা।',
        'who_can_use': 'Branch Manager, Senior Cashier, Admin',
        'steps': (
            'Step 1: Billing > Billing Service > Post Order Update এ ক্লিক করুন।\n'
            'Step 2: ইনভয়েস নম্বর লিখে ইনভয়েস লোড করুন।\n'
            'Step 3: প্রয়োজন অনুযায়ী নতুন আইটেম যোগ করুন বা বিদ্যমান আইটেমের Qty/Price পরিবর্তন করুন; অপ্রয়োজনীয় আইটেম Delete করুন।\n'
            'Step 4: Carrying Cost থাকলে Buyer বা Seller মোড সিলেক্ট করুন।\n'
            'Step 5: অতিরিক্ত টাকা নিলে Payment অংশে লিখুন।\n'
            'Step 6: Update/Save বাটনে ক্লিক করুন।'
        ),
        'required_fields': 'Invoice No\nItem\nQty\nPrice\nCarrying Cost Mode (Carrying Cost থাকলে)',
        'validation_rules': (
            'বাতিল (Cancel) হওয়া ইনভয়েস বা আইটেম আপডেট/ডিলিট করা যাবে না।\n'
            'Carrying Cost থাকলে Buyer/Seller মোড সিলেক্ট বাধ্যতামূলক।\n'
            'স্টকের চেয়ে বেশি পরিমাণ (Negative Stock বন্ধ থাকলে) দেওয়া যাবে না।'
        ),
        'permissions': '"Post Order Update" পেজ অ্যাক্সেস এবং বিলিং ফর্ম থেকে "Invoice Update (POU) Button Access" লাগবে।',
        'common_mistakes': 'ডেলিভারি হয়ে যাওয়া আইটেমের পরিমাণ কমিয়ে দেওয়া, ফলে চালানের সাথে মিল থাকে না।',
        'troubleshooting': '"Invoice Not Found" আসলে ইনভয়েস নম্বর ও ব্রাঞ্চ ঠিক আছে কিনা দেখুন।',
        'tips': 'বড় পরিবর্তনের আগে রিসিট প্রিন্ট করে রাখুন, যাতে আগের অবস্থা তুলনা করা যায়।',
        'faq': 'Q: আপডেট করলে ইনভয়েস নম্বর বদলায়?\nA: না, একই ইনভয়েস নম্বর থাকে।',
        'important_notes': 'আপডেটের ফলে ক্যাশ, স্টক ও রিপোর্ট নতুন হিসাব অনুযায়ী পরিবর্তিত হয়। Cash Session বাধ্যতামূলক হলে দিন Open থাকতে হবে।',
    },
    # ------------------------------------------------------------------ Quotation
    {
        'link': '/quotation/',
        'title': 'How to Create a Quotation (কীভাবে কোটেশন তৈরি করবেন)',
        'description': 'গ্রাহককে দাম জানানোর জন্য আইটেম, পরিমাণ, দাম, ডিসকাউন্ট, ভ্যাট ও অন্যান্য চার্জ সহ কোটেশন (মূল্য প্রস্তাব) তৈরি ও প্রিন্ট করা যায়। কোটেশনে স্টক বা ক্যাশের কোনো পরিবর্তন হয় না।',
        'purpose': 'বিক্রির আগে গ্রাহককে লিখিত মূল্য প্রস্তাব দেওয়া এবং পরে সেটির অবস্থা (Pending/Sent/Accepted/Rejected) ট্র্যাক করা।',
        'who_can_use': 'Sales Man, Branch Manager, Admin',
        'steps': (
            'Step 1: Billing > Billing Service > Quotation এ ক্লিক করুন।\n'
            'Step 2: Organization/Branch, কোটেশনের তারিখ ও মেয়াদ (Valid Until) ঠিক করুন।\n'
            'Step 3: গ্রাহক সার্চ করে সিলেক্ট করুন অথবা নাম/মোবাইল/ঠিকানা লিখুন।\n'
            'Step 4: আইটেম সার্চ করে যোগ করুন, Qty, UoM ও Rate দিন।\n'
            'Step 5: Gross Discount, VAT/Tax % ও Other Charge প্রয়োজন হলে দিন; মোট টাকা স্বয়ংক্রিয়ভাবে হিসাব হবে।\n'
            'Step 6: Save করুন, তারপর Print করে গ্রাহককে দিন।'
        ),
        'required_fields': 'Organization\nBranch\nQuotation Date\nCustomer Name\nকমপক্ষে ১টি আইটেম\nQty\nRate',
        'validation_rules': 'কোটেশন নম্বর ব্রাঞ্চ ও তারিখ অনুযায়ী স্বয়ংক্রিয়ভাবে তৈরি হয়।\nনিজের প্রতিষ্ঠানের কোটেশনই শুধু তৈরি/দেখা যায়।',
        'permissions': '"Quotation" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'কোটেশনকে বিল ভেবে নেওয়া; কোটেশনে কোনো বিক্রি হয় না।',
        'troubleshooting': 'আইটেম সার্চে না এলে Item Setup এ আইটেম Active আছে কিনা দেখুন।',
        'tips': 'গ্রাহক রাজি হলে Quotation List থেকে স্ট্যাটাস Accepted করে দিন, তারপর Add New Bill এ বিল করুন।',
        'faq': 'Q: কোটেশন করলে স্টক কমে?\nA: না, কোটেশন শুধু মূল্য প্রস্তাব।',
        'important_notes': 'কোটেশনের স্ট্যাটাসের সাথে পেমেন্টের কোনো সম্পর্ক নেই।',
    },
    {
        'link': '/quotation_list/',
        'title': 'How to Manage Quotation List (কোটেশন লিস্ট কীভাবে ব্যবহার করবেন)',
        'description': 'তৈরি হওয়া সব কোটেশন তারিখ, নম্বর, গ্রাহক ও স্ট্যাটাস দিয়ে খুঁজে দেখা, এডিট, প্রিন্ট এবং স্ট্যাটাস (Pending, Sent, Accepted, Rejected) পরিবর্তন করা যায়।',
        'purpose': 'কোন কোটেশন গ্রাহকের কাছে পাঠানো হয়েছে, কোনটি গৃহীত বা বাতিল তা ট্র্যাক করা।',
        'who_can_use': 'Sales Man, Branch Manager, Admin',
        'steps': (
            'Step 1: Billing > Billing Service > Quotation List এ ক্লিক করুন।\n'
            'Step 2: তারিখ বা স্ট্যাটাস ফিল্টার দিয়ে কোটেশন খুঁজুন।\n'
            'Step 3: Edit দিয়ে সংশোধন, Print দিয়ে প্রিন্ট করুন।\n'
            'Step 4: Status ড্রপডাউন থেকে Sent / Accepted / Rejected সিলেক্ট করে স্ট্যাটাস আপডেট করুন।'
        ),
        'required_fields': '',
        'validation_rules': 'স্ট্যাটাস শুধু Pending, Sent, Accepted, Rejected এর মধ্যে একটি হতে পারে।',
        'permissions': '"Quotation List" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'গ্রাহককে পাঠানোর পর স্ট্যাটাস Sent না করা।',
        'troubleshooting': 'কোটেশন না দেখালে তারিখের রেঞ্জ ও স্ট্যাটাস ফিল্টার চেক করুন।',
        'tips': 'নিয়মিত Pending কোটেশন ফলো-আপ করুন।',
        'faq': '',
        'important_notes': '',
    },
    # ------------------------------------------------------------------ Billing Configuration (button access)
    {
        'link': 'BILLINGFORMACCESSBTN',
        'title': 'Billing Configuration Button Access (বিলিং ফর্মের বাটন অ্যাক্সেস)',
        'description': 'Billing Configuration টাইপের ফিচারগুলো কোনো আলাদা পেজ নয়; এগুলো বিলিং ফর্মের ভিতরের বাটন দেখানো/লুকানোর অনুমতি। যেমন: Billing Form, Delivery Chalan, Customer Reg., Manually Item Ret. Rec., LP Receive, LP Return, GRN, GRN Return, Invoice Update (POU), Cancel/Due Collection/Refund, Sales Report, Collection Report, Due Report, Invoice List, Store Transfer, Stock Reconciliation, Collections/Payment and Bank Info Details, Reward Point এবং UnApprove Chalan List বাটন।',
        'purpose': 'কোন ইউজার বিলিং ফর্ম থেকে কোন কাজ করতে পারবেন তা নিয়ন্ত্রণ করা, যাতে সংবেদনশীল কাজ (বাতিল, রিফান্ড, রিপোর্ট) শুধু অনুমোদিত ইউজার করতে পারেন।',
        'who_can_use': 'Admin, Super Admin',
        'navigation': 'Security Access Control > Security Setup > User Setup & Access > Access',
        'steps': (
            'Step 1: Security Access Control > Security Setup > User Setup & Access এ যান।\n'
            'Step 2: ইউজার লিস্ট থেকে ইউজারের Access বাটনে ক্লিক করুন।\n'
            'Step 3: Billing মডিউলের Billing Configuration অংশে যে বাটনগুলো দিতে চান সেগুলো টিক দিন।\n'
            'Step 4: Save করুন। ইউজার আবার লগইন করলে বা পেজ রিফ্রেশ করলে বাটনগুলো দেখা যাবে।'
        ),
        'required_fields': '',
        'validation_rules': 'টিক না দেওয়া বাটন বিলিং ফর্মে দেখা যাবে না।',
        'permissions': 'শুধু User Setup & Access পেজের অনুমতি আছে এমন Admin এই অ্যাক্সেস দিতে পারেন।',
        'common_mistakes': 'পেজ অ্যাক্সেস দিয়ে বাটন অ্যাক্সেস না দেওয়া (বা উল্টো), ফলে ইউজার কাজটি করতে পারেন না।',
        'troubleshooting': 'অ্যাক্সেস দেওয়ার পরও বাটন না দেখালে ইউজারকে লগআউট করে আবার লগইন করতে বলুন।',
        'tips': 'ক্যাশিয়ারকে সাধারণত Billing Form, Customer Reg. ও Invoice List দিন; Cancel/Refund ও রিপোর্ট বাটন ম্যানেজারকে দিন।',
        'faq': 'Q: Reward Point Access Button কী করে?\nA: বিলিং ফর্মে নিবন্ধিত গ্রাহকের রিওয়ার্ড পয়েন্ট দেখা ও যোগ/সমন্বয় করার বাটন দেখায়।',
        'important_notes': '',
    },
]
