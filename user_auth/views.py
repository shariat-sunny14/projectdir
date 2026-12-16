import json
import sys
import pytz
import logging
import calendar
import yagmail
from decouple import config
from decimal import Decimal
from django.contrib.auth.hashers import make_password
from django.views.decorators.http import require_http_methods
from package_setup.models import package_list
from website_app.about_us.models import AboutUs, Award, Certificate, LifeAtOur, TeamMember
from website_app.advertisement_item.models import banner_list
from website_app.facebook_feed.models import FacebookPost
from website_app.photo_gallery.models import photos_gallery, photos_gallery_dtls
from website_app.why_us.models import FAQ
from website_app.youtube_gallery.models import YouTubeVideo
from .forms import UserLoginForm
from django.contrib import messages
from collections import defaultdict
from django.utils import timezone
from django.utils.timezone import now
from datetime import date, datetime, timedelta
from django_ratelimit.decorators import ratelimit
from django.contrib.sessions.models import Session
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.csrf import csrf_exempt
from django.shortcuts import get_object_or_404
from django.contrib.auth.forms import UserCreationForm
from django.core.serializers.json import DjangoJSONEncoder
from django.contrib.auth.decorators import login_required
from django.contrib.auth import authenticate, login, logout
from django.shortcuts import render, redirect, HttpResponseRedirect
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.db.models import Q, ExpressionWrapper, F, FloatField, Sum, Count
from module_setup.models import module_type, module_list, feature_list
from user_setup.models import access_list, serviceChargePayment
from user_setup.service_charge_utils import covered_months as sc_covered_months, month_due_map as sc_month_due_map
from organizations.models import branchslist, organizationlst
from django.http import HttpResponseNotFound
from .decorators import login_required_with_timeout
from stock_list.models import in_stock, stock_lists
from item_pos.models import invoice_list, invoicedtl_list, payment_list, rent_others_exps
from jarvis_assistant.views import export_voice_commands
from user_auth.utils.save_user_context import save_user_context_to_json
from user_auth.utils.save_navbar_context import save_navbar_json_for_user
from user_auth.utils.save_service_charge_context import save_org_service_charge_to_json
from user_auth.utils.notification_data_context import save_notification_data_json
from item_setup.models import items
from . models import PasswordResetOTP, SignupOTP, SystemShutdown, isWebsiteActivator
from . import shutdown_utils
from login_theme.models import login_themes
from django.contrib.auth import get_user_model
User = get_user_model()


def websitesManagerAPI(request):
    website_active = isWebsiteActivator.objects.order_by('-web_id').first()

    # is_website=False hole login e ferot pathabe
    if not (website_active and website_active.is_website):
        return redirect('login')

    banner_data = banner_list.objects.filter(is_publist=True)
    org_data = organizationlst.objects.first()
    package_data = package_list.objects.all().order_by('package_id')
    posts = FacebookPost.objects.all().order_by('-created_time')
    yt_videos = YouTubeVideo.objects.all().order_by('-created_at')
    faqs = FAQ.objects.filter(is_active=True).order_by('is_serial')
    about = AboutUs.objects.last()
    team_members = TeamMember.objects.all().order_by('id')
    my_awards = Award.objects.all().order_by('id')
    my_certificates = Certificate.objects.all().order_by('id')
    Life_at = LifeAtOur.objects.last()
    galleries = photos_gallery.objects.all()

    gallery_data = []

    for gallery in galleries:

        # Cover Photo (is_cover_photo=True)
        cover_photo = photos_gallery_dtls.objects.filter(
            phgallery_id=gallery,
            is_cover_photo=True
        ).first()

        # Random 7 non-cover photos
        other_photos = photos_gallery_dtls.objects.filter(
            phgallery_id=gallery
        ).exclude(is_cover_photo=True).order_by('?')[:7]

        gallery_data.append({
            'gallery': gallery,
            'cover_photo': cover_photo,
            'other_photos': other_photos
        })

    context = {
        'banner_data': banner_data,
        'org_data': org_data,
        'gallery_data': gallery_data,
        'posts': posts,
        'package_data': package_data,
        'yt_videos': yt_videos,
        'faqs': faqs,
        'about': about,
        'team_members': team_members,
        'my_awards': my_awards,
        'my_certificates': my_certificates,
        'Life_at': Life_at,
    }

    return render(request, 'website_temp/websites/websites.html', context)

def websitesLoginAPI(request):

    return render(request, 'logger/website_login.html')

def ratelimited_view(request, exception):
    return JsonResponse({'success': False, 'errmsg': 'Too many requests. Please try again later.'}, status=429)

