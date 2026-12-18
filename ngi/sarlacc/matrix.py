"""Read the GWAS "ID matrix" spreadsheet into clean records. No Django imports, so it can be
tested on its own; the management commands do the database work.

The matrix has one row per array assay (IID = NAME^BARCODE^DATASET). Participant-level facts
(status, sex, APOE ...) repeat on every row of a participant, so they are merged per participant
and disagreements are reported rather than silently picked.
"""
import re
from collections import defaultdict

import pandas as pd

from .idutils import MAX_BARCODE, MAX_COHORT, MAX_ID_NUMBER, MAX_UPID, split_unique_pheno_id

REQUIRED_COLUMNS = [
    'IID', 'unique_pheno_ID', 'Barcode', 'Dataset', 'Cohort', 'Grouped_Array', 'Status',
    'Simple_Status', 'Amyloid', 'AAO', 'ALA', 'Sex', 'APOE.harmonized.lab.or.from.collaborator',
    'GWAS_APOE', 'PC_race', 'Admixture_race',
]
ALIAS_COLUMNS_FOLLOW = 'PC10'    # every column after this one is a cohort cross-reference column
MAX_STATUS_NAME = 200
PERSON_FIELDS = ['status', 'simple_status', 'sex', 'amyloid', 'aao', 'ala', 'apoe']


def clean(value):
    "Stripped string, or None for blanks/NaN."
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    text = str(value).strip()
    return text or None


def to_float(value, what='number'):
    text = clean(value)
    if text is None:
        return None
    try:
        return float(text)
    except ValueError:
        raise ValueError("%s '%s' is not a number" % (what, text))


def normalize_apoe(value):
    "'43' -> '34', '32' -> '23'. Blank/NA -> ''. Anything else is an error."
    text = clean(value)
    if text is None or text.upper() == 'NA':
        return ''
    if re.fullmatch(r'[2-4]{2}', text):
        return ''.join(sorted(text))
    raise ValueError("APOE '%s' is not a genotype like 33 or 34" % text)


def normalize_sex(value):
    text = (clean(value) or '').lower()
    if text in ('', 'na', 'unknown'):
        return ''
    if text in ('f', 'female'):
        return 'F'
    if text in ('m', 'male'):
        return 'M'
    raise ValueError("Sex '%s' is not Male/Female" % text)


def normalize_amyloid(value):
    text = clean(value)
    if text is None:
        return ''
    if text in ('A+', 'A-'):
        return text
    raise ValueError("Amyloid '%s' is not A+ or A-" % text)


class ParsedMatrix:
    def __init__(self):
        self.assays = []              # one dict per assay row
        self.people = {}              # unique_pheno_id -> merged participant-level dict
        self.problems = []            # fatal: nothing should be imported while these exist
        self.attribute_conflicts = [] # (upid, field, [values]); first value is used
        self.barcode_conflicts = {}   # barcode -> sorted [upids]
        self.statuses = defaultdict(set)   # status name -> {simple status codes seen}
        self.datasets = defaultdict(int)
        self.alias_edges = []         # (upid, 'COHORT_IDNUM of the same person elsewhere')
        self.duplicates_dropped = 0
        self.barcodes_zero_restored = 0
        self.status_blank_with_simple = 0


def cohort_columns(df):
    cols = list(df.columns)
    if ALIAS_COLUMNS_FOLLOW not in cols:
        return []
    return cols[cols.index(ALIAS_COLUMNS_FOLLOW) + 1:]


