"""CSV layouts. One function per grain; each returns (header, rows)."""
from .logic import TYPE_ORDER

PERSON_BASE = ['participant_id', 'same_person_as', 'cohort', 'diagnosis', 'sex', 'age_at_last',
               'apoe', 'amyloid', 'ancestry_pc']


def _base(p):
    return [p['name'], ';'.join(p['aka']), p['cohort'], p['status'], p['sex'], p['age_at_last'],
            p['apoe'], p['amyloid'], p['pc']]


def person_table(res, f):
    head = PERSON_BASE + ['age_onset', 'education', 'ancestry_admixture'] + \
        ['n_%s' % t.lower() for t in TYPE_ORDER]
    rows = [_base(p) + [p['age_onset'], p['education'], p['adm']] + [p['counts'][t] for t in TYPE_ORDER]
            for p in res.people]
    return head, rows


ASSAY_COLS = ['assay_id', 'full_sample_id', 'sample_barcode', 'sample_tissue', 'assay_type',
              'platform', 'project', 'public_data', 'qc_pass', 'reference_genome', 'env']


def _assay_cells(a):
    return [a['id'], a['full_id'], a['barcode'], a['tissue'], a['type'], a['platform'],
            a['project'], a['public'], a['qc'], a['genome'], a['env']]


def assay_table(res, f):
    rows = [_base(p) + _assay_cells(a) for p in res.people for a in p['assays']]
    return PERSON_BASE + ASSAY_COLS, rows


def pair_table(res, f):
    head = PERSON_BASE + ['same_sample'] + ['genetic_' + c for c in ASSAY_COLS] + \
        ['molecular_' + c for c in ASSAY_COLS]
    rows = [_base(p) + [g['sample_id'] == m['sample_id']] + _assay_cells(g) + _assay_cells(m)
            for p, g, m in res.pairs]
    return head, rows


TABLES = {'person': person_table, 'assay': assay_table, 'pair': pair_table}
