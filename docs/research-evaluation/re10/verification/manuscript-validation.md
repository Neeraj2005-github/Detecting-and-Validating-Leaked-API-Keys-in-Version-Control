# RE-10 academic artifact validation

## Inputs and boundaries

RE-09 corrections were manually committed in `d618cf05f9b327f994b06da775b95481484a2075`. RE-08 and the RE-07 release were verified against their manifests. The 389 upstream inventory entries passed the preservation check. The evidence audit also rechecked the RE-07 246 normalized source entries, 22 runtime entries, the RE-08 seal/raw/code/publication entries, and the RE-09 run/code/publication entries. Counts overlap across inventories. [Machine-readable inventory](artifact-inventory.json) · [Experiment manifest](../supplementary-material/experiment-manifest.json)

The available project records support the team designation, project code and university name. No officially supplied capstone template, institutionally approved named roster, guide/signatures, or target conference was found. The capstone follows the requested structure with explicit institutional fields for manual completion. The conference paper uses the official distributed IEEEtran class in conference mode and a standard two-column layout. Its team byline is a draft designation, not a verified final author list. No artificial page cap or venue compliance claim was assigned.

## Build and visual inspection

| Deliverable | Verified build and inspection |
|---|---|
| IEEE conference paper | Compiled with pdfLaTeX and BibTeX (TeX Live 2026), using IEEEtran class and bibliography style. Citation and cross-reference passes resolved. The final PDF has six pages. Rendered pages were checked for two-column flow, equations, captions, wide and column figures, tabular boundaries and the numbered references. |
| Consolidated CP1/CP2 capstone | Compiled from editable LaTeX with a chapter-level contents page, populated lists of figures and tables, shared IEEE numeric references and institutional completion fields. Fonts, tables, page flow and captions were checked in the 23-page PDF. The final layout correction restored entries to both lists. |
| Academic presentation | Exported with the packaged Artifact Tool. Verified 15 slide XML parts, notes on 15 slides and editable shape geometry inside the canvas. Checked the exported renders for title and chart clipping. The PDF is a 2× render-based export, because the package's direct PDF export could not resolve a standard font on this host. The PowerPoint file retains editable text and diagram and chart shapes. |
| Research poster | Compiled from an editable A1 portrait LaTeX source. The single page was rendered and inspected for columns, figure labels, denominators, text and footer spacing. Vector graphics are embedded. |

The paper and capstone use PDF vector copies of selected frozen figures. The conference figures retain corresponding SVG, CSV and JSON, and other research tables are linked or retained as CSV. Captions state the relevant denominator and scope. The lifecycle effect plot uses percentage points and the paper distinguishes its three resampling contrasts. Local resource tables and plot labels separate the packed RE-07 fixture from RE-08 first/repeat timing.

## Claim and reference checks

The saved-data replay reproduced P1/B1/B2 historical matches, the 42/42 identity tie, the 63/70 control result, RF's 787/896 recall and role-specific error counts, and the −48.18-point primary lifecycle estimate and its exploratory interval. The saved predictions and 380 persisted journal records agree. Manuscript tables, slides, poster and viva distinguish initial cases from nested checkpoints where both are mentioned. No detectors or models were run for this publication-only phase. The team-facing claim and citation audits provide the wording and source checks. [Claims](claims-verification.md) · [Citations](citation-audit.md)

The deliverables are for review. Author approval, faculty sign-off, independent evaluation, production qualification and conference submission each remain outside technical compilation and packaging.
