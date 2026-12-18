"""Database -> plain dicts for the finder. All the filtering rules live in logic.py."""
from collections import Counter, defaultdict

from django.db.models import F, Q

from sarlacc.models import Ancestry, Assay, Participant, Phenotype, Tissue, UNKNOWN_BARCODE
from tauntaun.models import PROTAssay

from .logic import (GENETIC_TYPES, apply_person_filters, coverage, make_pairs,
                    subtree_ids)

PLATFORM_LABEL = {code: label for _, opts in PROTAssay.PLATFORM_CHOICES for code, label in opts}


def _tree(model, label):
    "Flatten a hierarchy to [{'id','label','depth'}] in tree order, plus child map and root-code map."
    rows = list(model.objects.values('id', 'parent_id', 'code' if label == 'code' else 'name'))
    children = defaultdict(list)
    for r in rows:
        children[r['parent_id']].append(r)
    for kids in children.values():
        kids.sort(key=lambda r: r[label])
    flat, root_of, child_ids = [], {}, defaultdict(list)

    def walk(parent, depth, root):
        for r in children.get(parent, ()):
            this_root = root or r[label]
            root_of[r['id']] = this_root
            if parent is not None:
                child_ids[parent].append(r['id'])
            flat.append({'id': r['id'], 'label': r[label], 'depth': depth})
            walk(r['id'], depth + 1, this_root)
    walk(None, 0, None)
    return flat, dict(child_ids), root_of


def reference_options():
    "Everything the sidebar needs to draw its checkboxes."
    from sarlacc.models import SimpleStatus
    anc, _, _ = _tree(Ancestry, 'code')
    tissue, _, _ = _tree(Tissue, 'name')
    return {
        'ancestries': anc,
        'tissues': tissue,
        'statuses': list(SimpleStatus.objects.values('code', 'label')),
        'platforms': sorted(PLATFORM_LABEL.items(), key=lambda kv: kv[1]),
    }


def _canonical_map(merge):
    rows = list(Participant.objects.values_list('id', 'unique_pheno_id', 'alias_id'))
    alias = {i: a for i, _, a in rows}
    name = {i: n for i, n, _ in rows}
    canon = {}
    for i in alias:
        node, seen = i, set()
        while alias.get(node) and node not in seen:
            seen.add(node)
            node = alias[node]
        canon[i] = node if merge else i
    return canon, name


def _new_person(cid, name):
    return {'id': cid, 'name': name[cid], 'aka': [], 'names_lc': set(), 'cohorts': set(),
            'cohort': name[cid].split('_', 1)[0], 'status': '', 'status_full': '', 'sex': '',
            'apoe': '', 'amyloid': '', 'education': None, 'age_at_last': None, 'age_onset': None,
            'assays': [], 'types': set(), 'counts': Counter(), 'pc_ids': set(), 'adm_ids': set(),
            'pc': '', 'adm': ''}


def _load_people(merge):
    canon, name = _canonical_map(merge)
    people = {}
    for pid, cid in canon.items():
        p = people.get(cid) or people.setdefault(cid, _new_person(cid, name))
        p['names_lc'].add(name[pid].lower())
        p['cohorts'].add(name[pid].split('_', 1)[0])
        if pid != cid:
            p['aka'].append(name[pid])
    for p in people.values():
        p['aka'].sort()

    # Latest non-empty value per field, across every phenotype record of the person
    rows = (Phenotype.objects.filter(participant__isnull=False)
            .order_by(F('date_effective').desc(nulls_last=True), '-id')
            .values('participant_id', 'sex', 'apoe', 'amyloid', 'education', 'age_at_last',
                    'age_onset', 'final_cc_status__name', 'final_cc_status__simple_status__code'))
    for r in rows:
        p = people[canon[r['participant_id']]]
        for k in ('sex', 'amyloid', 'education', 'age_at_last', 'age_onset'):
            if p[k] in ('', None) and r[k] not in ('', None):
                p[k] = r[k]
        if not p['apoe'] and r['apoe'] not in ('', 'NA'):
            p['apoe'] = r['apoe']
        code = r['final_cc_status__simple_status__code']
        if not p['status'] and code:
            p['status'], p['status_full'] = code, r['final_cc_status__name']
    return people, canon, name


