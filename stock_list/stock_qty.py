import sys
import json
from django.db.models import Q, F, Sum, ExpressionWrapper, fields, FloatField, IntegerField
from django.db import models
from django.http import HttpResponse, JsonResponse
from stock_list.models import in_stock
from store_setup.models import store
from django.contrib.auth import get_user_model
User = get_user_model()


def get_available_qty(item_id, store_id, org_id):
    """
    Returns the total available quantity of a given item in a given store and organization,
    ignoring stores marked as 'is_not_countable'.
    """
    try:
        # Ensure the store exists and is countable
        store_instance = store.objects.filter(
            store_id=store_id,
            is_not_countable=False
        ).first()

        if not store_instance:
            # No such store or store is not countable
            return 0

        # Sum all stock quantities for this item in this store
        result = in_stock.objects.filter(
            item_id=item_id,
            store_id=store_instance
        ).aggregate(total_qty=Sum('stock_qty'))

        return result['total_qty'] or 0  # Return 0 if no stock exists

    except Exception as e:
        print(f"Error calculating available quantity: {str(e)}")
        return 0
    
def get_totalSum_available_qty(item_id): 
    try:
        # Sum stock only from countable stores
        available_qty = in_stock.objects.filter(
            item_id=item_id,
            store_id__is_not_countable=False
        ).aggregate(total_qty=Sum('stock_qty'))['total_qty']

        return available_qty if available_qty is not None else 0

    except Exception as e:
        print(f"Error calculating available quantity: {str(e)}")
        return 0


# def get_available_qty(item_id, store_id, org_id):
#     try:
#         # Aggregate stock quantities directly in the query
#         stock_total_qty = stock_lists.objects.filter(
#             is_approved=True, item_id=item_id, store_id=store_id
#         ).aggregate(total_stock_qty=Sum('stock_qty'))['total_stock_qty'] or 0

#         # Aggregate sales quantities directly in the query
#         sales_total_qty = invoicedtl_list.objects.filter(
#             item_id=item_id, store_id=store_id
#         ).aggregate(
#             sales_total_qty=Sum(ExpressionWrapper(F('qty') - F('is_cancel_qty'), output_field=FloatField()))
#         )['sales_total_qty'] or 0

#         # Aggregate return quantities directly in the query
#         tot_return_qty = po_return_details.objects.filter(
#             item_id=item_id, store_id=store_id
#         ).aggregate(
#             tot_return_qty=Sum(ExpressionWrapper(F('return_qty'), output_field=IntegerField()))
#         )['tot_return_qty'] or 0

#         available_qty = stock_total_qty - (sales_total_qty + tot_return_qty)
#         return available_qty
    
#     except Exception as e:
#         print(f"Error calculating available quantity: {str(e)}")
#         return 0