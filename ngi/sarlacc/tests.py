"""End-to-end check of the matrix loader on a tiny file (python manage.py test sarlacc)."""
import os
import tempfile
from io import StringIO

import pandas as pd
from django.core.management import call_command
from django.test import TestCase

from bantha.models import GWASAssay, GWASDatafreeze, GWASProject
from sarlacc import matrix as M
from sarlacc.models import Participant, Phenotype, Sample


def run(*args, **kwargs):
    out = StringIO()
    call_command(*args, stdout=out, **kwargs)
    return out.getvalue()


class MatrixImportTests(TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        cols = M.REQUIRED_COLUMNS + ['PC10', 'A4', 'ADNI']
        base = dict.fromkeys(cols)

        def r(upid, barcode, dataset, col_barcode, **kw):
            return {**base, 'IID': '%s^%s^%s' % (upid, barcode, dataset), 'unique_pheno_ID': upid,
                    'Barcode': col_barcode, 'Dataset': dataset, 'Cohort': upid.split('_')[0],
                    'Grouped_Array': 'GSA', **kw}
        rows = [
            r('A4_X1', 'unk', 'A4_GSA', 'unk', Status='AD patient', Simple_Status='AD', Amyloid='A+', AAO='70.5',
              ALA='75', Sex='Female', **{'APOE.harmonized.lab.or.from.collaborator': '43', 'GWAS_APOE': '34',
                                        'PC_race': 'EUR', 'Admixture_race': 'ADMIXED', 'A4': 'A4_X1', 'ADNI': '0001'}),
            r('ADNI_0001', '0012345678', '202103_GSAv3_SNOWMASS', '12345678', Status='AD patient', Simple_Status='AD',
              ADNI='ADNI_0001', PC_race='EUR', Admixture_race='EUR'),
            r('ADNI_0002', 'WG0012929-DNA_E01', '202103_GSAv3_SNOWMASS', 'WG0012929-DNA_E01', ADNI='ADNI_0002'),
        ]
        self.matrix = os.path.join(self.dir, 'matrix.csv')
        pd.DataFrame(rows, columns=cols).to_csv(self.matrix, index=False)
        self.projects = os.path.join(self.dir, 'projects.csv')
        pd.DataFrame([
            dict(dataset_name='A4_GSA', short_name='A4_GSA', start_date='', grouped_array='GSA'),
            dict(dataset_name='202103_GSAv3_SNOWMASS', short_name='GSAv3_SNOWMASS', start_date='2021-03-01',
                 grouped_array='GSA'),
        ]).to_csv(self.projects, index=False)
        self.report = os.path.join(self.dir, 'issues.csv')
        run('seed_vocab')
        run('import_gwas_projects', self.projects)

    def load(self, **kw):
        return run('import_gwas_matrix', self.matrix, freeze_name='test freeze', backfill_statuses=True,
                   report=self.report, **kw)

    def test_load_and_rerun(self):
        self.load()
        self.assertEqual(Participant.objects.count(), 3)
        self.assertEqual(Sample.objects.count(), 3)
        self.assertEqual(GWASAssay.objects.count(), 3)
        self.assertEqual(Phenotype.objects.count(), 3)
        self.assertTrue(Sample.objects.filter(barcode='0012345678').exists())      # zeros restored
        self.assertEqual(Phenotype.objects.get(cohort='A4', id_name='X1').apoe, '34')   # 43 normalised
        self.assertEqual(GWASDatafreeze.objects.get().assays.count(), 3)
        assay = GWASAssay.objects.get(sample__barcode='0012345678')
        self.assertEqual(assay.full_sample_id, 'ADNI_0001^0012345678^202103_GSAv3_SNOWMASS')
        self.load()                                                                  # safe to repeat
        self.assertEqual((Participant.objects.count(), GWASAssay.objects.count(), Phenotype.objects.count()), (3, 3, 3))

    def test_dry_run_saves_nothing(self):
        self.load(dry_run=True)
        self.assertEqual(Participant.objects.count(), 0)

    def test_changed_value_needs_update_flag(self):
        self.load()
        GWASAssay.objects.filter(sample__barcode='0012345678').update(gwas_apoe='44')
        self.load()
        self.assertEqual(GWASAssay.objects.get(sample__barcode='0012345678').gwas_apoe, '44')   # warned, kept
        self.load(update=True)
        self.assertEqual(GWASAssay.objects.get(sample__barcode='0012345678').gwas_apoe, '')

    def test_aliases(self):
        self.load()
        run('import_aliases', self.matrix, prefer_cohorts='ADNI', report=self.report)
        self.assertEqual(Participant.objects.get(unique_pheno_id='A4_X1').canonical.unique_pheno_id, 'ADNI_0001')
