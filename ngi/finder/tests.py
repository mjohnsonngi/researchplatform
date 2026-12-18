"""Database-backed tests (need Postgres): python manage.py test finder
The pure logic is covered by finder/test_logic.py, which needs no database."""
from django.contrib.auth.models import Permission, User
from django.test import TestCase
from django.urls import reverse

from bantha.models import GWASAssay, GWASProject
from sarlacc.models import Participant, Phenotype, Sample, SimpleStatus, FullStatus, Tissue
from tauntaun.models import PROTAssay, PROTProject


class FinderViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        blood = Tissue.objects.create(name='Blood')
        plasma = Tissue.objects.create(name='Plasma', parent=blood)
        ad = SimpleStatus.objects.create(code='AD')
        st = FullStatus.objects.create(name='Probable AD', simple_status=ad)
        gp = GWASProject.objects.create(short_name='GSA', dataset_name='202101_GSA_TEST')
        pp = PROTProject.objects.create(short_name='OLINK')
        a = Participant.objects.create(unique_pheno_id='ADNI_1')
        b = Participant.objects.create(unique_pheno_id='MAP_7', alias=a)   # same person as ADNI_1
        Phenotype.objects.create(cohort='ADNI', id_name='1', participant=a, sex='F', apoe='34', final_cc_status=st)
        s1 = Sample.objects.create(participant=a, barcode='111', tissue=blood)
        s2 = Sample.objects.create(participant=b, barcode='222', tissue=plasma)
        GWASAssay.objects.create(sample=s1, project=gp, qc_pass=True)
        PROTAssay.objects.create(sample=s2, project=pp, qc_pass=True, platform='O')
        cls.user = User.objects.create_user('tester', password='x')
        cls.user.user_permissions.add(Permission.objects.get(codename='use_finder'))

    def setUp(self):
        self.client.force_login(self.user)

    def test_requires_login_and_permission(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('finder:find')).status_code, 302)
        self.client.force_login(User.objects.create_user('nobody', password='x'))
        self.assertEqual(self.client.get(reverse('finder:find')).status_code, 403)

    def test_aliases_merge_into_one_person(self):
        r = self.client.get(reverse('finder:find'), {'has': ['ARRAY', 'PROT']})
        self.assertEqual([p['name'] for p in r.context['res'].people], ['ADNI_1'])

    def test_unmerged_splits_them(self):
        r = self.client.get(reverse('finder:find'), {'merge': 'no', 'has': ['ARRAY', 'PROT']})
        self.assertEqual(r.context['res'].people, [])

    def test_pairs_export_and_log(self):
        r = self.client.get(reverse('finder:export'), {'mode': 'pairs', 'grain': 'pair'})
        self.assertEqual(r.status_code, 200)
        lines = r['Content-Disposition'], r.content.decode().strip().splitlines()
        self.assertEqual(len(lines[1]), 2)                 # header + one pair
        self.assertIn('ADNI_1', lines[1][1])
        self.assertIn('ngi_export_', lines[0])
        rec = self.client.get(reverse('finder:recipe', args=[1]))
        self.assertEqual(rec.json()['grain'], 'pair')

    def test_sample_strictness_removes_cross_sample_pair(self):
        r = self.client.get(reverse('finder:find'), {'mode': 'pairs', 'strict': 'sample'})
        self.assertEqual(r.context['res'].pairs, [])

    def test_ancestry_filter_hides_people_without_genetic_ancestry(self):
        r = self.client.get(reverse('finder:find'), {'anc': ['999']})
        self.assertEqual(r.context['res'].people, [])
