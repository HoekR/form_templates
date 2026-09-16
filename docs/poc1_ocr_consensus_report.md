# OCR Consensus Comparison

**Scope:** 106 identical Model 56 dynamic-table crops

This report treats agreement between Tesseract, TrOCR, and Kraken as a quality check. It is a confidence proxy, not a measured accuracy score: engines can share mistakes, and disagreement is not proof that any one output is correct.

## Summary

| Preprocessing | Rows | 3-way agreement | 2-way agreement | No agreement | All empty |
| --- | ---: | ---: | ---: | ---: | ---: |
| raw | 106 | 45 | 11 | 50 | 0 |
| grayscale | 106 | 43 | 12 | 51 | 0 |
| clahe | 106 | 49 | 15 | 42 | 0 |
| clahe + Otsu | 106 | 51 | 10 | 45 | 0 |

## Engine Coverage

| Preprocessing | Tesseract | TrOCR | Kraken |
| --- | ---: | ---: | ---: |
| raw | 58/106 | 106/106 | 54/106 |
| grayscale | 58/106 | 106/106 | 57/106 |
| clahe | 58/106 | 106/106 | 34/106 |
| clahe + Otsu | 58/106 | 105/106 | 39/106 |

## Pairwise Similarity

Similarity is `difflib.SequenceMatcher` after case-folding and removing punctuation. The `>=0.8` count is a broad similarity indicator, not correctness.

| Preprocessing | Tesseract/Kraken mean | Tesseract/TrOCR mean | Kraken/TrOCR mean |
| --- | ---: | ---: | ---: |
| raw | 0.547 (54/106) | 0.211 (18/106) | 0.237 (20/106) |
| grayscale | 0.540 (54/106) | 0.211 (18/106) | 0.228 (19/106) |
| clahe | 0.625 (63/106) | 0.147 (10/106) | 0.166 (12/106) |
| clahe + Otsu | 0.592 (59/106) | 0.208 (14/106) | 0.226 (19/106) |

## Representative Disagreements

### raw

- `a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row006_col2_048.png` (no agreement, ink_fraction=0.043478260869565216): Tesseract='i'; Kraken=''; TrOCR='sp'
- `a2478-de-graaf-a-1456621_p0071_D1_page1__row001_col4_030.png` (no agreement, ink_fraction=0.06398809523809523): Tesseract='”'; Kraken='1'; TrOCR='0'
- `a2478-de-graaf-a-1456621_p0071_D1_page1__row001_col3_029.png` (no agreement, ink_fraction=0.0686504396584682): Tesseract='= a'; Kraken=''; TrOCR='0 1'
- `a2478-boesten-j-h-j-1408052_p0006_D1_page1__row003_col4_033.png` (no agreement, ink_fraction=0.07427536231884058): Tesseract='|'; Kraken='1'; TrOCR='sp'
- `a2478-boesten-j-h-j-1408052_p0006_D1_page1__row000_col0_000.png` (no agreement, ink_fraction=0.07739938080495357): Tesseract='— ry'; Kraken=']'; TrOCR='a member of the National Commission'
- `a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row005_col1_047.png` (no agreement, ink_fraction=0.08): Tesseract='rf'; Kraken='-'; TrOCR='sp'
- `a2478-boesten-j-h-j-1408052_p0006_D1_page1__row010_col3_047.png` (no agreement, ink_fraction=0.0821256038647343): Tesseract='hs'; Kraken='1'; TrOCR='sp'
- `a2478-de-graaf-a-1456621_p0071_D1_page1__row000_col1_017.png` (no agreement, ink_fraction=0.08322981366459627): Tesseract=''; Kraken='A.'; TrOCR='ago .'

### grayscale

- `a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row006_col2_048.png` (no agreement, ink_fraction=0.043478260869565216): Tesseract='i'; Kraken=''; TrOCR='sp'
- `a2478-boesten-j-h-j-1408052_p0006_D1_page1__row009_col2_044.png` (no agreement, ink_fraction=0.047619047619047616): Tesseract='|'; Kraken='1'; TrOCR='sp'
- `a2478-de-graaf-a-1456621_p0071_D1_page1__row001_col4_030.png` (no agreement, ink_fraction=0.06398809523809523): Tesseract='”'; Kraken='1'; TrOCR='0'
- `a2478-de-graaf-a-1456621_p0071_D1_page1__row001_col3_029.png` (no agreement, ink_fraction=0.0686504396584682): Tesseract='= a'; Kraken=''; TrOCR='0 1'
- `a2478-boesten-j-h-j-1408052_p0006_D1_page1__row003_col4_033.png` (no agreement, ink_fraction=0.07427536231884058): Tesseract='|'; Kraken='1'; TrOCR='sp'
- `a2478-boesten-j-h-j-1408052_p0006_D1_page1__row000_col0_000.png` (no agreement, ink_fraction=0.07739938080495357): Tesseract='— ry'; Kraken=']'; TrOCR='a member of the National Commission'
- `a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row005_col1_047.png` (no agreement, ink_fraction=0.08): Tesseract='rf'; Kraken='-'; TrOCR='sp'
- `a2478-boesten-j-h-j-1408052_p0006_D1_page1__row010_col3_047.png` (no agreement, ink_fraction=0.0821256038647343): Tesseract='hs'; Kraken='1'; TrOCR='sp'

