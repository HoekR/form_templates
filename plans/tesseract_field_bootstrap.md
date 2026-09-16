# Stepped Plan: Tesseract-Bootstrap voor Model 51 / D1-2 Veldgeometrie (PoC)

## Status

Sideline PoC, getrackt als `POC2` in [state.json](../docs/state.json) (niet `S3`). Dit plan
levert **kandidaat**-geometrie aan voor de bestaande reviewgate in
[master_template_builder.md](master_template_builder.md) (Step 3 in [PLAN.md](../PLAN.md));
het vervangt Gate B/C niet en wordt niet automatisch geaccepteerd. Bevindingen kunnen wel
Step 3's openstaande punten versnellen: Model 51 D1-1-geometrie en de onafhankelijke D1-2
review voor beide varianten.

## Context & Doel

Model 56's 27-29 velden zijn al handmatig gereconcilieerd uit "dirty" OCR/transcriptie:
Step 5 verzamelde `1.424` ruwe transcripties van geprinte vraagteksten en stemde die terug
naar `664` consensus `printed_question_bbox`-records (zie [PLAN.md](../PLAN.md) Step 5).
Diezelfde stem-methode kan worden hergebruikt met Tesseract als goedkopere, automatiseerbare
bron van "dirty" transcripties, specifiek om Model 51 D1-1 en D1-2 (beide varianten) te
bootstrappen — de twee openstaande punten in Step 3 — in plaats van die met de hand opnieuw
te annoteren in Label Studio.

**Scope-afbakening:** dit betreft alleen `printed_question_bbox` (gedrukte, herhalende
tekst). Het raakt `answer_bbox` (handschrift) niet — dat blijft het domein van
[PLAN.md](../PLAN.md) Phase A–D en `scripts/vote_answer_geometry.py`.

## Verworven inzichten die dit PoC-plan overneemt

1. **Stemmen op meerdere "dirty" bronnen werkt al aantoonbaar.** Step 5's
   transcriptie-naar-consensus pijplijn (1.424 → 664 records) is het precedent; dit plan
   herhaalt dat patroon met OCR in plaats van handmatige transcriptie als bron.
2. **Geen losstaande SvZ-status.** Gebruik `POC2`, niet `S3` — Step 3's menselijke
   reviewgate blijft de enige autoriteit die Model 51/D1-2 geometrie accepteert.
3. **AGENTS.md blijft gelden.** Nieuwe outputs (OCR-harvest, gestemde kandidaten) eerst
   registreren in `data_manifest.toml`, dan schrijven via
   `data_io.save_semi_structured`.

## Regels voor de AI Agent

1. Voer minder dan 1 stap tegelijk uit.
2. Wacht na elke stap op expliciete menselijke goedkeuring ("GO").
3. Neem geen zelfstandige besluiten over fuzzy-match-drempels, minimale vote-counts of
   clustergrootte; toon het Intermediate Result in de chat en vraag om keuzes.
4. Werk na het afronden van een subtaak de projectstatus bij via `python scripts/svz.py
   update POC2 <status> --notes "..."`.

### Step 0 (niet in oorspronkelijke scope, bleek noodzakelijk): Corpus variant-classificatie

Bij aanvang van Step 1 bleek `output/model_51_workflow.jsonl` precies **1** record te
bevatten (Hooyer, hardcoded als `MODEL_51_SOURCE_NAME` in
`scripts/review_model_51_variant.py`) — er was geen corpus-brede classificatie van welke
van de 100 ground-truth-scans Model 51 versus Model 56 zijn. Stemmen (Step 3) is zinloos
met n=1, dus is eerst `scripts/classify_form_variant.py` gebouwd om het model-nummer in de
voettekst van alle 50 D1-1-scans te OCR'en.

