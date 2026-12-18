"""Pure-Python finder logic (no Django imports, so it can be unit-tested anywhere).

A "person" is a dict built by finder.data from the database:
    id, name, aka[], names_lc{}, cohorts{}, cohort, status, sex, apoe, amyloid, education,
    age_at_last, age_onset, assays[], types{}, counts{}, pc_ids{}, adm_ids{}, pc, adm
An "assay" is a dict: id, sample_id, type, platform, project, public, qc, full_id, barcode,
    tissue, genome, env.
"""
import re
from collections import Counter
from urllib.parse import urlencode

TYPE_ORDER = ('ARRAY', 'WGS', 'WES', 'PROT')          # display order everywhere
GENETIC_TYPES = ('ARRAY', 'WGS', 'WES')
TYPE_LABEL = {'ARRAY': 'Genotyping array', 'WGS': 'Whole genome', 'WES': 'Whole exome',
              'PROT': 'Proteomics'}
TYPE_SHORT = {'ARRAY': 'Array', 'WGS': 'WGS', 'WES': 'WES', 'PROT': 'Proteomics'}
GENETIC_PREFERENCE = ('WGS', 'WES', 'ARRAY')          # "best" genetic assay for a QTL pair
NO_STATUS = '~none'


def _pick(values, allowed, default):
    return values if values in allowed else default


class Filters:
    """Everything the user can set on the finder screen. Round-trips through a query string."""
    MULTI = ('cohort', 'status', 'sex', 'apoe4', 'has', 'platform')
    INTS = ('anc', 'tissue', 'project')

    def __init__(self, **kw):
        self.cohort, self.status, self.sex, self.apoe4, self.has, self.platform = ([] for _ in range(6))
        self.anc, self.tissue, self.project = [], [], []
        self.ids = []
        self.source = 'all'          # all | own | public
        self.qc = 'pass'             # pass | all
        self.merge = 'yes'           # yes | no   (merge aliases into one person)
        self.mode = 'people'         # people | pairs
        self.genetic = list(GENETIC_TYPES)   # pairs mode: which genetic assays count
        self.strict = 'person'       # pairs mode: person | sample
        self.best = 'one'            # pairs mode: one | all
        for k, v in kw.items():
            setattr(self, k, v)

    @classmethod
    def from_query(cls, qd):
        many = lambda k: [v for v in qd.getlist(k) if v]
        f = cls()
        f.cohort, f.status, f.platform = many('cohort'), many('status'), many('platform')
        f.sex = [v for v in many('sex') if v in ('F', 'M', 'U')]
        f.apoe4 = [v for v in many('apoe4') if v in ('carrier', 'non', 'unknown')]
        f.has = [v for v in many('has') if v in TYPE_ORDER]
        for k in cls.INTS:
            setattr(f, k, [int(v) for v in many(k) if v.isdigit()])
        f.ids = [t for t in re.split(r'[\s,;]+', qd.get('ids', '')) if t]
        f.source = _pick(qd.get('source'), ('all', 'own', 'public'), 'all')
        f.qc = _pick(qd.get('qc'), ('pass', 'all'), 'pass')
        f.merge = _pick(qd.get('merge'), ('yes', 'no'), 'yes')
        f.mode = _pick(qd.get('mode'), ('people', 'pairs'), 'people')
        f.strict = _pick(qd.get('strict'), ('person', 'sample'), 'person')
        f.best = _pick(qd.get('best'), ('one', 'all'), 'one')
        gen = [v for v in many('genetic') if v in GENETIC_TYPES]
        f.genetic = gen or list(GENETIC_TYPES)
        return f

    def as_dict(self):
        "Every setting, defaults included (this is what goes in the export recipe)."
        keys = list(self.MULTI) + list(self.INTS) + ['ids', 'source', 'qc', 'merge', 'mode',
                                                     'genetic', 'strict', 'best']
        return {k: getattr(self, k) for k in keys}

    def urlencode(self, **override):
        "Query string holding only non-default settings; `override` replaces fields."
        d = self.as_dict()
        d.update(override)
        pairs = []
        for k, v in d.items():
            if k == 'ids':
                if v:
                    pairs.append(('ids', ' '.join(v) if isinstance(v, list) else v))
            elif isinstance(v, list):
                if k == 'genetic' and set(v) == set(GENETIC_TYPES):
                    continue
                pairs += [(k, x) for x in v]
            else:
                default = {'source': 'all', 'qc': 'pass', 'merge': 'yes', 'mode': 'people',
                           'strict': 'person', 'best': 'one'}[k]
                if v != default:
                    pairs.append((k, v))
        return urlencode(pairs)

    def active_count(self):
        n = sum(1 for k in self.MULTI + self.INTS if getattr(self, k))
        return n + bool(self.ids) + (self.source != 'all')


def subtree_ids(children, roots):
    "ids of `roots` and everything beneath them. children: {parent_id: [child_id, ...]}"
    out, frontier = set(roots), list(roots)
    while frontier:
        nxt = [c for p in frontier for c in children.get(p, ())]
        frontier = [c for c in nxt if c not in out]
        out.update(frontier)
    return out


def apoe4_class(apoe):
    if not apoe:
        return 'unknown'
    return 'carrier' if '4' in apoe else 'non'


def apply_person_filters(people, f, anc_allowed=None):
    "Person-level filters. `anc_allowed` is the set of Ancestry ids selected (with descendants)."
    ids = {x.lower() for x in f.ids}
    cohorts, status, sex, apoe = set(f.cohort), set(f.status), set(f.sex), set(f.apoe4)
    out = []
    for p in people:
        if ids and not (ids & p['names_lc']):
            continue
        if cohorts and not (cohorts & p['cohorts']):
            continue
        if status and (p['status'] or NO_STATUS) not in status:
            continue
        if sex and (p['sex'] or 'U') not in sex:
            continue
        if apoe and apoe4_class(p['apoe']) not in apoe:
            continue
        if anc_allowed is not None and not (p['pc_ids'] & anc_allowed):
            continue
        if f.has and not all(t in p['types'] for t in f.has):
            continue
        out.append(p)
    return out


def coverage(people):
    "[(combo tuple, count)] biggest first. combo = which layers a person has."
    c = Counter(tuple(t for t in TYPE_ORDER if t in p['types']) for p in people)
    return sorted(c.items(), key=lambda kv: (-kv[1], len(kv[0])))


def best_genetic(candidates):
    "Prefer WGS > WES > array, then QC-passed, then most recently added."
    return min(candidates, key=lambda a: (GENETIC_PREFERENCE.index(a['type']),
                                          not a['qc'], -a['id']))


def make_pairs(people, f):
    """QTL pairs: (person, genetic assay, molecular assay).

    strict='person': any genetic assay of the same (merged) person.
    strict='sample': genetic and molecular assay must come from the same physical sample.
    best='one': keep one genetic assay per molecular assay (the best one); 'all': every combination.
    """
    pairs = []
    for p in people:
        gens = [a for a in p['assays'] if a['type'] in f.genetic]
        mols = [a for a in p['assays'] if a['type'] not in GENETIC_TYPES]
        for m in mols:
            cands = [g for g in gens if f.strict == 'person' or g['sample_id'] == m['sample_id']]
            if not cands:
                continue
            for g in ([best_genetic(cands)] if f.best == 'one' else cands):
                pairs.append((p, g, m))
    return pairs
