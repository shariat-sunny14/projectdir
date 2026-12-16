"""Puts the Accounts pages into the software's own menu tables (module_setup: module_list / module_type / feature_list),
so they show in Module Setup, in User Setup > Access and in the side menu like every other page."""

# (menu group, page name, link, icon, older links of the same page)
PAGES = [
    ('Cash Counter', 'Cash Session & Day Close', '/accounts/day-close/', 'bx bx-lock-alt', ()),
    ('Cash Counter', 'Cash Session', '/accounts/cash-session/', 'bx bx-wallet', ()),
    ('Cash Counter', 'Cash Closing Review', '/accounts/cash-review/', 'bx bx-clipboard', ()),
    ('Cash Counter', 'bKash / Card Verification', '/accounts/noncash-verify/', 'bx bx-credit-card', ()),
    ('Accounts', 'Account Reports', '/accounts/reports/', 'bx bx-bar-chart-alt-2', ('/accounts/reports/trial-balance/',)),
    ('Accounts', 'Journal Voucher', '/accounts/journals/', 'bx bx-book-add', ()),
    ('Accounts', 'Chart of Accounts', '/accounts/chart-of-accounts/', 'bx bx-sitemap', ()),
    ('Accounts', 'Accounts Settings', '/accounts/settings/', 'bx bx-cog', ()),
    ('Accounts', 'Cash Points', '/accounts/cash-points/', 'bx bx-store-alt', ()),
]
GROUP_ICON = {'Cash Counter': 'bx bx-calculator', 'Accounts': 'bx bx-bar-chart-alt-2'}
RETIRED = ('/accounts/',)  # the old overview page; the 4-step guide on every cash page replaces it


def ensure_menu(log=print):
    """Create / bring up to date the 'Accounts' module with two menu groups (Cash Counter, Accounts) and one feature per page.
    Safe to run again. Returns the active features."""
    from module_setup.models import module_list, module_type, feature_list
    mod = module_list.objects.filter(module_name='Accounts').first()
    if not mod:
        mod = module_list(module_no='ACC', module_name='Accounts', module_code='ACC', is_active=True)
        mod.save()
        log('module_list: added Accounts')
    types = {}
    for i, g in enumerate(GROUP_ICON, 1):
        t = module_type.objects.filter(module_id=mod, type_name=g).first()
        if not t:
            t = module_type(type_no='ACC%d' % i, type_name=g, type_code='ACC%d' % i, module_id=mod, type_icon=GROUP_ICON[g], is_active=True)
            t.save()
            log('module_type: added %s' % g)
        types[g] = t
    feats = []
    for i, (g, name, link, icon, old) in enumerate(PAGES, 1):
        f = feature_list.objects.filter(feature_page_link__in=(link,) + tuple(old)).first()
        if not f:
            f = feature_list(feature_no='ACC%02d' % i, feature_name=name, feature_type='Form', serial_no=900 + i, feature_code='ACC%02d' % i,
                             feature_page_link=link, command_name=name, module_id=mod, type_id=types[g], feature_icon=icon, is_active=True)
            f.save()
            log('feature_list: added %s' % name)
        else:
            feature_list.objects.filter(pk=f.pk).update(feature_name=name, feature_page_link=link, command_name=name, feature_icon=icon,
                                                        type_id=types[g], module_id=mod, serial_no=900 + i, is_active=True)
            f.refresh_from_db()
        feats.append(f)
    n = feature_list.objects.filter(feature_page_link__in=RETIRED, module_id=mod).update(is_active=False)
    if n:
        log('feature_list: old Accounts Overview hidden')
    return feats


def add_to_packages(feats, log=print):
    """Non-superusers can only be given pages that are in their organization's package, so add the pages to every package
    an organization is using now."""
    try:
        from package_setup.models import package_feature, organization_package
    except ImportError:
        return
    pkg_ids = set(organization_package.objects.filter(is_active=True).exclude(package_id=None).values_list('package_id', flat=True))
    for pid in pkg_ids:
        for f in feats:
            if not package_feature.objects.filter(package_id_id=pid, feature_id=f).exists():
                package_feature(package_id_id=pid, feature_id=f, is_active=True).save()
    if pkg_ids:
        log('package_feature: Accounts pages added to %d package(s)' % len(pkg_ids))


def grant(users, feats, log=print):
    from user_setup.models import access_list
    for u in users:
        for f in feats:
            if not access_list.objects.filter(user_id=u, feature_id=f).exists():
                access_list(user_id=u, feature_id=f, is_active=True).save()
        log('access_list: Accounts pages given to %s' % u.username)


def rebuild_nav(log=print):
    """The side menu is read from user_nav_data/user_navbar_<id>.json, which is only rebuilt by Module/User Setup saves."""
    from django.contrib.auth import get_user_model
    from user_auth.utils.save_navbar_context import save_navbar_json_for_user
    n = 0
    for u in get_user_model().objects.filter(is_active=True):
        save_navbar_json_for_user(u)
        n += 1
    log('side menu rebuilt for %d users' % n)