**Bijvangst: een echte bug in gedeelde, gated code.** `detect_page_corners()` in
`scripts/review_model_51_variant.py` — gebruikt door zowel deze PoC als het echte
(gated) Step 3 Model 51-uitlijnwerk in [master_template_builder.md](master_template_builder.md)
— bleek alleen ooit gevalideerd op die ene Hooyer-scan (1/100 correcte detectie met de
oorspronkelijke dark-threshold-heuristiek: die neemt een bijna-zwarte fotolijst aan, terwijl
de meeste scans op een lichtere achtergrond gefotografeerd zijn, of al strak op de pagina
bijgesneden zijn zonder achtergrond). Vervangen door een contour-gebaseerde detector
(Canny-randen → grootste externe contour → `approxPolyDP`, `minAreaRect`-fallback expliciet
verworpen na validatie dat die 4/4 keer een verkeerd contour oppikte): **91/100 correcte
detectie** op de volledige corpus, de overige ~9% correct behandeld als "al bijgesneden,
geen correctie nodig" in plaats van een fout. Hooyer-baseline opnieuw gedraaid na de fix:
nog steeds `geometry_valid`, uitlijning slaagt (64 inliers, 1.45px reprojectiefout);
bestaande 13 tests blijven groen.

**ROI-verscherping (op verzoek, na eerste ronde).** Een vaste-fractie-crop van het
voettekstgebied bleek onbetrouwbaar: de Y-positie van de voettekst varieert empirisch van
~80% tot ~98% van de paginahoogte (scan-framing- en contourdetectie-jitter, en formulieren
met meer vragen duwen de voettekst lager), en een band breed genoeg om alles te vangen
ving ook vraag 16-18 en het vervagende "National Archives of Australia"-stempel mee.
Opgelost met een adaptieve regel-locator: woord-niveau OCR op een ruime bodemband vindt de
regel met "Model" of een plausibel serienummer, sluit regels met watermerk-woorden uit, en
snijdt strak rond alleen die regel. Kernbug gevonden en gefixt: Tesseract meet het
zegel/embleem-glyph (`§`) met een sterk overschatte bounding-box-hoogte, wat de crop eerder
de watermerk-regel liet meenemen — verworpen als hoogte-outlier vóór het berekenen van de
box loste dit op. Resultaat: op de 25/50 scans waar een regel gevonden wordt, is de tekst nu
schoon (`Model 56 & 722568 - 34`, `% 27940 - '51`), inclusief het ergste
watermerk-overlap-geval van eerder (`appeldoorn`). Op de overige 25/50 vindt de
initiële woord-detectie geen kandidaat-token (beeldkwaliteit/contrast/scheefstand — niet
gecorreleerd met de contourdetectie), en die scans vallen terug op de ruwe brede band,
expliciet gemarkeerd `footer_line_located: false` zodat ze niet ten onrechte als betrouwbaar
gelden.

