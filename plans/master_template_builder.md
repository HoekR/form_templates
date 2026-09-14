# Stepped Plan: Master Template Consolidation & Alignment Pipeline

## Context & Doel
Het bouwen van een canoniek sjabloon (`form_d1.json`) op basis van mediaan-projectie naar Master Space (Fase 1), en de voorbereiding van de productie-alignment en uitsnijd-pijplijn voor onbekende scans (Fase 2).

## Regels voor de AI
1. Voer MINDER dan 1 stap tegelijk uit.
2. Wacht na ELKE stap op expliciete goedkeuring ("GO").
3. Neem geen zelfstandige besluiten over geometrie-drempels of label-keuzes; toon het `Intermediate Result` in de chat en vraag om keuzes.
4. Werk na het afronden van een subtaak de projectstatus en metrieken bij via `python scripts/svz.py`.

---

### Step 1: BBox Projectie & Mediaan-Consolidatie naar Master Space
* **Actie:** Schrijf `tasks/01_template_builder/scripts/01_build_canonical_master.py`.
* **Logica:**
  1. Laad `templates/master_ref_d1.png` en de gescorede merge-proposals CSV (`printed_prompt_review_with_scored_merge_proposals.csv`).
  2. Bereken per scan de ORB-homografiematrix $H$ ten opzichte van `master_ref_d1.png`.
  3. Transformeer alle bounding boxes van de 29 merge-groepen naar Master Space via `cv2.perspectiveTransform()`.
  4. Bereken per `merge_group` de **mediaan** $X, Y, W, H$.
  5. Sla het canonieke resultaat op in `templates/form_d1.json` met snake_case veldnamen.
* **Intermediate Result:** Een geformatteerde tabel met de geconsolideerde mediaan-coördinaten en finale `derived_label` waarden per veld.
* **Beslispunt:** Zijn alle 29 velden strak gecentreerd op het Master-stramien?

**Step 1 status (2026-09-14): uitgevoerd; canonieke kandidaat gegenereerd, review blijft nodig.**

