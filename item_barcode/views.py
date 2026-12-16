import io
import os
import re
import json
import requests
from django.core.files.uploadedfile import InMemoryUploadedFile
from django.views.decorators.http import require_POST
from PIL import Image, ImageDraw, ImageFont
from io import BytesIO
from barcode import Code128, EAN13
from barcode.writer import ImageWriter
from django.shortcuts import render, redirect
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.db.models import Q, ExpressionWrapper, F, FloatField, Sum, Count, Prefetch
from collections import defaultdict
from django.db.models import FloatField
from django.db import transaction
from datetime import datetime
from django.contrib.auth.decorators import login_required
from django.urls import reverse
from item_pos.models import invoicedtl_list
from store_setup.models import store
from item_setup.models import items, item_supplierdtl
from stock_list.models import stock_lists
from user_setup.models import store_access
from .models import barcodes
from django.contrib.auth import get_user_model
User = get_user_model()


@login_required
def itemBarcodeManagerAPI(request):
    user = request.user

    # user er store_access theke joto store ache oi shob store id gulo ber kora
    user_store_ids = store_access.objects.filter(
        user_id=user
    ).values_list('store_id', flat=True)

    store_data = store.objects.filter(is_main_store=True).all().order_by('store_name')

    # stock_lists ke user er accessible store_id diye filter kora hocche
    stock_batch = stock_lists.objects.filter(
        is_approved=True,
        store_id__in=user_store_ids
    ).values('item_batch').annotate(count=Count('item_batch')).order_by('item_batch')

    context = {
        'store_data': store_data,
        'stock_batch': stock_batch,
    }

    return render(request, 'item_barcode/item_barcode.html', context)


@login_required
def getItemWiseBarcodeAPI(request):
    selected_store_id = request.GET.get('store_id')
    selected_batch_id = request.GET.get('item_batch')
    search_query = request.GET.get('search_item_bw')

    # --------------------------
    # Base query
    # --------------------------
    base_query = Q(is_approved=True, store_id=selected_store_id)

    if selected_batch_id != "1":
        base_query &= Q(item_batch=selected_batch_id)

    # --------------------------
    # Search filter
    # --------------------------
    if search_query:
        base_query &= (
            Q(item_id__item_no__icontains=search_query) |
            Q(item_id__item_name__icontains=search_query) |
            Q(item_id__type_id__type_name__icontains=search_query) |
            Q(item_id__item_uom_id__item_uom_name__icontains=search_query) |
            Q(item_batch__icontains=search_query) |
            Q(store_id__store_name__icontains=search_query)
        )

    # --------------------------
    # Optimized Query
    # --------------------------
    stock_data = stock_lists.objects.filter(base_query).select_related(
        'item_id',
        'store_id',
        'item_id__type_id',
        'item_id__item_uom_id',
        'item_id__supplier_id'
    ).prefetch_related(
        Prefetch(
            'item_id__item_supplierdtl_set',
            queryset=item_supplierdtl.objects.select_related('supplier_id')
        )
    )

    # --------------------------
    # Barcode status (bulk fetch)
    # --------------------------
    barcode_map = {
        b.stock_id_id: b.status
        for b in barcodes.objects.filter(
            stock_id__in=stock_data
        )
    }

    batch_wise_data = []

    for item in stock_data:

        # ---------- Supplier from supplier detail ----------
        supplier_data = item.item_id.item_supplierdtl_set.first()

        supplier_name = None
        if supplier_data and supplier_data.supplier_id:
            supplier_name = supplier_data.supplier_id.supplier_name

        # ---------- Manufacturer (SAFE) ----------
        manufacturer_name = None
        if item.item_id.supplier_id:
            manufacturer_name = item.item_id.supplier_id.supplier_name

        # ---------- Barcode status ----------
        status = barcode_map.get(item.stock_id, False)

        # ---------- Safe values ----------
        item_type = item.item_id.type_id.type_name if item.item_id.type_id else ""
        item_uom = item.item_id.item_uom_id.item_uom_name if item.item_id.item_uom_id else ""

        batch_wise_item = {
            'item_id': item.item_id.item_id,
            'store_id': item.store_id.store_id if item.store_id else None,
            'stock_id': item.stock_id,
            'stock_qty': item.stock_qty,
            'item_no': item.item_id.item_no,
            'item_name': item.item_id.item_name,
            'item_type': item_type,
            'item_uom': item_uom,
            'item_batch': item.item_batch,
            'item_Supplier': supplier_name,
            'item_Manufacturer': manufacturer_name,
            'store_name': item.store_id.store_name if item.store_id else None,
            'status': status,
        }

        batch_wise_data.append(batch_wise_item)

    return JsonResponse({'data': batch_wise_data})

# ==========================================================================================
# Bulk Barcode Generation and Printing via Windows API
# ==========================================================================

WINDOWS_PRINT_API = "http://127.0.0.1:9000/print-barcode"  # Windows machine IP

@login_required
def generate_barcode_bulk(request):
    try:
        selected_item_ids = request.POST.getlist('item_id[]')
        selected_stock_ids = request.POST.getlist('stock_id[]')
        selected_qty = request.POST.getlist('qty[]')

        for item_id, stock_id, qty in zip(selected_item_ids, selected_stock_ids, selected_qty):

            item_instance = items.objects.get(item_id=item_id)
            
            stock_instance = stock_lists.objects.get(stock_id=stock_id)

            payload = {
                "item_code": str(item_instance.item_id),
                "item_name": item_instance.item_name,
                "price": str(item_instance.sales_price),
                "qty": int(qty)
            }

            res = requests.post(WINDOWS_PRINT_API, json=payload, timeout=10)

            if res.status_code != 200:
                return JsonResponse({
                    "error": "Printer API Request Failed",
                    "details": res.text
                }, status=500)

        return JsonResponse({
            "status": "success",
            "msg": "Barcodes sent to printer successfully"
        })

    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)