# login page render
def user_loginManagerAPI(request):
    # login page shows no flash messages, so drop leftovers (e.g. "Logout success!")
    # here; otherwise they pile up and all appear on the next page that shows messages
    list(messages.get_messages(request))

    # Retrieve the latest login theme, or use a default if none exists
    logintheme = login_themes.objects.all()

    if logintheme.exists():
        latest_theme = logintheme.latest('login_theme_id')
        login_template = f'logger/{latest_theme.login_theme_name}.html' if latest_theme.login_theme_name else 'logger/login_theme1.html'
    else:
        login_template = 'logger/login_theme1.html'

    dhaka_tz = pytz.timezone('Asia/Dhaka')
    present_time = timezone.now().astimezone(dhaka_tz).date()

    # license validity: org-wise shutdown row gulor sys_validity faka thake, tai sudhu jeta te date ache seta dhori
    sys_expiry = SystemShutdown.objects.filter(sys_validity__isnull=False).order_by('-sys_id').first()
    website_active = isWebsiteActivator.objects.order_by('-web_id').first()

    # ✅ is_website=True hole redirect, is_website=False hole login_template render
    if website_active and website_active.is_website:
        return redirect('websites')   # 'websites' -> urls.py te deya name
    else:
        if sys_expiry and sys_expiry.sys_validity and present_time > sys_expiry.sys_validity:
            return render(request, 'sys_shut_down/sys_validity.html')

        # sudhu purono global (org chara) shutdown e login page block hobe.
        # org-wise shutdown login er somoy (user_loginAPI) check hoy, jate onno org e effect na pore.
        shutdown_data = SystemShutdown.objects.filter(org_id__isnull=True, is_sys_shut_down=True).order_by('-sys_id').first()

        if shutdown_data:
            present_time_datetime = timezone.now().astimezone(dhaka_tz)
            if present_time_datetime > shutdown_data.sys_down_time_validity:
                return render(request, login_template)
            else:
                return render(request, 'sys_shut_down/sys_shut_down.html')

        return render(request, login_template)


# organization data informations
def fetch_organizations(request):
    if request.method == 'POST':
        username = request.POST.get('username')

        # Fetch the user object
        try:
            user = User.objects.get(username__iexact=username)
        except User.DoesNotExist:
            return JsonResponse({'organizations': []})

        # Check if the user has an org_id
        if user.org_id:
            # Fetch organizations based on the user's org_id
            organizations = organizationlst.objects.filter(org_id=user.org_id, is_active=True).values('org_id', 'org_name')

            if organizations.exists():
                organizations_list = list(organizations)
                return JsonResponse({'organizations': organizations_list})
        
        return JsonResponse({'organizations': []})

    return JsonResponse({'error': 'Invalid request'})


# checked user is authenticated or not
def check_session_status(request):
    # Session expired is or not
    if not request.user.is_authenticated:
        return JsonResponse({'is_authenticated': False})

    expiry_age = request.session.get_expiry_age()
    expiry_date = request.session.get_expiry_date()
    is_expired = expiry_age <= 0 or now() > expiry_date

    if is_expired:
        # Forcefully clear session if expired
        request.session.flush()
        return JsonResponse({'is_authenticated': False})
    
    return JsonResponse({'is_authenticated': True})


def getBlockedWithoutServiceChargePayment(request):
    
    return render(request, 'service_charge_payment/service_charge_date_over.html')

# List of months for service charge payment validation
MONTHS_LIST = [
    'january', 'february', 'march', 'april', 'may', 'june',
    'july', 'august', 'september', 'october', 'november', 'december'
]

