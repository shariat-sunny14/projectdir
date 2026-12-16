# -*- coding: utf-8 -*-
"""Feature Doc seed: Security Access Control module (setup + security services)."""


def _simple_setup(link, title_en, title_bn, what, fields, unique_rule, who='Admin, Super Admin', tips='', faq='', notes=''):
    """Choto master-data setup page (No + Name, Add / Edit) er jonno ek-i dhoroner doc."""
    return {
        'link': link,
        'title': '%s (%s)' % (title_en, title_bn),
        'description': what,
        'purpose': 'সফটওয়্যারের অন্যান্য ফর্মে (বিলিং, স্টক, রিপোর্ট) ড্রপডাউন হিসাবে ব্যবহারের জন্য মূল তথ্য (Master Data) একবার সেটআপ করে রাখা।',
        'who_can_use': who,
        'steps': (
            'Step 1: মেনু থেকে পেজটি খুলুন।\n'
            'Step 2: Add বাটনে ক্লিক করুন, ফর্ম খুলবে।\n'
            'Step 3: প্রয়োজনীয় তথ্য পূরণ করুন এবং Active টিক দিন।\n'
            'Step 4: Save করুন।\n'
            'Step 5: পরিবর্তনের জন্য লিস্ট থেকে Edit বাটনে ক্লিক করে তথ্য বদলে আবার Save করুন।'
        ),
        'required_fields': fields,
        'validation_rules': unique_rule,
        'permissions': 'এই পেজের অ্যাক্সেস User Setup & Access থেকে দেওয়া থাকতে হবে।',
        'common_mistakes': 'একই জিনিস দুইবার ভিন্ন বানানে তৈরি করা।\nInactive করে রাখা তথ্য ড্রপডাউনে খোঁজা।',
        'troubleshooting': '"Already Exists" মেসেজ আসলে লিস্টে সার্চ করে পুরনো রেকর্ডটি এডিট করুন।',
        'tips': tips,
        'faq': faq,
        'important_notes': notes,
    }


