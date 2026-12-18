# researchplatform

Internal database for finding samples across omics layers to support GWAS and QTL analyses.
Pilot scope: genetic (array, WGS/WES) and proteomic data. Django 5.2 + Postgres 17.

| App | Purpose |
|---|---|
| `sarlacc` | Core: participants, phenotypes, statuses, samples, tissue and ancestry hierarchies, projects, the shared `Assay` table, the base data freeze |
| `bantha` | Genotyping arrays |
| `ronto` | WGS / WES |
| `tauntaun` | Proteomics |
| `finder` | The web app for filtering people/assays across layers and exporting CSVs (incl. QTL pairs) |

## First-time setup (Docker)

```bash
cp .env.example .env          # then edit: set DJANGO_SECRET_KEY and POSTGRES_PASSWORD
docker compose build
docker compose up -d db
docker compose run --rm web python manage.py makemigrations
docker compose run --rm web python manage.py migrate
docker compose run --rm web python manage.py seed_vocab
docker compose run --rm web python manage.py createsuperuser
docker compose up -d
```

Open http://localhost:8215/ (the finder; log in with the superuser you just made).

## Running without Docker (to try it before the server is ready)

You need Python 3.12+ and a local Postgres 15+ with an empty database and user.

```bash
python -m venv .venv && source .venv/bin/activate
grep -v pygraphviz requirements.txt | pip install -r /dev/stdin   # pygraphviz is only for ER diagrams
cp .env.example .env     # set POSTGRES_HOST=localhost and your local DB name/user/password
cd ngi
python manage.py makemigrations
python manage.py migrate
python manage.py seed_vocab
python manage.py createsuperuser
python manage.py runserver 8215
```