# system log in function
@csrf_protect
@ratelimit(key='user', rate='100/m', method='POST', block=True)
def user_loginAPI(request):
    resp = {'success': False, 'errmsg': 'Invalid Username and Password. Please Try Again.'}
    today = date.today()

    if request.method == 'POST':
        logout(request)

        username = request.POST.get('username')
        password = request.POST.get('password')
        org_name = request.POST.get('org_name')

        try:
            user = User.objects.get(username__iexact=username)
        except User.DoesNotExist:
            return JsonResponse(resp)

        if user and user.check_password(password):
            try:
                organization = organizationlst.objects.get(org_id=org_name)

                if user.org_id != organization.org_id:
                    return JsonResponse({'success': False, 'errmsg': 'Invalid Organization.'})

                if user.expiry_date and user.expiry_date < today:
                    return JsonResponse({'success': False, 'errmsg': 'User Account Expired. Please Contact Administrator.'})

                if not user.is_active:
                    return JsonResponse({'success': False, 'errmsg': 'User Account is Inactive. Please Contact Administrator.'})

                # Organization-wise system shutdown (superuser block hoy na)
                if not user.is_superuser:
                    active_shutdown = shutdown_utils.get_active_shutdown(organization.org_id)
                    if active_shutdown:
                        return JsonResponse({
                            'success': False,
                            'errmsg': 'System is temporarily down for this organization until '
                                      + shutdown_utils.fmt_local(active_shutdown.sys_down_time_validity) + '.',
                        })

                # Only for normal users (not superusers)
                if not user.is_superuser:
                    is_start_up = organization.is_start_up
                    is_alert_end = organization.is_alert_end or 1

                    # Build alert_end_date
                    alert_day = min(is_alert_end, calendar.monthrange(today.year, today.month)[1])
                    alert_end_date = date(today.year, today.month, alert_day)

                    if today > alert_end_date:
                        if not is_start_up:
                            return JsonResponse({
                                'success': False,
                                'errmsg': 'Startup date not configured.',
                                'redirect_url': '/get_blocked_without_service_charge_payment/'
                            })

                        # Calculate months from is_start_up to previous month of today
                        prev_month = today.replace(day=1) - timedelta(days=1)
                        pointer = is_start_up.replace(day=1)
                        required_months = []
                        while pointer <= prev_month:
                            required_months.append((pointer.year, MONTHS_LIST[pointer.month - 1].lower()))
                            pointer = (pointer.replace(day=28) + timedelta(days=4)).replace(day=1)

                        # Get all service payments for this org
                        all_payments = serviceChargePayment.objects.filter(
                            org_id=organization,
                            service_year__isnull=False,
                            service_month__isnull=False
                        )

                        if not all_payments.exists():
                            return JsonResponse({
                                'success': False,
                                'errmsg': 'No service charge payments found.',
                                'redirect_url': '/get_blocked_without_service_charge_payment/'
                            })

                        # Filter approved or passed payments
                        approved_or_passing = all_payments.filter(Q(is_approved=True) | Q(is_passing=True))

                        # Normalize paid months (partial payment aware:
                        # a month counts only when its approved/passing payments cover the full charge)
                        paid_months = sc_covered_months(
                            approved_or_passing, organization.service_charge or 0, field='counted_paid')

                        # Detect unpaid months
                        missing_months = [m for m in required_months if m not in paid_months]

                        if missing_months:
                            return JsonResponse({
                                'success': False,
                                'errmsg': 'Missing approved or passed service charge for some months.',
                                'redirect_url': '/get_blocked_without_service_charge_payment/'
                            })

                        # All required months are paid (approved or passed)

                # Login success
                user.is_login_status = True
                user.save()
                login(request, user)

                # Optional helpers
                save_user_context_to_json(user)
                save_navbar_json_for_user(user)
                save_org_service_charge_to_json(user)
                export_voice_commands()
                save_notification_data_json()

                return JsonResponse({'success': True, 'msg': 'Login Successful.', 'redirect_url': '/accounts/profile/'})

            except organizationlst.DoesNotExist:
                return JsonResponse({'success': False, 'errmsg': 'Organization not found.'})

    return JsonResponse(resp)


@csrf_exempt
def get_blocked_service_data_public(request):
    org_id = request.GET.get('org_name') or request.POST.get('org_name')
    if not org_id:
        return render(request, 'page_notFound/page_not_found.html')

    org = get_object_or_404(organizationlst, org_id=org_id, is_active=True)

    is_start_up = org.is_start_up
    service_charge = org.service_charge or 0
    is_alert_start = org.is_alert_start or 1
    is_alert_end = org.is_alert_end or 1
    today = date.today()

    current_year, current_month = today.year, today.month
    alert_start_date = date(current_year, current_month, min(is_alert_start, calendar.monthrange(current_year, current_month)[1]))
    next_month = 1 if current_month == 12 else current_month + 1
    next_year = current_year + 1 if current_month == 12 else current_year
    alert_end_date = date(next_year, next_month, min(is_alert_end, calendar.monthrange(next_year, next_month)[1]))

    remaining_alert_days = max((alert_end_date - today).days, 0)

    unpaid_months = []
    paid_months = set()
    due_amount = 0
    total_months = 0

    if is_start_up:
        current_pointer = date(is_start_up.year, is_start_up.month, 1)
        last_pointer = date(today.year, today.month, 1)
        all_months = []

        while current_pointer <= last_pointer:
            y = current_pointer.year
            m = current_pointer.month
            all_months.append((y, MONTHS_LIST[m - 1]))
            current_pointer = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)

        total_months = len(all_months)

        paid_records = serviceChargePayment.objects.filter(
            org_id=org, is_approved=True,
            service_year__isnull=False,
            service_month__isnull=False
        )
        # partial payment aware: only fully covered months are "paid"
        paid_months = sc_covered_months(paid_records, service_charge, field='approved_paid')
        due_map = sc_month_due_map(paid_records, service_charge, field='approved_paid')

        unpaid_months = [m for m in all_months if m not in paid_months]
        due_amount = sum(due_map.get(m, service_charge) for m in unpaid_months)

    return JsonResponse({
        'success': True,
        'is_start_up_date': is_start_up.strftime('%d %B %Y') if is_start_up else None,
        'service_charge': service_charge,
        'due_amount': due_amount,
        'is_alert_start': alert_start_date.strftime('%d %B %Y'),
        'is_alert_end': alert_end_date.strftime('%d %B %Y'),
        'remaining_alert_days': remaining_alert_days,
        'total_months': total_months,
        'paid_months': list(paid_months),
        'unpaid_months': unpaid_months,
    })

