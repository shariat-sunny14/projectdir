"""
Stock reconciliation (READ-ONLY): in_stock er qty ke shob movement record theke abar hishab kore compare kore.

Install:  stock_list/management/commands/stock_recon.py  e copy korun
          (stock_list/management/__init__.py o stock_list/management/commands/__init__.py khali file lagbe)
Run:      python manage.py stock_recon
          python manage.py stock_recon --org 101110000000 --csv mismatch.csv
          python manage.py stock_recon --item 1234567 --detail      (ekta item er source-wise breakdown)

Ei command kono data change kore na. Shudhu report dey.

Rule (code je bhabe in_stock change kore, sei bhabei expected qty):
  + opening stock (approved)              + GRN (approved, row store, qty + bonus)
  - GRN return                            + PO receive (qty + bonus)
  - PO return                             + PO return receive
  + local purchase (approved, header store)
  - LP return qty, + LP return cancel qty + manual return receive (approved, header store)
  +/- reconciliation (approved, type 1 = +, type 2/3/4 = -)
  +/- store transfer (approved, to_store +, from_store -)
  - delivery chalan (deliver - cancel; manual chalan shudhu approved hole; pasting row bad)
  - pasting component delivery (deliver - cancel)
  + POS return row (abs qty)
  - grocery/pharmacy bill (qty - cancel)  [org er billing template grocery_store/pharmacy_store hole]

Note: org kokhono billing template change korle (grocery <-> board) purono bill er hishab bhul ashte pare;
      --sale-mode diye override korte paren.
"""
import csv
from collections import defaultdict

from django.core.management.base import BaseCommand

from stock_list.models import in_stock
from opening_stock.models import opening_stockdtl
from G_R_N_with_without.models import without_GRNdtl
from without_G_R_N_return.models import grn_return_details
from po_receive.models import po_receive_details
from po_return.models import po_return_details
from po_return_receive.models import po_return_received_details
from local_purchase.models import local_purchasedtl
from local_purchase_return.models import lp_return_details
from manual_return_receive.models import manual_return_receivedtl
from stock_reconciliation.models import item_reconciliationdtl
from store_transfers.models import stock_transfer_listdtl
from deliver_chalan.models import delivery_Chalandtl_list
from item_pos.models import invoicedtl_list, pasting_delivery_dtl
from bill_templates.models import in_apps_templates


