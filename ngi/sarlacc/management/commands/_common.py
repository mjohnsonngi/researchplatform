"""Small helpers shared by the import commands."""
import csv

import pandas as pd
from django.core.management.base import CommandError


def read_table(path, sheet=0):
    "Read .csv/.tsv/.xlsx into a DataFrame of strings."
    lower = path.lower()
    try:
        if lower.endswith(('.xlsx', '.xlsm', '.xls')):
            return pd.read_excel(path, sheet_name=sheet, dtype=str)
        if lower.endswith('.tsv'):
            return pd.read_csv(path, sep='\t', dtype=str)
        return pd.read_csv(path, dtype=str)
    except FileNotFoundError:
        raise CommandError('File not found: %s' % path)


def write_issues(path, issues):
    "issues: list of (kind, detail). Written only when there is something to say."
    if not issues:
        return False
    with open(path, 'w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['kind', 'detail'])
        writer.writerows(issues)
    return True
