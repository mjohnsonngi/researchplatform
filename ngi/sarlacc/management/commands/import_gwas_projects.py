import pandas as pd
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from bantha.models import GROUPED_ARRAY_CHOICES, GWASProject
from sarlacc.matrix import clean

from ._common import read_table

TRUE = {'1', 'true', 'yes', 'y', 't'}


class Command(BaseCommand):
    help = ("Create/update array (GWAS) projects from a sheet with columns dataset_name, short_name, "
            "start_date, grouped_array and optionally is_public_data, description. Safe to re-run.")

    def add_arguments(self, parser):
        parser.add_argument('path', help='.csv or .xlsx (see make_project_sheet for a draft)')
        parser.add_argument('--update', action='store_true',
                            help='Overwrite projects that already exist and differ (default: warn only)')
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        df = read_table(opts['path'])
        for col in ('dataset_name', 'short_name', 'start_date', 'grouped_array'):
            if col not in df.columns:
                raise CommandError("Column '%s' not found. Columns are: %s" % (col, list(df.columns)))
        by_label = {label.lower(): code for code, label in GROUPED_ARRAY_CHOICES}
        by_code = {code: code for code, _ in GROUPED_ARRAY_CHOICES}

        wanted, problems = [], []
        for number, row in enumerate(df.to_dict('records'), start=2):
            name = clean(row['dataset_name'])
            if not name:
                continue
            where = 'row %d (%s)' % (number, name)
            raw_array = clean(row['grouped_array']) or 'Unknown'
            code = by_label.get(raw_array.lower()) or by_code.get(raw_array)
            if code is None:
                problems.append("%s: array '%s' is not one of %s" % (where, raw_array, sorted(by_label)))
                continue
            start = clean(row['start_date'])
            if start:
                try:
                    start = pd.to_datetime(start).date()
                except (ValueError, TypeError):
                    problems.append("%s: start_date '%s' is not a date" % (where, start))
                    continue
            short = clean(row['short_name']) or name
            if len(short) > 30 or len(name) > 60:
                problems.append('%s: short_name (max 30) or dataset_name (max 60) is too long' % where)
                continue
            public = (clean(row.get('is_public_data')) or '').lower() in TRUE
            wanted.append(dict(dataset_name=name, short_name=short, start_date=start or None,
                               grouped_array=code, is_public_data=public,
                               description=clean(row.get('description')) or ''))
        if problems:
            raise CommandError('%d problem(s), nothing saved:\n  %s' % (len(problems), '\n  '.join(problems[:10])))

        created = updated = unchanged = differ = 0
        with transaction.atomic():
            for fields in wanted:
                project = GWASProject.objects.filter(dataset_name=fields['dataset_name']).first()
                if project is None:
                    GWASProject(**fields).save()
                    created += 1
                    continue
                changes = [k for k, v in fields.items() if getattr(project, k) != v]
                if not changes:
                    unchanged += 1
                elif opts['update']:
                    for k in changes:
                        setattr(project, k, fields[k])
                    project.save()
                    updated += 1
                else:
                    differ += 1
                    self.stdout.write(self.style.WARNING(
                        '%s exists and differs in: %s (use --update to overwrite)'
                        % (fields['dataset_name'], ', '.join(changes))))
            if opts['dry_run']:
                transaction.set_rollback(True)
        prefix = '[DRY RUN, nothing saved] ' if opts['dry_run'] else ''
        self.stdout.write(self.style.SUCCESS(
            '%s%d created, %d updated, %d unchanged, %d differ but were left alone.'
            % (prefix, created, updated, unchanged, differ)))
