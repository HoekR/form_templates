# Printed Reference OCR Checks

These checks use text that is printed on the forms as a weak reference. They are separate from the TrOCR/Kraken/Tesseract handwriting consensus: the stored printed-field matches are Tesseract-derived and the field IDs are the canonical vocabulary used for fuzzy matching.

## Header

Expected header marker: `Model 56`.

- Records checked: 50
- Records containing normalized `Model 56`: 16
- Header detection rate: 32.0%

The header check is useful for confirming model routing, but it is not a complete page-level OCR score because some records have a missing or mislocated footer ROI.

## Printed Field Names

The existing Tesseract field matcher compares printed-question OCR paragraphs with canonical field IDs using fuzzy token similarity.

- OCR paragraphs checked: 430
- Score median: 40.9
- Score range: 0.0-98.6
- Matches at the existing acceptance threshold (45): 173
- Stronger matches at score 60: 79

These results support using printed labels as alignment and routing evidence, but the low median and OCR-derived slugs mean they should not be treated as exact transcription ground truth.

## Lowest-scoring Examples

- score=0.0: `~` -> `christian_name_voornaamen`
- score=0.0: `|` -> `christian_name_voornaamen`
- score=0.0: `|` -> `christian_name_voornaamen`
- score=0.0: `|` -> `christian_name_voornaamen`
- score=0.0: `|` -> `christian_name_voornaamen`
- score=0.0: `|` -> `christian_name_voornaamen`
- score=0.0: `|` -> `christian_name_voornaamen`
- score=0.0: `=` -> `christian_name_voornaamen`
- score=0.0: `«` -> `christian_name_voornaamen`
- score=0.0: `.` -> `christian_name_voornaamen`
- score=0.0: `®` -> `christian_name_voornaamen`
- score=0.0: `|` -> `christian_name_voornaamen`

## Use in POC1

Use the header marker and high-scoring printed-label matches as structural quality checks. Keep the three-engine consensus report for crop-level OCR confidence. Neither check establishes handwritten transcription accuracy, but together they distinguish routing/label failures from uncertain ink reads.
