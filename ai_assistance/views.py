import os
import hashlib
from django.conf import settings
from gtts import gTTS
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, FileResponse
from django.db.models import Q
from django.views.decorators.http import require_GET
from module_setup.models import feature_list, module_list, module_type
from .models import feature_documentation
from .forms import FeatureDocumentationForm


# ---------------------------------------------------------------------------
# CRUD VIEWS
# ---------------------------------------------------------------------------
@login_required
def feature_doc_list(request):
    docs = feature_documentation.objects.select_related(
        'module_id', 'type_id', 'feature_id').all()

    search = request.GET.get('search', '').strip()
    module_filter = request.GET.get('module', '')
    status_filter = request.GET.get('status', '')

    if search:
        docs = docs.filter(
            Q(title__icontains=search) |
            Q(description__icontains=search) |
            Q(feature_id__feature_name__icontains=search) |
            Q(module_id__module_name__icontains=search) |
            Q(type_id__type_name__icontains=search)
        )
    if module_filter:
        docs = docs.filter(module_id_id=module_filter)
    if status_filter == 'active':
        docs = docs.filter(is_active=True)
    elif status_filter == 'inactive':
        docs = docs.filter(is_active=False)

    # NOTE: server-side Paginator was removed. The list template now uses
    # DataTables for instant client-side search / sort / pagination, so the
    # full filtered queryset is handed straight to the template.
    context = {
        'docs': docs,
        'modules': module_list.objects.all().order_by('module_name'),
        'search': search,
        'module_filter': module_filter,
        'status_filter': status_filter,
    }
    return render(request, 'ai_assistance/list.html', context)


@login_required
def feature_doc_detail(request, pk):
    doc = get_object_or_404(feature_documentation, pk=pk)
    return render(request, 'ai_assistance/detail.html', {'doc': doc})


@login_required
def feature_doc_create(request):
    if request.method == 'POST':
        form = FeatureDocumentationForm(request.POST, request.FILES)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.ss_creator = request.user
            obj.ss_modifier = request.user
            obj.save()
            messages.success(request, 'Feature documentation created successfully.')
            return redirect('feature_doc_list')
        messages.error(request, 'Please correct the errors below.')
    else:
        form = FeatureDocumentationForm()

    return render(request, 'ai_assistance/form.html', {'form': form, 'is_edit': False})


@login_required
def feature_doc_update(request, pk):
    doc = get_object_or_404(feature_documentation, pk=pk)
    if request.method == 'POST':
        form = FeatureDocumentationForm(request.POST, request.FILES, instance=doc)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.ss_modifier = request.user
            obj.save()
            messages.success(request, 'Feature documentation updated successfully.')
            return redirect('feature_doc_list')
        messages.error(request, 'Please correct the errors below.')
    else:
        form = FeatureDocumentationForm(instance=doc)

    return render(request, 'ai_assistance/form.html', {'form': form, 'is_edit': True, 'doc': doc})


@login_required
def feature_doc_delete(request, pk):
    doc = get_object_or_404(feature_documentation, pk=pk)
    if request.method == 'POST':
        doc.delete()
        messages.success(request, 'Feature documentation deleted.')
        return redirect('feature_doc_list')
    return render(request, 'ai_assistance/confirm_delete.html', {'doc': doc})


# ---------------------------------------------------------------------------
# AJAX helpers for the cascading Module -> Type -> Feature dropdowns
# BUG FIX: dropped `is_active=True` here too - same root cause as the form
# queryset bug, this was returning an empty JSON array for every module
# whose types/features hadn't been manually marked active.
# ---------------------------------------------------------------------------
@login_required
def ajax_load_types(request):
    module_id = request.GET.get('module_id')
    types = module_type.objects.filter(module_id=module_id).order_by('type_name')
    data = [{'id': t.type_id, 'name': t.type_name or f'Type #{t.type_id}'} for t in types]
    return JsonResponse(data, safe=False)


@login_required
def ajax_load_features(request):
    type_id = request.GET.get('type_id')
    features = feature_list.objects.filter(type_id=type_id).order_by('feature_name')
    data = [{'id': f.feature_id, 'name': f.feature_name or f'Feature #{f.feature_id}'} for f in features]
    return JsonResponse(data, safe=False)


# ---------------------------------------------------------------------------
# AI SOFTWARE TRAINER INTEGRATION
# Returns the documentation for one feature as structured JSON, matching
# every section referenced in the AI Trainer system prompt. The AI
# assistant backend calls this endpoint and must treat it as the ONLY
# source of truth.
# ---------------------------------------------------------------------------
@login_required
def ai_trainer_lookup(request):
    """
    Usage: /feature-doc/ai/lookup/?feature_name=Patient Registration
    Also accepts feature_id as a query param.
    """
    feature_name = request.GET.get('feature_name', '').strip()
    feature_id_param = request.GET.get('feature_id', '').strip()

    docs = feature_documentation.objects.filter(is_active=True).select_related(
        'module_id', 'type_id', 'feature_id')

    if feature_id_param:
        docs = docs.filter(feature_id_id=feature_id_param)
    elif feature_name:
        docs = docs.filter(feature_id__feature_name__icontains=feature_name)
    else:
        return JsonResponse(
            {'found': False, 'message': 'Provide feature_name or feature_id.'}, status=400)

    if not docs.exists():
        return JsonResponse({
            'found': False,
            'message': 'Sorry, this feature has not yet been documented in the system. '
                        'Please contact the system administrator.'
        })

    if docs.count() > 1:
        return JsonResponse({
            'found': True,
            'multiple': True,
            'matches': [
                {'feature_doc_id': d.feature_doc_id, 'title': d.title}
                for d in docs
            ],
        })

    doc = docs.first()
    return JsonResponse({
        'found': True,
        'multiple': False,
        'data': serialize_doc_for_ai(doc),
    })


