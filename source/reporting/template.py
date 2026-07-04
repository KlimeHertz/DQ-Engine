"""
HTML template and stylesheet for the data quality report.
The page is fully self-contained: no external scripts, stylesheets or fonts,
so the generated .html can be opened or shared as a single file.
"""

REPORT_CSS = """
:root {
  --page: #f9f9f7;
  --surface: #fcfcfb;
  --ink: #0b0b0b;
  --ink-2: #52514e;
  --muted: #898781;
  --hairline: #e1e0d9;
  --border: rgba(11, 11, 11, 0.10);
  --accent: #2a78d6;
  --good: #0ca30c;
  --warning: #fab219;
  --serious: #ec835a;
  --critical: #d03b3b;
}
@media (prefers-color-scheme: dark) {
  :root {
    --page: #0d0d0d;
    --surface: #1a1a19;
    --ink: #ffffff;
    --ink-2: #c3c2b7;
    --muted: #898781;
    --hairline: #2c2c2a;
    --border: rgba(255, 255, 255, 0.10);
    --accent: #3987e5;
  }
}
* { margin: 0; padding: 0; box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body {
  font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
  background: var(--page);
  color: var(--ink);
  font-size: 14px;
  line-height: 1.5;
}
.report {
  max-width: 1080px;
  margin: 0 auto;
  padding: 40px 24px 64px;
}

/* ---- header ---- */
.report-header { margin-bottom: 28px; }
.report-header h1 { font-size: 22px; font-weight: 650; letter-spacing: -0.01em; }
.report-meta { margin-top: 6px; color: var(--muted); font-size: 13px; }
.report-meta .sep { margin: 0 8px; opacity: 0.6; }
.report-meta .dataset { color: var(--ink-2); font-weight: 550; }

/* ---- cards / sections ---- */
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 24px;
  margin-bottom: 20px;
}
.card h2 {
  font-size: 14px;
  font-weight: 650;
  margin-bottom: 16px;
  display: flex;
  align-items: baseline;
  gap: 8px;
}
.card h2 .count { color: var(--muted); font-size: 12px; font-weight: 500; }
.card h3 {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-2);
  margin: 18px 0 8px;
}

/* ---- overview: hero + stat tiles ---- */
.overview { display: flex; flex-wrap: wrap; gap: 32px; align-items: stretch; }
.hero { min-width: 200px; }
.hero-label { font-size: 12px; color: var(--ink-2); }
.hero-row { display: flex; align-items: center; gap: 12px; margin-top: 2px; }
.hero-value { font-size: 52px; font-weight: 650; letter-spacing: -0.02em; line-height: 1.1; }
.hero-sub { margin-top: 6px; font-size: 12px; color: var(--muted); }
.tiles {
  flex: 1;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 12px;
  align-content: center;
}
.tile {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 14px 16px;
}
.tile-label { font-size: 12px; color: var(--ink-2); }
.tile-value { font-size: 24px; font-weight: 600; margin-top: 2px; }
.tile-sub { font-size: 12px; color: var(--muted); margin-top: 2px; }

/* ---- badges ---- */
.badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 2px 10px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
  color: var(--ink);
}
.badge .dot { width: 7px; height: 7px; border-radius: 50%; flex: none; }
.badge.grade { font-size: 16px; padding: 4px 14px; }
.b-good     { background: rgba(12, 163, 12, 0.12); }
.b-good     .dot { background: var(--good); }
.b-warning  { background: rgba(250, 178, 25, 0.16); }
.b-warning  .dot { background: var(--warning); }
.b-serious  { background: rgba(236, 131, 90, 0.15); }
.b-serious  .dot { background: var(--serious); }
.b-critical { background: rgba(208, 59, 59, 0.13); }
.b-critical .dot { background: var(--critical); }
.b-neutral  { background: rgba(137, 135, 129, 0.14); }
.b-neutral  .dot { background: var(--muted); }

/* ---- meters ---- */
.meter-cell { display: flex; align-items: center; gap: 10px; min-width: 160px; }
.meter { flex: 1; height: 8px; border-radius: 999px; overflow: hidden; }
.meter-fill { height: 100%; border-radius: 999px; }
.meter-value {
  font-variant-numeric: tabular-nums;
  font-size: 13px;
  min-width: 42px;
  text-align: right;
}

/* ---- tables ---- */
.tbl-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th {
  text-align: left;
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--muted);
  padding: 8px 12px 8px 0;
  border-bottom: 1px solid var(--hairline);
  white-space: nowrap;
}
td {
  font-size: 13px;
  padding: 9px 12px 9px 0;
  border-bottom: 1px solid var(--hairline);
  vertical-align: middle;
}
tr:last-child td { border-bottom: none; }
th.num, td.num { text-align: right; font-variant-numeric: tabular-nums; }
td.name { font-weight: 550; }
td .muted, .muted { color: var(--muted); }
code {
  font-family: ui-monospace, "Cascadia Code", Consolas, monospace;
  font-size: 12px;
  background: rgba(137, 135, 129, 0.12);
  border-radius: 6px;
  padding: 1px 6px;
}

/* ---- recommendations ---- */
.rec-list { list-style: none; }
.rec-item {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid var(--hairline);
}
.rec-item:last-child { border-bottom: none; }
.rec-item .badge { margin-top: 2px; }
.rec-body { flex: 1; }
.rec-msg { font-size: 13px; }
.rec-sub { font-size: 12px; color: var(--muted); margin-top: 3px; }
.rec-sub code { margin-left: 6px; }

/* ---- footer ---- */
.report-footer {
  margin-top: 8px;
  text-align: center;
  font-size: 12px;
  color: var(--muted);
}

@media print {
  body { background: #ffffff; }
  .card { break-inside: avoid; border-color: #dddddd; }
}
"""


def renderPage(title: str, meta_html: str, body_html: str, footer_html: str) -> str:
    """
    Wraps the report sections into a complete standalone HTML page.
    @param title : The page title.
    @param meta_html : The header meta line (dataset, timestamps), already escaped.
    @param body_html : The concatenated report sections, already escaped.
    @param footer_html : The footer line, already escaped.
    @return : The full HTML document as a string.
    """
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{title}</title>\n"
        f"<style>{REPORT_CSS}</style>\n"
        "</head>\n"
        "<body>\n"
        '<div class="report">\n'
        '<header class="report-header">\n'
        f"<h1>{title}</h1>\n"
        f'<div class="report-meta">{meta_html}</div>\n'
        "</header>\n"
        f"{body_html}\n"
        f'<footer class="report-footer">{footer_html}</footer>\n'
        "</div>\n"
        "</body>\n"
        "</html>\n"
    )
