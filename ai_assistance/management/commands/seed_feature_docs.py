# -*- coding: utf-8 -*-
"""
python manage.py seed_feature_docs            -> notun doc gulo insert kore (ager gulo skip)
python manage.py seed_feature_docs --dry-run  -> ki insert/skip hobe shudhu dekhay, DB te kichu save kore na
python manage.py seed_feature_docs --update   -> seed er banano (ss_creator khali) doc gulo notun text diye update kore

Niyom (idempotent):
* Ekta doc chena hoy title diye. Same title er doc DB te thakle notun kore insert hoy na, tai bar bar chalaleo duplicate hobe na.
* User er nijer banano doc (Feature Doc page theke add / edit kora, ss_creator ache) kokhono overwrite hoy na, --update dileo na.
* Feature khuje neya hoy feature_list.feature_page_link (page link ba button code) diye; Module ar Type oi feature theke ase.
  Feature na pele doc ta Module / Type / Feature chara-i save hoy (warning dekhay).
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from module_setup.models import feature_list
from ai_assistance.models import feature_documentation
from ai_assistance.seed_data import ALL_DOCS, TEXT_FIELDS


class _DryRun(Exception):
    pass


class Command(BaseCommand):
    help = 'Feature Doc (AI Assistance) table e sob module er "kivabe kaj kore" doc seed kore (duplicate hoy na).'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Kichu save na kore shudhu report dekhay.')
        parser.add_argument('--update', action='store_true',
                            help='Seed er banano doc (ss_creator khali) gulo notun text diye update kore. User er doc chhoy na.')

    def handle(self, *args, **opts):
        dry, update = opts['dry_run'], opts['update']
        counts = {'created': 0, 'updated': 0, 'skipped': 0, 'kept_user': 0, 'no_feature': 0}

        # duplicate title seed data te thakle age-i bole dei
        seen = set()
        for d in ALL_DOCS:
            if d['title'] in seen:
                self.stderr.write(self.style.ERROR('Seed data te same title 2 bar ache: %s' % d['title']))
                return
            seen.add(d['title'])

        try:
            with transaction.atomic():
                for d in ALL_DOCS:
                    self._one(d, update, counts)
                if dry:
                    raise _DryRun()
        except _DryRun:
            self.stdout.write(self.style.WARNING('DRY RUN: kichu save hoy ni.'))

        self.stdout.write(self.style.SUCCESS(
            'Done. Notun: %(created)d, Update: %(updated)d, Age theke chilo (skip): %(skipped)d, '
            'User er doc (chhoya hoy ni): %(kept_user)d, Feature pawa jay ni: %(no_feature)d' % counts))

    # ------------------------------------------------------------------
    def _one(self, d, update, counts):
        feature = None
        link = d.get('link')
        if link:
            feature = (feature_list.objects.select_related('module_id', 'type_id')
                       .filter(feature_page_link=link).order_by('feature_id').first())
            if feature is None:
                counts['no_feature'] += 1
                self.stdout.write(self.style.WARNING('  Feature pawa jay ni (%s): %s' % (link, d['title'])))

        values = {f: (d.get(f) or '') for f in TEXT_FIELDS}
        if not values['navigation'] and feature is not None:
            parts = [getattr(feature.module_id, 'module_name', None), getattr(feature.type_id, 'type_name', None), feature.feature_name]
            values['navigation'] = ' > '.join(p for p in parts if p)

        fk = {}
        if feature is not None:
            fk = {'module_id': feature.module_id, 'type_id': feature.type_id, 'feature_id': feature}

        existing = feature_documentation.objects.filter(title=values['title']).first()
        if existing is not None:
            if existing.ss_creator_id is not None:
                counts['kept_user'] += 1
                return
            if not update:
                counts['skipped'] += 1
                return
            for k, v in dict(values, **fk).items():
                setattr(existing, k, v)
            existing.save()
            counts['updated'] += 1
            self.stdout.write('  Update: %s' % values['title'])
            return

        feature_documentation(is_active=True, **values, **fk).save()
        counts['created'] += 1
        self.stdout.write('  Notun: %s' % values['title'])
