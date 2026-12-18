import csv

from django.core.management.base import BaseCommand

from sarlacc.matrix import draft_projects

from ._common import read_table


class Command(BaseCommand):
    help = ("Write a draft projects sheet (one row per Dataset in an ID matrix) for you to check, "
            "fill in and load with import_gwas_projects. Dates are guessed from the dataset name only.")

    def add_arguments(self, parser):
        parser.add_argument('matrix', help='The ID matrix (.xlsx/.csv)')
        parser.add_argument('--out', default='projects_gwas_draft.csv')

    def handle(self, *args, **opts):
        df = read_table(opts['matrix'])
        rows = draft_projects(df)
        with open(opts['out'], 'w', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        blanks = sum(1 for r in rows if not r['start_date'])
        self.stdout.write(self.style.SUCCESS(
            'Wrote %d datasets to %s (%d have no date: fill those in, and set is_public_data where it applies).'
            % (len(rows), opts['out'], blanks)))
