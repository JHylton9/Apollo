# Phase 1 methodology

## Research question

How does standard PDF text/OCR chunking compare with Docling's layout-aware parsing when
retrieving exact legal, statistical, and registry evidence from the supplied JCF corpus?

## Controlled variables

- Identical five-file source corpus.
- Identical Chroma embedding function and cosine-distance configuration.
- Identical natural-language queries and top-k value.
- Identical source-hit, reciprocal-rank, and evidence-coverage calculations.
- No LLM generation during scoring.

## Independent variable

The document representation and chunking strategy:

- Baseline: page text or OCR, then 1,000-character recursive chunks with 200-character
  overlap.
- Structural: Docling layout/table conversion and hybrid hierarchical chunks with repeated
  table headers.

## Metrics

`source_hit_rate` is the fraction of questions where the expected source appears in the
top-k. `mean_reciprocal_rank` rewards placing that source early. `evidence_coverage` is the
fraction of question-specific evidence groups present across the retrieved chunks. The last
metric is deliberately stricter than checking only the document name.

## Required qualitative review

The generated report includes ranked evidence previews. Review those previews for:

1. Correct fine-description-amount-points-section alignment.
2. Correct division-year-measure alignment in the wide crime matrix.
3. Correct year-count alignment across the historical table's four pages.
4. Complete wanted-person names, alleged offences, and public reporting numbers.

The comparison must report failures honestly. A structural parser can preserve tables better
while a page OCR pipeline can flatten a wide table and lose column relationships. Phase 1
measures that trade-off.

## Comparative findings

Numbers below are from the saved run in `reports/phase1/benchmark.md` (top-k 5, same queries,
same embedding function). Source hit rate is 100% and mean reciprocal rank is 0.875 for both
pipelines. The difference is whether the retrieved text still binds a legal or statistical
fact to the right row and column.

| Pipeline | Chunks | Source hit rate | MRR | Evidence coverage |
|---|---:|---:|---:|---:|
| Baseline (page text or OCR, 1,000 characters, 200 overlap) | 44 | 100% | 0.875 | 76.7% |
| Docling (layout conversion, hybrid chunks, repeated table headers) | 63 | 100% | 0.875 | 87.5% |

| Case | What it asks | Baseline coverage | Docling coverage |
|---|---|---:|---:|
| fine-comparison | Section 76(4) school-zone fine versus Section 72(4) seatbelt | 100% | 100% |
| division-comparison | 2025/2026 murders, St. James versus Westmoreland | 100% | 50% |
| wanted-murder | Names wanted for murder, plus 119, 311, and 876-838-3589 | 40% | 100% |
| historic-counts | National murder totals for 1980, 2005, and 2024 | 66.7% | 100% |

### What the retrieved text actually looks like

**Fine schedule.** Both pipelines surface Section 76(4) at $20,000 and 6 points and Section
72(4) at $2,000 and 2 points, so coverage ties. The baseline chunk is still a flattened
grid: headers such as `FINE AMOUNTPOINTSMCA` are concatenated, and a 1,000-character window
can cut a row away from the header that gives each number its meaning. The Docling chunk
keeps labeled cells (`35, DESCRIPTION = ...`, `35, FINE = $20,000`, `35, POINTS = 6`,
`35, SECTION OF RTA/REGULATIONS = Section 76(4)`). For a 140-row schedule, that label is
what stops a fine amount being read as the neighbouring offence.

**Wanted-person posters.** The page is a multi-column card grid. Baseline text reads across
the row, so the top-k set names only part of the murder list (4 of 10 evidence groups).
Docling's reading order keeps each person with the offence printed on that card and covers
all 10 groups, including the three public numbers.

**Historical counts.** Docling keeps year and count in one pair (`1980, MURDER = 889.00`)
and ranks `JCF-Murder-Counts.pdf` first. The baseline retriever ranks a divisional stats
page above the historical table, so 2005 is missing from the top-k even though 1980 and
2024 appear. Overlap preserves some neighbouring years; it does not restore a column.

**Divisional crime matrix.** This is the failure, and it is reported as a failure. Docling
coverage is 50% against the baseline's 100%. The wide matrix has a header cell for every
crime, year, change, and percentage. Docling merged later headers and shifted values, so
the St. James murder pair is not recoverable as a clean group even though Westmoreland's
pair is. The baseline page text happens to keep `Westmoreland 33 23 -10 -30.3%` and the
St. James figures in reading order, but they are still an unlabeled stream of numbers.
Structural parsing is what makes a column check possible. Phase 2 therefore does not trust
the raw matrix: each figure is checked against the printed change and percentage, swapped
cells are repaired, and unverified cells are never stated.

### Why structural parsing is required for this corpus

A recursive character split is the right baseline and the wrong representation for these
documents. It sees a string. A fine schedule, a division-by-crime matrix, and a poster grid
are records. Once PDF extraction merges two columns into one line, no overlap can put the
fine back on the correct offence.

The Docling technical report states the same failure mode for ordinary PDF libraries:
merged text cells across tokens that are far apart on the page, including across table
columns. Docling avoids that by reading text with coordinates, detecting layout, recovering
table structure with TableFormer, and only then serializing a document. Hybrid chunking
repeats the table header on each chunk so a retrieved window still names its columns.
That is the mechanism behind the coverage gain on the fine schedule, the wanted posters,
and the historical year/count table.

The division-matrix miss shows the limit of that mechanism on a very wide table: structure
recognition can still attach a value to the wrong header. The remedy used in this project
is to keep the structured parse and reject cells that contradict the table's own arithmetic,
rather than to fall back to a flat character split.

### Sources

- Auer et al., "Docling Technical Report" (IBM Research). Layout analysis with DocLayNet,
  table structure with TableFormer, and the note that common PDF parsers merge cells across
  columns: <https://arxiv.org/abs/2408.09869>
- IBM Research write-up of the same toolkit (AAAI 2025):
  <https://research.ibm.com/publications/docling-an-efficient-open-source-toolkit-for-ai-driven-document-conversion>
- Docling project paper list, including the layout-model follow-up:
  <https://docling.ai/papers/> and <https://arxiv.org/abs/2509.11720>
- Docling documentation (conversion, hybrid chunking, `repeat_table_header`):
  <https://docling-project.github.io/docling/>
- Walkthrough of Docling for RAG, including tables and images:
  <https://www.youtube.com/watch?v=zSA7ylHP6AY>
- Walkthrough of Docling's PDF-to-Markdown path and TableFormer on table-heavy documents:
  <https://www.youtube.com/watch?v=YAgjtZKLVKo>
- LangChain `RecursiveCharacterTextSplitter`, the baseline splitter used with a
  200-character overlap: <https://python.langchain.com/docs/how_to/recursive_text_splitter/>
