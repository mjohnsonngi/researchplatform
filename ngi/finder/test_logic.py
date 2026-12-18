"""Tests for the pure logic (no database needed): python -m unittest finder.test_logic"""
import unittest
from collections import Counter

from finder.logic import Filters, apply_person_filters, coverage, make_pairs, subtree_ids


class QD(dict):
    def getlist(self, k):
        v = self.get(k, [])
        return v if isinstance(v, list) else [v]


def person(name, types=(), status='AD', sex='F', apoe='33', aka=(), pc=(), assays=()):
    return {'id': name, 'name': name, 'aka': list(aka), 'names_lc': {name.lower()} | {a.lower() for a in aka},
            'cohorts': {name.split('_')[0]} | {a.split('_')[0] for a in aka}, 'cohort': name.split('_')[0],
            'status': status, 'sex': sex, 'apoe': apoe, 'types': set(types), 'pc_ids': set(pc),
            'assays': list(assays), 'counts': Counter(types)}


def assay(i, t, sample, qc=True):
    return {'id': i, 'type': t, 'sample_id': sample, 'qc': qc}


class FilterTests(unittest.TestCase):
    def setUp(self):
        self.people = [
            person('ADNI_1', ['ARRAY', 'PROT'], pc=[1]),
            person('MAP_2', ['WGS'], status='', sex='M', apoe='', pc=[2]),
            person('DIAN_3', ['ARRAY', 'WGS', 'PROT'], aka=['ADNI_9'], apoe='44', pc=[3]),
            person('PD_4', [], status='PD'),
        ]

    def run_f(self, **qd):
        f = Filters.from_query(QD(qd))
        anc = subtree_ids({1: [2, 3]}, f.anc) if f.anc else None   # ancestry 1 has children 2 and 3
        return [p['name'] for p in apply_person_filters(self.people, f, anc)]

    def test_no_filters_returns_everyone(self):
        self.assertEqual(len(self.run_f()), 4)

    def test_must_have_all_layers(self):
        self.assertEqual(self.run_f(has=['ARRAY', 'PROT']), ['ADNI_1', 'DIAN_3'])

    def test_alias_id_is_found_by_pasted_ids(self):
        self.assertEqual(self.run_f(ids='adni_9'), ['DIAN_3'])

    def test_cohort_matches_any_alias(self):
        self.assertEqual(self.run_f(cohort=['ADNI']), ['ADNI_1', 'DIAN_3'])

    def test_unmapped_status(self):
        self.assertEqual(self.run_f(status=['~none']), ['MAP_2'])

    def test_apoe4(self):
        self.assertEqual(self.run_f(apoe4=['carrier']), ['DIAN_3'])
        self.assertEqual(self.run_f(apoe4=['unknown']), ['MAP_2'])

    def test_sex_unknown_bucket(self):
        self.assertEqual(self.run_f(sex=['M']), ['MAP_2'])

    def test_ancestry_includes_descendants(self):
        self.assertEqual(self.run_f(anc=['1']), ['ADNI_1', 'MAP_2', 'DIAN_3'])
        self.assertEqual(self.run_f(anc=['2']), ['MAP_2'])

    def test_coverage_counts(self):
        cov = dict(coverage(self.people))
        self.assertEqual(cov[('ARRAY', 'PROT')], 1)
        self.assertEqual(cov[()], 1)

    def test_bad_input_is_ignored(self):
        f = Filters.from_query(QD(sex=['X'], has=['BOGUS'], anc=['abc'], qc='zzz'))
        self.assertEqual((f.sex, f.has, f.anc, f.qc), ([], [], [], 'pass'))

    def test_querystring_roundtrip(self):
        f = Filters.from_query(QD(cohort=['ADNI'], has=['PROT'], mode='pairs', ids='a b'))
        self.assertIn('mode=pairs', f.urlencode())
        self.assertNotIn('qc=', f.urlencode())     # defaults are omitted


class PairTests(unittest.TestCase):
    def pairs(self, **qd):
        p = person('ADNI_1', ['ARRAY', 'WGS', 'PROT'], assays=[
            assay(1, 'ARRAY', 10), assay(2, 'WGS', 11), assay(3, 'PROT', 11), assay(4, 'PROT', 12)])
        return [(g['id'], m['id']) for _, g, m in make_pairs([p], Filters.from_query(QD(**qd)))]

    def test_best_one_prefers_wgs(self):
        self.assertEqual(self.pairs(), [(2, 3), (2, 4)])

    def test_every_combination(self):
        self.assertEqual(self.pairs(best='all'), [(1, 3), (2, 3), (1, 4), (2, 4)])

    def test_same_sample_only(self):
        self.assertEqual(self.pairs(strict='sample'), [(2, 3)])

    def test_genetic_type_restriction(self):
        self.assertEqual(self.pairs(genetic=['ARRAY']), [(1, 3), (1, 4)])

    def test_no_molecular_no_pairs(self):
        p = person('ADNI_2', ['WGS'], assays=[assay(1, 'WGS', 1)])
        self.assertEqual(make_pairs([p], Filters()), [])


if __name__ == '__main__':
    unittest.main()
