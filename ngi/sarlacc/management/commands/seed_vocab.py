from django.core.management.base import BaseCommand

from sarlacc.models import Ancestry, SimpleStatus, Tissue

# (top-level name, [children]). Brain regions are intentionally empty: add the ones you use
# in the admin (Tissues > Add, with Parent = Brain).
TISSUES = [
    ('Brain', []),
    ('Blood', ['Whole blood', 'Plasma']),
    ('CSF', []),
    ('iPSC', []),
    ('Unknown', []),
]

SIMPLE_STATUSES = [
    ('AD', "Alzheimer's Disease"),
    ('CO', 'Control'),
    ('ADAD', "Autosomal Dominant Alzheimer's Disease"),
    ('DLB', 'Dementia with Lewy Bodies'),
    ('FTD', 'FrontoTemporal Dementia'),
    ('PD', "Parkinson's Disease"),
    ('ALS', 'ALS'),
    ('OT', 'Other'),
    ('Stroke', 'Stroke'),
    ('DYS', 'Dystonia'),
    ('CBD', 'Corticobasal Degeneration'),
    ('MSA', 'Multiple System Atrophy'),
    ('PSP', 'Progressive Supranuclear Palsy'),
    ('UNK', 'Unknown'),
]

# 1000 Genomes (phase 3): 5 super-populations, 26 populations.
ANCESTRY = [
    ('AFR', 'African', [
        ('ACB', 'African Caribbean in Barbados'),
        ('ASW', 'Americans of African Ancestry in SW USA'),
        ('ESN', 'Esan in Nigeria'),
        ('GWD', 'Gambian in Western Division, The Gambia'),
        ('LWK', 'Luhya in Webuye, Kenya'),
        ('MSL', 'Mende in Sierra Leone'),
        ('YRI', 'Yoruba in Ibadan, Nigeria')]),
    ('AMR', 'Admixed American', [
        ('CLM', 'Colombians from Medellin, Colombia'),
        ('MXL', 'Mexican Ancestry from Los Angeles, USA'),
        ('PEL', 'Peruvians from Lima, Peru'),
        ('PUR', 'Puerto Ricans from Puerto Rico')]),
    ('EAS', 'East Asian', [
        ('CDX', 'Chinese Dai in Xishuangbanna, China'),
        ('CHB', 'Han Chinese in Beijing, China'),
        ('CHS', 'Southern Han Chinese'),
        ('JPT', 'Japanese in Tokyo, Japan'),
        ('KHV', 'Kinh in Ho Chi Minh City, Vietnam')]),
    ('EUR', 'European', [
        ('CEU', 'Utah Residents (CEPH) with Northern and Western European Ancestry'),
        ('FIN', 'Finnish in Finland'),
        ('GBR', 'British in England and Scotland'),
        ('IBS', 'Iberian Population in Spain'),
        ('TSI', 'Toscani in Italia')]),
    ('ADMIXED', 'Admixed (no single 1000 Genomes super-population)', []),
    ('SAS', 'South Asian', [
        ('BEB', 'Bengali from Bangladesh'),
        ('GIH', 'Gujarati Indian from Houston, Texas'),
        ('ITU', 'Indian Telugu from the UK'),
        ('PJL', 'Punjabi from Lahore, Pakistan'),
        ('STU', 'Sri Lankan Tamil from the UK')]),
]


class Command(BaseCommand):
    help = ("Create the starting tissues, simple statuses and 1000 Genomes ancestry hierarchy "
            "(safe to re-run; never changes or deletes existing rows).")

    def handle(self, *args, **options):
        made = 0
        for top, children in TISSUES:
            parent, created = Tissue.objects.get_or_create(name=top, parent=None)
            made += created
            for child in children:
                _, created = Tissue.objects.get_or_create(name=child, parent=parent)
                made += created
        for code, label in SIMPLE_STATUSES:
            _, created = SimpleStatus.objects.get_or_create(code=code, defaults={'label': label})
            made += created
        for code, name, pops in ANCESTRY:
            parent, created = Ancestry.objects.get_or_create(code=code, defaults={'name': name})
            made += created
            for pop_code, pop_name in pops:
                _, created = Ancestry.objects.get_or_create(
                    code=pop_code, defaults={'name': pop_name, 'parent': parent})
                made += created
        self.stdout.write(self.style.SUCCESS('Vocabularies ready (%d new rows).' % made))
