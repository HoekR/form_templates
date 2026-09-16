# Current Project State (SvZ)

Last updated: 2026-09-16 13:01

```mermaid
flowchart TD
    classDef done fill:#2e7d32,stroke:#1b5e20,color:#fff,stroke-width:2px;
    classDef inprogress fill:#f57c00,stroke:#e65100,color:#fff,stroke-width:2px;
    classDef todo fill:#424242,stroke:#212121,color:#ddd,stroke-width:1px,stroke-dasharray: 5 5;
    classDef blocked fill:#c62828,stroke:#b71c1c,color:#fff,stroke-width:2px;

    S1["S1: Data ingestion and selection"]:::done
    S2["S2: Alignment and subtraction prototype"]:::done
    S3["S3: Master template generation"]:::inprogress
    S4["S4: Production pipeline and HTR extraction"]:::todo
    S5["S5: Field-name OCR and consensus geometry"]:::inprogress
    POC1["POC1: Local production-pipeline PoC (Tesseract/TrOCR/Kraken, dynamic table extraction)"]:::inprogress
    POC2["POC2: Tesseract-bootstrap for Model 51/D1-2 field geometry"]:::inprogress
    S1 --> S2
    S2 --> S3
    S3 --> S4
    S4 --> S5
    S5 --> POC1
    POC1 --> POC2
```

## Overall Progress

- [x] S1: Data ingestion and selection — Ground-truth selection and manifest-backed inputs exist.
- [x] S2: Alignment and subtraction prototype — Alignment metrics and normalized scan outputs exist.
- [/] S3: Master template generation — 29-group Model 56 candidate exists; Model 51 and D1-2 variants remain under review.
- [ ] S4: Production pipeline and HTR extraction — Blocked until Step 3 variant review is accepted; crop-export integration remains.
- [/] S5: Field-name OCR and consensus geometry — 27 retained D1-1 fields; variant-aware geometry is provisional.
- [/] POC1: Local production-pipeline PoC (Tesseract/TrOCR/Kraken, dynamic table extraction) — Four-way ink benchmark completed on the same 106 crops: raw vs grayscale vs CLAHE-only vs CLAHE+Otsu. Grayscale improved diagnostic non-empty output Tesseract 98/106 -> 99/106 and Kraken 57/106 -> 60/106; TrOCR remained 106/106. CLAHE-only: Tesseract 55/106, Kraken 38/106. CLAHE+Otsu: Tesseract 56/106, Kraken 48/106. Raw remains control; grayscale is optional candidate; neither CLAHE mode is shared production preprocessing. Report: docs/poc1_ink_enhancement_report.md. Artifacts have provenance sidecars.
- [/] POC2: Tesseract-bootstrap for Model 51/D1-2 field geometry — Step 4 done, all 4 planned steps of the original PoC now complete. Key finding predates this session but was newly surfaced: the existing data/templates/form_d1_model_51.json baseline (27/28 fields, 23 source scans) has 8 scans (7 dossiers: de-groot, de-kroon, docen x2, gosen, hanen, heemskerk, huis) with confirmed Model 56 footer text used as Model 51 voting sources -- relevant to the real gated Step 3 review in master_template_builder.md, not just POC2. Overlay comparison (output/review_reports/poc2_tesseract_vs_baseline_overlay.png) shows most Tesseract-consensus boxes ARE correctly positioned on their question line; the very high raw distance/zero-IoU numbers are mostly explained by a granularity difference (baseline boxes are 3.9x larger in median area, spanning full bilingual multi-line regions vs POC2's tight single-line crop), not wrong positions. The 2 true outliers (MERGE_28 1599px, MERGE_273 1391px) are exactly the 2 fields Step 3 already flagged low-confidence. Nothing written to the production template. Full writeup in plans/tesseract_field_bootstrap.md.

## Active Focus

Build and review Model 56 / Model 51 template variants before Step 2.

## Key Intermediate Results & Metrics

- **step5 — Retained D1-1 fields:** 27
- **step5 — Fields with answer bbox:** 25/29 (post-Phase-A filtering; was 24/29 pre-filter)
- **step5 — Explicit answer candidates:** 399 retained (of original 559, after Phase A size/collapse filtering)
- **template — Merge-groups projected into Model 56 master space:** 29
- **template — Retained D1-1 fields in reviewed Step 5 source:** 27
- **template — Template variants:** Model 56 candidate; Model 51 provisional
- **template — D1-2 status:** pending independent review for both variants
- **template — Model 51 D1-1 review baseline:** alignment_valid; 27/28 fields have voted geometry from 23 scans, but 8 of those scans (7 dossiers) are confirmed Model 56 by footer text -- see blockers
- **template — Model 51 candidate scans found:** 3 (de-niet-w, hooyer, jansen); was 1 before POC2 Step 1 OCR tally

## Blockers / Open Questions

- [ ] Four reviewed fields have missing explicit answer evidence (date_of_birth, occupation, nationality, relatives_in_australia; per output/answer_region_consensus.jsonl after the Phase A clustering fix).
- [ ] data/templates/form_d1_model_51.json's existing 27/28-field voted geometry draws from 23 source scans, of which at least 8 (7 dossiers: de-groot, de-kroon, docen x2, gosen, hanen, heemskerk, huis) are confirmed Model 56 by footer text (output/form_variant_classification.jsonl), not Model 51 -- predates this session, surfaced during POC2 Step 4 (plans/tesseract_field_bootstrap.md), needs triage before the Model 51 D1-1 template is accepted.
- [ ] Model 51 needs footer/model-number anchored alignment and variant-specific D1-1 boxes.
- [ ] D1-2 needs independent geometry review; variant is inherited from D1-1 model number.
- [ ] Step 2 remains paused until the Model 56/Model 51 and D1-2 review is accepted.

## Next Actions

- Review and refine the 29-group Model 56 candidate and 27 retained printed-question geometries per model variant.
- Build Model 51-specific D1-1 and D1-2 overlays from model-number-selected sources.
- Review the four fields marked missing_answer_evidence.
- Integrate answer_bbox into the canonical template and HTR crop export.

<!-- Manual notes below this line are preserved by scripts/svz.py render. -->
## Notes
