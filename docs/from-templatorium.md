# From templatorium: ideas for the text layer of forms (note, 2026-12-17)

A message from a republic_sittings session; nothing has been built here. templatorium
(https://github.com/Data-Scopes/templatorium, MIT) finds and pairs formulaic text in HTR of the
States General's resolutions. Forms are an evolution of such formulas, so its ideas may carry
over. They apply to the **text layer** of the forms: OCR of printed labels and of filled-in
answers. The image pipeline (dewarping, homography/ECC alignment, subtraction, cropping, HTR
engines) stays as it is.

## What carries over

- **Anchors → printed labels.** A templatorium anchor is a fixed phrase with variants, found
  despite OCR noise (fuzzy-search), and each find says what it matched. POC2's
  `scripts/tesseract_match_field_vocabulary.py` (rapidfuzz against field phrases, no threshold)
  is a first version of this. An anchor can carry the English question, its Dutch translation
  and the Model 51 and Model 56 wordings as variants of one field.
- **Slots → filled-in answers.** A slot checks the value next to an anchor against a seed list and
  against what recurs: names, places, occupations; dates through a dates plugin. This checks
  recognition without ground truth. It would flag hallucinations such as TrOCR's text on blank
  cells ("a member of the National Commission"), because such text fits no slot.
- **Profile → form variant.** A TOML profile per model (D1 Model 51, Model 56, D1-1/D1-2) would
  hold anchors, slots and the expected order of fields. A formula and a form are then described
  in the same format: a form is a formula whose slots became printed blanks. That makes the two
  comparable.
- **Ordered alignment → field sequence.** `templatorium.align` matches two sequences in order,
  with skips, splits and lumps. Here it would match the labels found on a scan to the template's
  field list:
  - a missing field is a skip;
  - a merged multi-line region (the MERGE_ groups) is a lump;
  - a field spread over several OCR chunks is a split;
  - reviewed Label Studio geometry enters as forced links;
  - `conflicts` lists every place where the alignment goes against a review, which fits the
    existing review gates.
- **Routing by anchors.** Which variant's labels match best, or the model-number anchor, gives
  Model 51 versus Model 56. This would also catch the 8 scans whose Model 56 footers were used as
  Model 51 voting sources.

## The gap: position

templatorium works on character offsets in a linear text; on a form, *where* a text stands
matters as much. The bridge would be spans with page boxes (Tesseract word boxes) and a position
channel in the profile: an expected place on the master canvas, with tolerance. It fits
templatorium's channel design (one more scored channel), but it needs design work. Whether it
lives in templatorium or as a thin layer here is open.

## A cheap first test

No image work is needed:

1. Write a profile for Model 56 D1-1 from the 27 retained fields in
   `data/templates/form_d1_canonical.json`.
2. Run it on POC2's Tesseract output.
3. Compare it with the reviewed geometry, field by field.

If anchors plus order beat the current rapidfuzz best match, the idea holds. The test also shows
whether order alone is enough, or whether position is needed.