def parse_matrix(df):
    out = ParsedMatrix()
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        out.problems.append('Missing column(s): %s' % ', '.join(missing))
        return out

    cohort_values = {clean(v) for v in df['Cohort'].dropna()}
    header_to_cohort = {}
    for header in cohort_columns(df):
        header_to_cohort[header] = (header if header in cohort_values
                                    else header.replace('.', '-') if header.replace('.', '-') in cohort_values
                                    else header)

    seen = {}
    for number, row in enumerate(df.to_dict('records'), start=2):    # row 1 of the sheet is the header
        where = 'row %d' % number
        iid, upid, dataset = clean(row['IID']), clean(row['unique_pheno_ID']), clean(row['Dataset'])
        if not (iid and upid and dataset):
            out.problems.append('%s: IID, unique_pheno_ID and Dataset are all required' % where)
            continue
        parts = iid.split('^')
        if len(parts) != 3 or parts[0] != upid or parts[2] != dataset:
            out.problems.append('%s: IID %r does not match unique_pheno_ID/Dataset' % (where, iid))
            continue

        # The IID holds the real barcode; the Barcode column lost its leading zeros (Excel).
        iid_barcode = parts[1]
        barcode = None if iid_barcode.lower() == 'unk' else iid_barcode
        col_barcode = clean(row['Barcode'])
        if barcode is None:
            if col_barcode and col_barcode.lower() != 'unk':
                out.problems.append('%s: IID says unknown barcode but Barcode column has %r' % (where, col_barcode))
                continue
        else:
            if (col_barcode or '').lstrip('0') != barcode.lstrip('0'):
                out.problems.append('%s: Barcode %r disagrees with IID barcode %r' % (where, col_barcode, barcode))
                continue
            if col_barcode != barcode:
                out.barcodes_zero_restored += 1
            if len(barcode) > MAX_BARCODE:
                out.problems.append('%s: barcode %r is longer than %d characters' % (where, barcode, MAX_BARCODE))
                continue

        try:
            cohort, id_name = split_unique_pheno_id(upid)
            if len(upid) > MAX_UPID or len(id_name) > MAX_ID_NUMBER or len(cohort) > MAX_COHORT:
                raise ValueError('%r is too long for the ID fields' % upid)
            if cohort != clean(row['Cohort']):
                raise ValueError("ID prefix %r differs from the Cohort column %r" % (cohort, clean(row['Cohort'])))
            status = clean(row['Status'])
            if status and len(status) > MAX_STATUS_NAME:
                raise ValueError('status is longer than %d characters' % MAX_STATUS_NAME)
            record = dict(
                iid=iid, upid=upid, cohort=cohort, id_name=id_name, barcode=barcode, dataset=dataset,
                array_label=clean(row['Grouped_Array']),
                pc_race=clean(row['PC_race']), adm_race=clean(row['Admixture_race']),
                gwas_apoe=normalize_apoe(row['GWAS_APOE']),
                status=status, simple_status=clean(row['Simple_Status']),
                sex=normalize_sex(row['Sex']), amyloid=normalize_amyloid(row['Amyloid']),
                aao=to_float(row['AAO'], 'AAO'), ala=to_float(row['ALA'], 'ALA'),
                apoe=normalize_apoe(row['APOE.harmonized.lab.or.from.collaborator']),
            )
        except ValueError as exc:
            out.problems.append('%s (%s): %s' % (where, iid, exc))
            continue

        if iid in seen:
            if seen[iid] == record:
                out.duplicates_dropped += 1
            else:
                out.problems.append('%s: IID %s appears twice with different values' % (where, iid))
            continue
        seen[iid] = record
        out.assays.append(record)
        out.datasets[dataset] += 1

        for header, cohort_name in header_to_cohort.items():
            value = clean(row.get(header))
            if value is None:
                continue
            target = value if value.startswith(cohort_name + '_') else '%s_%s' % (cohort_name, value)
            if target != upid:
                out.alias_edges.append((upid, target))

    # participant-level merge
    by_person = defaultdict(list)
    for rec in out.assays:
        by_person[rec['upid']].append(rec)
    for upid, recs in by_person.items():
        person = dict(upid=upid, cohort=recs[0]['cohort'], id_name=recs[0]['id_name'])
        for field in PERSON_FIELDS:
            values = []
            for rec in recs:
                val = rec[field]
                if val not in (None, '') and val not in values:
                    values.append(val)
            person[field] = values[0] if values else (None if field in ('status', 'simple_status', 'aao', 'ala') else '')
            if len(values) > 1:
                out.attribute_conflicts.append((upid, field, values))
        out.people[upid] = person
        if person['status']:
            seen_simple = out.statuses[person['status']]      # creates the key even when no simple status
            if person['simple_status']:
                seen_simple.add(person['simple_status'])
        elif person['simple_status']:
            out.status_blank_with_simple += 1

    # one barcode must belong to one participant
    owners = defaultdict(set)
    for rec in out.assays:
        if rec['barcode']:
            owners[rec['barcode']].add(rec['upid'])
    out.barcode_conflicts = {b: sorted(u) for b, u in owners.items() if len(u) > 1}
    out.alias_edges = sorted(set(out.alias_edges))
    return out


# ---------------------------------------------------------------------------
# Aliases
# ---------------------------------------------------------------------------

def alias_components(edges):
    "Group IDs that are linked (directly or through others) into sets of the same person."
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in edges:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra
    groups = defaultdict(set)
    for node in list(parent):
        groups[find(node)].add(node)
    return [g for g in groups.values() if len(g) > 1]


def pick_canonical(members, assay_counts, prefer_cohorts=()):
    """The member treated as the real participant: earliest listed preferred cohort, then most
    assays, then alphabetical (so the choice is stable between runs)."""
    prefer = [c.upper() for c in prefer_cohorts]

    def rank(upid):
        cohort = upid.partition('_')[0].upper()
        pref = prefer.index(cohort) if cohort in prefer else len(prefer)
        return (pref, -assay_counts.get(upid, 0), upid.lower())
    return min(members, key=rank)


# ---------------------------------------------------------------------------
# Draft project sheet
# ---------------------------------------------------------------------------

def draft_projects(df):
    """One row per Dataset with guesses for short_name and start_date. The guesses are only
    from the dataset's name; the person should check them (and fill blanks) before importing."""
    rows = []
    for dataset, sub in df.groupby('Dataset'):
        name = str(dataset).strip()
        start, note = '', 'no date in the name: fill in'
        m = re.match(r'^(\d{4})(\d{2})_', name)
        if m and 1 <= int(m.group(2)) <= 12:
            start, note = '%s-%s-01' % (m.group(1), m.group(2)), 'from name (month)'
        else:
            m = re.match(r'^(\d{4})(?!\d)', name)
            if m:
                start, note = '%s-01-01' % m.group(1), 'year only, check the month'
        short = re.sub(r'^\d{4}(\d{2})?_?', '', name) if start else name
        arrays = sub['Grouped_Array'].dropna().unique()
        cohorts = sub['Cohort'].value_counts()
        rows.append(dict(
            dataset_name=name, short_name=(short or name)[:30], start_date=start,
            grouped_array=arrays[0] if len(arrays) == 1 else '', is_public_data='',
            n_assays=len(sub), cohorts=' '.join('%s(%d)' % (c, n) for c, n in cohorts.items()),
            date_note=note))
    return rows
