# Where this is going

## The point, in one paragraph

Today, finding "everyone with a genome *and* plasma proteomics, European ancestry, AD or control" means
opening several spreadsheets and matching IDs by hand. The platform answers it in a few clicks and downloads
the list as a CSV the analysis pipelines can read. Three things make that trustworthy: one place where every
sample and assay is recorded, one definition of "same person" across studies, and a record of which filters
produced which file.

`docs/mockup/sample-finder.html` is a clickable preview of the main screen (open it in a browser; made-up data).

## Layers of the system

| Layer | What it is | Status |
|---|---|---|
| Data model | `sarlacc` (core) + `bantha` (array) + `ronto` (WGS/WES) + `tauntaun` (proteomics) | built |
| Loaders | management commands that read spreadsheets, all with `--dry-run`, safe to repeat | array matrix + statuses built |
| Admin | Django admin: browse, fix, bulk QC, freezes, History of every change | built |
| **Finder** | a read-only web app for filtering and exporting (the mockup) | next |
| Exports | CSV plus a small "recipe" file saying how it was made | with the finder |

## The finder (build order)

1. **Find**: filters on the left (study, diagnosis group, ancestry, sex, APOE, tissue, platform), "must have"
   layer buttons, and the overlap chart that shows how many people have each combination of data.
2. **Select**: tick people, or "select all matching".
3. **Export**: one row per person or per assay; duplicates (same person in two studies) merged on request.
   Every export is logged (who, when, filters, row count) and writes a sidecar `.json` so a result can be
   re-created months later.

Under the hood this is ordinary Django views over the existing models: `Participant.canonical` handles
duplicates, `Assay` already spans layers, and `Tissue`/`Ancestry` hierarchies already support "Brain and
everything below it".

## QTL: the case that justifies the whole thing

A QTL needs a **genotype and a molecular measurement for the same person, ideally the same tissue**. The finder
needs a second mode, "pairs", with one row per (genetic assay, molecular assay) for a canonical participant, with
a choice of how strict to be: same person, or same sample. Plan the molecular layers (RNA-seq, methylation, more
proteomics) as new apps the same way `tauntaun` was added; the finder then picks them up with no change to
its logic.

## People and permissions

| Who | Can | How |
|---|---|---|
| You | everything | superuser |
| Curators | add and edit data, run loaders from the admin later | Django group with add/change on data models |
| Analysts / teammates | find and export, never edit | group with view only, finder pages only |

## Reproducibility

- Phenotype records and assays keep History (who changed what, when).
- Freezes are named, dated sets of assays.
- Each export records the filters and the database state, so "which samples were in that analysis?" has an answer.

## Things deliberately left for later

- PCs (computed when the subset is created; may live with the freeze).
- Per-user saved searches and shareable links.
- Importing from a browser upload page (the loaders already contain the logic).
- Anything outside genetics and proteomics.

## What to show your teammate

Three questions he already asks, answered live:
1. "How many ADNI people have both WGS and plasma proteomics?" (two clicks, a number)
2. "Which of them are the same person as someone in another study?" (shown on the row)
3. "Give me that list for the pipeline." (one download)