@login_required_with_timeout
def main_dashboard(request):
    
    return render(request, 'main_dashboard/main_dashboard.html')

@login_required()
def logoutuser(request):
    # Fetch the current user
    current_user = request.user

    # Update the user's login status to False upon logout
    if current_user.is_authenticated:
        current_user.is_login_status = False
        current_user.save()

    logout(request)
    messages.success(request, 'Logout success!')
    return redirect('login')

@login_required
def logout_all_users(request):
    """
    Organization-wise system shutdown.
    POST: minutes (30/60/120/360/720/1440), org_id (sudhu superuser onno org bachai korte pare),
          action = 'shutdown' (default) ba 'lift' (superuser, shutdown tule neya).
    Sudhu oi org er (non-superuser) user der session delete hoy; onno org er kichu hoy na.
    """
    if request.method != 'POST':
        return redirect('main_dashboard')

    current_user = request.user
    back_url = request.META.get('HTTP_REFERER') or '/accounts/profile/'

    org_id = current_user.org_id
    if current_user.is_superuser and request.POST.get('org_id'):
        try:
            org_id = int(request.POST.get('org_id'))
        except (TypeError, ValueError):
            pass

    organization = organizationlst.objects.filter(org_id=org_id).first() if org_id else None
    if not organization:
        messages.error(request, 'Organization not found. System shutdown cancelled.')
        return redirect(back_url)

    # Shutdown tule neya (sudhu superuser)
    if request.POST.get('action') == 'lift':
        if not current_user.is_superuser:
            messages.error(request, 'Only software admin can turn the system back on.')
            return redirect(back_url)
        shutdown_utils.lift_shutdown(organization, current_user)
        messages.success(request, f'System is back on for {organization.org_name}.')
        return redirect(back_url)

    minutes = shutdown_utils.clean_minutes(request.POST.get('minutes'))

    # Oi org er active session gulo khuje ber kori (superuser bade)
    current_session_key = request.session.session_key
    sessions = Session.objects.filter(expire_date__gte=timezone.now()).exclude(session_key=current_session_key)

    session_user = {}
    for session in sessions:
        try:
            user_id = session.get_decoded().get('_auth_user_id')
        except Exception:
            continue
        if user_id:
            try:
                session_user[session.session_key] = int(user_id)
            except (TypeError, ValueError):
                continue

    org_user_ids = set(
        User.objects.filter(user_id__in=set(session_user.values()),
                            org_id=organization.org_id, is_superuser=False)
        .values_list('user_id', flat=True)
    )
    keys_to_delete = [k for k, uid in session_user.items() if uid in org_user_ids]

    if org_user_ids:
        User.objects.filter(user_id__in=org_user_ids).update(is_login_status=False)
    if keys_to_delete:
        Session.objects.filter(session_key__in=keys_to_delete).delete()

    until = shutdown_utils.start_shutdown(organization, minutes, current_user)
    msg = (f'{organization.org_name} system shut down for {shutdown_utils.duration_label(minutes)} '
           f'(until {shutdown_utils.fmt_local(until)}). {len(org_user_ids)} user(s) logged out.')

    # Superuser (software admin) login thakbe, onno org/ shutdown tule nite parbe
    if current_user.is_superuser:
        messages.success(request, msg)
        return redirect(back_url)

    # Same org er normal user nijeo logout hobe
    User.objects.filter(user_id=current_user.user_id).update(is_login_status=False)
    logout(request)
    messages.success(request, msg)
    return redirect('login')