DOCS = [
    # ------------------------------------------------------------------ Item Setup
    {
        'link': '/item_setup/',
        'title': 'How to Setup Items (কীভাবে আইটেম সেটআপ করবেন)',
        'description': 'বিক্রয়/ক্রয়যোগ্য প্রতিটি পণ্যের তথ্য (Item No, Item Name, Type, UoM, Category, Manufacturer, Supplier, বিক্রয়মূল্য, ক্রয়মূল্য, Default Store, Box Qty, Re-Order Qty, ডিসকাউন্ট, মেয়াদযোগ্য কিনা, Pasting আইটেম কিনা) এখানে তৈরি ও সংশোধন করা হয়। একটি আইটেমে একাধিক সাপ্লায়ার ও তাদের দাম যোগ করা যায়।',
        'purpose': 'বিলিং, স্টক, ক্রয় ও রিপোর্টে একই আইটেম তথ্য ব্যবহার করা, যাতে দাম ও স্টক সঠিক থাকে।',
        'who_can_use': 'Admin, Store Keeper',
        'steps': (
            'Step 1: Security Access Control > Security Setup > Item Setup এ ক্লিক করুন।\n'
            'Step 2: Add Item বাটনে ক্লিক করুন।\n'
            'Step 3: Item No ও Item Name লিখুন এবং Type, UoM, Category, Manufacturer সিলেক্ট করুন।\n'
            'Step 4: Sales Price, Purchase Price, Re-Order Qty, Default Store ও ডিসকাউন্ট (% বা টাকা) দিন।\n'
            'Step 5: মেয়াদযুক্ত পণ্য হলে Expireable, একাধিক আইটেম মিলে তৈরি হলে Pasting টিক দিন।\n'
            'Step 6: Supplier অংশে সাপ্লায়ার ও তাদের দাম যোগ করুন।\n'
            'Step 7: Save করুন।'
        ),
        'required_fields': 'Item No\nItem Name\nType\nUoM\nSales Price\nPurchase Price',
        'validation_rules': 'একই প্রতিষ্ঠানে একই Item No বা একই Item Name দুইবার দেওয়া যাবে না: "Item No. Already Exists" / "Item Name Already Exists"।',
        'permissions': '"Item Setup" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'Purchase Price না দেওয়া, ফলে প্রফিট ভুল আসে।\nRe-Order Qty না দেওয়া, ফলে Re-Order রিপোর্টে আসে না।',
        'troubleshooting': 'বিলিংয়ে আইটেম না আসলে Active টিক আছে কিনা এবং স্টক আছে কিনা দেখুন।',
        'tips': 'Type, UoM, Category ও Supplier আগে সেটআপ করে নিন, তারপর আইটেম তৈরি করুন।',
        'faq': 'Q: আইটেম ডিলিট করা যায়?\nA: লেনদেন থাকা আইটেম ডিলিট না করে Inactive করুন।',
        'important_notes': '',
    },
    {
        'link': '/pasting_item_mapping/',
        'title': 'How to Map Pasting Item Components (পেস্টিং আইটেমের উপাদান ম্যাপিং)',
        'description': 'যে আইটেম অন্য কয়েকটি আইটেম মিলিয়ে তৈরি হয় (Pasting Item), তার উপাদান (Component) আইটেম ও প্রতি ইউনিটে কত পরিমাণ লাগে তা এখানে সেট করা হয়। বিল/চালানের সময় উপাদানগুলোর স্টক সেই অনুযায়ী কমে।',
        'purpose': 'মিশ্র/প্যাকেজ পণ্যের বিক্রিতে প্রকৃত উপাদানের স্টক সঠিকভাবে কমানো।',
        'who_can_use': 'Admin, Store Keeper',
        'steps': (
            'Step 1: Security Access Control > Security Setup > Pasting Item Mapping এ ক্লিক করুন।\n'
            'Step 2: Pasting আইটেম সিলেক্ট করুন (Item Setup এ Pasting টিক দেওয়া থাকতে হবে)।\n'
            'Step 3: Component আইটেম সার্চ করে যোগ করুন, প্রতিটির Qty ও UoM দিন।\n'
            'Step 4: Save করুন।'
        ),
        'required_fields': 'Pasting Item\nComponent Item (কমপক্ষে ১টি)\nQty',
        'validation_rules': (
            'সিলেক্ট করা আইটেম Pasting হিসাবে চিহ্নিত থাকতে হবে।\n'
            'কমপক্ষে একটি Component লাগবে; কোনো আইটেম নিজেই নিজের Component হতে পারবে না।\n'
            'Inactive বা অন্য প্রতিষ্ঠানের আইটেম Component হবে না; একই Component দুইবার যোগ করা যাবে না।\n'
            'Qty অবশ্যই ০ এর বেশি হতে হবে।'
        ),
        'permissions': '"Pasting Item Mapping" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'Item Setup এ Pasting টিক না দিয়ে ম্যাপিং করতে চাওয়া।',
        'troubleshooting': '',
        'tips': '',
        'faq': '',
        'important_notes': '',
    },
    _simple_setup('/type_uom_category/', 'Type, UoM & Category Setup', 'টাইপ, ইউনিট ও ক্যাটাগরি সেটআপ',
                  'আইটেমের ধরন (Type), পরিমাপের একক (UoM, যেমন Pcs, Kg, Box, Litre) এবং ক্যাটাগরি এই পেজের তিনটি ট্যাব থেকে তৈরি ও সংশোধন করা হয়।',
                  'No\nName', 'একই No বা একই Name দুইবার দেওয়া যাবে না (Type/UoM/Category প্রতিটির জন্য আলাদাভাবে)।',
                  tips='আইটেম সেটআপের আগে এগুলো তৈরি করে নিন।'),
    _simple_setup('/supplier_manufacturer_setup/', 'Supplier & Manufacturer Setup', 'সাপ্লায়ার ও প্রস্তুতকারক সেটআপ',
                  'যাদের কাছ থেকে মাল কেনা হয় (Supplier) এবং পণ্যের প্রস্তুতকারক (Manufacturer) প্রতিষ্ঠানের নাম, নম্বর, যোগাযোগ ও ঠিকানা এখানে তৈরি ও সংশোধন করা হয়।',
                  'Supplier/Manufacturer No\nName\nMobile', 'একই No বা একই Name দুইবার দেওয়া যাবে না।',
                  tips='সাপ্লায়ারের পুরনো পাওনা থাকলে সেটআপের পর Supplier Management > Supplier Opening Balance এ এন্ট্রি দিন।'),
    _simple_setup('/store_setup/', 'Store Setup', 'স্টোর সেটআপ',
                  'প্রতিষ্ঠান ও ব্রাঞ্চের অধীনে মাল রাখার স্থান (Store/গোডাউন/শোরুম) তৈরি ও সংশোধন করা হয়। প্রতিটি আইটেমের স্টক স্টোর অনুযায়ী আলাদা হিসাব হয়।',
                  'Organization\nBranch\nStore No\nStore Name', 'একই প্রতিষ্ঠানে একই Store No বা Store Name দুইবার দেওয়া যাবে না।',
                  notes='নতুন স্টোর তৈরির পর User Setup & Access > Store Access থেকে ইউজারদের সেই স্টোর দিতে হবে, না হলে তারা স্টোরটি দেখতে পাবেন না।'),
    _simple_setup('/departments_list/', 'Department Setup', 'ডিপার্টমেন্ট সেটআপ',
                  'প্রতিষ্ঠানের বিভাগ (Department) তৈরি ও সংশোধন করা হয়, যা B2B পার্সেন্টেজ ও অন্যান্য সেটআপে ব্যবহৃত হয়।',
                  'Dept. No\nDept. Name', 'একই Dept. No বা Dept. Name দুইবার দেওয়া যাবে না।'),
    _simple_setup('/drivers_setup_manager/', 'Drivers Setup', 'ড্রাইভার সেটআপ',
                  'মাল ডেলিভারির ড্রাইভারদের নাম, নম্বর ও মোবাইল নম্বর তৈরি ও সংশোধন করা হয়। বিলিং ও চালানে ড্রাইভার সার্চ করে সিলেক্ট করা যায়।',
                  'Driver No\nDriver Name\nMobile', 'একই Driver No বা Driver Name দুইবার দেওয়া যাবে না।'),
    _simple_setup('/banks_setup_manager/', 'Bank Setup', 'ব্যাংক সেটআপ',
                  'প্রতিষ্ঠানের ব্যাংক অ্যাকাউন্টের তথ্য (Bank No, Bank Name, Account No, Branch) তৈরি ও সংশোধন করা হয়। বিলিংয়ে Bank পেমেন্ট, Bank Statement ও Day Close এর ব্যাংক জমায় এই তালিকা ব্যবহৃত হয়।',
                  'Bank No\nBank Name\nAccount No', 'একই Bank No বা Bank Name দুইবার দেওয়া যাবে না।'),
    # ------------------------------------------------------------------ Organizations
    {
        'link': '/organizations_list/',
        'title': 'How to Setup Organization and Branch (কীভাবে প্রতিষ্ঠান ও ব্রাঞ্চ সেটআপ করবেন)',
        'description': 'প্রতিষ্ঠানের নাম, লোগো, যোগাযোগ, ঠিকানা, সার্ভিস চার্জ, চালুর তারিখ এবং কোন কোন সুবিধা চালু থাকবে (Delivery Chalan, GRN, Local Purchase, Manual Return Receive, Store Transfer, Stock Reconciliation, Manual Chalan, GRN without Batch ইত্যাদি) এখানে সেট করা হয়। একই পেজ থেকে ব্রাঞ্চ (Main/Sub Branch, Negative Stock অনুমতি, VAT %) তৈরি ও সংশোধন করা যায়।',
        'purpose': 'সফটওয়্যারকে প্রতিষ্ঠানের ধরন ও নিয়ম অনুযায়ী কনফিগার করা এবং রিসিটে প্রতিষ্ঠানের সঠিক তথ্য দেখানো।',
        'who_can_use': 'Super Admin, Admin',
        'steps': (
            'Step 1: Security Access Control > Security Setup > Organizations Setup এ ক্লিক করুন।\n'
            'Step 2: Add Organization বা বিদ্যমান প্রতিষ্ঠানের Edit বাটনে ক্লিক করুন।\n'
            'Step 3: Org No, Org Name, ফোন, ইমেইল, ঠিকানা, লোগো ইত্যাদি দিন।\n'
            'Step 4: প্রয়োজনীয় সুবিধার টিক (যেমন Delivery Chalan, GRN, LP, Store Transfer) দিন এবং Active করুন।\n'
            'Step 5: Save করুন।\n'
            'Step 6: Branch অংশে Add Branch দিয়ে Branch No, Branch Name, Main/Sub Branch, Allow Negative Stock ইত্যাদি দিয়ে Save করুন।'
        ),
        'required_fields': 'Org No\nOrg Name\nBranch No\nBranch Name',
        'validation_rules': 'একই Org No/Org Name এবং একই Branch No/Branch Name দুইবার দেওয়া যাবে না।',
        'permissions': '"Organizations Setup" পেজ অ্যাক্সেস লাগবে (সাধারণত শুধু Super Admin)।',
        'common_mistakes': 'Allow Negative Stock চালু রেখে দেওয়া, ফলে স্টক না থাকলেও বিক্রি হয়ে যায়।\nMain Branch চিহ্নিত না করা, ফলে Branch Deposit কাজ করে না।',
        'troubleshooting': 'কোনো সুবিধার বাটন না দেখালে প্রতিষ্ঠানের ঐ সুবিধার টিক এবং ইউজারের Button Access দুটোই দেখুন।',
        'tips': 'লোগো ও ঠিকানা সঠিক দিন, এগুলো রিসিট ও রিপোর্টে প্রিন্ট হয়।',
        'faq': 'Q: Allow Negative Stock কী?\nA: চালু থাকলে স্টকের চেয়ে বেশি বিক্রি করা যায়; বন্ধ থাকলে স্টক না থাকলে বিল সেভ হয় না।',
        'important_notes': 'সার্ভিস চার্জ ও চালুর তারিখ (Startup Date) লগইনের সময় সার্ভিস চার্জ পরিশোধ যাচাইয়ে ব্যবহৃত হয়।',
    },
    # ------------------------------------------------------------------ User Setup
    {
        'link': '/user_setup/',
        'title': 'How to Create Users and Give Access (কীভাবে ইউজার তৈরি ও অ্যাক্সেস দেবেন)',
        'description': 'সফটওয়্যারের ইউজার তৈরি, তথ্য সংশোধন, পাসওয়ার্ড পরিবর্তন, মেয়াদ (Expiry Date) নির্ধারণ এবং কোন ইউজার কোন পেজ/বাটন (Access), কোন স্টোর (Store Access) ও Replica লগইনে কোন ফিচার (Replica Access) ব্যবহার করতে পারবেন তা এখানে নির্ধারণ করা হয়।',
        'purpose': 'প্রতিটি কর্মীকে শুধু তার কাজের প্রয়োজনীয় অনুমতি দিয়ে সফটওয়্যার নিরাপদ রাখা।',
        'who_can_use': 'Admin, Super Admin',
        'steps': (
            'Step 1: Security Access Control > Security Setup > User Setup & Access এ ক্লিক করুন।\n'
            'Step 2: Add User বাটনে ক্লিক করুন।\n'
            'Step 3: Username, নাম, Email, Phone, Designation, Organization, Branch, Expiry Date, Default Page ও Password দিন।\n'
            'Step 4: Save করুন।\n'
            'Step 5: ইউজারের Access বাটনে ক্লিক করে মডিউল অনুযায়ী পেজ ও বাটন টিক দিন এবং Save করুন।\n'
            'Step 6: Store Access এ ইউজার যে স্টোরগুলো ব্যবহার করবেন সেগুলো টিক দিয়ে Save করুন।\n'
            'Step 7: প্রয়োজনে Replica Access ট্যাবে Replica লগইনের ফিচার টিক দিন।'
        ),
        'required_fields': 'Username\nEmail\nPhone Number\nOrganization\nBranch\nPassword ও Confirm Password',
        'validation_rules': (
            'Username, Email ও Phone Number অনন্য (Unique) হতে হবে।\n'
            'Phone Number খালি রাখা যাবে না এবং শুধু সংখ্যা হতে হবে।\n'
            'Password ও Confirm Password মিলতে হবে।\n'
            'তারিখ YYYY-MM-DD ফরম্যাটে হতে হবে।\n'
            'নিজের পাসওয়ার্ড পরিবর্তনে বর্তমান পাসওয়ার্ড সঠিক হতে হবে এবং নতুন পাসওয়ার্ড আগেরটির থেকে ভিন্ন হতে হবে।'
        ),
        'permissions': '"User Setup & Access" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'Access দিয়ে Store Access না দেওয়া, ফলে ইউজার স্টোর দেখতে পান না।\nমেয়াদ (Expiry Date) শেষ হয়ে যাওয়ায় ইউজার লগইন করতে পারেন না।',
        'troubleshooting': 'লগইনে "User Account Expired" আসলে Expiry Date বাড়ান। "Inactive" আসলে ইউজারকে Active করুন।\nঅ্যাক্সেস পরিবর্তনের পর ইউজারকে আবার লগইন করতে বলুন।',
        'tips': 'ইউজার তৈরির পর Default Page সেট করলে লগইনের পর সরাসরি সেই পেজ খোলে।',
        'faq': 'Q: ইউজার নিজের পাসওয়ার্ড বদলাতে পারেন?\nA: হ্যাঁ, প্রোফাইল থেকে বর্তমান পাসওয়ার্ড দিয়ে নতুন পাসওয়ার্ড সেট করতে পারেন। পাসওয়ার্ড ভুলে গেলে লগইন পেজ থেকে OTP দিয়ে রিসেট করা যায়।',
        'important_notes': 'Accounts এর Cash Point অ্যাক্সেস আলাদাভাবে Accounts > Cash Points > Users থেকে দিতে হয়।',
    },
    # ------------------------------------------------------------------ Module & Feature Setup
    {
        'link': '/module_feature_setup/',
        'title': 'How to Setup Modules, Types and Features (কীভাবে মডিউল, টাইপ ও ফিচার সেটআপ করবেন)',
        'description': 'সফটওয়্যারের মেনু কাঠামো তিন স্তরে সাজানো: Module (যেমন Billing) > Type (যেমন Billing Service) > Feature (যেমন Add New Bill)। এখানে প্রতিটির No, Name, Code, Icon এবং ফিচারের Page Link (পেজের URL) বা Button Access Code সেট করা হয়। কোন ফিচার Replica লগইনে দেখা যাবে তাও "Replica?" টিক দিয়ে ঠিক করা যায়।',
        'purpose': 'নতুন পেজ বা বাটন যোগ হলে মেনুতে দেখানো এবং User Access এ অনুমতি দেওয়ার ব্যবস্থা করা।',
        'who_can_use': 'Super Admin (Software Admin)',
        'steps': (
            'Step 1: Security Access Control > Security Setup > Module & Feature Setup এ ক্লিক করুন।\n'
            'Step 2: Module ট্যাবে নতুন মডিউল যোগ করুন (No, Name, Code)।\n'
            'Step 3: Type ট্যাবে মডিউল সিলেক্ট করে টাইপ যোগ করুন (No, Name, Code, Icon)।\n'
            'Step 4: Feature ট্যাবে মডিউল ও টাইপ সিলেক্ট করে ফিচার যোগ করুন (No, Name, Code, Page Link বা Button Code, Icon, Serial)।\n'
            'Step 5: প্রয়োজনে "Replica?" টিক দিন এবং Save করুন।'
        ),
        'required_fields': 'Module: No, Name, Code\nType: Module, No, Name, Code\nFeature: Module, Type, No, Name, Code, Page Link',
        'validation_rules': 'Module/Type/Feature এর No, Name, Code অনন্য হতে হবে। Type Icon, Feature Page Link ও Feature Icon ও পুনরাবৃত্তি করা যাবে না।\n"Replica?" টিক দেওয়ার আগে ফিচারটি সেভ করতে হবে।',
        'permissions': '"Module & Feature Setup" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'Page Link এ ভুল URL দেওয়া, ফলে মেনুতে ক্লিক করলে Page Not Found আসে।',
        'troubleshooting': 'নতুন ফিচার মেনুতে না দেখালে User Setup & Access থেকে ইউজারকে ফিচারটির অ্যাক্সেস দিন।',
        'tips': 'বাটন অ্যাক্সেসের জন্য Page Link এর জায়গায় বড় হাতের একটি কোড (যেমন GRNAPPROVEBTN) ব্যবহার করুন।',
        'faq': '',
        'important_notes': 'ফিচার মুছে ফেললে সংশ্লিষ্ট ইউজার অ্যাক্সেস ও Feature Doc এর লিংক কাজ করবে না, তাই সাবধানে ডিলিট করুন।',
    },
    # ------------------------------------------------------------------ B2B
    {
        'link': '/business_to_business_percentage/',
        'title': 'How to Setup B2B Client Percentage (B2B ক্লায়েন্টের পার্সেন্টেজ সেটআপ)',
        'description': 'B2B (Business to Business) ক্লায়েন্টদের জন্য আইটেম বা ডিপার্টমেন্ট অনুযায়ী বিশেষ ডিসকাউন্ট/পার্সেন্টেজ নির্ধারণ করা হয়। বিলিংয়ে B2B Client সিলেক্ট করলে এই হার প্রযোজ্য হয়।',
        'purpose': 'নিয়মিত ব্যবসায়িক গ্রাহকদের জন্য আলাদা মূল্যনীতি স্বয়ংক্রিয়ভাবে প্রয়োগ করা।',
        'who_can_use': 'Admin, Branch Manager',
        'steps': (
            'Step 1: Security Access Control > Security Setup > B2B Clients Percentage Setup এ ক্লিক করুন।\n'
            'Step 2: Organization ও B2B Client সিলেক্ট করুন।\n'
            'Step 3: আইটেম বা ডিপার্টমেন্ট অনুযায়ী পার্সেন্টেজ দিন।\n'
            'Step 4: Save করুন।'
        ),
        'required_fields': 'Organization\nB2B Client\nItem/Department\nPercentage',
        'validation_rules': 'প্রতিষ্ঠান ও আইটেম সঠিক থাকতে হবে, না হলে সেভ হবে না।',
        'permissions': '"B2B Clients Percentage Setup" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '',
        'troubleshooting': '',
        'tips': '',
        'faq': '',
        'important_notes': '',
    },
    {
        'link': '/business_to_business_rate_setup/',
        'title': 'How to Setup B2B Client Item Rate (B2B ক্লায়েন্টের আইটেম রেট সেটআপ)',
        'description': 'নির্দিষ্ট B2B ক্লায়েন্টের জন্য আইটেম অনুযায়ী নির্দিষ্ট বিক্রয়মূল্য (Rate) নির্ধারণ করা হয়।',
        'purpose': 'চুক্তিভিত্তিক গ্রাহকদের নির্ধারিত দামে বিল করা।',
        'who_can_use': 'Admin, Branch Manager',
        'steps': 'Step 1: Security Access Control > Security Setup > B2B Clients Item Rate Setup এ ক্লিক করুন।\nStep 2: Organization ও আইটেম সিলেক্ট করুন।\nStep 3: ক্লায়েন্ট অনুযায়ী Rate দিন।\nStep 4: Save করুন।',
        'required_fields': 'Organization\nItem\nB2B Client\nRate',
        'validation_rules': '',
        'permissions': '"B2B Clients Item Rate Setup" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '',
        'troubleshooting': '',
        'tips': '',
        'faq': '',
        'important_notes': '',
    },
    # ------------------------------------------------------------------ Security Services
    {
        'link': '/store_wise_setup_mode/',
        'title': 'How to Select Store Template (কীভাবে স্টোর টেমপ্লেট নির্বাচন করবেন)',
        'description': 'প্রতিষ্ঠানের ধরন অনুযায়ী (Board Store, Grocery Store, Pharmacy Store, Sanitary Store) সফটওয়্যারের UI টেমপ্লেট নির্বাচন করা হয়।',
        'purpose': 'প্রতিষ্ঠানের ব্যবসার ধরন অনুযায়ী উপযুক্ত ফর্ম ও কাজের ধারা চালু করা।',
        'who_can_use': 'Super Admin',
        'steps': 'Step 1: Security Access Control > Security Services > Store Template Selection এ ক্লিক করুন।\nStep 2: Organization সিলেক্ট করুন।\nStep 3: উপযুক্ত টেমপ্লেট নির্বাচন করে Save করুন।',
        'required_fields': 'Organization\nTemplate',
        'validation_rules': '',
        'permissions': '"Store Template Selection" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'চালু প্রতিষ্ঠানের টেমপ্লেট হঠাৎ পরিবর্তন করা, ফলে স্টক কমার নিয়ম বদলে যায়।',
        'troubleshooting': '',
        'tips': '',
        'faq': '',
        'important_notes': '',
    },
    {
        'link': '/apps_templates_manager/',
        'title': 'How to Choose Apps Templates (কীভাবে অ্যাপস টেমপ্লেট নির্বাচন করবেন)',
        'description': 'বিলিং ফর্ম ও অন্যান্য স্ক্রিনের কোন ডিজাইন/টেমপ্লেট ব্যবহার হবে তা স্ক্রিন অনুযায়ী নির্বাচন করা হয়। একাধিক পছন্দ একসাথে "Template Set" নামে সংরক্ষণ ও প্রয়োগ করা যায়।',
        'purpose': 'প্রতিষ্ঠানের ব্যবসা অনুযায়ী উপযুক্ত বিলিং ফর্ম (Board/Grocery/Pharmacy/Sanitary/Default) চালু করা।',
        'who_can_use': 'Super Admin, Admin',
        'steps': (
            'Step 1: Security Access Control > Security Services > Apps Templates এ ক্লিক করুন।\n'
            'Step 2: Organization সিলেক্ট করুন।\n'
            'Step 3: প্রতিটি স্ক্রিনের জন্য টেমপ্লেট বেছে নিন।\n'
            'Step 4: চাইলে নাম দিয়ে Template Set হিসাবে সেভ করুন এবং Apply/Save করুন।'
        ),
        'required_fields': 'Organization\nপ্রতিটি স্ক্রিনের Template\nTemplate Name (সেট সেভ করলে)',
        'validation_rules': 'Template Set সেভ করতে নাম বাধ্যতামূলক এবং প্রতিটি স্ক্রিনের টেমপ্লেট বেছে নিতে হবে।\nনিজের প্রতিষ্ঠান ছাড়া অন্য প্রতিষ্ঠানের টেমপ্লেট পরিবর্তন করা যায় না।',
        'permissions': '"Apps Templates" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '',
        'troubleshooting': 'টেমপ্লেট বদলানোর পর বিলিং পেজ রিফ্রেশ করুন।',
        'tips': '',
        'faq': '',
        'important_notes': 'Organization Package পরিবর্তন করলে বিলিং টেমপ্লেটও স্বয়ংক্রিয়ভাবে সেই প্যাকেজ অনুযায়ী মিলিয়ে নেওয়া হয়।',
    },
    {
        'link': '/select_bill_receipt_manager/',
        'title': 'How to Select Bill Receipt Design (কীভাবে বিলের রিসিট ডিজাইন নির্বাচন করবেন)',
        'description': 'বিল, চালান ইত্যাদি ডকুমেন্ট প্রিন্টের রিসিট লেআউট/ডিজাইন (যেমন হেডারসহ, হেডার ছাড়া, ছোট থার্মাল বা A4) নির্বাচন, নতুন লেআউট সেভ ও প্রিন্ট পছন্দ সেট করা যায়।',
        'purpose': 'প্রতিষ্ঠানের প্রিন্টার ও প্রয়োজন অনুযায়ী রিসিট প্রিন্ট করা।',
        'who_can_use': 'Admin, Super Admin',
        'steps': 'Step 1: Security Access Control > Security Services > Select Bill Receipt এ ক্লিক করুন।\nStep 2: Organization ও Document (যেমন Bill Receipt) সিলেক্ট করুন।\nStep 3: পছন্দের ডিজাইন/লেআউট বেছে নিন; প্রয়োজনে নাম দিয়ে নতুন লেআউট সেভ করুন।\nStep 4: Save করুন এবং একটি বিল প্রিন্ট করে যাচাই করুন।',
        'required_fields': 'Organization\nDocument\nDesign/Template',
        'validation_rules': 'নতুন লেআউট সেভ করতে Template Name বাধ্যতামূলক।',
        'permissions': '"Select Bill Receipt" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'থার্মাল প্রিন্টারে A4 ডিজাইন সিলেক্ট করা।',
        'troubleshooting': 'প্রিন্ট কেটে গেলে প্রিন্টারের পেপার সাইজের সাথে মিল রেখে ডিজাইন বদলান।',
        'tips': '',
        'faq': '',
        'important_notes': '',
    },
    {
        'link': '/login_themes_manager/',
        'title': 'How to Change Login Theme (কীভাবে লগইন থিম পরিবর্তন করবেন)',
        'description': 'সফটওয়্যারের লগইন পেজের ডিজাইন/থিম নির্বাচন ও সংরক্ষণ করা হয়।',
        'purpose': 'প্রতিষ্ঠানের পছন্দ অনুযায়ী লগইন পেজের চেহারা ঠিক করা।',
        'who_can_use': 'Super Admin',
        'steps': 'Step 1: Security Access Control > Security Services > Login Themes এ ক্লিক করুন।\nStep 2: পছন্দের থিম সিলেক্ট করুন।\nStep 3: Save করুন।',
        'required_fields': 'Theme',
        'validation_rules': '',
        'permissions': '"Login Themes" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '',
        'troubleshooting': 'পরিবর্তন না দেখালে ব্রাউজার রিফ্রেশ (Ctrl+F5) করুন।',
        'tips': '',
        'faq': '',
        'important_notes': '',
    },
    {
        'link': '/due_coll_allow_dis_policy/',
        'title': 'How to Set Due Allow, Discount and VAT Policy (বকেয়া অনুমতি, ডিসকাউন্ট ও ভ্যাট নীতি সেটআপ)',
        'description': 'প্রতিষ্ঠান অনুযায়ী বিলে বকেয়া (Due) রাখা যাবে কিনা এবং ব্রাঞ্চ অনুযায়ী Gross Discount ও VAT/Tax % নির্ধারণ করা হয়। বিলিং ফর্মে এই নীতি স্বয়ংক্রিয়ভাবে প্রয়োগ হয়।',
        'purpose': 'বকেয়া বিক্রি নিয়ন্ত্রণ এবং ব্রাঞ্চ অনুযায়ী ডিসকাউন্ট ও ভ্যাট সঠিকভাবে হিসাব করা।',
        'who_can_use': 'Super Admin, Admin',
        'steps': (
            'Step 1: Security Access Control > Security Services > Due collection Allow & Discount Policy এ ক্লিক করুন।\n'
            'Step 2: Organization সিলেক্ট করে Due Allow (বকেয়া অনুমতি) চালু/বন্ধ করে Submit করুন।\n'
            'Step 3: Branch অনুযায়ী Gross Discount দিন এবং Submit করুন।\n'
            'Step 4: Branch অনুযায়ী VAT/Tax % দিন এবং Submit করুন।'
        ),
        'required_fields': 'Organization\nBranch\nDiscount / VAT %',
        'validation_rules': 'Due অনুমতি বন্ধ থাকলে বিলিংয়ে বকেয়া রেখে বিল সেভ হবে না এবং Payment Correction এ টাকা কমিয়ে বকেয়া করা যাবে না।',
        'permissions': '"Due collection Allow & Discount Policy" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'ভুল ব্রাঞ্চে VAT % সেট করা।',
        'troubleshooting': 'বিলে "Due Payment Is Not Allowed!" আসলে এখানে Due অনুমতি দেখুন।',
        'tips': '',
        'faq': '',
        'important_notes': '',
    },
    {
        'link': '/package_list/',
        'title': 'How to Setup Packages (কীভাবে প্যাকেজ সেটআপ করবেন)',
        'description': 'সফটওয়্যারের বিক্রয় প্যাকেজ তৈরি, সংশোধন, Active/Inactive ও ডিলিট করা হয়। প্রতিটি প্যাকেজে কোন কোন ফিচার থাকবে তা মডিউল অনুযায়ী সিলেক্ট করা হয়।',
        'purpose': 'গ্রাহক প্রতিষ্ঠানকে প্রয়োজন অনুযায়ী ফিচারসহ প্যাকেজ দেওয়া।',
        'who_can_use': 'Super Admin (Software Admin)',
        'steps': 'Step 1: Security Access Control > Security Services > Package Setup এ ক্লিক করুন।\nStep 2: Create Package বাটনে ক্লিক করুন।\nStep 3: প্যাকেজের নাম, দাম, স্টোর ধরন ও বিবরণ দিন।\nStep 4: অন্তত একটি ফিচার সিলেক্ট করুন।\nStep 5: Save করুন।',
        'required_fields': 'Package Name\nকমপক্ষে ১টি Feature',
        'validation_rules': 'কোনো ফিচার সিলেক্ট না করলে সেভ হবে না: "অন্তত একটি ফিচার সিলেক্ট করুন"।',
        'permissions': '"Package Setup" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '',
        'troubleshooting': '',
        'tips': '',
        'faq': '',
        'important_notes': '',
    },
    {
        'link': '/org_package_manager/',
        'title': 'How to Assign Package to Organization (কীভাবে প্রতিষ্ঠানে প্যাকেজ দেবেন)',
        'description': 'প্রতিটি প্রতিষ্ঠান কোন প্যাকেজ ব্যবহার করবে তা নির্বাচন, পরিবর্তন, Activate/Deactivate করা এবং পরিবর্তনের ইতিহাস (কে, কখন, কী) দেখা যায়।',
        'purpose': 'গ্রাহক প্রতিষ্ঠানের প্যাকেজ ব্যবস্থাপনা ও অনুমোদিত ফিচার নিয়ন্ত্রণ।',
        'who_can_use': 'Super Admin (Software Admin)',
        'steps': 'Step 1: Security Access Control > Security Services > Organization Package এ ক্লিক করুন।\nStep 2: প্রতিষ্ঠান খুঁজে Assign/Change বাটনে ক্লিক করুন।\nStep 3: প্যাকেজ সিলেক্ট করে Save করুন।\nStep 4: প্রয়োজনে Toggle দিয়ে Active/Inactive করুন এবং History দেখুন।',
        'required_fields': 'Organization\nPackage',
        'validation_rules': 'একটি প্রতিষ্ঠানের এক সময়ে একটিই Active প্যাকেজ থাকে; পরিবর্তন করলে আগেরটি Inactive হয়।\nকোনো প্যাকেজ না থাকলে Activate করা যায় না, আগে Assign করতে হবে।',
        'permissions': '"Organization Package" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '',
        'troubleshooting': '',
        'tips': '',
        'faq': '',
        'important_notes': 'প্যাকেজ পরিবর্তন করলে বিলিং টেমপ্লেট স্বয়ংক্রিয়ভাবে মিলিয়ে নেওয়া হয়।',
    },
    {
        'link': '/feature-doc/',
        'title': 'How to Write Feature Documentation (AI Assistance) (কীভাবে ফিচার ডকুমেন্টেশন লিখবেন)',
        'description': 'প্রতিটি ফিচার কীভাবে ব্যবহার করতে হয় তার নির্দেশিকা (Title, Description, Purpose, Who Can Use, Navigation, Steps, Required Fields, Validation Rules, Permissions, Common Mistakes, Troubleshooting, Tips, FAQ, Important Notes, Screenshot, Video Link) এখানে লেখা ও সংরক্ষণ করা হয়। AI Assistant এবং বাংলা ভয়েস গাইড এই তথ্য থেকে ইউজারকে উত্তর দেয়।',
        'purpose': 'নতুন ইউজারকে প্রশিক্ষণ দেওয়া এবং AI Assistant কে সঠিক তথ্যের একমাত্র উৎস দেওয়া।',
        'who_can_use': 'Admin, Trainer, Super Admin',
        'steps': (
            'Step 1: Security Access Control > AI Assistance Setup > AI Assistance List এ ক্লিক করুন।\n'
            'Step 2: Add বাটনে ক্লিক করুন।\n'
            'Step 3: Module, Type ও Feature সিলেক্ট করুন।\n'
            'Step 4: Title, Description, Purpose, Steps (প্রতি লাইনে একটি ধাপ) ইত্যাদি পূরণ করুন।\n'
            'Step 5: প্রয়োজনে Screenshot ও Video Link দিন, Active টিক দিন।\n'
            'Step 6: Save করুন। লিস্ট থেকে View, Edit বা Delete করা যায়।'
        ),
        'required_fields': 'Module\nType\nFeature\nTitle\nDescription\nPurpose\nSteps',
        'validation_rules': 'Title, Description, Purpose ও Steps পূরণ থাকলে ডকুমেন্ট "Complete" হিসাবে ধরা হয়।\nশুধু Active ডকুমেন্ট AI Assistant ও ভয়েস গাইডে দেখায়।',
        'permissions': '"AI Assistance List" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'Steps এক লাইনে লিখে ফেলা; প্রতিটি ধাপ নতুন লাইনে লিখুন।\nWho Can Use কমা দিয়ে আলাদা না করা।',
        'troubleshooting': 'Feature ড্রপডাউনে না আসলে Module ও Type সঠিকভাবে সিলেক্ট করুন।',
        'tips': 'বাংলায় লিখলে ভয়েস গাইড সুন্দরভাবে পড়ে শোনায়।',
        'faq': 'Q: FAQ কীভাবে লিখব?\nA: প্রতি প্রশ্ন "Q: ..." এবং উত্তর "A: ..." আকারে আলাদা লাইনে লিখুন।',
        'important_notes': '',
    },
]
