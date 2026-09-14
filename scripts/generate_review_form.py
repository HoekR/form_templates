#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "output" / "review_reports" / "printed_prompt_review.csv"
OUT_HTML = ROOT / "output" / "review_reports" / "printed_prompt_review.html"
OUT_ORDERED_CSV = ROOT / "output" / "review_reports" / "printed_prompt_review_ordered.csv"


def load_csv(path: Path) -> list[dict[str, str]]:
    rows = []
    with path.open("r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for r in reader:
            rows.append(r)
    return rows


def parse_bbox_str(s: str):
    try:
        return json.loads(s)
    except Exception:
        return None


def build_html(rows: list[dict[str, str]]) -> str:
    # compute position order: parse consensus_bbox, sort by y then x
    enriched = []
    for r in rows:
        bbox = parse_bbox_str(r.get('consensus_bbox') or '')
        if bbox:
            cx = bbox.get('x', 0) + bbox.get('w', 0) / 2.0
            cy = bbox.get('y', 0) + bbox.get('h', 0) / 2.0
        else:
            cx = 1e6
            cy = 1e6
        nr = dict(r)
        nr['_cx'] = cx
        nr['_cy'] = cy
        enriched.append(nr)
    enriched.sort(key=lambda r: (r['_cy'], r['_cx']))
    for idx, r in enumerate(enriched, start=1):
        r['position_order'] = idx

    # also write ordered CSV
    OUT_ORDERED_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_ORDERED_CSV.open('w', encoding='utf-8', newline='') as fh:
        if enriched:
            fieldnames = list(enriched[0].keys())
            # remove internals
            fieldnames = [fn for fn in fieldnames if not fn.startswith('_')]
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            for r in enriched:
                row = {k: v for k, v in r.items() if not k.startswith('_')}
                writer.writerow(row)

    data_json = json.dumps(enriched, ensure_ascii=False)
    html = f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <title>Printed Prompt Review</title>
  <style>
    body {{ font-family: Arial, sans-serif; padding: 20px; }}
    table {{ border-collapse: collapse; width: 100%; }}
    th, td {{ border: 1px solid #ddd; padding: 8px; }}
    th {{ background: #f4f4f4; text-align: left; }}
    input[type=text] {{ width: 100%; }}
    .top-summary {{ margin-bottom: 12px; }}
    .controls {{ margin: 8px 0; }}
    pre {{ margin: 0; font-family: inherit; white-space: pre-wrap; }}
  </style>
</head>
<body>
  <h2>Printed Prompt Review</h2>
  <div class="top-summary">
    <p>Total rows: <span id="total">{len(enriched)}</span></p>
    <p>Instructions: review or edit `derived_label` and `merge_group`. Click "Download JSONL" to export edits.</p>
  </div>
  <div class="controls">
    <button id="download">Download JSONL</button>
    <button id="fill-empty">Fill empty derived_label with field_slug</button>
  </div>
  <table id="tbl">
    <thead>
      <tr>
        <th>order</th>
        <th>field_slug</th>
        <th>ocr_variants</th>
        <th>consensus_bbox</th>
        <th>vote_count</th>
        <th>flags</th>
        <th>derived_label</th>
        <th>merge_group</th>
      </tr>
    </thead>
    <tbody></tbody>
  </table>
  <script>
    const data = {data_json};
    const tbody = document.querySelector('#tbl tbody');
    function render() {{
      tbody.innerHTML = '';
      data.forEach((r, i) => {{
        const tr = document.createElement('tr');
        tr.innerHTML = `
          <td>${{r.position_order || ''}}</td>
          <td>${{r.field_slug || ''}}</td>
          <td><pre>${{r.ocr_variants || ''}}</pre></td>
          <td><pre>${{r.consensus_bbox || ''}}</pre></td>
          <td>${{r.vote_count || ''}}</td>
          <td>${{r.flags || ''}}</td>
          <td><input data-i='${{i}}' data-f='derived_label' type='text' value='${{r.derived_label || ''}}' /></td>
          <td><input data-i='${{i}}' data-f='merge_group' type='text' value='${{r.merge_group || ''}}' /></td>
        `;
        tbody.appendChild(tr);
      }});
      // wire inputs
      document.querySelectorAll('input[data-i]').forEach(inp => {{
        inp.onchange = e => {{
          const i = parseInt(inp.dataset.i, 10);
          const f = inp.dataset.f;
          data[i][f] = inp.value.trim();
        }};
      }});
    }}
    document.getElementById('download').onclick = () => {{
      // collect latest values
      document.querySelectorAll('input[data-i]').forEach(inp => {{
        const i = parseInt(inp.dataset.i, 10);
        const f = inp.dataset.f;
        data[i][f] = inp.value.trim();
      }});
      const blob = new Blob(data.map(d => JSON.stringify(d) + '\n'), {{type: 'application/json'}});
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'printed_prompt_edits.jsonl';
      a.click();
    }};
    document.getElementById('fill-empty').onclick = () => {{
      data.forEach(d => {{ if (!d.derived_label || d.derived_label.trim()==='') d.derived_label = d.field_slug; }});
      render();
    }};
    render();
  </script>
</body>
</html>
"""
    return html


def main():
    if not CSV_PATH.exists():
        print('CSV not found:', CSV_PATH)
        return 1
    rows = load_csv(CSV_PATH)
    html = build_html(rows)
    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    with OUT_HTML.open('w', encoding='utf-8') as fh:
        fh.write(html)
    print('Wrote', OUT_HTML)
    print('Also wrote ordered CSV at', OUT_ORDERED_CSV)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