def f(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


class Command(BaseCommand):
    help = 'Read-only: in_stock vs movement ledger compare kore mismatch dekhay.'

    def add_arguments(self, parser):
        parser.add_argument('--org', help='shudhu ei org er store')
        parser.add_argument('--item', help='shudhu ei item_id')
        parser.add_argument('--csv', help='mismatch CSV file e likhun')
        parser.add_argument('--tolerance', type=float, default=0.001)
        parser.add_argument('--detail', action='store_true', help='source-wise breakdown dekhan')
        parser.add_argument('--sale-mode', choices=['template', 'grocery', 'board'], default='template',
                            help='invoice sale kokhon stock kome: org template onujayi / shob grocery (save e) / shob board (chalan e)')

    def handle(self, *args, **o):
        exp = defaultdict(float)
        src = defaultdict(lambda: defaultdict(float))

        def add(item_id, store_id, qty, tag):
            if not item_id or not store_id:
                return
            if o['item'] and str(item_id) != str(o['item']):
                return
            exp[(item_id, store_id)] += qty
            src[(item_id, store_id)][tag] += qty

        for r in opening_stockdtl.objects.filter(op_st_id__is_approved=True).values('item_id', 'store_id', 'op_item_qty'):
            add(r['item_id'], r['store_id'], f(r['op_item_qty']), 'opening')

        for r in without_GRNdtl.objects.filter(wo_grn_id__is_approved=True).values('item_id', 'store_id', 'wo_grn_qty', 'bonus_qty'):
            add(r['item_id'], r['store_id'], f(r['wo_grn_qty']) + f(r['bonus_qty']), 'grn')

        for r in grn_return_details.objects.values('item_id', 'store_id', 'return_qty'):
            add(r['item_id'], r['store_id'], -f(r['return_qty']), 'grn_return')

        for r in po_receive_details.objects.values('item_id', 'store_id', 'receive_qty', 'bonus_qty'):
            add(r['item_id'], r['store_id'], f(r['receive_qty']) + f(r['bonus_qty']), 'po_receive')

        for r in po_return_details.objects.values('item_id', 'store_id', 'return_qty'):
            add(r['item_id'], r['store_id'], -f(r['return_qty']), 'po_return')

        for r in po_return_received_details.objects.values('item_id', 'store_id', 'ret_rec_qty'):
            add(r['item_id'], r['store_id'], f(r['ret_rec_qty']), 'po_return_receive')

        for r in local_purchasedtl.objects.filter(lp_id__is_approved=True).values('item_id', 'lp_id__store_id', 'lp_rec_qty'):
            add(r['item_id'], r['lp_id__store_id'], f(r['lp_rec_qty']), 'local_purchase')

        for r in lp_return_details.objects.values('item_id', 'store_id', 'lp_return_qty', 'is_cancel_qty'):
            add(r['item_id'], r['store_id'], -f(r['lp_return_qty']) + f(r['is_cancel_qty']), 'lp_return')

        for r in manual_return_receivedtl.objects.filter(manu_ret_rec_id__is_approved=True).values(
                'item_id', 'manu_ret_rec_id__store_id', 'manu_ret_rec_qty'):
            add(r['item_id'], r['manu_ret_rec_id__store_id'], f(r['manu_ret_rec_qty']), 'manual_return_receive')

        for r in item_reconciliationdtl.objects.filter(recon_id__is_approved=True).values(
                'item_id', 'recon_id__store_id', 'recon_qty', 'recon_id__recon_type'):
            sign = 1 if str(r['recon_id__recon_type']) == '1' else -1
            add(r['item_id'], r['recon_id__store_id'], sign * f(r['recon_qty']), 'reconciliation')

        for r in stock_transfer_listdtl.objects.filter(stock_trans_id__is_approved=True).values(
                'item_id', 'from_store', 'to_store', 'transfer_qty'):
            add(r['item_id'], r['to_store'], f(r['transfer_qty']), 'transfer_in')
            add(r['item_id'], r['from_store'], -f(r['transfer_qty']), 'transfer_out')

        pasting_rows = set(pasting_delivery_dtl.objects.values_list('chanaldtl_id', flat=True))
        for r in delivery_Chalandtl_list.objects.values(
                'chanaldtl_id', 'item_id', 'deliver_store', 'deliver_qty', 'is_cancel_qty',
                'chalan_id__is_manual_chalan', 'chalan_id__is_approved'):
            if r['chanaldtl_id'] in pasting_rows:
                continue
            if r['chalan_id__is_manual_chalan'] and not r['chalan_id__is_approved']:
                continue
            tag = 'manual_chalan' if r['chalan_id__is_manual_chalan'] else 'delivery_chalan'
            add(r['item_id'], r['deliver_store'], -(f(r['deliver_qty']) - f(r['is_cancel_qty'])), tag)

        for r in pasting_delivery_dtl.objects.values('component_item_id', 'deliver_store', 'deliver_qty', 'is_cancel_qty'):
            add(r['component_item_id'], r['deliver_store'], -(f(r['deliver_qty']) - f(r['is_cancel_qty'])), 'pasting_delivery')

        templates = dict(in_apps_templates.objects.values_list('org_id', 'billing_temp'))
        for r in invoicedtl_list.objects.values('item_id', 'store_id', 'qty', 'is_cancel_qty', 'is_return', 'inv_id__org_id'):
            if r['is_return']:
                add(r['item_id'], r['store_id'], abs(f(r['qty'])), 'pos_return')
                continue
            mode = o['sale_mode']
            grocery = (mode == 'grocery') or (
                mode == 'template' and templates.get(r['inv_id__org_id']) in ('grocery_store', 'pharmacy_store'))
            if grocery:
                add(r['item_id'], r['store_id'], -(f(r['qty']) - f(r['is_cancel_qty'])), 'grocery_sale')

        actual = defaultdict(float)
        rows_per_key = defaultdict(int)
        qs = in_stock.objects.all()
        if o['item']:
            qs = qs.filter(item_id=o['item'])
        for r in qs.values('item_id', 'store_id', 'stock_qty'):
            actual[(r['item_id'], r['store_id'])] += f(r['stock_qty'])
            rows_per_key[(r['item_id'], r['store_id'])] += 1

        from item_setup.models import items
        from store_setup.models import store
        stores = {s['store_id']: s for s in store.objects.values('store_id', 'store_name', 'org_id')}
        names = dict(items.objects.values_list('item_id', 'item_name'))

        out = []
        for key in sorted(set(exp) | set(actual), key=lambda k: (str(k[1]), str(k[0]))):
            st = stores.get(key[1], {})
            if o['org'] and str(st.get('org_id')) != str(o['org']):
                continue
            diff = round(actual[key] - exp[key], 4)
            dup = rows_per_key[key] > 1
            if abs(diff) > o['tolerance'] or dup:
                out.append((key, diff, dup))

        self.stdout.write(f"{'Item':40} {'Store':18} {'in_stock':>10} {'expected':>10} {'diff':>10}")
        for (item_id, store_id), diff, dup in out:
            name = (names.get(item_id) or str(item_id))[:40]
            sname = (stores.get(store_id, {}).get('store_name') or str(store_id))[:18]
            line = f"{name:40} {sname:18} {actual[(item_id, store_id)]:10.2f} {exp[(item_id, store_id)]:10.2f} {diff:+10.2f}"
            if dup:
                line += f"  DUPLICATE in_stock rows: {rows_per_key[(item_id, store_id)]}"
            self.stdout.write(line)
            if o['detail']:
                for tag, q in sorted(src[(item_id, store_id)].items()):
                    self.stdout.write(f"      {tag:24} {q:+10.2f}")

        self.stdout.write(f"\nChecked {len(set(exp) | set(actual))} item/store, mismatch {len(out)}.")
        self.stdout.write("diff > 0: in_stock e beshi (cancel/return double add, GRN wrong store, chalan delete).")
        self.stdout.write("diff < 0: in_stock e kom (double approve/delivery/bill, GRN unapprove wrong store).")

        if o['csv']:
            with open(o['csv'], 'w', newline='', encoding='utf-8') as fh:
                w = csv.writer(fh)
                w.writerow(['item_id', 'item_name', 'store_id', 'store_name', 'in_stock', 'expected', 'diff', 'duplicate_rows']
                           + ['src:' + t for t in sorted({t for k, _, _ in out for t in src[k]})])
                tags = sorted({t for k, _, _ in out for t in src[k]})
                for (item_id, store_id), diff, dup in out:
                    w.writerow([item_id, names.get(item_id), store_id, stores.get(store_id, {}).get('store_name'),
                                round(actual[(item_id, store_id)], 4), round(exp[(item_id, store_id)], 4), diff,
                                rows_per_key[(item_id, store_id)]] + [round(src[(item_id, store_id)].get(t, 0), 4) for t in tags])
            self.stdout.write(f"CSV: {o['csv']}")
