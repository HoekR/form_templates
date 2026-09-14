# Stepped Plan: Step 5 Review Consolidation & S4 HTR Prep

## Context & Doel
Afronden van **Step 5 (Field-name consensus & answer geometry)** en de voorbereiding voor **S4 (Production pipeline & HTR extraction)**. 
We lossen eerst het `data_io.check` probleem op, verwerken de 29 D1-1 velden en de 5 missende answer candidates, consolideren het baseline `form_d1.json` sjabloon via Master Coordinate Space projectie (Methode 1), en bereiden de HTR-crop export voor op de gealigneerde scans (Methode 2).

## Regels voor de AI
1. Voer MINDER dan 1 stap tegelijk uit.
2. Wacht na ELKE stap op expliciete menselijke goedkeuring ("GO").
3. Neem geen zelfstandige besluiten over geometrie-drempels of label-keuzes; toon het `Intermediate Result` in de chat en vraag om keuzes.
4. Werk na het afronden van een subtaak de projectstatus en metrieken bij via `python scripts/svz.py`.

---

### Step 5.1: Diagnose & Herstel van `data_io.check`
* **Actie:** Run `uv run python -m data_io.check` en analyseer de foutmelding.
* **Logica:**
  1. Inspecteer de exit code 1 en identificeer welke paden of afgeleide datasets ontbreken in `data_manifest.toml`.
  2. Herstel eventuele ontbrekende paddefinities of symlinks in het manifest.
  3. Run de check opnieuw tot exit code 0 wordt teruggegeven.
* **Intermediate Result:** Terminal output van `data_io.check` met bevestiging dat alle mounts en afgeleide datasets `OK` zijn.
* **SvZ Update:** Run `python scripts/svz.py metric S5 data_io_check "OK"`.

---

### Step 5.2: Review & Herstel 5 'missing_answer_evidence' Velden
* **Actie:** Schrijf `docs/steps/STEP5-field-name-consensus/scripts/01_fix_missing_evidence.py`.
* **Logica:**
  1. Filter de 5 velden uit `printed_prompt_review_with_scored_merge_proposals.csv` die gemarkeerd staan als `missing_answer_evidence` (24/29 met answer bbox -> 5 te gaan).
  2. Haal de bounding boxes van deze 5 velden op uit de ruwe Label Studio kandidaat-annotaties of berekend op basis van de gemiddelde relatieve offset ten opzichte van de voorgedrukte vraag.
  3. Vul de `answer_bbox` handmatig of via geprojecteerde heuristics aan.
* **Intermediate Result:** Tabel van de 5 herstelde velden met hun voorgestelde `answer_bbox` coördinaten.
* **Beslispunt:** Zijn de voorgestelde antwoordboxen voor deze 5 velden accuraat genoeg?

---

### Step 5.3: Master BBox Projectie & Update Baseline `form_d1.json` (Methode 1)
* **Actie:** Schrijf `docs/steps/STEP5-field-name-consensus/scripts/02_build_canonical_template.py`.
* **Logica:**
  1. Laad de geselecteerde master referentie-afbeelding (`master_ref_d1.png`).
  2. Bereken voor de 55 Label Studio taken de ORB-homografiematrix $H$ ten opzichte van de master.
  3. Projecteer alle `question_bbox` en `answer_bbox` coördinaten van de 29 geconsolideerde merge-groepen naar de Master Space via `cv2.perspectiveTransform()`.
  4. Bereken per veld de **mediaan** $X, Y, W, H$ en consolideer de definitieve `derived_label`.
  5. Update en overschrijf het canonieke `templates/form_d1.json`.
* **Intermediate Result:** Samenvattende JSON structuur van de 29 canonieke velden met hun mediaan master-coördinaten en vlaggen.
* **SvZ Update:** 
  ```bash
  python scripts/svz.py metric S5 Reviewed_D1_Fields 29
  python scripts/svz.py metric S5 Fields_With_Answer_Bbox 29/29
  python scripts/svz.py update S5 done
  python scripts/svz.py update S3 done