**Drieledige fallback-strategie voor variant-signaal (beslissing 2026-09-16):**
1. **Nu beschikbaar:** `has_model_keyword` (Model 51 drukt nooit het woord "Model" af, alleen
   het kale nummer `27940-'51`; Model 56 altijd `Model 56 [zegel] NNNNNN-NN`) en
   `roi_text_length` (Model 51's voettekst is daardoor veel korter) — beide als velden in
   `output/form_variant_classification.jsonl`, niet als harde classificatie maar als
   signaal voor Step 2's fuzzy-match of menselijke review.
2. **Gepland (Step 2, ongewijzigd):** fuzzy-match tegen het bekende Model 56-vocabulaire.
3. **Uitgesteld tot "achteraf" (oorspronkelijk voorstel van de gebruiker, bevestigd):**
   divergentie tussen veld-headers/-geometrie van de twee varianten als laatste fallback.
   Kan pas nadat er daadwerkelijk Model 51-specifieke veldgeometrie bestaat om tegen af te
   zetten — dat is precies wat Step 3/4 van dit plan nog moeten opleveren, dus deze fallback
   is per definitie circulair als "eerste" signaal en hoort thuis ná Step 4, niet ervoor.

**Resultaat corpus-tally (2026-09-16, na ROI-verscherping):** 2 scans regex-eenduidig Model
51 (`de-niet-w`, `jansen`) + `hooyer` leesbaar met het oog maar nog ruizig (3 totaal, was 1
vóór Step 0) — 16 scans eenduidig Model 56 — 32 onduidelijk (waarvan 7 wel een regel
gevonden had maar niet matchte, 25 zonder gevonden regel). Volledige data:
`output/form_variant_classification.jsonl` (`data_manifest.toml` sleutel
`form_variant_classification`).

**Openstaande beperking:** de 50%-locatiegraad is nu het echte plafond, niet de ROI-breedte.
Verder verbeteren vereist OCR-robuustheid op vervaagde/scheve scans (buiten de scope van een
ROI-aanpassing) — geparkeerd, geen verdere actie in deze sessie.

### Step 1: OCR-harvest op aligned Model 51 / D1-2 scans

- **Actie**: Schrijf `scripts/tesseract_harvest_field_text.py`.
- **Logica**:
  1. Loop over reeds uitgelijnde Model 51 D1-1-scans (herbruik het alignment-resultaat van
     Step 2 / `scripts/prototype_alignment.py`); D1-2 volgt zodra er een bruikbare
     D1-2-referentie is.
  2. Voer `pytesseract.image_to_data()` uit per scan (word-level bbox + tekst +
     confidence).
  3. Bewaar ruwe records (scan_id, tekst, bbox, confidence) als
     `output/tesseract_field_candidates_raw.jsonl` via `data_io.save_semi_structured`, na
     registratie in `data_manifest.toml`.
- **Intermediate Result**: Tabel met aantal gedetecteerde woorden per scan en een steekproef
  van 10 records ter inspectie op OCR-kwaliteit.

**Step 1 status (2026-09-16): uitgevoerd op alle 3 bevestigde Model 51-kandidaten.**
`scripts/tesseract_harvest_field_text.py` hergebruikt `run_canonical_workflow()` uit
`review_model_51_variant.py` rechtstreeks (niet de CLI, die momenteel faalt op een
verouderde `len(fields) != 27`-assertie — een onafhankelijke Step 3-kwestie, hier niet
aangeraakt) om een verse, contour-gecorrigeerde uitlijning te maken. Eerst gevalideerd dat
de uitlijning niet afhankelijk is van de Hooyer-specifieke `MODEL_NUMBER_ANCHOR`-constante
(die wordt alleen gebruikt voor rapportage, niet voor de warp zelf) — `de-niet-w` en
`jansen` lijnen daardoor probleemloos uit zonder codewijziging (`geometry_valid: true` voor
beide, 77 resp. 55 inliers, `border_detected: false` — beide scans zijn al strak
bijgesneden, dus de dewarp is een no-op resize). Totaal `1.646` woorden over de 3 scans,
opgeslagen in `output/tesseract_field_candidates_raw.jsonl`.

### Step 2: Fuzzy-match tegen bekend Model 56-vocabulaire

- **Actie**: Schrijf `scripts/tesseract_match_field_vocabulary.py`.
- **Logica**:
  1. Laad de gereviewde Model 56 veldteksten (`display_label` / brontekst uit
     `data/templates/form_d1_canonical.json` of de Step 5 CSV).
  2. Bereken fuzzy-similarity (bv. `rapidfuzz`) tussen elk OCR-record en elke bekende
     veldtekst; ken een kandidaat `field_id` toe boven een nader te bepalen drempel.
  3. **Beslispunt**: welke similarity-drempel? Toon de verdeling van scores in de chat voor
     een menselijke keuze in plaats van een vaste waarde aan te nemen.
- **Intermediate Result**: Tabel van OCR-tekst → toegewezen `field_id` → similarity-score,
  inclusief niet-toegewezen ("orphan") OCR-records.

**Step 2 status (2026-09-16): uitgevoerd, daarna herhaald na de 3-scan Step 1-update.**
`scripts/tesseract_match_field_vocabulary.py` groepeert de woorden per **scan** in
alinea's (bugfix: groeperen moet op `(source, block_num, par_num)`, niet alleen
`(block_num, par_num)` — die nummering is lokaal per Tesseract-run en zou anders
paragrafen van verschillende scans samenvoegen) en scoort elk tegen de 29
D1-1-veldteksten (`field_id` met underscores vervangen door spaties) via
`rapidfuzz.fuzz.token_sort_ratio`. Bevindingen op de eerste (Hooyer-only) run: (1)
`'8. Date of birth:'` matcht goed (60.9) tegen `3_date_of_birth_geboortedatum` — directe
evidentie dat Model 51 velden hernummert ten opzichte van Model 56 (bevestigt de aanname
in [PLAN.md](../PLAN.md) dat veldnummers geen cross-variant identiteit zijn); (2) het
watermerk `'Nate ral Archives of Australia'` matcht toevallig 55.6 tegen
`christian_name_voornamen` — een enkel bekend fout-positief midden in het plausibele
bereik, dat een zuivere score-drempel niet kan uitsluiten.
**Drempelbeslissing (mens, 2026-09-16): 45** (ruimer, hogere recall geaccepteerd omdat dit
alleen kandidaten voor menselijke review oplevert, geen definitieve geometrie).
Na uitbreiding naar 3 scans: `430` alinea's totaal, `173` geaccepteerd (59/57/57 per scan,
goed gebalanceerd), waaronder meerdere velden die door 2-3 scans onafhankelijk hoog scoren
(bv. "Nationality" 91.7 op alle drie) — echt stemmateriaal voor Step 3. Output:
`output/tesseract_field_matches.jsonl` (`accepted: bool`, `source` veld per record;
drempel herhaalbaar via `--threshold`).

