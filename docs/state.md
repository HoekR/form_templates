# Current Project State (SvZ)

Last updated: 2026-09-16 15:48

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

Follow-up finding (2026-09-16, via scripts/retag_poc1_content_type.py): the 106-crop benchmark set is not a handwriting test at all -- direct visual review of all 3 source scans (boesten, de-graaf-a, de-graaf-a-j-m) confirms their dependants tables are typewritten, not handwritten, so testing microsoft/trocr-base-handwritten against them is a model/task mismatch. Retagging by content type (inset dark-pixel fraction, isolates real text from the ruled table border which was contaminating ink_fraction) found only 46/106 crops have real content; the other 60/106 are blank/unfilled table cells. On those 60 blank crops, TrOCR hallucinates plausible-looking words 60/60 of the time (never returns empty) -- e.g. 'a member of the National Commission' on a literally blank crop. Tesseract is also non-empty on 59/60 blanks but mostly with short junk characters ('|', '1') rather than fabricated words, so its errors are more visually distinguishable as noise. This likely explains much of the reported cross-engine disagreement (42-51/106 'no agreement' in docs/poc1_ocr_consensus_report.md): engines mostly agree on real content but each hallucinates differently on the majority-blank cells. Recommend any future CER/WER ground-truth work on this benchmark restrict to the 46 real-content crops (output/poc1_content_type_tags.jsonl, content_type=='typed'), and treat blank-cell false-positive rate as its own separate metric. Not yet acted on further this session -- POC2's ground-truth CER/WER script was paused to do this retagging first.

CER/WER baseline built (2026-09-16, scripts/measure_poc1_cer_wer.py): ground truth is a single-pass visual transcription by Claude of the 46 content_type=='typed' crops, NOT independently human-reviewed -- directional baseline only. Recognition accuracy on 32/46 crops with real legible text: TrOCR mean CER 0.492 (0.419 case-insensitive), mean WER 0.849; Kraken mean CER 0.350, mean WER 0.469; Tesseract mean CER 0.445 (0.441 ci), mean WER 0.578 -- Kraken clearly outperforms both TrOCR and Tesseract here, consistent with the model/task mismatch (trocr-base-handwritten on typed content). False-positive rate on the 14/46 blank/illegible crops: TrOCR non-empty on 14/14, Tesseract on 13/14, Kraken on 8/14 -- Kraken is the only engine that mostly recognizes blanks correctly. Net: Kraken (medium PP-OCRv6) is the better default over trocr-base-handwritten on this typewritten sample; handwritten content is unmeasured so this does not settle the choice there. Tried microsoft/trocr-base-printed as a same-pipeline checkpoint swap (2026-09-16, scripts/bbox_crops_trocr.py --model, zero code changes): did not fix the core problem -- mean CER 0.811 (worse than base-handwritten 0.492, mostly a formatting artifact since trocr-base-printed emits all-uppercase; case-insensitive CER 0.397 is slightly better), mean WER 0.859 (about the same). False-positive rate on blank cells unchanged at 14/14 -- identical to base-handwritten, so the hallucination behavior looks like a property of TrOCR autoregressive decoding in general, not the checkpoint. No further TrOCR swaps planned; Kraken remains the recommended default for typed content. Loghi considered and ruled out (no macOS support). Also surfaced a crop-segmentation bug: 2/46 crops span 5-6 table rows instead of one cell, both engines produce near-garbage output on those. Output: output/poc1_cer_wer_baseline.jsonl. Full writeup: docs/FORM_PROCESSING_PIPELINE_PLAN.md 'Content-type retag and CER/WER ground-truth baseline' section. Not yet done: no genuinely handwritten crop has been through this same measurement -- whether handwriting recognition is as troubled as the raw cross-engine numbers suggested remains unmeasured. Ground truth needs independent human review before it can gate a model choice.

Also investigated (parked, not actioned): source-image resolution varies a lot per dossier in the original NAMA_digitised PDFs (Boesten ~301dpi, De Niet-W ~347dpi vs Hooyer ~135dpi, Arnts ~171dpi), but the current ground-truth PNGs (source_pdf_pages_png) are a uniform 1240x1755 harvest from Jan 2025 -- confirmed same source, not a separate higher-quality option. Re-harvesting at native resolution would require rescaling every reviewed bbox_px in data/templates/*.json, so it's deliberately not scoped further until the CER/WER baseline (once it covers handwriting) shows errors that plausibly trace back to resolution rather than model/task mismatch or crop-segmentation bugs. Details in the same plan doc section.

Handwriting-side candidate survey (2026-09-16, parked): searched HuggingFace for local handwriting-capable model candidates. Archive-specific TrOCR fine-tunes exist (Kansallisarkisto multicentury-htr-model, Riksarkivet Swedish historical) as zero-code-change --model swaps, but user does not trust the small-archive regional fine-tunes and ruled them out without evaluation. Chosen next candidate: reducto/RolmOCR (Qwen2.5-VL-7B OCR fine-tune, Apache 2.0, GGUF quantized builds available for local Apple Silicon use) -- needs a new integration (vLLM/GGUF runner), not a flag swap, and is a much heavier footprint than Kraken/TrOCR. Not yet integrated or tested; parked pending explicit go-ahead. Full writeup in docs/FORM_PROCESSING_PIPELINE_PLAN.md.

RolmOCR integration scoped (2026-09-16, planning only, nothing run): two real blockers found. (1) Runtime -- vLLM (the model card default) is CUDA-oriented, not viable on Apple Silicon; mlx-vlm is the realistic local runtime but has no pre-converted RolmOCR build, so mlx_vlm.convert would be needed first; GGUF+llama.cpp is a fallback but Qwen2.5-VL multimodal support in llama.cpp is unverified. (2) Pipeline shape -- RolmOCR is a full-page/document OCR model (prompt-driven, page-level training), not a per-crop recognizer like the current harness; feeding it the existing tiny table-cell crops is out of distribution. Realistic integration point is full-page input with free-text output parsed back to fields, not a drop-in swap. 4-step bounded plan recorded in docs/FORM_PROCESSING_PIPELINE_PLAN.md, not started.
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
- **poc1 — TrOCR(handwritten)/TrOCR(printed)/Kraken/Tesseract mean CER on 32 real-content crops (single-pass, unreviewed ground truth):** TrOCR-hw 0.492 (0.419 ci) / TrOCR-printed 0.811 (0.397 ci) / Kraken 0.350 / Tesseract 0.445 (0.441 ci)
- **poc1 — Non-empty output rate on 14 blank/illegible crops:** TrOCR-hw 14/14 / TrOCR-printed 14/14 / Kraken 8/14 / Tesseract 13/14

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
