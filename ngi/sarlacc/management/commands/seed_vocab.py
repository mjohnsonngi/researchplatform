from django.core.management.base import BaseCommand

from sarlacc.models import SimpleStatus, Tissue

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
    ('UNK', 'Unknown'),
]


class Command(BaseCommand):
    help = ("Create the starting tissue hierarchy and simple statuses "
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
        self.stdout.write(self.style.SUCCESS('Vocabularies ready (%d new rows).' % made))
