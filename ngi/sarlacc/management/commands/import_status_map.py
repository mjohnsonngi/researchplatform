import pandas as pd
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from sarlacc.models import FullStatus, SimpleStatus


def _clean(value):
    if value is None or pd.isna(value):
        return ''
    return str(value).strip()


class Command(BaseCommand):
    help = ("Create/update case-control statuses and their simple status from a spreadsheet "
            "(.csv or .xlsx). Safe to re-run whenever the spreadsheet changes.")

    def add_arguments(self, parser):
        parser.add_argument('path')
        parser.add_argument('--status-col', default='Original Status', help='Column holding the detailed status')
        parser.add_argument('--simple-col', default='Simplified Status', help='Column holding the simple status')
        parser.add_argument('--sheet', default=0, help='Sheet name or index for .xlsx (default: first)')
        parser.add_argument('--dry-run', action='store_true', help='Show what would change; save nothing')

    def handle(self, *args, **opts):
        path = opts['path']
        try:
            if path.lower().endswith(('.xlsx', '.xlsm', '.xls')):
                sheet = opts['sheet']
                sheet = int(sheet) if str(sheet).isdigit() else sheet
                df = pd.read_excel(path, sheet_name=sheet, dtype=str)
            else:
                df = pd.read_csv(path, dtype=str)
        except FileNotFoundError:
            raise CommandError('File not found: %s' % path)

        for col in (opts['status_col'], opts['simple_col']):
            if col not in df.columns:
                raise CommandError("Column '%s' not found. Columns are: %s" % (col, list(df.columns)))

        created = remapped = unchanged = new_simple = no_name = 0
        with transaction.atomic():
            for _, row in df.iterrows():
                name = _clean(row[opts['status_col']])
                simple_value = _clean(row[opts['simple_col']])
                if not name:
                    no_name += 1
                    continue
                simple = None
                if simple_value:
                    simple = SimpleStatus.objects.filter(code__iexact=simple_value).first()
                    if simple is None:
                        simple = SimpleStatus.objects.create(code=simple_value, label=simple_value)
                        new_simple += 1
                status, was_created = FullStatus.objects.get_or_create(
                    name=name, defaults={'simple_status': simple})
                if was_created:
                    created += 1
                # a blank simple status in the sheet never erases an existing mapping
                elif simple is not None and status.simple_status_id != simple.pk:
                    status.simple_status = simple
                    status.save()
                    remapped += 1
                else:
                    unchanged += 1
            unmapped = FullStatus.objects.filter(simple_status__isnull=True).count()
            if opts['dry_run']:
                transaction.set_rollback(True)

        prefix = '[DRY RUN, nothing saved] ' if opts['dry_run'] else ''
        self.stdout.write(self.style.SUCCESS(
            '%s%d new statuses, %d remapped, %d unchanged, %d new simple statuses.'
            % (prefix, created, remapped, unchanged, new_simple)))
        if no_name:
            self.stdout.write(self.style.WARNING(
                '%d row(s) had a blank status name and were skipped.' % no_name))
        if unmapped:
            self.stdout.write('%d status(es) still have no simple status (see the admin filter).' % unmapped)