### Step 3: Stemmen naar consensus-geometrie per veld

- **Actie**: Hergebruik de stem-/filterlogica van `scripts/vote_answer_geometry.py`
  (min. breedte/hoogte, spatial-compatibiliteitsregel) toegepast op de Step 2-toewijzingen.
- **Logica**:
  1. Groepeer per `field_id`, verwerp degenererende boxes.
  2. Bereken mediaan-bbox en `vote_count` per veld voor Model 51 (en later D1-2).
  3. Sla op als `output/tesseract_field_geometry_consensus.jsonl` (geregistreerd in
     `data_manifest.toml`).
- **Intermediate Result**: Consensus-tabel per veld met `vote_count`, vergelijkbaar met de
  bestaande Step 5-output.

**Step 3 status (2026-09-16): uitgevoerd.** `scripts/tesseract_vote_field_geometry.py`
hergebruikt `MIN_WIDTH`/`MIN_HEIGHT` (8px) en de mediaan-bbox-conventie van
`scripts/vote_answer_geometry.py`; geen homografie-projectie nodig (Step 1 OCR'te al de
uitgelijnde/master-space-afbeelding, dus elke kandidaat-box staat al in hetzelfde
coördinatenstelsel). Resultaat over de 29 D1-1-velden: **24 `accept`** (≥2 stemmen), **1
`review`** (1 stem), **4 `no_candidate`** (0 stemmen — geen enkele Step 2-match haalde de
drempel van 45 voor die `merge_group`s). Vergelijkbaar met Step 5's 27/29
retentiegraad. Eén geometrie-outlier opgemerkt voor menselijke review in Step 4:
`D1-1_MERGE_273` (veld 17) heeft `w=952` — bijna de volle paginabreedte, waarschijnlijk een
te ruime alinea-groepering, niet stilzwijgend gecorrigeerd. Output:
`output/tesseract_field_geometry_consensus.jsonl`.

### Step 4: Vergelijk tegen de bestaande Model 51-baseline

- **Actie**: Schrijf een overlay-script dat de Tesseract-gestemde boxes naast de huidige
  Model 51-baseline tekent (`alignment_valid; inherited_boxes_misaligned` — geprojecteerde
  Model 56-boxes via homografie, zie [state.md](../docs/state.md)).