### clahe

- `a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row006_col2_048.png` (no agreement, ink_fraction=0.043478260869565216): Tesseract='i'; Kraken=''; TrOCR='sp'
- `a2478-de-graaf-a-1456621_p0071_D1_page1__row001_col3_029.png` (no agreement, ink_fraction=0.0686504396584682): Tesseract='= a'; Kraken=''; TrOCR='0 1'
- `a2478-boesten-j-h-j-1408052_p0006_D1_page1__row000_col0_000.png` (no agreement, ink_fraction=0.07739938080495357): Tesseract='— ry'; Kraken=''; TrOCR='a b c d e f g h.'
- `a2478-boesten-j-h-j-1408052_p0006_D1_page1__row003_col0_031.png` (no agreement, ink_fraction=0.0792838874680307): Tesseract='1'; Kraken=''; TrOCR='sp'
- `a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row005_col1_047.png` (no agreement, ink_fraction=0.08): Tesseract='rf'; Kraken=''; TrOCR='0'
- `a2478-boesten-j-h-j-1408052_p0006_D1_page1__row010_col3_047.png` (no agreement, ink_fraction=0.0821256038647343): Tesseract='hs'; Kraken=''; TrOCR='sp'
- `a2478-de-graaf-a-1456621_p0071_D1_page1__row000_col1_017.png` (no agreement, ink_fraction=0.08322981366459627): Tesseract=''; Kraken='A.'; TrOCR='sp ,'
- `a2478-de-graaf-a-1456621_p0071_D1_page1__row000_col2_022.png` (no agreement, ink_fraction=0.08333333333333333): Tesseract='ie'; Kraken=''; TrOCR='spots'

### clahe + Otsu

- `a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row006_col2_048.png` (no agreement, ink_fraction=0.043478260869565216): Tesseract='i'; Kraken=''; TrOCR='six'
- `a2478-de-graaf-a-1456621_p0071_D1_page1__row001_col3_029.png` (no agreement, ink_fraction=0.0686504396584682): Tesseract='= a'; Kraken=''; TrOCR='spouse with the French Examiner'
- `a2478-boesten-j-h-j-1408052_p0006_D1_page1__row000_col0_000.png` (no agreement, ink_fraction=0.07739938080495357): Tesseract='— ry'; Kraken=''; TrOCR='effences and the establishment of the Government of the Government of the'
- `a2478-boesten-j-h-j-1408052_p0006_D1_page1__row003_col0_031.png` (no agreement, ink_fraction=0.0792838874680307): Tesseract='1'; Kraken=''; TrOCR='2'
- `a2478-de-graaf-a-j-m-1431637_p0018_D1_page1__row005_col1_047.png` (no agreement, ink_fraction=0.08): Tesseract='rf'; Kraken=''; TrOCR='99'
- `a2478-boesten-j-h-j-1408052_p0006_D1_page1__row010_col3_047.png` (no agreement, ink_fraction=0.0821256038647343): Tesseract='hs'; Kraken=''; TrOCR='2'
- `a2478-de-graaf-a-1456621_p0071_D1_page1__row000_col1_017.png` (no agreement, ink_fraction=0.08322981366459627): Tesseract=''; Kraken='4'; TrOCR='wife .'
- `a2478-de-graaf-a-1456621_p0071_D1_page1__row000_col2_022.png` (no agreement, ink_fraction=0.08333333333333333): Tesseract='ie'; Kraken=''; TrOCR='0/'

## Interpretation

- Three-way agreement is the strongest available consensus signal in this run.
- Tesseract/Kraken agreement is especially useful for names and numeric values.
- TrOCR frequently produces non-empty text on tiny or faint crops, so non-empty output alone is weak evidence.
- Low-ink crops and complete disagreement should be treated as low-confidence outputs.
- Preprocessing should be preferred only when it preserves or improves consensus, not merely because it produces more text.
