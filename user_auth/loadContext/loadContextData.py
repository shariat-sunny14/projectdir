import os
import json
from django.conf import settings

def load_navbar_context_from_json(request):
    if not request.user.is_authenticated:
        return {}

    json_path = os.path.join(settings.BASE_DIR, 'user_nav_data', f'user_navbar_{request.user.user_id}.json')

    if os.path.exists(json_path):
        try:
            with open(json_path, 'r', encoding='utf-8') as file:
                grouped_data = json.load(file)
                return {'grouped_data': grouped_data}
        except json.JSONDecodeError:
            return {'grouped_data': {}}

    return {'grouped_data': {}}


def load_user_context_from_json(request):
    if not request.user.is_authenticated:
        return {}

    user_id = getattr(request.user, 'user_id', None)
    if not user_id:
        return {}

    file_path = os.path.join(settings.BASE_DIR, 'user_context_data', f'user_context_{user_id}.json')
    
    # Default values
    context_data = {
        'user_org_name': 'Org Name Not Found',
        'user_org_address': 'Address Not Found',
        'user_branch_name': 'Branch Name Not Found',
        'user_branch_address': 'Address Not Found',  # <-- default if missing or empty
        'user_first_name': 'User Not Found',
        'user_last_name': '',
        'user_designation': 'Des. Not Found',
        'user_profile_img': ''
    }

    if os.path.exists(file_path):
        with open(file_path, 'r', encoding='utf-8') as f:
            try:
                data = json.load(f)

                # Fallback if key missing or empty
                context_data['user_org_name'] = data.get("org_name") or 'Org Name Not Found'
                context_data['user_org_address'] = data.get("org_address") or 'Address Not Found'
                context_data['user_branch_name'] = data.get("branch_name") or 'Branch Name Not Found'
                context_data['user_branch_address'] = data.get("branch_address") or 'Address Not Found'
                context_data['user_first_name'] = data.get("first_name") or 'User Not Found'
                context_data['user_last_name'] = data.get("last_name") or ''
                context_data['user_designation'] = data.get("designation") or 'Des. Not Found'
                context_data['user_profile_img'] = data.get("profile_img") or ''
                
            except json.JSONDecodeError:
                pass

    return context_data


def load_service_charge_context_from_json(request):
    context = {}
    if request.user.is_authenticated:
        try:
            file_path = os.path.join(settings.BASE_DIR, 'service_charge_data', f'service_charge_{request.user.user_id}.json')
            if os.path.exists(file_path):
                with open(file_path, 'r', encoding='utf-8') as f:
                    context = json.load(f)
        except Exception as e:
            context['service_charge_error'] = str(e)

    return context



def load_notifications_item_count_from_json(request):
    context = {}
    if request.user.is_authenticated:
        try:
            file_path = os.path.join(settings.BASE_DIR, 'notification_data', 'notification_data.json')
            if os.path.exists(file_path):
                with open(file_path, 'r', encoding='utf-8') as f:
                    context = json.load(f)
        except Exception as e:
            context['notification_error'] = str(e)

    return context

# ========================================
# reg due balance context save function
# ========================================
def load_reg_client_due_bal_from_json(request):
    context = {}

    if not request.user.is_authenticated:
        context['reg_client_due_bal'] = '[]'
        return context

    save_dir = os.path.join(settings.BASE_DIR, 'reg_client_due_bal')

    # ── 1. সব client এর combined list load ──────────────────────────────────
    try:
        all_path = os.path.join(save_dir, 'reg_client_due_bal.json')
        if os.path.exists(all_path):
            with open(all_path, 'r', encoding='utf-8') as f:
                raw_list = json.load(f)   # Python list

            # ✅ reg_id কে string করে normalize করো — JS precision issue এড়াতে
            normalized = [
                {
                    'reg_id' : str(item.get('reg_id', '')),
                    'org_id' : str(item.get('org_id', '')),
                    'balance': float(item.get('balance', 0.0)),
                }
                for item in raw_list
            ]
        else:
            normalized = []

        # ✅ json.dumps করে valid JSON string হিসেবে পাঠাও
        context['reg_client_due_bal'] = json.dumps(normalized)

    except (json.JSONDecodeError, OSError) as e:
        context['reg_client_due_bal'] = '[]'
        context['notification_error'] = str(e)

    # ── 2. Current user এর individual file load ──────────────────────────────
    try:
        reg_id = getattr(request.user, 'reg_id', None)
        if reg_id is not None:
            individual_path = os.path.join(save_dir, f'{reg_id}.json')
            if os.path.exists(individual_path):
                with open(individual_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                context['reg_id']  = str(data.get('reg_id', ''))
                context['org_id']  = str(data.get('org_id', ''))
                context['balance'] = float(data.get('balance', 0.0))
            else:
                context['reg_id']  = str(reg_id)
                context['org_id']  = None
                context['balance'] = 0.0
        else:
            context['reg_id']  = None
            context['org_id']  = None
            context['balance'] = 0.0

    except (json.JSONDecodeError, OSError) as e:
        context['reg_id']  = None
        context['org_id']  = None
        context['balance'] = 0.0
        context['notification_error'] = str(e)

    return context