- **Logica**: Markeer velden waar de twee bronnen sterk uiteenlopen als prioriteit voor
  menselijke review in Step 3 van [master_template_builder.md](master_template_builder.md).
- **Intermediate Result**: Overlay-afbeeldingen + een korte lijst van "disagreement"-velden,
  ter review — niet automatisch overgenomen in `data/templates/form_d1_model_51.json`.

**Step 4 status (2026-09-16): uitgevoerd — met een belangrijke voorafgaande bevinding.**
Voor de overlay draaide, bleek de bestaande `data/templates/form_d1_model_51.json` géén
simpele "inherited from Model 56"-placeholder: 27/28 velden hebben al gestemde geometrie uit
**23** bronscans. Kruiscontrole van die 23 bestandsnamen tegen Step 0's voettekst-OCR
(`output/form_variant_classification.jsonl`) vond **8 scans (7 dossiers) met expliciete
"Model 56"-voettekst** die toch als Model 51-stembron zijn gebruikt: `de-groot`, `de-kroon`,
`docen` (2 pagina's), `gosen`, `hanen`, `heemskerk`, `huis`. Dit voorafgaat deze sessie (al
in de eerste git-commit) en raakt ook het echte (gated) Step 3-traject in
[master_template_builder.md](master_template_builder.md), niet alleen deze PoC.
Gebruikersbeslissing (2026-09-16): overlay toch draaien, contaminatie expliciet per veld
markeren i.p.v. los te melden.

`scripts/tesseract_compare_baseline.py` vergelijkt de 23 velden met zowel een Step
3-consensusbox als een baseline-box, en markeert per veld hoeveel van de baseline's eigen
bronscans in de bevestigde-Model-56-lijst staan. Bevindingen:
- Ruwe afstand varieert enorm (4px tot 1599px) en **IoU is 0.000 voor de meeste velden** —
  op het eerste gezicht een ernstig meningsverschil.
- De overlay-afbeelding (`output/review_reports/poc2_tesseract_vs_baseline_overlay.png`,
  rood=baseline, groen=Tesseract-consensus) laat echter zien dat de meeste groene boxen wel
  degelijk correct op hun vraagregel liggen. De lage IoU komt grotendeels door een
  **granulariteitsverschil**, niet door verkeerde posities: de baseline-boxes zijn mediaan
  **3.9× groter in oppervlakte** (16.124px² vs 4.416px²) — die omvatten kennelijk het hele
  meerregelige tweetalige veldgebied, terwijl de Tesseract-consensus strak rond slechts de
  best-matchende regel snijdt. Een zuivere IoU-vergelijking is daardoor deels appels-met-peren.
- De twee echte uitschieters zijn precies de velden die Step 3 al als laag-vertrouwen
  markeerde: `D1-1_MERGE_28` (1599px, het enige-stem "review"-veld) en `D1-1_MERGE_273`
  (1391px, de eerder gemelde `w=952`-outlier) — een nuttige interne consistentiecheck dat de
  Step 3-vertrouwensvlag iets echts meet.
- Contaminatie correleert losjes met grotere afstand maar is geen betrouwbare voorspeller op
  zichzelf (bv. `D1-1_MERGE_181`: 1/5 bronnen gecontamineerd, toch maar 4.3px afstand en de
  beste IoU van de set, 0.515).

Output: `output/tesseract_baseline_comparison.jsonl` (per veld: `distance_px`, `iou`,
`baseline_contaminated_count`/`baseline_contaminated_sources`) en de overlay-PNG. Niets
hiervan is overgenomen in `data/templates/form_d1_model_51.json`.

## Succesvoorwaarde

Kandidaat `printed_question_bbox`-geometrie voor Model 51 (en zodra haalbaar D1-2), met
provenance (`source = "tesseract_vote"`), die het handmatige reviewwerk in Step 3 versnelt
zonder de reviewgate te omzeilen. Geen wijziging aan reeds gereviewde Model 56-geometrie.
