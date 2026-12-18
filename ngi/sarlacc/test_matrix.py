"""Tests for the Django-free parsing code (python manage.py test sarlacc)."""
import unittest

import pandas as pd

from sarlacc import matrix as M
from sarlacc.idutils import split_unique_pheno_id, to_unique_pheno_id

COLUMNS = M.REQUIRED_COLUMNS + ['PC10', 'A4', 'ADNI']


def frame(*rows):
    base = dict.fromkeys(COLUMNS)
    return pd.DataFrame([{**base, **r} for r in rows], columns=COLUMNS, dtype=str)


def row(upid, barcode, dataset='DS1', **kw):
    cohort = upid.partition('_')[0]
    iid = '%s^%s^%s' % (upid, barcode, dataset)
    return {'IID': iid, 'unique_pheno_ID': upid, 'Barcode': barcode.lstrip('0') if barcode != 'unk' else 'unk',
            'Dataset': dataset, 'Cohort': cohort, 'Grouped_Array': 'GSA', **kw}


class IdTests(unittest.TestCase):
    def test_split_on_first_underscore(self):
        self.assertEqual(split_unique_pheno_id('NIALOAD_19_L0022_X'), ('NIALOAD', '19_L0022_X'))
        with self.assertRaises(ValueError):
            split_unique_pheno_id('nounderscore')

    def test_public_id(self):
        self.assertEqual(to_unique_pheno_id('PPMISI012345', 'PPMI', 'PPMISI'), 'PPMI_012345')


class NormalizeTests(unittest.TestCase):
    def test_apoe(self):
        self.assertEqual(M.normalize_apoe('43'), '34')
        self.assertEqual(M.normalize_apoe('32'), '23')
        self.assertEqual(M.normalize_apoe('33'), '33')
        self.assertEqual(M.normalize_apoe(None), '')
        with self.assertRaises(ValueError):
            M.normalize_apoe('15')

    def test_sex_amyloid(self):
        self.assertEqual(M.normalize_sex('Female'), 'F')
        self.assertEqual(M.normalize_amyloid('A-'), 'A-')
        with self.assertRaises(ValueError):
            M.normalize_amyloid('positive')


class ParseTests(unittest.TestCase):
    def test_leading_zeros_come_from_the_iid(self):
        p = M.parse_matrix(frame(row('MAP_1', '0008299127')))
        self.assertEqual(p.problems, [])
        self.assertEqual(p.assays[0]['barcode'], '0008299127')
        self.assertEqual(p.barcodes_zero_restored, 1)

    def test_unknown_barcode_is_none(self):
        self.assertIsNone(M.parse_matrix(frame(row('A4_B1', 'unk'))).assays[0]['barcode'])

    def test_exact_duplicate_dropped_but_different_duplicate_is_a_problem(self):
        same = M.parse_matrix(frame(row('A4_B1', 'unk'), row('A4_B1', 'unk')))
        self.assertEqual((len(same.assays), same.duplicates_dropped, same.problems), (1, 1, []))
        diff = M.parse_matrix(frame(row('A4_B1', 'unk', Sex='Male'), row('A4_B1', 'unk', Sex='Female')))
        self.assertEqual(len(diff.problems), 1)

    def test_barcode_shared_by_two_participants(self):
        p = M.parse_matrix(frame(row('AIBL_1', 'VB1'), row('AIBL_2', 'VB1')))
        self.assertEqual(p.barcode_conflicts, {'VB1': ['AIBL_1', 'AIBL_2']})

    def test_participant_merge_and_conflicts(self):
        p = M.parse_matrix(frame(
            row('MAP_1', 'B1', Sex='Male', Status='CO', Simple_Status='CO'),
            row('MAP_1', 'B2', 'DS2', Sex='Female', Status='CO', Simple_Status='CO')))
        self.assertEqual(p.people['MAP_1']['sex'], 'M')            # first value wins
        self.assertEqual([(u, f) for u, f, _ in p.attribute_conflicts], [('MAP_1', 'sex')])

    def test_long_ids_and_underscore_ids_fit(self):
        p = M.parse_matrix(frame(row('NIALOAD_19_L0022_L0022CONTROL-1', 'unk')))
        self.assertEqual(p.problems, [])
        self.assertEqual(p.people['NIALOAD_19_L0022_L0022CONTROL-1']['id_name'], '19_L0022_L0022CONTROL-1')

    def test_alias_edges(self):
        p = M.parse_matrix(frame(row('A4_X1', 'unk', A4='A4_X1', ADNI='0001')))
        self.assertEqual(p.alias_edges, [('A4_X1', 'ADNI_0001')])

    def test_missing_column(self):
        self.assertTrue(M.parse_matrix(pd.DataFrame({'IID': ['x']})).problems)


class AliasTests(unittest.TestCase):
    def test_components_chain_and_split(self):
        comps = M.alias_components([('A', 'B'), ('B', 'C'), ('X', 'Y')])
        self.assertEqual(sorted(sorted(c) for c in comps), [['A', 'B', 'C'], ['X', 'Y']])

    def test_canonical_choice(self):
        members = {'A4_1', 'ADNI_1'}
        self.assertEqual(M.pick_canonical(members, {}, []), 'A4_1')                  # alphabetical
        self.assertEqual(M.pick_canonical(members, {'ADNI_1': 2}, []), 'ADNI_1')     # most assays
        self.assertEqual(M.pick_canonical(members, {'A4_1': 5}, ['ADNI']), 'ADNI_1') # preferred cohort


class DraftProjectTests(unittest.TestCase):
    def test_dates_from_names(self):
        df = frame(row('A_1', 'unk', '202103_GSAv3_SNOWMASS'), row('A_2', 'unk', '2017NeuroX2'), row('A_3', 'unk', 'A4_GSA'))
        by = {r['dataset_name']: r for r in M.draft_projects(df)}
        self.assertEqual(by['202103_GSAv3_SNOWMASS']['start_date'], '2021-03-01')
        self.assertEqual(by['202103_GSAv3_SNOWMASS']['short_name'], 'GSAv3_SNOWMASS')
        self.assertEqual(by['2017NeuroX2']['start_date'], '2017-01-01')
        self.assertEqual(by['A4_GSA']['start_date'], '')


if __name__ == '__main__':
    unittest.main()