@login_required
def sys_shutdown_status(request):
    """Shutdown modal er jonno: org list + kon org kokhon porjonto down."""
    user = request.user
    if user.is_superuser:
        orgs = organizationlst.objects.filter(is_active=True).order_by('org_name')
    else:
        orgs = organizationlst.objects.filter(org_id=user.org_id)

    active = {}
    for rec in SystemShutdown.objects.filter(org_id__in=orgs, is_sys_shut_down=True,
                                             sys_down_time_validity__gt=timezone.now()):
        active[rec.org_id_id] = shutdown_utils.fmt_local(rec.sys_down_time_validity)

    return JsonResponse({
        'is_superuser': user.is_superuser,
        'my_org_id': user.org_id,
        'default_minutes': shutdown_utils.DEFAULT_MINUTES,
        'durations': [{'minutes': m, 'label': l} for m, l in shutdown_utils.DURATION_CHOICES],
        'orgs': [{'org_id': o.org_id, 'org_name': o.org_name, 'down_until': active.get(o.org_id)} for o in orgs],
    })


@login_required()
def statisticsManagerAPI(request):
    user = request.user

    if user.is_superuser:
        # If the user is a superuser, retrieve all organizations
        org_list = organizationlst.objects.filter(is_active=True).all()
    elif user.org_id is not None:
        # If the user has an associated organization, retrieve only that organization
        org_list = organizationlst.objects.filter(
            is_active=True, org_id=user.org_id).all()
    else:
        # If neither a superuser nor associated with an organization, set organizations to an empty list or handle as needed
        org_list = []

    context = {
        'org_list': org_list,
    }

    return render(request, 'statistics/statistics.html', context)

@login_required()
def get_total_itemsManagerAPI(request):

    total_items_count = items.objects.filter(is_active=True).count()

    data = {'total_items_count': total_items_count}

    return JsonResponse(data)

@login_required()
def getConsumptionManagerAPI(request):
    static_start = 0
    static_end = 0
    if request.method == "POST":
        today = date.today()
        sales_total_qty = 0

        static_start = request.POST.get('static_start')
        static_end = request.POST.get('static_end')

        # Parse the dates from the request POST data
        static_start = datetime.strptime(static_start, '%Y-%m-%d').date()
        static_end = datetime.strptime(static_end, '%Y-%m-%d').date()
        
        # Fetch all invoices for the specified date range
        invoices = invoice_list.objects.filter(invoice_date__range=(static_start, static_end)).all()
        
        # Calculate total sales quantity for each invoice
        for inv in invoices:
            invoice_details = invoicedtl_list.objects.filter(inv_id=inv).all()
            total_qty = invoice_details.aggregate(
                total_qty=Sum(ExpressionWrapper(F('qty') - F('is_cancel_qty'), output_field=FloatField()))
            )['total_qty'] or 0
            
            # Accumulate the total sales quantity
            sales_total_qty += total_qty

        data = {'sales_total_qty': sales_total_qty}

        return JsonResponse(data)
    
    # Return an empty response if the request method is not 'POST'
    return JsonResponse({'message': 'Invalid request method'}, status=200)


@login_required()
def storeWiseStockQtyManagerAPI(request):
    store_id = request.GET.get('store_id', None)  # Get store_id from the request
    
    # Initialize item_quantities as an empty list
    item_quantities = []

    if store_id:
        # Filter based on the selected store
        item_quantities = in_stock.objects.filter(store_id=store_id).values('item_id__item_name').annotate(total_quantity=Sum('stock_qty'))

    labels = []
    sizes = []

    # Only process item_quantities if it contains data
    for item_quantity in item_quantities:
        item_name = item_quantity['item_id__item_name']  # Get item name
        quantity = item_quantity['total_quantity']  # Get stock quantity for this item
        labels.append(item_name)
        sizes.append(quantity)

    data = {
        'labels': labels,
        'sizes': sizes,
    }

    return JsonResponse(data)


@login_required()
def getDetailsSalesManagerAPI(request):
    static_start = 0
    static_end = 0
    if request.method == "POST":
        today = datetime.now().date()
        invoice_timestamps = defaultdict(set)  # Store timestamps for each inv_id
        details_sales_amt = []

        static_start = request.POST.get('static_start')
        static_end = request.POST.get('static_end')

        # Parse the dates from the request POST data
        static_start = datetime.strptime(static_start, '%Y-%m-%d').date()
        static_end = datetime.strptime(static_end, '%Y-%m-%d').date()

        # Fetch all invoices for today
        invoices = invoice_list.objects.filter(invoice_date__range=(static_start, static_end)).all()

        # Calculate total sales quantity for each invoice
        for inv in invoices:
            invoice_details = invoicedtl_list.objects.filter(inv_id=inv).all()
            total_sales_amt = 0
            timestamps = set()  # Store timestamps for the current inv_id
            for detail in invoice_details:
                # Convert the UTC time to local time zone
                local_time = timezone.localtime(detail.ss_created_on)
                
                # Retrieve timestamp_field and format it to display only time
                timestamp = local_time.strftime('%I.%M %p')  # Format time as '12.15 AM'
                timestamps.add(timestamp)

                # Calculate sales amount per detail and accumulate in total_sales_amt
                sales_amt = (detail.qty - detail.is_cancel_qty) * detail.sales_rate
                total_sales_amt += sales_amt

            # Store timestamps for the current inv_id
            invoice_timestamps[inv.inv_id] = timestamps
            
            # Append total sales amount for the invoice after processing all details
            details_sales_amt.append(total_sales_amt)

        # Flatten the timestamps for each inv_id
        timestamps = [timestamp for timestamps_set in invoice_timestamps.values() for timestamp in timestamps_set]

        data = {'timestamps': timestamps, 'details_sales_amt': details_sales_amt}

        return JsonResponse(data)
    
    # Return an empty response if the request method is not 'POST'
    return JsonResponse({'message': 'Invalid request method'}, status=200)


