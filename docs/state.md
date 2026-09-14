# Current Project State (SvZ)

Last updated: 2026-09-14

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
    S1 --> S2
    S2 --> S3
    S3 --> S4
    S4 --> S5
```

## Overall Progress

- [x] S1: Data ingestion and selection — Ground-truth selection and manifest-backed inputs exist.
- [x] S2: Alignment and subtraction prototype — Alignment metrics and normalized scan outputs exist.
- [/] S3: Master template generation — Model 56 candidate exists; Model 51 and page2 variants remain under review.
- [ ] S4: Production pipeline and HTR extraction — Crop-export integration remains.
- [/] S5: Field-name OCR and consensus geometry — 27 retained D1-1 fields; variant-aware geometry is provisional.

## Active Focus

Build and review Model 56 / Model 51 template variants before Step 2.

## Key Intermediate Results & Metrics

- **step5 — Retained D1-1 fields:** 27
- **template — Variants:** Model 56 candidate; Model 51 provisional
- **template — D1-2 status:** pending independent review for both variants
- **step5 — Fields with answer bbox:** 24/29 (source metric)
- **step5 — Explicit answer candidates:** 559

## Blockers / Open Questions

- [ ] uv run python -m data_io.check currently exits with code 1 and needs diagnosis.
- [ ] Five reviewed fields have missing explicit answer evidence.
- [ ] Model 51 needs footer/model-number anchored alignment and variant-specific D1-1 boxes.
- [ ] D1-2 needs independent geometry review; variant is inherited from D1-1 model number.

## Next Actions

- Review and refine the 27 retained printed-question geometries per model variant.
- Build Model 51-specific D1-1 and D1-2 overlays from model-number-selected sources.
- Review the five fields marked missing_answer_evidence.
- Integrate answer_bbox into the canonical template and HTR crop export.

<!-- Manual notes below this line are preserved by scripts/svz.py render. -->
## Notes