def serialize_doc_for_ai(doc):
    """Structured payload matching every section of the trainer prompt."""
    return {
        'feature_name': doc.title,
        'purpose': doc.purpose,
        'description': doc.description,
        'who_can_use': doc.who_can_use_as_list(),
        'navigation': doc.navigation,
        'steps': doc.steps_as_list(),
        'required_fields': doc.required_fields_as_list(),
        'validation_rules': doc.validation_rules,
        'permissions': doc.permissions,
        'common_mistakes': doc.common_mistakes,
        'troubleshooting': doc.troubleshooting,
        'tips': doc.tips,
        'faq': doc.faq,
        'important_notes': doc.important_notes,
        'screenshot_url': doc.screenshot.url if doc.screenshot else None,
        'video_link': doc.video_link,
        'is_complete': doc.is_complete(),
    }

# ###################################################################################
# ###################################################################################
# ###################################################################################
@require_GET
def feature_title_list(request):
    docs = (
        feature_documentation.objects
        .filter(is_active=True)
        .exclude(title__isnull=True)
        .exclude(title__exact='')
        .select_related('type_id', 'feature_id')
        .order_by('type_id__type_name', 'title')
        .values(
            'feature_doc_id',
            'title',
            'description',
            'type_id',
            'type_id__type_name',
            'feature_id',
            'feature_id__feature_name',
        )
    )
    data = [
        {
            "id": doc["feature_doc_id"],
            "title": doc["title"],
            "desc": (doc["description"] or "")[:60],
            "type_id": doc["type_id"],
            "type_name": doc["type_id__type_name"] or "অন্যান্য",
            "feature_id": doc["feature_id"],
            "feature_name": doc["feature_id__feature_name"] or "",
        }
        for doc in docs
    ]
    return JsonResponse({"success": True, "results": data})


def _build_speak_text(doc):
    parts = []
    if doc.description:
        parts.append(f"বর্ণনা: {doc.description}")
    if doc.purpose:
        parts.append(f"এই ফিচারের উদ্দেশ্য হলো, {doc.purpose}")
    if doc.who_can_use:
        roles = ", ".join(doc.who_can_use_as_list())
        if roles:
            parts.append(f"যারা এটি ব্যবহার করতে পারবেন: {roles}")
    if doc.navigation:
        parts.append(f"এই ফিচারে যেতে হলে যান: {doc.navigation}")
    steps = doc.steps_as_list()
    if steps:
        parts.append("ধাপগুলো হলো, " + ". ".join(steps))
    required = doc.required_fields_as_list()
    if required:
        parts.append("প্রয়োজনীয় ফিল্ড: " + ", ".join(required))
    if doc.validation_rules:
        parts.append(f"ভ্যালিডেশন নিয়ম: {doc.validation_rules}")
    if doc.permissions:
        parts.append(f"অনুমতি সংক্রান্ত তথ্য: {doc.permissions}")
    if doc.common_mistakes:
        parts.append(f"সাধারণ ভুলগুলো: {doc.common_mistakes}")
    if doc.troubleshooting:
        parts.append(f"কোনো সমস্যা হলে: {doc.troubleshooting}")
    if doc.tips:
        parts.append(f"কিছু টিপস: {doc.tips}")
    if doc.important_notes:
        parts.append(f"গুরুত্বপূর্ণ নোট: {doc.important_notes}")
    return " ".join(parts) if parts else "এই ফিচার সম্পর্কে কোনো তথ্য পাওয়া যায়নি।"


@require_GET
def feature_detail(request, doc_id):
    """Text detail + audio_url dutoy return kore"""
    try:
        doc = feature_documentation.objects.get(feature_doc_id=doc_id, is_active=True)
    except feature_documentation.DoesNotExist:
        return JsonResponse({"success": False, "error": "Not found"}, status=404)

    speak_text = _build_speak_text(doc)

    # Cache audio file by content hash, so same text re-generate na hoy
    text_hash = hashlib.md5(speak_text.encode('utf-8')).hexdigest()
    filename = f"feature_{doc_id}_{text_hash}.mp3"

    audio_dir = os.path.join(settings.MEDIA_ROOT, 'feature_audio')
    os.makedirs(audio_dir, exist_ok=True)
    filepath = os.path.join(audio_dir, filename)

    if not os.path.exists(filepath):
        tts = gTTS(text=speak_text, lang='bn', slow=False)
        tts.save(filepath)

    audio_url = f"{settings.MEDIA_URL}feature_audio/{filename}"

    return JsonResponse({
        "success": True,
        "id": doc.feature_doc_id,
        "title": doc.title,
        "speak": speak_text,
        "audio_url": audio_url,
    })