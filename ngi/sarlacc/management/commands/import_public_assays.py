import pandas as pd
from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from sarlacc.idutils import to_unique_pheno_id
from sarlacc.ingest import get_or_create_assay, get_or_create_participant, get_or_create_stub_sample
from sarlacc.models import Project, Tissue

# project subclass accessor -> (app, assay model)
LAYERS = {
    'wxsproject': ('ronto', 'WXSAssay'),
    'gwasproject': ('bantha', 'GWASAssay'),
    'protproject': ('tauntaun', 'PROTAssay'),
}


def read_ids(path, id_col):
    if path.lower().endswith(('.txt', '.list')):
        with open(path) as handle:
            values = [line.strip() for line in handle if line.strip()]
    else:
        df = pd.read_excel(path, dtype=str) if path.lower().endswith(('.xlsx', '.xls')) \
            else pd.read_csv(path, dtype=str)
        if id_col not in df.columns:
            raise CommandError("Column '%s' not found. Columns are: %s" % (id_col, list(df.columns)))
        values = [str(v).strip() for v in df[id_col].dropna() if str(v).strip()]
    return list(dict.fromkeys(values))   # drop repeats, keep order


class Command(BaseCommand):
    help = ("Create participants, stub samples and assays for outside/public data from a list of IDs. "
            "Create the project in the admin first. Safe to re-run: existing rows are reused.")

    def add_arguments(self, parser):
        parser.add_argument('path', help='.txt (one ID per line), .csv or .xlsx')
        parser.add_argument('--id-col', default='id', help='Column holding the IDs (csv/xlsx)')
        parser.add_argument('--cohort', required=True, help="Cohort code for our IDs, e.g. PPMI")
        parser.add_argument('--strip-prefix', default='', help="Remove this from the start of each ID, e.g. PPMISI")
        parser.add_argument('--project', required=True, help="The project's full name, e.g. 201807_SC_WGS_PPMI")
        parser.add_argument('--assay-type', choices=['WGS', 'WES'], help='Required for WGS/WES projects')
        parser.add_argument('--tissue', default='Unknown', help="Tissue name for the stub samples (default Unknown)")
        parser.add_argument('--dry-run', action='store_true', help='Show what would be created; save nothing')

    def handle(self, *args, **opts):
        project = Project.objects.filter(full_name=opts['project']).first()
        if project is None:
            names = list(Project.objects.values_list('full_name', flat=True)[:10])
            raise CommandError("No project named '%s'. Create it in the admin first. Existing: %s"
                               % (opts['project'], names or 'none'))
        attr = next((a for a in LAYERS if hasattr(project, a)), None)
        if attr is None:
            raise CommandError("Project '%s' is not an array, WGS/WES or proteomics project." % project)
        assay_model = apps.get_model(*LAYERS[attr])
        specific_project = getattr(project, attr)

        fields = {}
        if attr == 'wxsproject':
            if not opts['assay_type']:
                raise CommandError('--assay-type WGS or WES is required for a WGS/WES project.')
            fields['assay_type'] = opts['assay_type']

        tissues = Tissue.objects.filter(name__iexact=opts['tissue'])
        if tissues.count() != 1:
            raise CommandError("Tissue '%s' matched %d rows. Run seed_vocab, or add it in the admin."
                               % (opts['tissue'], tissues.count()))
        tissue = tissues.get()

        raw_ids = read_ids(opts['path'], opts['id_col'])
        converted, problems = [], []
        for raw in raw_ids:
            try:
                converted.append((raw, to_unique_pheno_id(raw, opts['cohort'], opts['strip_prefix'])))
            except ValueError as exc:
                problems.append('%s: %s' % (raw, exc))
        if problems:
            raise CommandError('%d ID(s) could not be converted, nothing saved. First few:\n  %s'
                               % (len(problems), '\n  '.join(problems[:5])))

        counts = dict(participants=0, samples=0, assays=0)
        with transaction.atomic():
            for raw, upid in converted:
                participant, created = get_or_create_participant(upid)
                counts['participants'] += created
                sample, created = get_or_create_stub_sample(participant, tissue)
                counts['samples'] += created
                assay, created = get_or_create_assay(assay_model, sample, specific_project, **fields)
                counts['assays'] += created
            if opts['dry_run']:
                transaction.set_rollback(True)

        prefix = '[DRY RUN, nothing saved] ' if opts['dry_run'] else ''
        self.stdout.write(self.style.SUCCESS(
            '%s%d IDs read. Created %d participants, %d samples, %d assays (the rest already existed).'
            % (prefix, len(converted), counts['participants'], counts['samples'], counts['assays'])))
        if converted:
            raw, upid = converted[0]
            self.stdout.write('Example: %s -> %s' % (raw, upid))