(Settings read `.env` from the repo root automatically when it isn't running in Docker.)

## Everyday commands

```bash
# prefix with:  docker compose run --rm web   (when using Docker)
python manage.py shell_plus
python manage.py check
python manage.py graph_models -a -o models.png      # ER diagram
python manage.py collectstatic --noinput            # only with DEBUG=False
```

## How the data fits together

- **Participant** is known only by its `unique_pheno_id` (`COHORT_IDNUM`, e.g. `DIAN_ABC123`), which is
  unique. If two participant records are the same person, point one's **alias** at the other;
  `participant.canonical` follows the chain.
- **Phenotype** is a record exactly as received: `cohort` + `id_name` plus the clinical fields. sex, amyloid, APOE and the
  CDR fields are optional (leave blank when unknown). Its `participant` link starts empty. Select records
  in the admin and run **"Match selected (unmatched) records to participants by ID"**; it only fills empty
  links, so it never undoes a deliberate fix. To handle a swap, edit the phenotype's participant directly
  (every change is kept under **History**).
- **Statuses.** A phenotype's `final_cc_status` points at a row in **Full statuses**, and each full status
  points at a **Simple status**. The simple status shown for a phenotype is looked up through that mapping,
  so changing a mapping updates every phenotype immediately.
  - Day to day: open *Full statuses* in the admin. The Simple status column is editable right in the list,
    with a "Not mapped yet" filter. Changes are recorded in History.
  - Bulk update from your spreadsheet (CSV or Excel), safe to re-run any time:
    ```bash
    python manage.py import_status_map statuses.xlsx --status-col "<status column header>" \
        --simple-col "<simple status column header>" --dry-run     # preview; drop --dry-run to save
    ```
    New statuses are added, changed mappings are updated, and a blank simple status never erases an
    existing mapping.
- **Sample** belongs to a participant, has a **Tissue** and an optional barcode (up to 30 characters). A
  barcode must be unique when present; unknown barcodes are stored as empty, and IDs built from them use
  a placeholder like `UNK57`.
- **Tissue and Ancestry are hierarchies.** Tissue: Brain > (regions you add), Blood > Whole blood / Plasma,
  CSF, iPSC, Unknown. Ancestry: the 1000 Genomes super-populations (AFR, AMR, EAS, EUR, SAS) with their 26
  populations beneath (e.g. EUR > CEU). In the admin, the tissue and ancestry filters include everything
  beneath the row you pick (choose *Brain* and you get every brain region), and typing "Brain" in the
  search box finds samples from any region under Brain. In code:
  ```python
  brain = Tissue.objects.get(name='Brain', parent=None)
  Sample.objects.filter(tissue__in=brain.self_and_descendants())
  ```
  Add brain regions under Tissues (set Parent to Brain). Ancestry works the same way via `Ancestry`.
- **Assay** is one assay on one sample, in any layer; array, WGS/WES and proteomics each extend it.
  `qc_pass` is a yes/no (new assays start as not passed). The Assays page shows every layer together
  with bulk pass/fail and CSV export.
  - Array and WGS/WES assays also carry `reference_genome`, `PC_race` (ancestry called from PCs),
    `ADM_race` (ancestry called from ADMIXTURE), and an optional `env` path to the run's env file.
    Arrays additionally have `grouped_array` and `array_barcode`.
- **Project** is a batch/run, with a `short_name` and an `is_public_data` flag (tick it for outside data such
  as PPMI). Its `full_name` is stored (e.g. `201807_SC_WGS_PPMI`) and `Assay.full_sample_id` is
  `NAME^BARCODE^PROJECT`.
- **Datafreeze** is a named collection of assays, one kind per layer: **GWASDatafreeze**, **WXSDatafreeze**,
  **PROTDatafreeze**. Each holds only assays of its own layer. Fields: name, freeze date, description, a
  **complete** flag, and **last_modified** (also updated when assays are added or removed). An assay can be
  in no freeze, one, or several. Add assays from the freeze's page (searchable picker); on each layer's
  Assays page you can filter by freeze or by "(in no freeze)". Select freezes and run **Export assays in
  selected data freezes to CSV**.

## Loading the GWAS ID matrix (first real data)

Order matters: each step needs the one before it. Every command has `--dry-run`; run it first. Paths are
inside the container, so put the files under `ngi/` (it is bind-mounted at `/code`).

```bash
# 1. statuses: your lookup sheet (new statuses added, mappings updated; blank rows reported)
python manage.py import_status_map simplestatus_lookup_20260107.xlsx --dry-run
# 2. projects: one per Dataset. Draft the sheet, open it, fill in blank dates, then load it
python manage.py make_project_sheet ID_matrix_hg38_202605.xlsx --out projects_gwas.csv
python manage.py import_gwas_projects projects_gwas.csv --dry-run
# 3. participants, samples, array assays, phenotype records and the data freeze
python manage.py import_gwas_matrix ID_matrix_hg38_202605.xlsx --freeze-name hg38_202605 \
    --backfill-statuses --dry-run
# 4. same-person links from the cross-reference columns
python manage.py import_aliases ID_matrix_hg38_202605.xlsx --prefer-cohorts ADNI,NIALOAD --dry-run
```

What to expect from this particular file (all reported in `import_gwas_matrix_issues.csv`):
- **Barcodes** lost leading zeros in the Barcode column; the loader takes them from the IID instead.
- **14 barcodes belong to two participants.** The loader stops and lists them. Fix the file, or add
  `--skip-conflicts` to leave those rows out.
- **178 statuses are not in the lookup.** `--backfill-statuses` adds them using the matrix's own Simple_Status
  (the lookup always wins where it has an entry). One of them (NPH) maps to two different simple statuses in the matrix, so it is
  left unmapped for you to decide in the admin (filter: *Not mapped yet*).
- **Unknown barcodes** (`unk`) become one data-only sample per person (physical sample unticked). Tissue is
  `Unknown` unless you pass `--tissue`.
- **Changed values.** Re-running never changes existing rows unless you add `--update`; without it you get a
  warning with the count and examples of what *would* change.
- **Aliases.** The cross-reference cells are merged into groups of the same person. Groups bigger than 4 are
  not merged and are listed for review (one cell, `NIALOAD_1`, otherwise links 33 unrelated people).
- Assays are not marked QC-passed unless you add `--mark-qc-pass`.

## Adding outside / public data (e.g. PPMI WGS)

Every assay hangs off a chain: **Participant -> Sample -> Assay** (plus a **Project**). For data we did not
generate, you will know almost nothing about the person or the specimen, so those rows are created as
minimal stubs:

| Row | What it holds for outside data |
|---|---|
| Participant | just the ID, `PPMI_012345` |
| Sample | no barcode, **physical sample** unticked, tissue *Unknown* (or whatever you pass) |
| Assay | links the sample and project; QC starts as not passed |
| Project | you create it once in the admin, with **public data** ticked |

1. In the admin, add a **WGS/WES project** (e.g. short name `PPMI`, start date July 2018, sequencing center left as `SC`, type WGS, public data
   ticked). Note the full name it generates.
2. Put the IDs in a file (`.txt` with one per line, or a `.csv` / `.xlsx` with an ID column).
3. Run (use `--dry-run` first to preview):
   ```bash
   python manage.py import_public_assays ppmi_ids.txt --cohort PPMI --strip-prefix PPMISI \
       --project <full name of the project> --assay-type WGS --dry-run
   ```
   `PPMISI012345` becomes participant `PPMI_012345`; a stub sample and the WGS assay are created for it.
   Re-running reuses what exists, so it is safe to repeat or to add more IDs later. If any ID can't be
   converted, nothing is saved and the first few problems are listed.
4. **Clinical data later:** when you load PPMI phenotype records (`cohort` = `PPMI`, `id_name` = `012345`), the
   admin action *Match selected (unmatched) records to participants by ID* attaches them to the participants
   created above. A participant does not need a phenotype record to exist.
5. **Check for gaps** with the admin filters: Participants -> "has a phenotype record" / "has a sample";
   Samples -> "has an assay" and "physical sample".

The same command works for array and proteomics projects (it picks the assay type from the project).
For your own data, add samples with real barcodes in the admin or a sample-sheet importer.

## Giving someone admin access

In the admin, create a user, tick **Staff status**, and grant model permissions
(add/change/view on the models they should edit).

## The finder (`/finder/`)

- **People & assays** tab: filter on the left, require layers with the *Must have* pills, read the coverage chart,
  download a per-person or per-assay CSV.
- **QTL pairs** tab: one row per (genetic assay, molecular assay). Match on the same person (aliases merged)
  or the same sample; keep the single best genetic assay per molecular sample (WGS > WES > array, QC-passed first)
  or every combination.
- Sample type and platform filters apply only to molecular assays, so they never hide a person's genetic data.
- Ancestry is the PC-called ancestry of a person's genetic assays; ticking EUR includes every population beneath it.
- Assays that have not passed QC are hidden by default (the page tells you how many); switch to *All assays* to see them.
- Every download is logged (**My exports**) with a recipe JSON and a link that re-opens the same filters.
- Tests: `python -m unittest finder.test_logic` (no database) and `python manage.py test finder` (needs Postgres).
- After pulling this in, run `python manage.py makemigrations finder && python manage.py migrate`.
- Permissions: users need `finder | export log | Can use the finder and download CSV exports` (superusers have it).
  Make a **Analyst** group with just that permission for read-only teammates; they never need Staff status.
- Look and feel: all colours and fonts are variables at the top of `finder/static/finder/theme.css`.