@login_required()
def getItemWiseSalesManagerAPI(request):
    if request.method == "POST":
        static_start = request.POST.get('static_start')
        static_end = request.POST.get('static_end')

        # Parse the dates from the request POST data
        static_start = datetime.strptime(static_start, '%Y-%m-%d').date()
        static_end = datetime.strptime(static_end, '%Y-%m-%d').date()

        # Fetch all invoices for the specified date range
        invoices = invoice_list.objects.filter(invoice_date__range=(static_start, static_end)).all()

        # Calculate total sales quantity for each item_id across all invoices
        item_wise_sales = defaultdict(float)

        for inv in invoices:
            invoice_details = invoicedtl_list.objects.filter(inv_id=inv).all()
            for detail in invoice_details:
                item_id = detail.item_id.item_name  # Get the item_id for the detail
                sales_amt = (detail.qty - detail.is_cancel_qty) * detail.sales_rate
                item_wise_sales[item_id] += sales_amt  # Accumulate sales amount for each item_id

        data = {'item_wise_sales': dict(item_wise_sales)}
        print(data)
        return JsonResponse(data)
    
    # Return an empty response if the request method is not 'POST'
    return JsonResponse({'message': 'Invalid request method'}, status=200)

# get user org information
@login_required()
def getUserInfoAPI(request):
    user = request.user

    # Access user data
    user_data = {
        'user_id': user.user_id,
        'org_id': user.org_id,
        'first_name': user.first_name,
        'last_name': user.last_name,
        'designation': user.designation,
    }

    # Fetch organization information
    try:
        organization = organizationlst.objects.get(org_id=user.org_id)
        org_data = {
            'org_id': organization.org_id,
            'org_name': organization.org_name,
            'address': organization.address,
            'phone': organization.phone,
            'hotline': organization.hotline,
            'fax': organization.fax,
            'email': organization.email,
            'website': organization.website,
            'org_logo': organization.org_logo.url if organization.org_logo else None,  # Get the URL of the image
        }
    except organizationlst.DoesNotExist:
        org_data = {
            'org_id': None,
            'org_name': None,
            'address': None,
            'phone': None,
            'hotline': None,
            'fax': None,
            'email': None,
            'website': None,
            'org_logo': None,
        }

    # Combine user and organization data
    result_data = {**user_data, **org_data}

    return JsonResponse(result_data, encoder=DjangoJSONEncoder)


# =========================================================================
# password reset
# =========================================================================
# Password reset codes are valid for this many minutes
OTP_VALID_MINUTES = 10


def _get_valid_reset_otp(user, otp):
    """Return the matching, not-expired reset code for this user, or None."""
    if not otp:
        return None
    cutoff = timezone.now() - timedelta(minutes=OTP_VALID_MINUTES)
    return PasswordResetOTP.objects.filter(
        user=user,
        otp_code=str(otp).strip(),
        created_at__gte=cutoff
    ).last()


def send_reset_otp(request):
    data = json.loads(request.body)
    email = data.get('email')
    
    try:
        user = User.objects.get(email=email)
        otp = PasswordResetOTP.generate_otp()
        PasswordResetOTP.objects.create(user=user, otp_code=otp)

        yag = yagmail.SMTP(config('EMAIL_HOST_USER', default=''), config('EMAIL_HOST_PASSWORD', default=''))
        yag.send(
            to=email,
            subject='Password Reset Verification Code',
            contents = (
                f"Tbox (Pvt.) Limited 🔐 | Secure Verification Message. "
                f"Your verification code is {otp}. "
                f"Please do not share this code with anyone."
            )
        )

        return JsonResponse({'status':'success'})

    except User.DoesNotExist:
        return JsonResponse({'status':'error','message':'Email not found'})
    

