# -*- coding: utf-8 -*-
"""Feature Doc seed: Home, Fixed Asset, HRM / Loan, Accounts (Cash Counter), Website and
system-wide topics (System Shutdown, Replica Login, Login & Password) that have no menu feature."""


def _web(link, title_en, title_bn, what, steps, fields):
    return {
        'link': link,
        'title': '%s (%s)' % (title_en, title_bn),
        'description': what,
        'purpose': 'প্রতিষ্ঠানের পাবলিক ওয়েবসাইটের কনটেন্ট সফটওয়্যার থেকেই হালনাগাদ রাখা।',
        'who_can_use': 'Admin, Website Manager',
        'steps': steps,
        'required_fields': fields,
        'validation_rules': '',
        'permissions': 'এই পেজের অ্যাক্সেস User Setup & Access থেকে দেওয়া থাকতে হবে।',
        'common_mistakes': 'খুব বড় সাইজের ছবি আপলোড করা, ফলে ওয়েবসাইট ধীর হয়ে যায়।',
        'troubleshooting': 'ওয়েবসাইটে পরিবর্তন না দেখালে ব্রাউজার রিফ্রেশ (Ctrl+F5) করুন।',
        'tips': '',
        'faq': '',
        'important_notes': '',
    }


DOCS = [
    # ================================================================== Home
    {
        'link': '/statistics_dashboard/',
        'title': 'How to Read the Statistics Dashboard (স্ট্যাটিস্টিকস ড্যাশবোর্ড কীভাবে দেখবেন)',
        'description': 'হোম পেজের ড্যাশবোর্ডে মোট বিক্রি, ক্যাশ কালেকশন, বকেয়া, স্টোর অনুযায়ী স্টক, আইটেম অনুযায়ী বিক্রি ও কনজাম্পশন চার্ট ও কার্ড আকারে দেখা যায়।',
        'purpose': 'এক নজরে ব্যবসার অবস্থা বোঝা এবং দ্রুত সিদ্ধান্ত নেওয়া।',
        'who_can_use': 'Owner, Branch Manager, Admin',
        'steps': 'Step 1: Home > BI Statistics > Status of Statistics এ ক্লিক করুন।\nStep 2: Organization, Branch ও সময়কাল (আজ/সপ্তাহ/মাস/কাস্টম তারিখ) সিলেক্ট করুন।\nStep 3: কার্ড ও চার্ট দেখুন; বিস্তারিত দেখতে সংশ্লিষ্ট রিপোর্টে যান।',
        'required_fields': '',
        'validation_rules': 'নিজের প্রতিষ্ঠানের তথ্যই দেখা যায়।',
        'permissions': '"Status of Statistics" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '',
        'troubleshooting': 'চার্ট খালি দেখালে সময়কাল পরিবর্তন করে দেখুন।',
        'tips': '',
        'faq': '',
        'important_notes': '',
    },
    # ================================================================== Fixed Asset
    {
        'link': '/fixed_asset_report/',
        'title': 'How to See Total Asset Report (মোট সম্পদ রিপোর্ট কীভাবে দেখবেন)',
        'description': 'স্টোর অনুযায়ী বর্তমান স্টকের ক্রয়মূল্যে মোট সম্পদের পরিমাণ (Stock Value) এবং সাপ্লায়ার অনুযায়ী বিস্তারিত দেখা যায়। Profit & Loss এর জন্য Accounts > Account Reports এ যাওয়া হয়।',
        'purpose': 'দোকানে থাকা মালের মোট মূল্য জানা।',
        'who_can_use': 'Owner, Accounts, Admin',
        'steps': 'Step 1: Fixed Asset > Fixed Asset > Total Asset এ ক্লিক করুন।\nStep 2: Organization সিলেক্ট করুন।\nStep 3: স্টোর অনুযায়ী মোট সম্পদ দেখুন; বিস্তারিত দেখতে স্টোরে ক্লিক করুন এবং প্রয়োজনে Supplier ফিল্টার দিন।',
        'required_fields': 'Organization',
        'validation_rules': '',
        'permissions': '"Total Asset" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'আইটেমের ক্রয়মূল্য (Purchase Price) না দেওয়া, ফলে সম্পদের মূল্য কম দেখায়।',
        'troubleshooting': '',
        'tips': '',
        'faq': '',
        'important_notes': '',
    },
    # ================================================================== HRM
    {
        'link': '/employees/',
        'title': 'How to Manage Employees (কীভাবে কর্মচারী তালিকা পরিচালনা করবেন)',
        'description': 'প্রতিষ্ঠানের সব কর্মচারীর তালিকা দেখা, সার্চ, বিস্তারিত দেখা, এডিট ও ডিলিট করা যায়।',
        'purpose': 'কর্মচারীদের তথ্য এক জায়গায় রাখা এবং বেতন/লোনের সাথে যুক্ত করা।',
        'who_can_use': 'HR, Admin',
        'steps': 'Step 1: HRM > HRM > Employees এ ক্লিক করুন।\nStep 2: নাম/কোড দিয়ে সার্চ করুন বা Organization/Branch ফিল্টার দিন।\nStep 3: View দিয়ে বিস্তারিত, Edit দিয়ে সংশোধন, Delete দিয়ে মুছুন।',
        'required_fields': '',
        'validation_rules': 'যে কর্মচারীর বেতনের রেকর্ড আছে তাকে Delete করলে মুছে না গিয়ে Inactive হয়ে যায়।',
        'permissions': '"Employees" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/employees/add/',
        'title': 'How to Add a New Employee (কীভাবে নতুন কর্মচারী যোগ করবেন)',
        'description': 'কর্মচারীর ব্যক্তিগত তথ্য (নাম, জন্ম তারিখ, লিঙ্গ, রক্তের গ্রুপ, বৈবাহিক অবস্থা, NID, ছবি), যোগাযোগ, ঠিকানা এবং চাকরির তথ্য (Employee Code, Designation, Department, Joining Date, Basic Salary) এন্ট্রি দেওয়া হয়।',
        'purpose': 'নতুন কর্মচারীকে সিস্টেমে যুক্ত করা।',
        'who_can_use': 'HR, Admin',
        'steps': 'Step 1: HRM > HRM > Add New Employee এ ক্লিক করুন।\nStep 2: Organization ও Branch সিলেক্ট করুন।\nStep 3: ব্যক্তিগত, যোগাযোগ ও চাকরির তথ্য পূরণ করুন।\nStep 4: Save করুন।',
        'required_fields': 'Organization\nBranch\nFirst Name\nEmployee Code\nDesignation\nJoining Date\nBasic Salary',
        'validation_rules': 'Employee Code অনন্য হতে হবে।\nফর্মে ভুল থাকলে "Please fix the errors below" দেখাবে।',
        'permissions': '"Add New Employee" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'Basic Salary না দেওয়া, ফলে বেতন হিসাব হয় না।', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/salary/',
        'title': 'How to Manage Salary List (বেতন তালিকা কীভাবে ব্যবহার করবেন)',
        'description': 'কর্মচারীদের পরিশোধিত সব বেতন/অগ্রিম/বোনাস মাস ও বছর অনুযায়ী দেখা, এডিট ও ডিলিট করা যায়।',
        'purpose': 'বেতন পরিশোধের ইতিহাস রাখা।',
        'who_can_use': 'HR, Accounts, Admin',
        'steps': 'Step 1: HRM > HRM > Salary List এ ক্লিক করুন।\nStep 2: মাস/বছর/কর্মচারী দিয়ে ফিল্টার করুন।\nStep 3: Edit বা Delete করুন।',
        'required_fields': '',
        'validation_rules': 'Cash এ দেওয়া বেতন এডিট/ডিলিট করলে Cash on Hand স্বয়ংক্রিয়ভাবে সমন্বয় হয় এবং লোন কর্তন থাকলে তা ফেরত যায়।',
        'permissions': '"Salary List" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/salary/add/',
        'title': 'How to Pay Salary (কীভাবে বেতন পরিশোধ করবেন)',
        'description': 'কর্মচারীর মাসিক বেতন, অগ্রিম (Advance), বোনাস, ইনসেনটিভ, অ্যালাউন্স বা অন্যান্য পেমেন্ট এন্ট্রি দেওয়া হয়। কর্মচারীর চলমান লোন থাকলে বেতন থেকে কিস্তি কাটা যায়। অগ্রিম কিস্তিতে ভাগ করে পরের মাসগুলোতে সমন্বয় করা যায়।',
        'purpose': 'বেতন পরিশোধ, লোন কর্তন ও ক্যাশের হিসাব একসাথে রাখা।',
        'who_can_use': 'HR, Accounts, Admin',
        'steps': (
            'Step 1: HRM > HRM > Add New Salary এ ক্লিক করুন।\n'
            'Step 2: Organization, Branch ও Employee সিলেক্ট করুন; Basic Salary স্বয়ংক্রিয়ভাবে আসবে।\n'
            'Step 3: Salary Type (Monthly/Advance/Bonus/Incentive/Allowance/Other), মাস ও বছর দিন।\n'
            'Step 4: প্রয়োজনে Allowance/Deduction ও Loan Deduction দিন।\n'
            'Step 5: Payment Mode (Cash, Cheque, Card, bKash, Nagad, Bank Deposit ইত্যাদি) দিন।\n'
            'Step 6: Save করুন।'
        ),
        'required_fields': 'Organization\nBranch\nEmployee\nSalary Type\nMonth\nYear\nPayment Mode',
        'validation_rules': 'একই কর্মচারীর একই মাসের মাসিক বেতন আগে দেওয়া হয়েছে কিনা সিস্টেম যাচাই করে।\nCash Session বাধ্যতামূলক হলে দিন Close থাকলে সেভ হবে না।',
        'permissions': '"Add New Salary" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'ভুল মাস সিলেক্ট করা।', 'troubleshooting': '', 'tips': '', 'faq': '',
        'important_notes': 'Cash এ পরিশোধিত বেতন ব্রাঞ্চের Cash on Hand থেকে বাদ যায় এবং Accounts এ খরচ হিসাবে যোগ হয়।',
    },
    {
        'link': '/salary/report/',
        'title': 'Salary Report (বেতন রিপোর্ট)',
        'description': 'নির্দিষ্ট মাস/বছর বা সময়ের কর্মচারী অনুযায়ী বেতন, বোনাস, কর্তন ও নিট পরিশোধের রিপোর্ট দেখা ও প্রিন্ট করা যায়।',
        'purpose': 'বেতনের মোট খরচ জানা ও অডিট করা।',
        'who_can_use': 'HR, Accounts, Owner',
        'steps': 'Step 1: HRM > HRM > Salary Report এ ক্লিক করুন।\nStep 2: Organization, Branch, মাস/বছর বা তারিখ দিন।\nStep 3: Search করুন এবং Print দিন।',
        'required_fields': 'Organization',
        'validation_rules': '', 'permissions': '"Salary Report" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/loan_list/',
        'title': 'How to Give and Collect Employee Loan (কীভাবে কর্মচারীকে লোন দেবেন ও আদায় করবেন)',
        'description': 'কর্মচারীকে লোন দেওয়া (Loan Disbursement), লোনের টাকা ফেরত নেওয়া (Loan Repayment) এবং লোনের তালিকা দেখা, এডিট ও ডিলিট করা যায়। বেতন থেকে কাটা কিস্তি (Salary Deduction) স্বয়ংক্রিয়ভাবে যুক্ত হয়।',
        'purpose': 'কর্মচারীর লোন ও বকেয়া লোনের হিসাব রাখা।',
        'who_can_use': 'HR, Accounts, Admin',
        'steps': (
            'Step 1: HRM > Loan Managements > Add New Loan এ ক্লিক করুন।\n'
            'Step 2: লোন দিতে Disbursement, ফেরত নিতে Repayment অপশন বেছে নিন।\n'
            'Step 3: কর্মচারী সার্চ করে সিলেক্ট করুন (Repayment এ চলমান লোন সিলেক্ট করুন)।\n'
            'Step 4: টাকা, তারিখ, Payment Method, Reference ও Remarks দিন।\n'
            'Step 5: Save করুন।'
        ),
        'required_fields': 'Organization\nBranch\nEmployee\nAmount\nTransaction Date\nPayment Method',
        'validation_rules': 'Repayment এর টাকা লোনের অবশিষ্ট ব্যালেন্সের বেশি হতে পারবে না।\nCash Session বাধ্যতামূলক হলে দিন Close থাকলে সেভ হবে না।',
        'permissions': '"Add New Loan" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/loan_report/',
        'title': 'Loan Report (লোন রিপোর্ট)',
        'description': 'কর্মচারী অনুযায়ী মোট লোন, ফেরত, বেতন থেকে কর্তন ও অবশিষ্ট লোন দেখা এবং কর্মচারীর বিস্তারিত লোন ইতিহাস দেখা যায়।',
        'purpose': 'কার কাছে কত লোন বাকি তা জানা।',
        'who_can_use': 'HR, Accounts, Owner',
        'steps': 'Step 1: HRM > Loan Managements > Loan Reports এ ক্লিক করুন।\nStep 2: Organization, Branch ও তারিখ দিন।\nStep 3: Search করুন; কর্মচারীর নামে ক্লিক করে বিস্তারিত দেখুন।',
        'required_fields': 'Organization',
        'validation_rules': '', 'permissions': '"Loan Reports" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/reports/salary-loan/',
        'title': 'Salary and Loan Report (বেতন ও লোন একত্রিত রিপোর্ট)',
        'description': 'কর্মচারী অনুযায়ী বেতন ও লোনের তথ্য এক রিপোর্টে দেখা যায়: বেতন, বোনাস, লোন প্রদান, ফেরত, কর্তন ও অবশিষ্ট।',
        'purpose': 'কর্মচারী সংক্রান্ত সব খরচ এক জায়গায় দেখা।',
        'who_can_use': 'HR, Accounts, Owner',
        'steps': 'Step 1: HRM > Salary Load Report > Salary & Loan Reports এ ক্লিক করুন।\nStep 2: Organization, Branch, কর্মচারী ও সময় দিন।\nStep 3: Search করুন এবং Print দিন।',
        'required_fields': 'Organization',
        'validation_rules': 'Super Admin ছাড়া অন্যরা শুধু নিজের প্রতিষ্ঠানের তথ্য দেখতে পান।',
        'permissions': '"Salary & Loan Reports" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },

    # ================================================================== Accounts
    {
        'link': '/accounts/day-close/',
        'title': 'How to Open and Close the Day (Cash Session & Day Close) (কীভাবে দিন শুরু ও Day Close করবেন)',
        'description': 'এক পেজেই পুরো দিনের ক্যাশ ব্যবস্থাপনা: সকালে আগের দিনের Cash on Hand (প্রয়োজনে অতিরিক্ত ক্যাশ) দিয়ে দিন Open করা, দিনভর বিল/কালেকশন, এবং রাতে ড্রয়ারের নোট গুনে (Denomination) বইয়ের হিসাবের সাথে পার্থক্য দেখা, ব্যাংক বা মেইন ব্রাঞ্চে জমা দেওয়া এবং দিন Close করা। বাকি টাকা পরের দিনের Opening Cash হয়।',
        'purpose': 'প্রতিদিনের ক্যাশ হিসাব মিলিয়ে লক করা, যাতে পরে কেউ পুরনো দিনের হিসাব বদলাতে না পারে এবং ঘাটতি/অতিরিক্ত (Short/Over) ধরা পড়ে।',
        'who_can_use': 'Cashier, Branch Manager, Accounts',
        'steps': (
            'Step 1: Accounts > Cash Counter > Day Close এ ক্লিক করুন।\n'
            'Step 2 (সকাল): Opening Cash যাচাই করুন (আগের দিনের Cash on Hand নিজে থেকে আসে); অতিরিক্ত ক্যাশ যোগ হলে টাকা, উৎস ও নোট দিন, তারপর Open Day তে ক্লিক করুন। এরপর বিলিং শুরু করা যাবে।\n'
            'Step 3 (রাত): নিজের ক্যাশ সেশন থাকলে আগে সেটি Close করুন।\n'
            'Step 4: ড্রয়ারের নোট গুনে প্রতিটি নোটের সংখ্যা (১০০০, ৫০০, ২০০, ১০০...) দিন অথবা মোট টাকা লিখুন।\n'
            'Step 5: বইয়ের হিসাব (Expected) ও গোনা টাকার পার্থক্য দেখুন; প্রয়োজনে নোট লিখুন।\n'
            'Step 6: ব্যাংকে জমা দিলে Bank Deposit ও ব্যাংক, মেইন ব্রাঞ্চে পাঠালে Main Branch Deposit দিন।\n'
            'Step 7: Close Day তে ক্লিক করুন। দিন লক হয়ে যাবে এবং বাকি টাকা পরের দিনের Cash on Hand হবে।'
        ),
        'required_fields': 'Opening Cash (Open এর সময়)\nCounted Cash / Denomination (Close এর সময়)',
        'validation_rules': (
            'আগের দিন Close না করলে আজকের দিন Open বা বিলিং করা যায় না (Cash Session বাধ্যতামূলক হলে)।\n'
            'Cash Point দেওয়া না থাকলে Day Close করা যায় না: Admin কে Accounts > Cash Points > Users থেকে দিতে বলুন।\n'
            'Close হওয়া দিনের খরচ, ব্যাংক জমা, ক্যারিং কস্ট ইত্যাদি এডিট/ডিলিট করা যায় না।\n'
            'Close হওয়া দিন প্রয়োজনে কারণ লিখে Reopen করা যায়।'
        ),
        'permissions': '"Day Close" পেজ অ্যাক্সেস এবং Accounts > Cash Points থেকে Cash Point অ্যাক্সেস লাগবে।',
        'common_mistakes': 'আগের দিন Close না করে চলে যাওয়া, ফলে পরের দিন বিলিং আটকে যায়।\nনোট গুনতে ভুল করা।\nব্যাংক জমা Day Close এ দিয়ে আবার Bank Statement এ দেওয়া।',
        'troubleshooting': 'বিলিং এ "Day not opened/previous day not closed" আসলে এই পেজে আগে পুরনো দিন Close, তারপর আজকের দিন Open করুন।\nভুল পে-মোডে নেওয়া টাকার জন্য দিন Reopen না করে Billing > Payment Correction ব্যবহার করুন।',
        'tips': 'ক্যাশিয়াররা নিজেদের সেশন Close করার সময় নোট গুনলে Day Close এ সেই গোনা নিজে থেকে চলে আসে, দুইবার গুনতে হয় না।',
        'faq': 'Q: পার্থক্য (Short/Over) থাকলে কী হবে?\nA: পার্থক্য রেকর্ড হয় এবং Cash Closing Review ও Session Variance রিপোর্টে দেখা যায়।\nQ: Close হওয়া দিন আবার খোলা যায়?\nA: হ্যাঁ, কারণ লিখে Reopen করা যায়।',
        'important_notes': 'Day Close পুরো ব্রাঞ্চের (সব Cash Point একসাথে) জন্য।',
    },
    {
        'link': '/accounts/cash-session/',
        'title': 'Cash Session (ক্যাশ সেশন)',
        'description': 'প্রতিটি ক্যাশিয়ারের শিফটের কাউন্টার: শুরুতে হাতে থাকা টাকা দিয়ে সেশন Open, দিনভর বিল নেওয়া, শেষে নোট গুনে সেশন Close। এই অংশ এখন Day Close পেজের ভিতরেই আছে; পুরনো লিংকে ক্লিক করলে Day Close পেজে নিয়ে যায়।',
        'purpose': 'প্রতিটি ক্যাশিয়ারের আলাদা হিসাব রাখা এবং কার কাউন্টারে পার্থক্য হয়েছে তা চিহ্নিত করা।',
        'who_can_use': 'Cashier',
        'steps': 'Step 1: Accounts > Cash Counter > Cash Session (বা Day Close) এ ক্লিক করুন।\nStep 2: নিজের সেশন Open করুন।\nStep 3: শিফট শেষে নোট গুনে সেশন Close করুন।\nStep 4: ম্যানেজার Cash Closing Review থেকে সেশন যাচাই করবেন।',
        'required_fields': 'Opening Cash\nCounted Cash',
        'validation_rules': 'Accounts Settings এ ব্রাঞ্চের জন্য "নিজের কাউন্টার Open" নিয়ম চালু থাকলে সেশন Open না করে বিল করা যায় না।',
        'permissions': '"Cash Session" / "Day Close" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/accounts/cash-review/',
        'title': 'How to Review Cash Closing (কীভাবে ক্যাশ ক্লোজিং যাচাই করবেন)',
        'description': 'ম্যানেজারের জন্য: প্রতিটি কাউন্টার/সেশনে কত টাকা থাকার কথা ছিল, কত গোনা হয়েছে এবং পার্থক্য কত তা দেখা যায়। Close হওয়া সেশন খুলে দেখে Accept করা হয়। Waiting, With a difference, Reviewed, Still open ও All ট্যাব আছে।',
        'purpose': 'ক্যাশিয়ারদের ক্যাশ হিসাবের উপর নজরদারি রাখা।',
        'who_can_use': 'Branch Manager, Accounts',
        'steps': 'Step 1: Accounts > Cash Counter > Cash Closing Review এ ক্লিক করুন।\nStep 2: তারিখ ও ক্যাশিয়ার ফিল্টার দিন।\nStep 3: "Waiting for review" ট্যাবে সেশন খুলে হিসাব দেখুন।\nStep 4: নোট লিখে Accept করুন।',
        'required_fields': '',
        'validation_rules': 'শুধু Close হওয়া সেশনই Accept করা যায়।',
        'permissions': '"Cash Closing Review" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': 'পার্থক্য থাকা সেশন আলাদা ট্যাবে দেখুন।', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/accounts/noncash-verify/',
        'title': 'How to Verify bKash / Card Payments (কীভাবে bKash/কার্ড পেমেন্ট যাচাই করবেন)',
        'description': 'bKash, Nagad, কার্ড বা চেকে নেওয়া পেমেন্টগুলো স্টেটমেন্ট বা SMS এর সাথে মিলিয়ে Verified অথবা সমস্যা থাকলে Disputed হিসাবে চিহ্নিত করা হয়।',
        'purpose': 'নন-ক্যাশ পেমেন্ট আসলেই অ্যাকাউন্টে এসেছে কিনা নিশ্চিত করা।',
        'who_can_use': 'Branch Manager, Accounts',
        'steps': 'Step 1: Accounts > Cash Counter > bKash / Card Verification এ ক্লিক করুন।\nStep 2: তারিখ ও পে-মোড ফিল্টার দিন।\nStep 3: "Waiting" ট্যাবে পেমেন্টগুলো স্টেটমেন্টের সাথে মিলিয়ে টিক দিন।\nStep 4: Verified বা Disputed সিলেক্ট করে নোটসহ Save করুন।',
        'required_fields': 'Payment(s)\nMark (Verified / Disputed / Pending)',
        'validation_rules': 'Payment Correction এ পরিবর্তিত পেমেন্টের Verification টিক বাতিল হয়ে আবার Waiting এ আসে।',
        'permissions': '"bKash / Card Verification" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/accounts/reports/',
        'title': 'How to Use Account Reports (কীভাবে অ্যাকাউন্ট রিপোর্ট দেখবেন)',
        'description': 'সফটওয়্যারে এন্ট্রি হওয়া বিল, কালেকশন, ক্রয়, খরচ, ব্যাংক জমা, বেতন ও লোন থেকে স্বয়ংক্রিয়ভাবে তৈরি হিসাবের রিপোর্ট: Daily Close Pack, Cash Book, Cash Session/Closing Variance, bKash/Card Verification, Customer Dues, Supplier Dues, Party Statement, Profit & Loss, Expense Register, Balance Sheet, Trial Balance, Account Ledger ও Day Book।',
        'purpose': 'আলাদা করে হিসাব না লিখেই ব্যবসার আর্থিক অবস্থা জানা।',
        'who_can_use': 'Owner, Accounts, Branch Manager',
        'steps': 'Step 1: Accounts > Accounts > Account Reports এ ক্লিক করুন।\nStep 2: বাম পাশ থেকে রিপোর্ট বেছে নিন।\nStep 3: Organization, Branch ও তারিখ/সময়কাল দিন।\nStep 4: Run করুন এবং প্রয়োজনে Print দিন।',
        'required_fields': 'Report\nDate / Period',
        'validation_rules': 'Daily Close Pack এর জন্য Branch সিলেক্ট বাধ্যতামূলক।',
        'permissions': '"Account Reports" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '',
        'troubleshooting': 'রিপোর্টে সংখ্যা ভুল মনে হলে মূল এন্ট্রি (বিল, খরচ, পেমেন্ট) ঠিক আছে কিনা দেখুন; রিপোর্ট সেখান থেকেই তৈরি হয়।',
        'tips': 'প্রতিদিন Day Close এর পর Daily Close Pack প্রিন্ট করে রাখুন।',
        'faq': 'Q: Trial Balance এ দুই পাশ না মিললে?\nA: প্রয়োজনীয় সংশোধন Journal Voucher দিয়ে করুন এবং অ্যাকাউন্ট্যান্টের সাথে যাচাই করুন।',
        'important_notes': '',
    },
    {
        'link': '/accounts/journals/',
        'title': 'How to Enter a Journal Voucher (কীভাবে জার্নাল ভাউচার এন্ট্রি দেবেন)',
        'description': 'অ্যাকাউন্ট্যান্টের জন্য: এমন সমন্বয় যা অন্য কোনো স্ক্রিন থেকে এন্ট্রি দেওয়া যায় না (যেমন মালিকের মূলধন বা কোনো সংশোধন), Debit/Credit আকারে এন্ট্রি দেওয়া হয়।',
        'purpose': 'হিসাবের বিশেষ সমন্বয় রেকর্ড করা।',
        'who_can_use': 'Accounts',
        'steps': 'Step 1: Accounts > Accounts > Journal Voucher এ ক্লিক করুন।\nStep 2: তারিখ ও বিবরণ দিন।\nStep 3: অ্যাকাউন্ট সিলেক্ট করে Debit ও Credit লাইন যোগ করুন।\nStep 4: মোট Debit ও Credit সমান হলে Save করুন।',
        'required_fields': 'Date\nAccount\nDebit / Credit Amount\nNarration',
        'validation_rules': 'মোট Debit ও মোট Credit অবশ্যই সমান হতে হবে।',
        'permissions': '"Journal Voucher" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'বিল/খরচ যেগুলো অন্য স্ক্রিন থেকে আসে সেগুলো আবার JV তে দেওয়া (ডাবল হয়)।',
        'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/accounts/chart-of-accounts/',
        'title': 'Chart of Accounts (হিসাবের তালিকা)',
        'description': 'রিপোর্টগুলো যে অ্যাকাউন্ট তালিকা ব্যবহার করে তা দেখা যায়। সফটওয়্যার নিজেই অ্যাকাউন্টগুলো তৈরি ও পূরণ করে; প্রয়োজন হলে গ্রুপের অধীনে Code ও Name দিয়ে নতুন অ্যাকাউন্ট যোগ করা যায়।',
        'purpose': 'হিসাবের কাঠামো দেখা ও প্রয়োজনমতো নতুন হেড যোগ করা।',
        'who_can_use': 'Accounts, Admin',
        'steps': 'Step 1: Accounts > Accounts > Chart of Accounts এ ক্লিক করুন।\nStep 2: অ্যাকাউন্ট তালিকা দেখুন।\nStep 3: নতুন অ্যাকাউন্ট লাগলে Parent Group সিলেক্ট করে Code ও Name দিয়ে Add করুন।',
        'required_fields': 'Parent Group\nCode\nName',
        'validation_rules': 'Code ও Name খালি রাখা যাবে না।',
        'permissions': '"Chart of Accounts" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': 'অপ্রয়োজনে নতুন অ্যাকাউন্ট তৈরি করা।', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/accounts/settings/',
        'title': 'Accounts Settings (অ্যাকাউন্টস সেটিংস)',
        'description': 'প্রতিটি ব্রাঞ্চের জন্য দৈনিক Cash Open/Close বাধ্যতামূলক। এখানে ব্রাঞ্চ অনুযায়ী প্রতিটি ক্যাশিয়ারকে নিজের কাউন্টার (Cash Session) Open করতে বাধ্য করা হবে কিনা তা ON/OFF করা যায়।',
        'purpose': 'ক্যাশ নিয়ন্ত্রণের নিয়ম ব্রাঞ্চ অনুযায়ী ঠিক করা।',
        'who_can_use': 'Admin, Super Admin',
        'steps': 'Step 1: Accounts > Accounts > Accounts Settings এ ক্লিক করুন।\nStep 2: প্রতিটি ব্রাঞ্চের Cashier session rule ON বা OFF করুন।\nStep 3: Save করুন।',
        'required_fields': '',
        'validation_rules': 'শুধু Admin/Staff ইউজার এই সেটিংস পরিবর্তন করতে পারেন।',
        'permissions': '"Accounts Settings" পেজ অ্যাক্সেস এবং Admin হতে হবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    {
        'link': '/accounts/cash-points/',
        'title': 'How to Setup Cash Points (কীভাবে ক্যাশ পয়েন্ট সেটআপ করবেন)',
        'description': 'Cash Point হলো ব্রাঞ্চের একটি বিলিং কাউন্টার। এখানে কাউন্টার তৈরি, কোন কোন স্টোর ও ফর্ম (বিলিং, কালেকশন, পেমেন্ট, খরচ, GRN, LP ইত্যাদি) ঐ কাউন্টারে চলবে তা সেট, ডিফল্ট স্টোর নির্ধারণ এবং কোন ইউজার কোন Cash Point থেকে কাজ করবেন তা দেওয়া হয়।',
        'purpose': 'বিলিং, দিন Open/Close ও ক্যাশ সেশন কাউন্টার অনুযায়ী আলাদা করে নিয়ন্ত্রণ করা।',
        'who_can_use': 'Admin, Super Admin',
        'steps': (
            'Step 1: Accounts > Accounts > Cash Points এ ক্লিক করুন।\n'
            'Step 2: Branch সিলেক্ট করে Add দিয়ে Cash Point এর নাম ও কোড দিন।\n'
            'Step 3: স্টোর ও ফর্ম টিক দিন এবং ডিফল্ট স্টোর বেছে নিন।\n'
            'Step 4: Save করুন।\n'
            'Step 5: Users অংশে ইউজারদের Cash Point অ্যাক্সেস দিন।'
        ),
        'required_fields': 'Branch\nCash Point Name (কমপক্ষে ২ অক্ষর)\nStore',
        'validation_rules': 'একই ব্রাঞ্চে একই নামের দুটি Cash Point হতে পারবে না।\nশুধু Admin/Staff ইউজার Cash Point সেটআপ করতে পারেন।',
        'permissions': '"Cash Points" পেজ অ্যাক্সেস এবং Admin হতে হবে।',
        'common_mistakes': 'Cash Point তৈরি করে ইউজারকে অ্যাক্সেস না দেওয়া, ফলে ইউজার বিল বা Day Close করতে পারেন না।',
        'troubleshooting': '"No cash point is given to you" আসলে এখানে Users অংশ থেকে অ্যাক্সেস দিন।',
        'tips': '', 'faq': '', 'important_notes': '',
    },

    # ================================================================== Website
    {
        'link': '/web/sites/',
        'title': 'Web Sites (ওয়েবসাইট)',
        'description': 'প্রতিষ্ঠানের পাবলিক ওয়েবসাইট দেখা ও ওয়েবসাইট সংক্রান্ত সেটিংসে যাওয়া যায়। ওয়েবসাইটের কনটেন্ট Advertisement, Photo Gallery, YouTube, FAQ, About Us ইত্যাদি মডিউল থেকে আসে।',
        'purpose': 'সফটওয়্যার থেকেই প্রতিষ্ঠানের ওয়েবসাইট পরিচালনা করা।',
        'who_can_use': 'Admin, Website Manager',
        'steps': 'Step 1: Home > Web site > Web Sites এ ক্লিক করুন।\nStep 2: ওয়েবসাইট দেখুন এবং প্রয়োজনীয় কনটেন্ট মডিউলে গিয়ে হালনাগাদ করুন।',
        'required_fields': '', 'validation_rules': '', 'permissions': '"Web Sites" পেজ অ্যাক্সেস লাগবে।',
        'common_mistakes': '', 'troubleshooting': '', 'tips': '', 'faq': '', 'important_notes': '',
    },
    _web('/advertisment_item_list/', 'Advertisements', 'বিজ্ঞাপন/ব্যানার',
         'ওয়েবসাইটের ব্যানার/বিজ্ঞাপন (Title, Banner Text, Startup Price, ছবি) তৈরি, এডিট ও Publish/Unpublish করা যায়।',
         'Step 1: Advertisement Items > Advertisement List > Advertisements এ ক্লিক করুন।\nStep 2: Add দিয়ে Title, Text, Price ও ছবি দিন।\nStep 3: Publish টিক দিয়ে Save করুন।',
         'Title\nBanner Image'),
    _web('/add_new_photo_gallery_list/', 'Photo Gallery', 'ফটো গ্যালারি',
         'ওয়েবসাইটের ফটো গ্যালারি (গ্যালারির নাম, থাম্বনেইল টাইটেল, বিবরণ) এবং প্রতিটি গ্যালারিতে একাধিক ছবি, কভার ও থাম্বনেইল ছবি যোগ করা যায়।',
         'Step 1: Photos Gallery > Photos Gallery > Add New Photo Gallery এ ক্লিক করুন।\nStep 2: গ্যালারির নাম ও বিবরণ দিন।\nStep 3: ছবি আপলোড করে কভার/থাম্বনেইল চিহ্নিত করুন।\nStep 4: Save করুন।',
         'Gallery Name\nPhotos'),
    _web('/inquire_list/', 'Inquire List', 'অনুসন্ধান/ইনকোয়ারি তালিকা',
         'ওয়েবসাইট থেকে আসা গ্রাহকের অনুসন্ধান (নাম, ইমেইল, ফোন, প্রশ্ন, পরিকল্পনা, মন্তব্য) তালিকা আকারে দেখা যায়।',
         'Step 1: Inquire Manager > Inquire Manager > Inquire List এ ক্লিক করুন।\nStep 2: তারিখ অনুযায়ী অনুসন্ধান দেখুন।\nStep 3: গ্রাহকের সাথে যোগাযোগ করে ফলো-আপ করুন।',
         ''),
    _web('/facebook_posts_sync/', 'Facebook Posts Sync', 'ফেসবুক পোস্ট সিঙ্ক',
         'প্রতিষ্ঠানের ফেসবুক পেজের পোস্ট (টেক্সট, ছবি, লিংক) ওয়েবসাইটে দেখানোর জন্য সিঙ্ক করা হয়।',
         'Step 1: আগে Facebook Access Settings এ Page ID ও Access Token দিন।\nStep 2: YouTube Gallery > Facebook Sync > Facebook Posts Sync এ ক্লিক করুন।\nStep 3: Sync বাটনে ক্লিক করুন।',
         ''),
    _web('/facebook_settings/', 'Facebook Access Settings', 'ফেসবুক অ্যাক্সেস সেটিংস',
         'ফেসবুক পোস্ট সিঙ্কের জন্য ফেসবুক পেজের Page ID ও Access Token সংরক্ষণ করা হয়।',
         'Step 1: YouTube Gallery > Facebook Sync > Facebook Access Settings এ ক্লিক করুন।\nStep 2: Page ID ও Access Token দিন।\nStep 3: Save করুন।',
         'Page ID\nAccess Token'),
    _web('/video_list/', 'YouTube Videos List', 'ইউটিউব ভিডিও তালিকা',
         'ওয়েবসাইটে দেখানোর জন্য ইউটিউব ভিডিওর Title ও Embed (iframe) কোড যোগ, এডিট ও ডিলিট করা যায়।',
         'Step 1: YouTube Gallery > YouTube Gallery > You Tube Videos List এ ক্লিক করুন।\nStep 2: Add দিয়ে Title ও ইউটিউবের Embed কোড দিন।\nStep 3: Save করুন।',
         'Title\nIframe Code'),
    _web('/faq_list/', 'FAQ List', 'সাধারণ জিজ্ঞাসা তালিকা',
         'ওয়েবসাইটের "Why Us" অংশের প্রশ্নোত্তর (FAQ) তালিকা দেখা, এডিট, Active/Inactive ও ডিলিট করা যায়।',
         'Step 1: Why us > Why us > Faq Lists এ ক্লিক করুন।\nStep 2: Edit দিয়ে প্রশ্ন/উত্তর বা Serial পরিবর্তন করুন।\nStep 3: Save করুন।',
         ''),
    _web('/faq_create/', 'Add New FAQ', 'নতুন FAQ যোগ',
         'ওয়েবসাইটের জন্য নতুন প্রশ্ন (Question), উত্তর (Answer) ও প্রদর্শনের ক্রম (Serial) যোগ করা হয়।',
         'Step 1: Why us > Why us > Add New Faq এ ক্লিক করুন।\nStep 2: Question, Answer ও Serial দিন এবং Active টিক দিন।\nStep 3: Save করুন।',
         'Question\nAnswer\nSerial'),
    _web('/about/', 'About Us Info', 'আমাদের সম্পর্কে তথ্য',
         'ওয়েবসাইটের About Us পেজের হেডার ও বিবরণ, টিম মেম্বার (নাম, পদবি, ছবি, সোশ্যাল লিংক), পুরস্কার, সার্টিফিকেট এবং "Life at Our" অংশ যোগ ও সংশোধন করা হয়।',
         'Step 1: About Us > About Us > Add new About Info এ ক্লিক করুন।\nStep 2: প্রয়োজনীয় অংশ (About, Team, Award, Certificate, Life at Our) বেছে নিয়ে তথ্য দিন।\nStep 3: Save করুন।',
         'Header\nDescription'),

    # ================================================================== System-wide topics (no menu feature)
    {
        'link': None,
        'title': 'How to Shut Down the System (কীভাবে সিস্টেম শাটডাউন করবেন)',
        'description': 'প্রতিষ্ঠান অনুযায়ী নির্দিষ্ট সময়ের (৩০ মিনিট, ১, ২, ৬, ১২ বা ২৪ ঘণ্টা; ডিফল্ট ৬ ঘণ্টা) জন্য সিস্টেম বন্ধ করা যায়। শাটডাউন করলে ঐ প্রতিষ্ঠানের সব সাধারণ ইউজার সাথে সাথে লগআউট হয়ে যান এবং মেয়াদ শেষ না হওয়া পর্যন্ত লগইন করতে পারেন না। অন্য প্রতিষ্ঠানের উপর কোনো প্রভাব পড়ে না।',
        'purpose': 'হিসাব মেলানো, ডাটা সংশোধন বা জরুরি প্রয়োজনে সাময়িকভাবে সবার কাজ বন্ধ রাখা।',
        'who_can_use': 'Admin, Super Admin (Software Admin)',
        'navigation': 'Profile মেনু > System Shutdown',
        'steps': (
            'Step 1: উপরের প্রোফাইল মেনু থেকে System Shutdown অপশনে ক্লিক করুন।\n'
            'Step 2: সময়কাল (Duration) বেছে নিন। Super Admin হলে কোন প্রতিষ্ঠান বন্ধ হবে তাও সিলেক্ট করুন।\n'
            'Step 3: Shutdown নিশ্চিত করুন।\n'
            'Step 4: সাধারণ ইউজার নিজে শাটডাউন করলে নিজেও লগআউট হয়ে যাবেন।\n'
            'Step 5: মেয়াদের আগে সিস্টেম চালু করতে Super Admin "Lift/Turn On" অপশন ব্যবহার করবেন।'
        ),
        'required_fields': 'Duration\nOrganization (Super Admin এর ক্ষেত্রে)',
        'validation_rules': 'শুধু Software Admin (Super Admin) শাটডাউন তুলে নিয়ে সিস্টেম আবার চালু করতে পারেন।\nSuper Admin শাটডাউনের সময়ও লগইন থাকেন।',
        'permissions': 'সাধারণ Admin শুধু নিজের প্রতিষ্ঠান বন্ধ করতে পারেন; Super Admin যেকোনো প্রতিষ্ঠান বন্ধ ও চালু করতে পারেন।',
        'common_mistakes': 'কাজ চলাকালীন সতর্ক না করে শাটডাউন করা, ফলে অসম্পূর্ণ বিল হারিয়ে যায়।',
        'troubleshooting': 'লগইনে "System is temporarily down for this organization until ..." আসলে নির্দিষ্ট সময় পর্যন্ত অপেক্ষা করুন অথবা Software Admin এর সাথে যোগাযোগ করুন।',
        'tips': 'শাটডাউনের আগে সবাইকে বিল সেভ করে লগআউট করতে বলুন।',
        'faq': '',
        'important_notes': '',
    },
    {
        'link': None,
        'title': 'Replica Login (রেপ্লিকা লগইন)',
        'description': 'Replica হলো একটি আলাদা লগইন (/accounts/rep/v2/login/), যেখানে ইউজার মূল সফটওয়্যারের সীমিত একটি সংস্করণ ব্যবহার করেন। শুধু Module & Feature Setup এ "Replica?" টিক দেওয়া এবং User Setup & Access এর Replica Access ট্যাবে ইউজারকে দেওয়া ফিচারগুলোই মেনুতে দেখা যায়। লগইনের নিয়ম (পাসওয়ার্ড, প্রতিষ্ঠান, মেয়াদ, সার্ভিস চার্জ) মূল লগইনের মতোই।',
        'purpose': 'নির্দিষ্ট ইউজারকে শুধু প্রয়োজনীয় কিছু ফিচারসহ আলাদা পরিবেশে কাজ করতে দেওয়া।',
        'who_can_use': 'Admin (সেটআপ), নির্ধারিত Replica ইউজার',
        'navigation': 'Replica Login Page: /accounts/rep/v2/login/',
        'steps': (
            'Step 1: Module & Feature Setup এ যে ফিচারগুলো Replica তে দেখাতে চান সেগুলোতে "Replica?" টিক দিন।\n'
            'Step 2: User Setup & Access এ ইউজার খুলে Replica Access ট্যাবে ফিচারগুলো টিক দিয়ে Save করুন।\n'
            'Step 3: ইউজার /accounts/rep/v2/login/ লিংকে গিয়ে নিজের Username ও Password দিয়ে লগইন করবেন।\n'
            'Step 4: লগইনের পর শুধু অনুমোদিত ফিচারগুলো মেনুতে দেখা যাবে।'
        ),
        'required_fields': 'Username\nPassword\nOrganization',
        'validation_rules': 'Replica সেশনে Replica Access সেটিং পরিবর্তন করা যায় না; মূল লগইন থেকে করতে হয়।\nকোনো ফিচার থেকে "Replica?" টিক তুলে দিলে সব ইউজারের ঐ ফিচারের Replica Access মুছে যায়।',
        'permissions': 'Replica Access দিতে User Setup & Access পেজের অনুমতি লাগে; "Replica?" টিক দিতে Module & Feature Setup এর অনুমতি লাগে।',
        'common_mistakes': 'ফিচারে "Replica?" টিক না দিয়ে ইউজারকে Replica Access দিতে চাওয়া।',
        'troubleshooting': 'সেশন শেষ হলে Replica লগইন পেজে ফিরিয়ে নেওয়া হয়; আবার লগইন করুন।',
        'tips': '',
        'faq': '',
        'important_notes': '',
    },
    {
        'link': None,
        'title': 'How to Login and Reset Password (কীভাবে লগইন ও পাসওয়ার্ড রিসেট করবেন)',
        'description': 'Username, Password ও Organization দিয়ে সফটওয়্যারে লগইন করা হয়। পাসওয়ার্ড ভুলে গেলে ইমেইলে OTP নিয়ে নতুন পাসওয়ার্ড সেট করা যায়। লগইনের পর প্রোফাইল থেকে নিজের তথ্য ও পাসওয়ার্ড পরিবর্তন করা যায়।',
        'purpose': 'নিরাপদভাবে সফটওয়্যারে প্রবেশ ও অ্যাকাউন্ট সুরক্ষিত রাখা।',
        'who_can_use': 'সকল ইউজার',
        'navigation': 'Login Page',
        'steps': (
            'Step 1: লগইন পেজে Username ও Password দিন এবং Organization সিলেক্ট করুন।\n'
            'Step 2: Login বাটনে ক্লিক করুন; ডিফল্ট পেজ খুলবে।\n'
            'Step 3: পাসওয়ার্ড ভুলে গেলে "Forgot Password" এ ক্লিক করে ইমেইলে আসা OTP দিন এবং নতুন পাসওয়ার্ড সেট করুন।\n'
            'Step 4: লগইনের পর প্রোফাইল > Change Password থেকে বর্তমান ও নতুন পাসওয়ার্ড দিয়ে পরিবর্তন করুন।'
        ),
        'required_fields': 'Username\nPassword\nOrganization',
        'validation_rules': (
            'ভুল Username/Password হলে: "Invalid Username and Password"।\n'
            'অ্যাকাউন্টের মেয়াদ শেষ হলে: "User Account Expired"; Inactive হলে: "User Account is Inactive"।\n'
            'প্রতিষ্ঠান শাটডাউন থাকলে বা সার্ভিস চার্জ বকেয়া থাকলে লগইন বন্ধ থাকে।\n'
            'বারবার ভুল চেষ্টা করলে কিছুক্ষণের জন্য আটকে যায়: "Too many requests"।'
        ),
        'permissions': '',
        'common_mistakes': 'ভুল Organization সিলেক্ট করা।\nCaps Lock চালু রেখে পাসওয়ার্ড দেওয়া।',
        'troubleshooting': 'মেয়াদ বা Inactive সমস্যায় Admin এর সাথে যোগাযোগ করুন। সার্ভিস চার্জ সংক্রান্ত মেসেজ আসলে Service Charge Payment পরিশোধ করুন।',
        'tips': 'নিয়মিত পাসওয়ার্ড পরিবর্তন করুন এবং কারও সাথে শেয়ার করবেন না।',
        'faq': '',
        'important_notes': '',
    },
]
