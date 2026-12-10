"""Images for the LinkedIn post drafts, rendered locally from HTML (1200x627 PNG).

- project findings: a bar chart drawn from the numbers measured in that project
- tips: a code card showing the tip's code
- news: a title card with the headline and the source name (no images copied)

Rendering uses Playwright's Chromium through RENDER_PYTHON (a Python that has the
playwright package). When it is not available the draft is sent without an image.
"""

import html
import os
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "post_images"
RENDER_PYTHON = os.environ.get("RENDER_PYTHON",
                               str(Path.home() / ".venvs" / "tools" / "bin" / "python"))
SIGNATURE = "abanoobmorckos.github.io"

NAVY, NAVY_2, TEAL, WHITE, MUTED = "#0b1f3a", "#13294b", "#14b8a6", "#ffffff", "#9fb3c8"

# Bars for each finding post: (title, subtitle, [(label, value, unit)], note)
FINDING_CHARTS = {
    "olist": ("Late deliveries and bad reviews",
              "Share of orders with a 1-2 star review",
              [("Late orders", 62.4, "%"), ("On-time orders", 9.3, "%")],
              "About 100,000 Olist marketplace orders, analysed with SQL"),
    "telco": ("Churn by contract type",
              "Share of customers who churned",
              [("Month-to-month", 42.7, "%"), ("Two-year", 2.8, "%")],
              "IBM sample data, 7,043 customers · model recall 78.3% · ROC-AUC 0.842"),
    "jobmarket": ("What data & AI job postings ask for",
                  "Share of postings that described data/AI work",
                  [("Python", 55.4, "%"), ("LLM skills", 40.4, "%"), ("SQL", 28.7, "%")],
                  "1,247 unique postings after cleaning 1,334 records"),
    "jobhunter": ("Rules first, LLM second",
                  "Jobs at each step of one run",
                  [("Collected", 1000, ""), ("Eligible after rules", 75, "")],
                  "Python · SQLite · local LLM · Telegram alerts"),
}

BASE_CSS = f"""
* {{ margin:0; padding:0; box-sizing:border-box; }}
body {{ width:1200px; height:627px; background:{NAVY}; color:{WHITE};
       font-family:'DejaVu Sans', Arial, sans-serif; position:relative; overflow:hidden; }}
.wrap {{ padding:56px 72px; }}
.accent {{ width:72px; height:6px; background:{TEAL}; border-radius:3px; margin-bottom:22px; }}
h1 {{ font-size:46px; line-height:1.15; font-weight:700; }}
.sub {{ color:{MUTED}; font-size:24px; margin-top:12px; }}
.sig {{ position:absolute; right:40px; bottom:26px; color:{MUTED}; font-size:18px; }}
.note {{ position:absolute; left:72px; bottom:26px; color:{MUTED}; font-size:18px; }}
"""


def _chart_html(title, subtitle, bars, note):
    top = max(v for _, v, _ in bars)
    rows = ""
    for label, value, unit in bars:
        width = max(4, 680 * value / top)
        shown = f"{value:,.1f}{unit}" if unit else f"{value:,.0f}"
        rows += (f'<div class="row"><div class="lab">{html.escape(label)}</div>'
                 f'<div class="bar" style="width:{width:.0f}px"></div>'
                 f'<div class="val">{shown}</div></div>')
    css = BASE_CSS + f"""
    .rows {{ margin-top:60px; }}
    .row {{ display:flex; align-items:center; margin-bottom:34px; }}
    .lab {{ flex:0 0 300px; font-size:26px; color:{WHITE}; }}
    .bar {{ height:62px; background:{TEAL}; border-radius:8px; }}
    .row:not(:first-child) .bar {{ background:#2c4a73; }}
    .val {{ margin-left:18px; font-size:30px; font-weight:700; }}
    """
    return (f"<html><head><style>{css}</style></head><body><div class='wrap'>"
            f"<div class='accent'></div><h1>{html.escape(title)}</h1>"
            f"<div class='sub'>{html.escape(subtitle)}</div><div class='rows'>{rows}</div>"
            f"</div><div class='note'>{html.escape(note)}</div>"
            f"<div class='sig'>{SIGNATURE}</div></body></html>")


def _code_html(title, code):
    css = BASE_CSS + f"""
    .code {{ margin-top:30px; background:{NAVY_2}; border-left:6px solid {TEAL};
            border-radius:10px; padding:26px 30px; font-family:'DejaVu Sans Mono', monospace;
            font-size:23px; line-height:1.45; white-space:pre; color:#e2e8f0; }}
    h1 {{ font-size:38px; }}
    """
    return (f"<html><head><style>{css}</style></head><body><div class='wrap'>"
            f"<div class='accent'></div><h1>{html.escape(title)}</h1>"
            f"<div class='code'>{html.escape(code)}</div></div>"
            f"<div class='sig'>{SIGNATURE}</div></body></html>")


def _news_html(headline, source):
    css = BASE_CSS + f"""
    .label {{ color:{TEAL}; font-size:22px; letter-spacing:3px; margin-bottom:26px; }}
    h1 {{ font-size:50px; max-width:1000px; margin-top:20px; }}
    .src {{ color:{MUTED}; font-size:24px; margin-top:34px; }}
    """
    return (f"<html><head><style>{css}</style></head><body><div class='wrap'>"
            f"<div class='accent'></div><div class='label'>WHAT I'M READING</div>"
            f"<h1>{html.escape(headline)}</h1><div class='src'>Source: {html.escape(source)}</div>"
            f"</div><div class='sig'>{SIGNATURE}</div></body></html>")


RENDER_SCRIPT = """
import sys
from playwright.sync_api import sync_playwright
src, dst = sys.argv[1], sys.argv[2]
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1200, "height": 627}, device_scale_factor=1)
    page.goto("file://" + src)
    page.wait_for_timeout(300)
    page.screenshot(path=dst)
    browser.close()
"""


def render(html_text, name):
    """Write the PNG to post_images/<name>.png and return its path, or None."""
    if not Path(RENDER_PYTHON).exists():
        return None
    OUT_DIR.mkdir(exist_ok=True)
    out = OUT_DIR / f"{name}.png"
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "card.html"
        script = Path(tmp) / "render.py"
        page.write_text(html_text, encoding="utf-8")
        script.write_text(RENDER_SCRIPT)
        result = subprocess.run([RENDER_PYTHON, str(script), str(page), str(out)],
                                capture_output=True, timeout=120)
    return out if result.returncode == 0 and out.exists() else None


def finding_image(key):
    title, subtitle, bars, note = FINDING_CHARTS[key]
    return render(_chart_html(title, subtitle, bars, note), f"finding_{key}")


def tip_image(index, title, code):
    return render(_code_html(title, code), f"tip_{index}")


def news_image(headline, source):
    safe = "".join(c for c in headline.lower() if c.isalnum())[:40] or "news"
    return render(_news_html(headline, source), f"news_{safe}")