def verify_reset_otp(request):

    data = json.loads(request.body)
    email = data.get('email')
    otp = data.get('otp')

    try:

        user = User.objects.get(email=email)

        otp_obj = _get_valid_reset_otp(user, otp)

        if otp_obj:
            return JsonResponse({'status':'success'})
        else:
            return JsonResponse({'status':'error','message':'Invalid OTP'})

    except:
        return JsonResponse({'status':'error'})
    

def change_password(request):

    data = json.loads(request.body)

    email = data.get('email')
    password = data.get('password')
    otp = data.get('otp')

    if not password:
        return JsonResponse({'status': 'error', 'message': 'Password is required'})

    try:

        user = User.objects.get(email=email)

        # Security fix: the reset code must be checked again here, otherwise
        # anyone who knows an email address could set a new password.
        if not _get_valid_reset_otp(user, otp):
            return JsonResponse({'status': 'error', 'message': 'Invalid or expired code'})

        user.password = make_password(password)
        user.save()

        # A code can only be used once
        PasswordResetOTP.objects.filter(user=user).delete()

        return JsonResponse({'status':'success'})

    except:
        return JsonResponse({'status':'error'})


# =========================================================================
# signup otp verification
# =========================================================================
def send_signup_otp(request):
    data = json.loads(request.body)
    email = data.get('email')

    if not email:
        return JsonResponse({'status': 'error', 'message': 'Email is required'})

    if User.objects.filter(email=email).exists():
        return JsonResponse({'status': 'error', 'message': 'An account with this email already exists'})

    import traceback

    try:
        otp = SignupOTP.generate_otp()
        SignupOTP.objects.create(email=email, otp_code=otp)

        yag = yagmail.SMTP(config('EMAIL_HOST_USER', default=''), config('EMAIL_HOST_PASSWORD', default=''))
        yag.send(
            to=email,
            subject='TBOX Account Verification Code',
            contents=(
                f"Tbox (Pvt.) Limited 🔐 | Secure Verification Message. "
                f"Your verification code is {otp}. "
                f"Please do not share this code with anyone."
            )
        )
        return JsonResponse({'status': 'success'})

    except Exception as e:
        traceback.print_exc()   # console/log-এ পুরো error দেখাবে
        return JsonResponse({'status': 'error', 'message': str(e)})


def verify_signup_otp(request):
    data = json.loads(request.body)
    email = data.get('email')
    otp = data.get('otp')

    otp_obj = SignupOTP.objects.filter(email=email, otp_code=otp).last()

    if otp_obj:
        return JsonResponse({'status': 'success'})
    else:
        return JsonResponse({'status': 'error', 'message': 'Invalid OTP'})

# =========================================================================
# registration API
# =========================================================================    

