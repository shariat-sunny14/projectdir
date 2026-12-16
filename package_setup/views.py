from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction

from user_auth.models import IsCustomerDataLoaded

from .models import organization_package, package_list, package_feature
from .forms import PackageForm
from module_setup.models import module_list, module_type, feature_list


def get_grouped_features():
    modules = module_list.objects.filter(is_active=True).order_by('module_name')
    grouped = []
    for mod in modules:
        types = module_type.objects.filter(module_id=mod, is_active=True).order_by('type_name')
        type_data = []
        for typ in types:
            features = feature_list.objects.filter(type_id=typ, is_active=True).order_by('serial_no')
            if features.exists():
                type_data.append({'type': typ, 'features': features})
        if type_data:
            grouped.append({'module': mod, 'types': type_data})
    return grouped


@login_required
def package_list_view(request):
    packages = package_list.objects.all().order_by('-package_id')
    context = {'packages': packages}
    return render(request, 'package_setup/package_list.html', context)



def _get_current_org(request):
    """
    TODO: point this at however org context actually works in your app
    (request.user.org, a session key, a middleware-attached request.org, etc).
    Left as its own function so it's a one-line swap.
    """
    return getattr(request.user, 'org', None)
 
 
@login_required
def package_confirm_view(request, package_id):
    package = get_object_or_404(package_list, package_id=package_id, is_active=True)
 
    # same grouping you already use on the detail modal
    grouped_data = {}
    for pf in package_feature.objects.filter(package_id=package, is_active=True).select_related('feature_id'):
        header = pf.feature_id.feature_name  # adjust to your actual field name
        grouped_data.setdefault(header, []).append(pf)
 
    if request.method == 'POST':
        org = _get_current_org(request)
 
        if not org:
            messages.error(request, "We couldn't find an organization on your account. Please contact support.")
            return redirect(request.path)
 
        with transaction.atomic():
            org_package, _created = organization_package.objects.update_or_create(
                org=org,
                package=package,
                is_active=True,
                defaults={
                    'ss_creator': request.user,
                    'ss_modifier': request.user,
                },
            )
 
            data_loaded, _created = IsCustomerDataLoaded.objects.get_or_create(
                org_id=org,
                defaults={
                    'ss_creator': request.user,
                    'ss_modifier': request.user,
                },
            )
            data_loaded.is_package_booked = True
            data_loaded.ss_modifier = request.user
            data_loaded.save()
 
        messages.success(request, f"{package.package_name} has been confirmed and activated.")
        return redirect('website_temp:home')  # send to wherever makes sense post-confirm
 
    return render(request, 'website_temp/websites/package_confirmation.html', {
        'package': package,
        'grouped_data': grouped_data,
    })


@login_required
def package_create_view(request):
    if request.method == 'POST':
        # request.FILES pass করা must, নাহলে uploaded image form এ যাবে না
        form = PackageForm(request.POST, request.FILES)
        feature_ids = request.POST.getlist('feature_ids')

        if form.is_valid():
            if not feature_ids:
                messages.error(request, 'অন্তত একটি ফিচার সিলেক্ট করুন')
            else:
                with transaction.atomic():
                    package = form.save(commit=False)
                    package.ss_creator = request.user
                    package.ss_modifier = request.user
                    package.save()

                    for fid in feature_ids:
                        feature = get_object_or_404(feature_list, feature_id=fid)
                        package_feature.objects.create(
                            package_id=package,
                            feature_id=feature,
                            is_active=True,
                            ss_creator=request.user,
                            ss_modifier=request.user,
                        )
                messages.success(request, 'প্যাকেজ সফলভাবে তৈরি হয়েছে')
                return redirect('package_setup:package_list')
    else:
        form = PackageForm()

    context = {
        'form': form,
        'grouped_features': get_grouped_features(),
        'selected_feature_ids': [],
        'title': 'নতুন প্যাকেজ তৈরি করুন',
    }
    return render(request, 'package_setup/package_form.html', context)


@login_required
def package_edit_view(request, package_id):
    package = get_object_or_404(package_list, package_id=package_id)

    if request.method == 'POST':
        form = PackageForm(request.POST, request.FILES, instance=package)
        feature_ids = request.POST.getlist('feature_ids')

        if form.is_valid():
            if not feature_ids:
                messages.error(request, 'অন্তত একটি ফিচার সিলেক্ট করুন')
            else:
                with transaction.atomic():
                    package = form.save(commit=False)
                    package.ss_modifier = request.user
                    package.save()

                    package_feature.objects.filter(package_id=package).delete()
                    for fid in feature_ids:
                        feature = get_object_or_404(feature_list, feature_id=fid)
                        package_feature.objects.create(
                            package_id=package,
                            feature_id=feature,
                            is_active=True,
                            ss_creator=request.user,
                            ss_modifier=request.user,
                        )
                messages.success(request, 'প্যাকেজ সফলভাবে আপডেট হয়েছে')
                return redirect('package_setup:package_list')
    else:
        form = PackageForm(instance=package)

    selected_feature_ids = list(
        package_feature.objects.filter(package_id=package).values_list('feature_id_id', flat=True)
    )

    context = {
        'form': form,
        'grouped_features': get_grouped_features(),
        'selected_feature_ids': selected_feature_ids,
        'title': 'প্যাকেজ এডিট করুন',
        'package': package,
    }
    return render(request, 'package_setup/package_form.html', context)


@login_required
def package_detail_view(request, package_id):
    package = get_object_or_404(package_list, package_id=package_id)
    features = package_feature.objects.filter(
        package_id=package, is_active=True).select_related('feature_id', 'feature_id__module_id', 'feature_id__type_id')
    context = {'package': package, 'features': features}
    return render(request, 'package_setup/package_detail.html', context)


@login_required
def package_delete_view(request, package_id):
    package = get_object_or_404(package_list, package_id=package_id)
    package_feature.objects.filter(package_id=package).delete()
    package.delete()
    messages.success(request, 'প্যাকেজ ডিলিট করা হয়েছে')
    return redirect('package_setup:package_list')


@login_required
def package_toggle_status(request, package_id):
    package = get_object_or_404(package_list, package_id=package_id)
    package.is_active = not package.is_active
    package.ss_modifier = request.user
    package.save()
    return redirect('package_setup:package_list')


# ==================================================================================
# package details modal view for manage API in website
# ==================================================================================
def showPackageDetailsModalManageAPI(request, package_id):
    package = get_object_or_404(package_list, package_id=package_id)

    package_details = package_feature.objects.filter(
        package_id=package,
        is_active=True
    ).select_related('feature_id').order_by('feature_id__feature_id')

    grouped_data = {}
    
    for item in package_details:
        # NOTE: replace `feature_name` with the real display field on
        # feature_list once you confirm it — falling back to str() for now.
        header = getattr(item.feature_id, 'feature_name', None) or str(item.feature_id) if item.feature_id else "Others"

        if header not in grouped_data:
            grouped_data[header] = []

        grouped_data[header].append(item)

    # Store-type badge — mirrors the STORE_TEMPLATE_MAP flag priority in models.py
    store_type_map = {
        'is_board': 'Board Store',
        'is_pharmacy': 'Pharmacy',
        'is_grocery': 'Grocery',
        'is_sanitary': 'Sanitary Store',
    }
    store_type_label = None
    for flag, label in store_type_map.items():
        if getattr(package, flag, False):
            store_type_label = label
            break

    context = {
        'package': package,
        'grouped_data': grouped_data,
        'store_type_label': store_type_label,
    }

    return render(request, 'website_temp/websites/package_details.html', context)