def _assay_queryset(f, tissue_ids):
    qs = Assay.objects.all().order_by('id')
    if f.source == 'own':
        qs = qs.filter(project__is_public_data=False)
    elif f.source == 'public':
        qs = qs.filter(project__is_public_data=True)
    if f.project:
        qs = qs.filter(project_id__in=f.project)
    # Sample type and platform describe the molecular assay, so they never hide genetic assays.
    genetic = Q(assay_type__in=GENETIC_TYPES)
    if f.tissue:
        qs = qs.filter(genetic | Q(sample__tissue_id__in=tissue_ids))
    if f.platform:
        qs = qs.filter(genetic | Q(protassay__platform__in=f.platform))
    return qs.values(
        'id', 'sample_id', 'sample__participant_id', 'sample__barcode', 'sample__tissue_id',
        'project__full_name', 'project__is_public_data', 'assay_type', 'qc_pass',
        'gwasassay__PC_race_id', 'wxsassay__PC_race_id',
        'gwasassay__ADM_race_id', 'wxsassay__ADM_race_id',
        'gwasassay__reference_genome', 'wxsassay__reference_genome',
        'gwasassay__env', 'wxsassay__env', 'protassay__platform')


class Result:
    pass


def build(f):
    """Run the whole pipeline for a Filters object. Returns a Result with
    .people (matching), .base_people (before the must-have filter, for the coverage chart),
    .pairs (pairs mode), .hidden_qc, .total_people, .assay_total."""
    _, anc_children, anc_root = _tree(Ancestry, 'code')
    _, tissue_children, _ = _tree(Tissue, 'name')
    tissue_label = {t.pk: t.path for t in Tissue.objects.select_related('parent')}
    tissue_ids = subtree_ids(tissue_children, f.tissue) if f.tissue else None

    people, canon, name = _load_people(f.merge == 'yes')

    hidden_qc = assay_total = 0
    for a in _assay_queryset(f, tissue_ids):
        assay_total += 1
        if f.qc == 'pass' and not a['qc_pass']:
            hidden_qc += 1
            continue
        p = people[canon[a['sample__participant_id']]]
        pc = a['gwasassay__PC_race_id'] or a['wxsassay__PC_race_id']
        adm = a['gwasassay__ADM_race_id'] or a['wxsassay__ADM_race_id']
        t = a['assay_type']
        project = a['project__full_name']
        barcode = a['sample__barcode']
        p['assays'].append({
            'id': a['id'], 'sample_id': a['sample_id'], 'type': t, 'qc': a['qc_pass'],
            'platform': PLATFORM_LABEL.get(a['protassay__platform'], '') if t == 'PROT' else '',
            'project': project, 'public': a['project__is_public_data'],
            'barcode': barcode or '', 'tissue': tissue_label.get(a['sample__tissue_id'], ''),
            'genome': a['gwasassay__reference_genome'] or a['wxsassay__reference_genome'] or '',
            'env': a['gwasassay__env'] or a['wxsassay__env'] or '',
            # same FULLSMID as Assay.full_sample_id: name^barcode^project (name = the sample's own ID)
            'full_id': '%s^%s^%s' % (name[a['sample__participant_id']], barcode or UNKNOWN_BARCODE, project),
        })
        p['types'].add(t)
        p['counts'][t] += 1
        if pc:
            p['pc_ids'].add(pc)
        if adm:
            p['adm_ids'].add(adm)

    for p in people.values():
        p['pc'] = '/'.join(sorted({anc_root.get(i, '?') for i in p['pc_ids']}))
        p['adm'] = '/'.join(sorted({anc_root.get(i, '?') for i in p['adm_ids']}))

    anc_allowed = subtree_ids(anc_children, f.anc) if f.anc else None
    everyone = sorted(people.values(), key=lambda p: p['name'])

    r = Result()
    r.total_people, r.assay_total, r.hidden_qc = len(everyone), assay_total, hidden_qc
    no_layer = type(f)(**{**f.__dict__, 'has': []})
    r.base_people = apply_person_filters(everyone, no_layer, anc_allowed)
    r.people = apply_person_filters(everyone, f, anc_allowed)
    r.pairs = []
    if f.mode == 'pairs':
        r.pairs = make_pairs(r.people, f)
        seen = {p['id'] for p, _, _ in r.pairs}
        r.people = [p for p in r.people if p['id'] in seen]
    r.coverage = coverage(r.base_people)
    r.cohorts = sorted({c for p in everyone for c in p['cohorts']})
    return r