@csrf_exempt  # Using CSRF token via header in JS; kept exempt to match existing pattern
def register_user_managerAPI(request):
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Invalid request method'})
 
    # ---------- Step 1: account fields (always required) ----------
    first_name = request.POST.get('first_name')
    last_name = request.POST.get('last_name')
    username = request.POST.get('username')
    phone_no = request.POST.get('phone')
    email = request.POST.get('email')
    password = request.POST.get('password')
    org_mode = request.POST.get('org_mode', 'new')  # 'existing' or 'new'
 
    if not all([first_name, last_name, username, phone_no, email, password]):
        return JsonResponse({'status': 'error', 'message': 'Please fill in all required account fields'})
 
    if User.objects.filter(username=username).exists():
        return JsonResponse({'status': 'error', 'message': 'Username already exists'})
    if User.objects.filter(email=email).exists():
        return JsonResponse({'status': 'error', 'message': 'Email already exists'})
    if User.objects.filter(phone_no=phone_no).exists():
        return JsonResponse({'status': 'error', 'message': 'Phone number already exists'})
 
    org = None
    branch = None
 
    # ================= EXISTING ORGANIZATION: only user is created =================
    if org_mode == 'existing':
        org_id = request.POST.get('org_id')
        branch_id = request.POST.get('branch_id')
 
        if not org_id or not branch_id:
            return JsonResponse({'status': 'error', 'message': 'Please select an organization and branch'})
 
        try:
            org = organizationlst.objects.get(org_id=org_id)
        except organizationlst.DoesNotExist:
            return JsonResponse({'status': 'error', 'message': 'Selected organization was not found'})
 
        try:
            branch = branchslist.objects.get(branch_id=branch_id, org_id=org)
        except branchslist.DoesNotExist:
            return JsonResponse({'status': 'error', 'message': 'Selected branch was not found for this organization'})
 
    # ================= NEW ORGANIZATION: org + main branch created first =================
    elif org_mode == 'new':
        org_no = request.POST.get('org_no')
        org_name = request.POST.get('org_name')
        org_email = request.POST.get('org_email')
        org_phone = request.POST.get('org_phone')
        org_address = request.POST.get('org_address')
        org_logo = request.FILES.get('org_logo')
 
        branch_no = request.POST.get('branch_no')
        branch_name = request.POST.get('branch_name')
        branch_email = request.POST.get('branch_email')
        branch_phone = request.POST.get('branch_phone')
        branch_address = request.POST.get('branch_address')
        branch_logo = request.FILES.get('branch_logo')
 
        if not all([org_no, org_name, org_email, org_phone, org_address,
                    branch_no, branch_name, branch_email, branch_phone, branch_address]):
            return JsonResponse({'status': 'error', 'message': 'Please fill in all required organization and branch fields'})
 
        if organizationlst.objects.filter(org_no=org_no).exists():
            return JsonResponse({'status': 'error', 'message': 'Organization No. already exists'})
        if branchslist.objects.filter(branch_no=branch_no).exists():
            return JsonResponse({'status': 'error', 'message': 'Branch No. already exists'})
 
        org = organizationlst(
            org_no=org_no,
            org_name=org_name,
            email=org_email,
            phone=org_phone,
            address=org_address,
            is_active=True,
        )
        if org_logo:
            org.org_logo = org_logo
        org.save()  # org_id auto-generated by model's save()
 
        branch = branchslist(
            branch_no=branch_no,
            branch_name=branch_name,
            org_id=org,
            email=branch_email,
            phone=branch_phone,
            address=branch_address,
            is_main_branch=True,   # newly created branch is always the Main Branch
            is_sub_branch=False,
            is_active=True,
        )
        if branch_logo:
            branch.branch_logo = branch_logo
        branch.save()  # branch_id auto-generated by model's save()
 
    else:
        return JsonResponse({'status': 'error', 'message': 'Invalid organization mode'})
 
    # ================= CREATE USER, LINKED TO THE RESOLVED ORG & BRANCH =================
    user = User(
        first_name=first_name,
        last_name=last_name,
        username=username,
        phone_no=phone_no,
        email=email,
        is_active=True,
        org_id=org.org_id,        # User.org_id is a plain number field, not a FK
        branch_id=branch.branch_id,  # User.branch_id is a plain number field, not a FK
        password=make_password(password),
    )
    user.save()
 
    return JsonResponse({'status': 'success', 'message': 'User registered successfully'})
 
 
# ================= Support endpoints used by the registration wizard's dropdowns =================
 
@require_http_methods(['GET'])
def getRegOrganizations(request):
    orgs = (
        organizationlst.objects.filter(is_active=True)
        .order_by('org_name')
        .values('org_id', 'org_no', 'org_name')
    )
    return JsonResponse({'organizations': list(orgs)})
 
 
@require_http_methods(['GET'])
def getRegBranches(request):
    org_id = request.GET.get('org_id')
    if not org_id:
        return JsonResponse({'branches': []})
 
    branches = (
        branchslist.objects.filter(org_id=org_id, is_active=True)
        .order_by('-is_main_branch', 'branch_name')
        .values('branch_id', 'branch_no', 'branch_name', 'is_main_branch')
    )
    return JsonResponse({'branches': list(branches)})


@csrf_exempt  # see note below — recommend removing this
@require_http_methods(['POST'])
def check_signup_availability(request):
    """Called when the wizard's Next button is clicked on Step 1, before the
    OTP is sent, so the user finds out immediately if their email or phone
    is already registered instead of discovering it only at final submit."""
    try:
        data = json.loads(request.body or '{}')
    except json.JSONDecodeError:
        data = {}

    email = (data.get('email') or '').strip()
    phone = (data.get('phone') or '').strip()
    username = (data.get('username') or '').strip()

    if not username or not email or not phone:
        return JsonResponse({'status': 'error', 'field': None, 'message': 'Username, email and phone are required'})

    try:
        if User.objects.filter(username__iexact=username).exists():
            return JsonResponse({'status': 'error', 'field': 'username', 'message': 'This User Name is already registered, please choose a different User Name'})

        if User.objects.filter(email__iexact=email).exists():
            return JsonResponse({'status': 'error', 'field': 'email', 'message': 'This email is already registered, please choose a different email'})

        if User.objects.filter(phone_no=phone).exists():
            return JsonResponse({'status': 'error', 'field': 'phone', 'message': 'This phone number is already registered, please choose a different phone number'})
    except Exception:
        return JsonResponse({'status': 'error', 'field': None, 'message': 'Something went wrong. Try again!'}, status=500)

    return JsonResponse({'status': 'success'})