- Uitgevoerd met `data/ground_truth/images/a2478-abeling-j-a-1423039_p0006_D1_page1.png` als primaire D1-1-masterreferentie; de eerder toegevoegde `data/templates/master_ref_d1.png` bleek voor meerdere bronnen geometrisch instabiel.
- Alleen `form_page == "D1-1"` en bronbestanden met `_D1_page1.png` worden verwerkt.
- Bronafbeelding en bbox worden eerst samen naar de masterafmetingen geschaald; de huidige bronnen zijn al `1240x1755`, dus hun schaalfactor is `1.0`.
- ORB gebruikt CLAHE-preprocessing; SIFT is fallback wanneer ORB onvoldoende inliers heeft. Ongeldige geprojecteerde boxes worden niet opgenomen.
- Gerichte tests: `2 passed`; de definitieve run bevat 29 merge-groepen en 89 geldige bronrecords.
- Gegenereerd: `data/templates/form_d1.json`, overlay `output/review_reports/form_d1_step1_overlay.png` en rapport `output/review_reports/step1_canonical_master_report.md`.
- De output is compleet, maar de spreiding is niet uniform: maximaal `174.82 px` in X en `268.49 px` in Y, vooral bij `MERGE_259`, `MERGE_276`, `MERGE_141`, `MERGE_117`, `MERGE_181` en `MERGE_156`.
- `data/templates/form_d1.json` is daarom een canonieke kandidaat voor review, niet automatisch vrijgegeven voor Step 2.
- Een afzonderlijke inspectie van `a2478-hooyer-p-1219190_p0014_D1_page1.png` is uitgevoerd zonder het canonieke JSON te wijzigen. ORB vond `467` goede matches en `48` inliers; alle 29 velden zijn op de aligned scan getekend. De homografie is functioneel bruikbaar voor visuele inspectie, maar faalt de strikte geometry-check (`geometry_valid: false`) doordat de geprojecteerde bronhoeken buiten de mastermarge vallen.
- Gegenereerd voor deze inspectie: `output/review_reports/hooyer_d1_projected_aligned.png`, `output/review_reports/hooyer_d1_projected_overlay.png` en `output/review_reports/hooyer_d1_projected_metrics.json`.
- Reviewbeslissing: de duidelijke linkermargevelden zijn handmatig uitgelijnd op `x=52`, gebaseerd op de beste referenties groep 11 (`x=49`), groep 115 (`x=54`) en veld 17 / groep 273 (`x=52`). Dit betreft 14 groepen; ingesprongen subvelden zijn bewust behouden. De Hooyer-overlay is daarna opnieuw gegenereerd.
- Hooyer is opnieuw geregistreerd met een tweestapsprocedure: ORB-feature-homografie (`467` goede matches, `48` inliers), gevolgd door canvas-realign waarbij de vier getransformeerde scanhoeken naar exact `1240x1755` zijn gebracht. De eindcontrole is `geometry_valid: true`. Nieuwe artifacts: `output/review_reports/hooyer_d1_realigned.png`, `output/review_reports/hooyer_d1_realigned_overlay.png` en `output/review_reports/hooyer_d1_realigned_metrics.json`.
- De realigned overlay toont nog boxes onder het zichtbare masterformulier voor de bestaande groepen `254`, `273`, `281` en `276`. Dit is geen resterende Hooyer-vervorming: de gekozen masterafbeelding eindigt visueel bij formulier 18, terwijl `form_d1.json` ook latere velden bevat. Deze template-coordinaten blijven daarom een apart reviewpunt.
- Reviewupdate: `MERGE_259` en `MERGE_276` zijn uit `form_d1.json` verwijderd. `MERGE_281` behoudt zijn afmetingen en is lager gezet naar `y=1618`; de linkermarge blijft `x=52`. `MERGE_254`, `MERGE_273` en `MERGE_226` zijn behouden.
- Correctie alignmentdiagnose: Hooyer heeft wel degelijk een modelnummer in het originele document (`27940-'51`, linksonder). Het nummer ontbrak niet in de scan; het was alleen nog niet als expliciet correspondentie-anker in de alignment gebruikt. De modelnummerpositie en de mastervariant worden daarom meegenomen in de volgende realign.
- Variantnaamgeving: de templates worden benoemd als `Model 56` en `Model 51`. Het volledige gedrukte Hooyer-nummer `27940-'51` blijft als bronmetadata bewaard, maar bepaalt niet de variantnaam.
- Volgende Step 1-uitbreiding: splits de template naar twee layoutvarianten: `form_d1_model_56.json` voor de huidige master en `form_d1_model_51.json` voor Hooyer en gelijkvormige formulieren. Behoud dezelfde veldnamen, maar leg per variant eigen `bbox_px`-coordinaten, masterreferentie, modelnummer-anker en review-overlay vast. Gebruik de modelnummerpositie eerst voor variantselectie en daarna als extra alignment-anker; pas daarna opnieuw `226`, `281` en de overige velden per variant beoordelen.
- Pagina 2 heeft geen eigen modelnummer. Variantselectie gebeurt daarom uitsluitend op `D1-1.model_number` en wordt vervolgens doorgegeven aan de gekoppelde `D1-2`-scan. `a2478-abeling-j-a-1423039_p0007_D1_page2.png` en `a2478-hooyer-p-1219190_p0015_D1_page2.png` blijven afzonderlijk te reviewen; Model 51 page2 mag niet automatisch van Model 56 worden overgenomen.

**Benodigde beslissing:** beoordeel de overlay en de genoemde high-spread merge-groepen. Na acceptatie kan Step 2 worden gestart; tot die tijd blijft Step 2 gepauzeerd.

---

### Step 2: Alignment & Crop Pipeline Test op Nieuwe Scans
* **Actie:** Schrijf `tasks/04_production_pipeline/scripts/01_crop_aligned_answers.py`.
* **Logica:**
  1. Lees een onbekende testscan in.
  2. Lijn de scan uit op `master_ref_d1.png` via OpenCV ORB feature matching en `cv2.warpPerspective()`.
  3. Lees de canonieke coördinaten uit `templates/form_d1.json`.
  4. Snijd de invulvakken uit de **gealigneerde** scan en sla ze op onder `data/interim/htr_crops/`.
* **Intermediate Result:** Toon 3 voorbeeld-uitsnedes van gedrukte en handgeschreven vakjes.
* **SvZ Update:** Run `python scripts/svz.py update S4 inprogress`.