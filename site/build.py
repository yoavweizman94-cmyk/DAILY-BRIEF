# -*- coding: utf-8 -*-
"""גנרטור סטטי: output/brief_*.md → site/dist/ (RTL, נפרס ל-GitHub Pages).

- index.html   — דשבורד: מצב מקורות, רצועת שווקים, לוח אירועים, הברייף המלא, ארכיון
- briefs/<date>.html — עמוד לכל ברייף
- archive.html — רשימת כל הברייפים
שימוש: python site/build.py
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from datetime import date, datetime
from pathlib import Path

import markdown
import yaml

import autonews
import gov
import digest
import commodities
import cbsdata
import coverlist
import nadlan
import otc
import offex
import jumbo
import transcripts
import callreviews
import meetings
import peers as peerspage
import mcp_data
import impact
import share
import reportcal

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site" / "dist"
STYLE = Path(__file__).parent / "style.css"
PAGES = Path(__file__).parent / "pages"

# בלי smarty: הוא ממיר גרשיים אנגליים טיפוגרפיים ומשבש עברית —
# ש"ח הפך ל-ש&rdquo;ח וג'י סיטי ל-ג&rsquo;י סיטי.
MD_EXT = ["tables", "sane_lists"]

# מזהה מקור ("my:<דיווח>", "dg:<כותרת>") → העוגן שלו בעמוד ההשפעה על מניות. נמלא
# בתחילת main, לפני שנבנים העמודים שמקשרים אליו.
IMPACT_LINKS: dict[str, str] = {}

# מספר עם סימן מפורש בהקשר RTL: אלגוריתם ה-bidi מציב את הסימן מימין למספר,
# כך ש-"-7.11%" נקרא על המסך "7.11%-". בטבלת שווקים זו טעות קריאה של ממש,
# ולכן כל מספר חתום בתא טבלה נעטף ב-span עם כיוון LTR מפורש.
_CELL = re.compile(r"<(td|th)([^>]*)>(.*?)</\1>", re.S)
_SIGNED_NUM = re.compile(r"([+\-−])(\d[\d,.]*\s*%?)")

PAGE = """<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<meta name="color-scheme" content="light dark">
<title>{title}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Assistant:wght@400;500;600;700&family=Frank+Ruhl+Libre:wght@500;700;900&family=IBM+Plex+Mono:wght@400;500;600&display=swap">
<link rel="stylesheet" href="{root}style.css">
</head>
<body>
<header>
  <nav><a href="{root}index.html">סקירה</a><a href="{root}headlines.html">כותרות</a><a href="{root}reports.html">דיווחים</a><a href="{root}impact.html">השפעה על מניות</a><a href="{root}cbs.html">למ"ס</a><a href="{root}auto.html">רכב</a><a href="{root}commodities.html">סחורות</a><a href="{root}gov.html">רגולציה</a><a href="{root}filings.html">דוחות כספיים</a><a href="{root}calls.html">שיחות ועידה</a><a href="{root}transcripts.html">תמלולים</a><a href="{root}results.html">דוח ושיחה</a><a href="{root}meetings.html" data-owner hidden>השיחות שלי</a><a href="{root}peers.html" data-owner hidden>מתחרים</a><a href="{root}offex.html">מחוץ לבורסה</a><a href="{root}nadlan.html">שוק הדיור</a><a href="{root}deals.html">עסקאות נדל"ן</a><a href="{root}coverage.html">כיסוי</a><a href="{root}archive.html">ארכיון</a><a href="{root}account.html">החשבון</a></nav>
  <a class="brand" href="{root}index.html">{site_title}<em>מחקר יומי · הבורסה בתל אביב</em></a>
</header>
<main>
{body}
</main>
<footer>
  <b>{site_title}</b>
  <span>הנתונים נאספים ממקורות ציבוריים — מאיה, הלמ"ס, רמ"י, רשות המסים ופרסומי שוק.</span>
  <span>אין באמור ייעוץ השקעות, שיווק השקעות או המלצה לפעולה בניירות ערך, ואין בו תחליף לייעוץ אישי המתחשב בנתוניו של כל אדם.</span>
</footer>
<script>
/* קישורים לבעלים בלבד ("השיחות שלי"). השער האמיתי הוא _middleware.js — כאן רק התצוגה.
   **בעותק המקומי** (file://, scripts/local_site.py) אין /api/me. העותק נבנה במחשב של
   הבעלים ונפתח ממנו, והסתרה בתצוגה אינה מגינה על דבר ממילא: התוכן כבר בקובץ. */
(location.protocol === "file:" ? Promise.resolve({{owner: true}})
  : fetch("/api/me", {{credentials: "same-origin"}}).then(function (r) {{ return r.ok ? r.json() : null; }}))
  .then(function (j) {{ if (j && j.owner) {{ window.__owner = true; document.querySelectorAll("[data-owner]").forEach(function (e) {{ e.hidden = false; }}); }} }})
  .catch(function () {{}});
/* העתקת הפוסטים ל-X (share.post_block) — מאזין אחד לכל העמודים, כולל סקירה שנטענת
   לעמוד הדוחות אחרי הטעינה. data-src: הרכיב שהטקסט שלו מועתק. */
(function () {{
  function fallback(text) {{
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try {{ document.execCommand("copy"); }} catch (err) {{ /* אין גישה ללוח */ }}
    document.body.removeChild(ta);
  }}
  document.addEventListener("click", function (e) {{
    var btn = e.target.closest ? e.target.closest(".im-copy") : null;
    if (!btn) {{ return; }}
    var one = document.getElementById(btn.getAttribute("data-src"));
    if (!one) {{ return; }}
    var text = one.textContent;
    function done() {{
      var was = btn.textContent;
      btn.textContent = "הועתק";
      setTimeout(function () {{ btn.textContent = was; }}, 1500);
    }}
    if (navigator.clipboard && window.isSecureContext) {{
      navigator.clipboard.writeText(text).then(done, function () {{ fallback(text); done(); }});
    }} else {{
      fallback(text);
      done();
    }}
  }});
}})();
/* פס שמסמן את העותק המקומי ואת שעת הבנייה שלו: מועד השינוי של הקובץ הוא שעת הבנייה. */
if (location.protocol === "file:") {{
  var lc = document.createElement("div");
  lc.className = "local-copy";
  lc.textContent = "עותק מקומי · נבנה " + new Date(document.lastModified).toLocaleString("he-IL",
    {{day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit"}});
  document.body.insertBefore(lc, document.body.firstChild);
}}
</script>
</body>
</html>
"""


LANDING = """<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Assistant:wght@400;500;600;700&family=Frank+Ruhl+Libre:wght@500;700;900&family=IBM+Plex+Mono:wght@400;500;600&display=swap">
<link rel="stylesheet" href="style.css">
</head>
<body>
<header>
  <nav><a href="#what">מה כלול</a><a href="#preview">דוגמאות</a><a class="hi" href="#request">בקשת גישה</a><a href="https://app.tlvtaseview.com">כניסה למנויים</a></nav>
  <a class="brand" href="/">{site_title}<em>מחקר יומי · הבורסה בתל אביב</em></a>
</header>
<main>
{body}
</main>
<footer>
  <b>{site_title}</b>
  <span>אין באמור ייעוץ השקעות, שיווק השקעות או המלצה לפעולה בניירות ערך.</span>
</footer>
</body>
</html>
"""


AUTH = """<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<meta name="color-scheme" content="light dark">
<title>{title}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Assistant:wght@400;500;600;700&family=Frank+Ruhl+Libre:wght@500;700;900&family=IBM+Plex+Mono:wght@400;500;600&display=swap">
<link rel="stylesheet" href="/style.css">
</head>
<body class="authpage">
<header>
  <a class="brand" href="https://tlvtaseview.com/">{site_title}<em>מחקר יומי · הבורסה בתל אביב</em></a>
</header>
<main>
{body}
</main>
<footer>
  <b>{site_title}</b>
  <span>אין באמור ייעוץ השקעות, שיווק השקעות או המלצה לפעולה בניירות ערך.</span>
</footer>
</body>
</html>
"""


def landing_facts() -> str:
    """מספרי היקף מהנתונים בפועל.

    נקראים מהאינדקסים עצמם ולא נכתבים ביד — מספר שיווקי שמתיישן גרוע
    מלא לכתוב אותו כלל, ובאתר שמוכר דיוק הוא גם סותר את עצמו.
    """
    import json as _json
    facts = []
    man = load_json(ROOT / "output" / "filings" / "manifest.json") or {}
    if man.get("total"):
        facts.append((f"{man['total']:,}", "דוחות כספיים בארכיון"))
    briefs = len(list(ROOT.glob("output/brief_*.md")))
    if briefs:
        facts.append((str(briefs), "סקירות שפורסמו"))
    reports_dir = ROOT / "output" / "reports"
    if reports_dir.is_dir():
        n = sum(1 for f in reports_dir.glob("*.jsonl")
                for l in f.read_text(encoding="utf-8").splitlines() if l.strip())
        if n:
            facts.append((f"{n:,}", "דיווחי מאיה שנקראו וסוכמו"))
    facts.append(("15", "דקות בין סריקה לסריקה"))
    return ('<div class="facts">' +
            "".join(f"<div><b>{v}</b><span>{k}</span></div>" for v, k in facts) +
            "</div>") if facts else ""


def preview_blocks(markets, te, reports, calls) -> str:
    """תצוגות מקדימות מרכיבי האתר עצמם.

    לא צילומי מסך: הרכיבים נבנים מאותן פונקציות ועם אותו CSS כמו באפליקציה,
    ולכן הם נשארים מסונכרנים לנצח ומראים את המוצר האמיתי ולא ייצוג שלו.
    """
    out = []

    def shot(label, note, inner):
        if not inner:
            return
        out.append(f'<div class="shot"><div class="shot-bar"><b>{label}</b>'
                   f'<span>{note}</span></div><div class="shot-body">{inner}</div></div>')

    shot("רצועת השווקים", "מתעדכנת בכל מהדורה",
         markets_strip(markets, te))
    shot("דיווחי מאיה", "מסוכמים אוטומטית, כולל גוף ה-PDF",
         f'<ul class="reports">{reports_rows(reports, limit=2)}</ul>' if reports else "")
    if calls:
        rows = "".join(
            f'<tr><td class="t">{c.get("time") or "—"}</td>'
            f'<td>{c.get("company") or "—"}</td>'
            f'<td class="q">{c.get("period") or ""}</td>'
            f'<td>{call_link_cell(c)}</td></tr>' for c in calls[:3])
        shot("שיחות ועידה", "קישור הכניסה נשלף מדיווח החברה",
             f'<div class="tw"><table class="calls"><thead><tr><th>שעה</th>'
             f'<th>חברה</th><th>רבעון</th><th>כניסה</th></tr></thead>'
             f'<tbody>{rows}</tbody></table></div>')
    return "".join(out)


def _isolate_signed_numbers(html_text: str) -> str:
    def fix(m):
        tag, attrs, inner = m.groups()
        inner = _SIGNED_NUM.sub(
            lambda x: f'<span dir="ltr">{x.group(1)}{x.group(2)}</span>', inner)
        return f"<{tag}{attrs}>{inner}</{tag}>"
    return _CELL.sub(fix, html_text)


_TABLE = re.compile(r"<table\b.*?</table>", re.S)


def wrap_tables(html_text: str) -> str:
    """עוטף כל טבלה בגולל אופקי משלה.

    בלי זה טבלת השווקים דוחפת את כל העמוד לרוחב במסך צר, וכל הטקסט נגלל
    לצדדים. גלילה על ה-table עצמו (display:block) שוברת את פריסת העמודות,
    ולכן העטיפה היא ב-div חיצוני.
    """
    return _TABLE.sub(lambda m: f'<div class="tw">{m.group(0)}</div>', html_text)


_H2 = re.compile(r"<h2>(.*?)</h2>", re.S)


def _slug(text: str, seen: dict) -> str:
    base = re.sub(r"<[^>]+>", "", text).strip()
    base = re.sub(r"[^\w֐-׿]+", "-", base).strip("-")[:40] or "s"
    seen[base] = seen.get(base, 0) + 1
    return base if seen[base] == 1 else f"{base}-{seen[base]}"


def render(md_text: str, with_toc: bool = False) -> str:
    """מרנדר את הברייף, ואופציונלית מוסיף ניווט סעיפים.

    הברייף הוא מסמך של אלפי תווים שנקרא בסריקה שלוש פעמים ביום. רשימת
    קפיצה לסעיפים היא ההבדל בין גלילה לחיפוש לבין הגעה ישירה למה שמעניין.
    """
    html = wrap_tables(_isolate_signed_numbers(
        markdown.markdown(md_text, extensions=MD_EXT)))
    if not with_toc:
        return html
    seen, items = {}, []

    def anchor(m):
        inner = m.group(1)
        sid = _slug(inner, seen)
        items.append((sid, re.sub(r"<[^>]+>", "", inner).strip()))
        return f'<h2 id="{sid}">{inner}</h2>'

    html = _H2.sub(anchor, html)
    if len(items) < 3:
        return html
    nav = "".join(f'<a href="#{sid}">{label}</a>' for sid, label in items)
    return f'<nav class="toc">{nav}</nav>{html}'


def _render_brief(md_text: str) -> str:
    return render(md_text, with_toc=True)


def brief_title(md_text: str, fallback: str) -> str:
    first = md_text.strip().splitlines()[0] if md_text.strip() else ""
    return first.lstrip("# ").strip() or fallback


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_published(sub: str, day: str, raw_fallback: Path):
    """תוצר ingest מ-output/<sub>/, עם נפילה ל-data/raw ואז ליום האחרון שיש.

    data/raw מוחרג מגיט, ולכן בנייה שאינה ריצת ברייף (maya-watch, כל רבע
    שעה) לא רואה אותו כלל. בלי הנפילה לאחור רצועת השווקים ופאנל
    האינדיקטורים פשוט נעלמו מהדשבורד עד ריצת הברייף הבאה.
    """
    d = load_json(ROOT / "output" / sub / f"{day}.json")
    if d:
        return d
    d = load_json(raw_fallback)
    if d:
        return d
    files = sorted((ROOT / "output" / sub).glob("*.json"), reverse=True) \
        if (ROOT / "output" / sub).is_dir() else []
    return load_json(files[0]) if files else None


# --------------------------------------------------------------------------
# מקטעי הדשבורד
# --------------------------------------------------------------------------

def sources_panel(day: str, raw_dir: Path) -> str:
    """מצב המקורות של הריצה.

    קורא מ-output/status/<date>.json ולא מ-data/raw/, כי data/raw מוחרג מגיט:
    כש-maya-watch בונה את האתר, ה-runner שלו לא ראה את קבצי הברייף כלל
    וכל המקורות הופיעו כ-✗.
    """
    st = load_json(ROOT / "output" / "status" / f"{day}.json")
    stamp = ""
    if not (st and st.get("sources")):
        # בין חצות למהדורת הבוקר עוד אין קובץ ליום החדש, ו-maya-watch בונה
        # את האתר בינתיים. נופלים לסטטוס האחרון הקיים ומסמנים את תאריכו.
        d = ROOT / "output" / "status"
        prev = sorted(d.glob("*.json"), reverse=True) if d.exists() else []
        if prev:
            st = load_json(prev[0])
            if st and st.get("date") != day:
                stamp = (f'<li class="bad" title="לא נאסף מחדש">'
                         f'<span>·</span>נכון ל-{st["date"][8:10]}/{st["date"][5:7]}</li>')
    if st and st.get("sources"):
        rows = st["sources"]
    else:                                   # נפילה לאחור: הרצה מקומית
        rows = []
        for label, fname in [("RSS", "rss.jsonl"), ("Gmail", "gmail.jsonl"),
                             ("מאיה", "maya.jsonl"), ("שווקים", "markets.json"),
                             ('רמ"י', "rmi.json"), ("Trading Economics", "te.json")]:
            p = raw_dir / fname
            rows.append({"label": label, "ok": p.exists() and p.stat().st_size > 0,
                         "detail": ""})
    cells = []
    for s in rows:
        if s.get("ok"):
            cells.append(f'<li class="ok"><span>✓</span>{s["label"]}'
                         f'<em>{s.get("detail","")}</em></li>')
        else:
            cells.append(f'<li class="bad"><span>✗</span>{s["label"]}</li>')
    return f'<ul class="sources">{"".join(cells)}{stamp}</ul>'


def fmt_value(v, is_yield: bool) -> str:
    """עיצוב לפי סדר גודל — אחרת מופיע 4,164.8701 לצד 84.7 באותה רצועה."""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    if is_yield:
        return f"{x:.3f}%"
    if abs(x) >= 1000:
        return f"{x:,.0f}"
    if abs(x) >= 10:
        return f"{x:,.2f}"
    return f"{x:,.4f}"


def markets_strip(markets: dict | None, te: dict | None = None) -> str:
    """רצועת מספרים קומפקטית — הדבר הראשון שרואים."""
    if not markets:
        return ""
    tiles = []
    # תשואת הממשלתי הישראלי מגיעה מ-TE ולא מ-markets.json, אבל מקומה כאן
    # בראש הרצועה — היא עוגן התמחור של כל סקטור הנדל"ן בכיסוי.
    il = (te or {}).get("il_gov_10y")
    if il and il.get("yield") is not None:
        ch = il.get("daily")
        cls = "flat" if not ch else ("up" if ch > 0 else "down")
        sign = "+" if (ch or 0) > 0 else ""
        tiles.append(
            f'<div class="tile {cls}"><span class="lbl">ממשלתי ישראלי 10ש</span>'
            f'<span class="val" dir="ltr">{il["yield"]:.3f}%</span>'
            f'<span class="chg" dir="ltr">{"—" if ch is None else f"{sign}{ch}"}</span></div>')
    order = ["fx_usd_ils", "fx_eur_ils", "brent", "us10y", "ta125", "ta35",
             "sp500", "nasdaq", "steel_hrc", "aluminum", "cocoa", "dry_bulk"]
    pool = {**markets.get("fx", {}), **markets.get("instruments", {})}
    for key in order:
        v = pool.get(key)
        if not v:
            continue
        ch = (v.get("changes") or {}).get("daily")
        unit = v.get("change_unit", "%")
        cls = "flat" if ch in (None, 0) else ("up" if ch > 0 else "down")
        sign = "" if ch is None else ("+" if ch > 0 else "")
        chtxt = "—" if ch is None else f"{sign}{ch}{'' if unit == 'pp' else '%'}"
        # התאריך חייב בידוד דו-כיווני: הספרות שבסוף שם המכשיר והספרות של
        # התאריך מתמזגות אחרת לריצה אחת, ו-"ת\"א-125" עם "08-14" מוצג
        # כ-"12508-14" — מספר שאינו קיים. שוליים לבדם אינם פותרים זאת.
        stale = ""
        if v.get("stale_days"):
            a = v["asof"]
            dd = f"{a[8:10]}/{a[5:7]}"
            stale = (f'<b class="asof" dir="ltr" title="הנתון האחרון מ-{dd} — '
                     f'טרם פורסמה סגירה חדשה">{dd}</b>')
        tiles.append(
            f'<div class="tile {cls}"><span class="lbl">{v["label"]}{stale}</span>'
            f'<span class="val" dir="ltr">{fmt_value(v["value"], unit == "pp")}</span>'
            f'<span class="chg" dir="ltr">{chtxt}</span></div>')
    return f'<section class="strip">{"".join(tiles)}</section>' if tiles else ""


# שווקים בעולם — התמונה שבדף הבית של Koyfin, מהמקורות שלנו (yfinance, בנק ישראל,
# Trading Economics). Koyfin עצמו אינו נמשך: סעיף 5.1 בתנאי השימוש שלו אוסר לפרסם
# את המידע לאחרים, והאתר מופץ ללקוחות (יואב, 10/11/2026).
WORLD_CARDS = [
    ("מדדים בארה\"ב", ["sp500", "ndx", "nasdaq", "dow", "rut", "vix"]),
    ("מט\"ח מול השקל", ["fx_usd_ils", "fx_eur_ils", "fx_gbp_ils", "fx_jpy_ils"]),
    ("אנרגיה ומתכות", ["brent", "wti", "natgas", "gold", "aluminum"]),
]
# השם ב-Trading Economics ולא המדינה: "US 10Y", "UK 10Y" — כך גם בקבצים שנכתבו
# לפני שנוסף שדה country (10/11/2026).
BOND_NAMES = [("israel 10y", "ישראל"), ("us 10y", "ארה\"ב"), ("germany 10y", "גרמניה"),
              ("uk 10y", "בריטניה"), ("italy 10y", "איטליה"), ("japan 10y", "יפן")]


def _asof_badge(iso: str) -> str:
    dd = f"{iso[8:10]}/{iso[5:7]}"
    return (f'<b class="asof" dir="ltr" title="הנתון האחרון מ-{dd} — '
            f'טרם פורסמה סגירה חדשה">{dd}</b>')


def _wm_card(title: str, rows: list[dict], tall: bool = False) -> str:
    """כרטיס של טבלה קטנה: שם · ערך · שינוי יומי."""
    if not rows:
        return ""
    old = [r for r in rows if r.get("stale")]
    # כמה שורות מאותו יום ישן (מדדי ארה"ב בריצת הבוקר) — תאריך אחד בכותרת ולא חמישה:
    # תאריך בכל שורה שובר את השם לשתי שורות. שורה עדכנית (VIX נסחר גם בלילה) — בלי סימון.
    one = len(old) > 1 and len({r["asof"] for r in old}) == 1
    body = []
    for r in rows:
        ch, unit = r["ch"], r["unit"]
        cls = "flat" if ch in (None, 0) else ("up" if ch > 0 else "down")
        # ספרות קבועות: "+3.4%" מעל "+3.73%" אינם מיושרים בעמודה
        chtxt = "—" if ch is None else (f"{ch:+.3f}" if unit == "pp" else f"{ch:+.2f}%")
        note = _asof_badge(r["asof"]) if r.get("stale") and not one else ""
        # bdi: "100 JPY/ILS" בתוך שורה מימין לשמאל מוצג אחרת כ-"JPY/ILS 100"
        body.append(f'<tr class="{cls}"><td class="n"><bdi>{r["label"]}</bdi>{note}</td>'
                    f'<td class="v" dir="ltr">{r["value"]}</td>'
                    f'<td class="c" dir="ltr">{chtxt}</td></tr>')
    head = _asof_badge(old[0]["asof"]) if one else ""
    return (f'<section class="wm-card{" wm-tall" if tall else ""}"><h3>{title}{head}</h3>'
            f'<table class="wm"><tbody>{"".join(body)}</tbody></table></section>')


def world_panel(markets: dict | None, te: dict | None = None) -> str:
    """שווקים בעולם: מדדי ארה"ב ו-VIX, תעודות הסקטורים, תשואות 10ש, מט"ח, אנרגיה ומתכות."""
    if not markets:
        return ""
    pool = {**markets.get("fx", {}), **markets.get("instruments", {})}

    def row(v: dict) -> dict:
        unit = v.get("change_unit", "%")
        return {"label": v["label"], "value": fmt_value(v["value"], unit == "pp"),
                "ch": (v.get("changes") or {}).get("daily"), "unit": unit,
                "asof": v.get("asof") or "", "stale": bool(v.get("stale_days"))}

    def card(title: str, keys: list[str]) -> str:
        return _wm_card(title, [row(pool[k]) for k in keys if pool.get(k)])

    def daily(v: dict) -> float:
        d = (v.get("changes") or {}).get("daily")
        return -1e9 if d is None else d

    # מהחזקה לחלשה — כך נקרא לוח סקטורים, ולא בסדר אלפביתי
    sectors = sorted((v for v in markets.get("instruments", {}).values()
                      if v.get("group") == "us_sectors"), key=lambda v: -daily(v))
    bonds = []
    for name, he in BOND_NAMES:
        # ארה"ב מ-yfinance, כמו ברצועה שלמעלה — אחרת שני מספרים שונים לאותה תשואה בעמוד
        if name == "us 10y" and pool.get("us10y"):
            bonds.append({**row(pool["us10y"]), "label": he})
            continue
        b = next((x for x in (te or {}).get("bonds") or []
                  if (x.get("name") or "").strip().lower() == name), None)
        if b and b.get("yield") is not None:
            ch = b.get("daily")
            bonds.append({"label": he, "value": f'{b["yield"]:.3f}%',
                          "ch": None if ch is None else round(ch, 3), "unit": "pp",
                          "asof": "", "stale": False})
    cards = [card(*WORLD_CARDS[0]),
             _wm_card("סקטורים בארה\"ב", [row(v) for v in sectors], tall=True),
             _wm_card("תשואות ממשלתיות 10 שנים", bonds),
             card(*WORLD_CARDS[1]), card(*WORLD_CARDS[2])]
    cards = [c for c in cards if c]
    if not cards:
        return ""
    return ('<h2>שווקים בעולם</h2>'
            f'<div class="wm-grid">{"".join(cards)}</div>'
            '<p class="wm-src">שינוי יומי; תשואות בנקודות אחוז. מקורות: yfinance (מדדים, '
            'סחורות ותעודות הסקטורים — תעודות סל של SPDR, קירוב למדד הסקטור), בנק ישראל '
            '(שערים יציגים; הין ל-100 יחידות), Trading Economics (תשואות, מלבד ארה"ב — '
            'yfinance).</p>')


def indicators_panel(te: dict | None) -> str:
    """אינדיקטורי מאקרו לישראל מ-Trading Economics, עם כיוון מול הקריאה הקודמת."""
    if not te or not te.get("indicators"):
        return ""
    rows = []
    for i in te["indicators"]:
        val, prev = i.get("value"), i.get("previous")
        arrow = ""
        if isinstance(val, (int, float)) and isinstance(prev, (int, float)):
            arrow = ('<span class="up">▲</span>' if val > prev
                     else '<span class="down">▼</span>' if val < prev else "—")
        rows.append(
            f"<tr><td>{i.get('category','')}</td>"
            f"<td dir='ltr'>{val} {i.get('unit','') or ''}</td>"
            f"<td class='imp'>{arrow}</td>"
            f"<td dir='ltr'>{prev if prev is not None else '—'}</td>"
            f"<td>{str(i.get('date') or '')[:10]}</td></tr>")
    # העטיפה ב-.tw ידנית: wrap_tables רץ רק על ה-markdown של הברייף, והפאנל
    # הזה נבנה כאן ישירות — כלומר חמק מהגולל האופקי ודחף את העמוד בנייד.
    return ('<h2>מאקרו ישראל — אינדיקטורים</h2><div class="tw"><table class="cal"><thead><tr>'
            '<th>מדד</th><th>ערך</th><th>כיוון</th><th>קודם</th><th>לתאריך</th>'
            f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def calendar_panel(te: dict | None) -> str:
    """לוח האירועים הקרובים — מ-Trading Economics, אם קיים."""
    if not te or not te.get("calendar"):
        return ""
    rows = []
    for e in sorted(te["calendar"], key=lambda x: x.get("date") or "")[:14]:
        imp = int(e.get("importance") or 0)
        dots = "●" * imp + "○" * (3 - imp)
        when = (e.get("date") or "")[:16].replace("T", " ")
        vals = " · ".join(
            f"{k}: {v}" for k, v in (("צפי", e.get("forecast")), ("קודם", e.get("previous")))
            if v not in (None, ""))
        rows.append(f"<tr><td>{when}</td><td>{e.get('country','')}</td>"
                    f"<td>{e.get('event','')}</td><td class='imp'>{dots}</td>"
                    f"<td>{vals}</td></tr>")
    return ('<h2>לוח אירועים קרוב</h2><table class="cal"><thead><tr>'
            '<th>מועד</th><th>מדינה</th><th>אירוע</th><th>חשיבות</th><th>צפי / קודם</th>'
            f'</tr></thead><tbody>{"".join(rows)}</tbody></table>')


def archive_panel(entries: list[tuple[str, str]], limit: int = 10) -> str:
    if not entries:
        return ""
    items = "\n".join(f'<li><a href="briefs/{d}.html">{t}</a></li>'
                      for d, t in entries[1:limit + 1])
    if not items:
        return ""
    return (f'<h2>ברייפים קודמים</h2><ul class="archive">{items}</ul>'
            '<p><a href="archive.html">לארכיון המלא ←</a></p>')


def load_reports(day: str | None = None) -> list[dict]:
    """סיכומי מאיה מ-output/reports/*.jsonl, החדש ביותר קודם."""
    d = ROOT / "output" / "reports"
    if not d.exists():
        return []
    files = sorted(d.glob("*.jsonl"), reverse=True)
    if day:
        files = [f for f in files if f.stem == day]
    rows = []
    for f in files[:5]:
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return sorted(rows, key=lambda x: x.get("ts") or "", reverse=True)


def _impact_link(r: dict) -> str:
    """קישור לכרטיס של הדיווח בעמוד ההשפעה על מניות, כשנותח שם."""
    a = IMPACT_LINKS.get(f"my:{r.get('id')}")
    return (f'<div class="rep-watch"><a class="im-link" href="{impact.PAGE}#{a}">'
            'מה זה עושה למניה ←</a></div>' if a else "")


def reports_rows(rows: list[dict], limit: int | None = None,
                 day_separators: bool = False) -> str:
    out, last_day = [], None
    for r in (rows[:limit] if limit else rows):
        if day_separators:
            day = (r.get("ts") or "")[:10]
            if day != last_day:
                out.append(f'<li class="daysep">{day[8:10]}/{day[5:7]}</li>')
                last_day = day
        mat = r.get("materiality") or 1
        cov = r.get("coverage") or []
        badge = ('<span class="cov">כיסוי</span>' if cov else "")
        dirc = (r.get("direction") or "").strip()
        dcls = {"חיובי": "up", "שלילי": "down"}.get(dirc, "flat")
        figs = "".join(
            f'<span class="fig"><b>{f.get("label","")}</b>{f.get("value","")}</span>'
            for f in (r.get("key_figures") or [])[:5] if isinstance(f, dict))
        aff = ", ".join(r.get("affected") or [])
        head = r.get("headline") or r.get("title") or ""
        out.append(
            f'<li class="rep m{mat}">'
            f'<div class="rep-head"><span class="t">{(r.get("ts") or "")[11:16]}</span>'
            f'<a href="{r.get("url","#")}" target="_blank" rel="noopener">'
            f'{", ".join(r.get("companies") or []) or "—"}</a>{badge}'
            f'<span class="chg {dcls}">{dirc}</span>'
            f'<span class="mat">{"●" * int(mat)}</span></div>'
            + (f'<div class="rep-hl">{head}</div>' if head else "")
            + f'<div class="rep-sum">{r.get("summary","")}</div>'
            + (f'<div class="figs">{figs}</div>' if figs else "")
            + (f'<div class="rep-ctx">מגמה: {r.get("trend") or r.get("context")}</div>'
               if (r.get("trend") or r.get("context") or "").strip() else "")
            # הניתוח הוא הסיבה שהכרטיס קיים, ולכן הוא מסומן ולא עוד פסקה
            + (f'<div class="rep-analysis"><b>מתחת למספרים</b>{r.get("analysis")}</div>'
               if (r.get("analysis") or "").strip() else "")
            + (f'<div class="rep-balance"><b>מאזן ומינוף:</b> {r.get("balance")}</div>'
               if (r.get("balance") or "").strip() else "")
            + (('<ul class="rep-flags">'
                + "".join(f"<li>{x}</li>" for x in (r.get("flags") or [])[:4] if str(x).strip())
                + "</ul>") if (r.get("flags") or []) else "")
            + (f'<div class="rep-omit"><b>מה שלא נאמר:</b> {r.get("omissions")}</div>'
               if (r.get("omissions") or "").strip() else "")
            + (f'<div class="rep-why">{r.get("why","")}</div>'
               if (r.get("why") or "").strip() not in ("", "טכני") else "")
            + (f'<div class="rep-aff"><b>נוגע ל:</b> {aff}'
               + (f' — {r.get("affected_why")}' if (r.get("affected_why") or "").strip() else "")
               + "</div>" if aff else "")
            + (f'<div class="rep-watch"><b>לעקוב:</b> {r.get("watch")}</div>'
               if (r.get("watch") or "").strip() else "")
            + _impact_link(r)
            + "</li>")
    return "".join(out)


def reports_panel(rows: list[dict]) -> str:
    if not rows:
        return ""
    lvl3 = [r for r in rows if (r.get("materiality") or 1) >= 3]
    head = (f'<h2>דיווחי מאיה — {len(rows)} סוכמו'
            + (f', {len(lvl3)} מהותיים' if lvl3 else "") + "</h2>")
    return (head + f'<ul class="reports">{reports_rows(rows, 12)}</ul>'
            '<p><a href="reports.html">כל הדיווחים ←</a></p>')


def load_news(days: int = 14) -> list[dict]:
    """חדשות מסווגות מ-output/news/*.jsonl, החדשות קודם."""
    d = ROOT / "output" / "news"
    if not d.exists():
        return []
    rows = []
    for f in sorted(d.glob("*.jsonl"), reverse=True)[:days]:
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return sorted(rows, key=lambda x: x.get("ts") or "", reverse=True)


def news_items_html(rows: list[dict], limit: int | None = None) -> str:
    out, last_day = [], None
    for r in (rows[:limit] if limit else rows):
        day = (r.get("ts") or "")[:10]
        if day != last_day:
            out.append(f'<li class="daysep">{day[8:10]}/{day[5:7]}</li>')
            last_day = day
        url = r.get("url") or ""
        # **ניוזלטר אינו קישור.** שורות שנכתבו לפני 17/11/2026 נושאות קישור לתיבת הדואר
        # של הבעלים ושורת From מלאה (ingest/gmail_pull.py); הקישור אינו נפתח לאף קורא,
        # והכתובת הייתה ב-HTML כתגית. כותרת בלי קישור, ושם הפרסום בלבד.
        if "mail.google." in url:
            url = ""
        src = r.get("source") or ""
        if src.startswith("gmail:"):
            src = "ניוזלטר: " + (src[6:].split("<")[0].strip().strip('"') or "Gmail")
        title = r.get("title", "")
        head = (f'<a href="{url}" target="_blank" rel="noopener">{title}</a>' if url
                else f'<span class="nl">{title}</span>')
        out.append(
            f'<li class="nw"><span class="t">{(r.get("ts") or "")[11:16]}</span>'
            f'{head}<span class="src">{esc(src)}</span></li>')
    return "".join(out)


# טקסט שמגיע ממודל ונכתב ל-HTML. שם חברה עם גרשיים ("אלקו בע\"מ") הוא
# הכלל ולא היוצא מן הכלל, ולכן בריחה אינה אופציונלית.
def esc(t) -> str:
    return (str(t if t is not None else "")
            .replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def load_topic_summaries() -> tuple[dict, str]:
    """סיכומי הנושאים האחרונים + התאריך שלהם, לסימון טריות בעמוד."""
    d = ROOT / "output" / "topics"
    if not d.exists():
        return {}, ""
    files = sorted(d.glob("*.json"), reverse=True)
    if not files:
        return {}, ""
    data = load_json(files[0]) or {}
    return (data.get("summaries") or {}), data.get("date", "")


def topic_summary_html(slug: str, summaries: dict, day: str) -> str:
    """תמונת המצב של הסקטור — כמה אייטמים, לא פסקה אחת.

    **זה היה "פסקה אחת דלה" בכל ענף.** העמוד הציג `summary` יחיד באורך
    2–4 משפטים ומשפט "משמעות", וזה כל מה שהיה בו. עכשיו הוא מציג את
    האייטמים שהסקירה מייצרת, כל אחד עם כותרת, גוף, החברות הנוגעות
    וכיוון ההשפעה.

    קובץ סיכום ישן מכיל רק `summary`, ולכן הוא עדיין מוצג כפי שהיה —
    אחרת העמוד היה מתרוקן עד להרצה הבאה.
    """
    s = summaries.get(slug) or {}
    items = s.get("items") or []
    lead = (s.get("lead") or s.get("summary") or "").strip()
    take = (s.get("takeaway") or "").strip()
    if not lead and not items:
        return ""
    stamp = f'<span class="stamp">סיכום ל-{day[8:10]}/{day[5:7]}</span>' if day else ""
    out = [f'<div class="topic-sum"><div class="topic-sum-head">תמונת מצב{stamp}</div>']
    if lead:
        out.append(f'<p class="topic-lead">{esc(lead)}</p>')
    for it in items:
        title = esc((it.get("title") or "").strip())
        body = esc((it.get("body") or "").strip())
        if not title and not body:
            continue
        co = esc((it.get("companies") or "").strip())
        dr = (it.get("direction") or "").strip()
        cls = {"חיובי": "up", "שלילי": "down", "מעורב": "mixed"}.get(dr, "flat")
        out.append('<div class="topic-item">')
        if title:
            out.append(f'<h3>{title}</h3>')
        if body:
            out.append(f'<p>{body}</p>')
        if co or dr:
            out.append('<p class="topic-meta">'
                       + (f'<span class="co">{co}</span>' if co else "")
                       + (f'<span class="dir {cls}">{esc(dr)}</span>' if dr else "")
                       + '</p>')
        out.append('</div>')
    if take:
        out.append(f'<p class="takeaway"><b>משמעות לכיסוי:</b> {esc(take)}</p>')
    out.append('</div>')
    return "".join(out)


def load_calls() -> list[dict]:
    data = load_json(ROOT / "output" / "calls" / "upcoming.json") or {}
    return data.get("calls") or []


def load_report_dates() -> list[dict]:
    """מועדי פרסום הדוחות מלוח האירועים של מאיה (ingest/maya_calls.py, מ-10/11/2026)."""
    data = load_json(ROOT / "output" / "calls" / "upcoming.json") or {}
    return data.get("reports") or []


def call_link_cell(c: dict, root: str = "") -> str:
    """התא שמסביר איך נכנסים לשיחה — כולל המקרים שבהם אי אפשר לדעת.

    שלושה מצבים שאסור לכווץ לאחד: קישור ודאי, קישור משוער (נמצא אצל ספק
    שאינו ברשימת המארחים המוכרים), וחוסר הכרעה — חברה שמקיימת שיחה בעברית
    ושיחה באנגלית באותו יום מפרסמת שני קישורים בדיווח אחד, והלוח אינו אומר
    איזה שייך לאיזו. שיוך שרירותי היה נותן קישור שגוי לאחת מהן.
    """
    rep = c.get("report_url")
    rep_a = f'<a class="rep-lnk" href="{rep}" target="_blank" rel="noopener">דיווח</a>' if rep else ""
    if c.get("ambiguous"):
        links = " · ".join(
            f'<a href="{u}" target="_blank" rel="noopener">קישור {i + 1}</a>'
            for i, u in enumerate((c.get("other_links") or [])[:2]))
        return f'<span class="amb">שני קישורים בדיווח:</span> {links} {rep_a}'
    if c.get("link"):
        tag = "" if c.get("link_certain") else '<span class="amb">(משוער)</span> '
        return (f'{tag}<a class="join" href="{c["link"]}" target="_blank" '
                f'rel="noopener">כניסה / הרשמה</a> {rep_a}')
    return f'<span class="none">לא פורסם קישור</span> {rep_a}'


def calls_panel(calls: list[dict], day: str) -> str:
    todays = [c for c in calls if c.get("date") == day]
    if not todays:
        return ""
    rows = "".join(
        f'<tr><td class="t">{c.get("time") or "—"}</td>'
        f'<td>{c.get("company") or "—"}</td>'
        f'<td class="q">{c.get("period") or ""}</td>'
        f'<td>{call_link_cell(c)}</td></tr>' for c in todays)
    return ('<h2>שיחות ועידה היום</h2>'
            f'<div class="tw"><table class="calls"><thead><tr><th>שעה</th><th>חברה</th>'
            f'<th>רבעון</th><th>כניסה</th></tr></thead><tbody>{rows}</tbody></table></div>'
            '<p class="stamp"><a href="calls.html">כל השיחות הקרובות →</a></p>')


def calls_page(calls: list[dict], today: str, reports: list[dict] | None = None) -> str:
    upcoming = [c for c in calls if (c.get("date") or "") >= today]
    past = [c for c in calls if (c.get("date") or "") < today]
    if not calls and not reports:
        return ('<h1>שיחות ועידה</h1><p>אין נתונים. '
                '<code>ingest/maya_calls.py</code> לא רץ עדיין.</p>')

    def call_rows(rows: list[dict]) -> str:
        return "".join(f'<tr><td class="t">{c.get("time") or "—"}</td>'
                       f'<td>{c.get("company") or "—"}</td>'
                       f'<td class="q">{c.get("period") or ""}</td>'
                       f'<td>{call_link_cell(c)}</td></tr>' for c in rows)

    # **לפי שבוע ויום: מי מפרסם דוח, ומי מקיים שיחה** (site/reportcal.py, מ-10/11/2026).
    # לכל שבוע — כפתור לתמונה בסגנון לוחות הדוחות שברשתות.
    weeks = reportcal.weeks(calls, reports or [], today)
    secs = []
    for w in weeks:
        key = "wk-" + w["start"]
        n_rep = sum(1 for d in w["days"] for it in d["items"])
        n_call = sum(1 for d in w["days"] for it in d["items"] if it["c"])
        days_html = []
        for d in w["days"]:
            if d["date"] < today:
                continue
            iso = d["date"]
            dname = reportcal.DAY_HE[date.fromisoformat(iso).weekday()]
            # שיחה בלי הודעת פרסום (co) מופיעה בטבלת השיחות שמתחת, לא ברשימת המפרסמים
            reps = [it for it in d["items"] if not it.get("co")]
            cl = sorted(d["calls"], key=lambda c: (c.get("time") or "", c.get("company") or ""))
            h = (f'<div class="rc-day"><h3>יום {dname} {iso[8:10]}/{iso[5:7]} '
                 f'<span class="au-cnt">{len(d["items"])} חברות · {len(cl)} שיחות</span></h3>')
            if reps:
                h += (f'<p class="rc-reps"><span class="rc-lbl">מפרסמים דוח כספי:</span> '
                      f'{reportcal.chips(reps)}</p>')
            if cl:
                h += ('<div class="tw"><table class="calls"><thead><tr><th>שעה</th><th>חברה</th>'
                      f'<th>רבעון</th><th>כניסה</th></tr></thead><tbody>{call_rows(cl)}</tbody></table></div>')
            days_html.append(h + "</div>")
        if not days_html:
            continue
        secs.append(f'<section class="rc-week"><div class="rc-head"><h2>שבוע {reportcal.week_range(w)}</h2>'
                    f'<span class="au-cnt">{n_rep} חברות מפרסמות · {n_call} עם שיחת ועידה</span>'
                    f'{otc.png_button("ייצוא תמונה לשבוע", key=key)}</div>'
                    f'{otc.embed(key, reportcal.image(w))}{"".join(days_html)}</section>')

    def table(rows: list[dict]) -> str:
        out, seen_day = [], None
        for c in rows:
            if c.get("date") != seen_day:
                seen_day = c.get("date")
                d = "/".join(reversed((seen_day or "").split("-")))
                out.append(f'<tr class="daysep"><td colspan="4">{d}</td></tr>')
            out.append(f'<tr><td class="t">{c.get("time") or "—"}</td>'
                       f'<td>{c.get("company") or "—"}</td>'
                       f'<td class="q">{c.get("period") or ""}</td>'
                       f'<td>{call_link_cell(c)}</td></tr>')
        return ('<div class="tw"><table class="calls"><thead><tr><th>שעה</th><th>חברה</th>'
                f'<th>רבעון</th><th>כניסה</th></tr></thead>'
                f'<tbody>{"".join(out)}</tbody></table></div>')

    n_link = sum(1 for c in upcoming if c.get("link"))
    n_rep = sum(1 for r in reports or [] if (r.get("date") or "") >= today)
    body = ('<h1>שיחות ועידה ודוחות</h1>'
            '<p class="lead">מי מפרסם דוח כספי בכל יום ומי מקיים שיחת ועידה, לפי לוח האירועים '
            'של מאיה — כולל חברות שרק הודיעו מתי יפרסמו את הדוח. קישור הכניסה לשיחה נשלף מדיווח '
            'החברה עצמו. חברה במסגרת מודגשת מקיימת גם שיחת ועידה. לכל שבוע אפשר לייצא תמונה. '
            'שיחות שכבר התקיימו — <a href="transcripts.html">סיכומי התמלילים</a>.</p>'
            f'<p class="stamp">{n_rep} מועדי פרסום קרובים · {len(upcoming)} שיחות קרובות · '
            f'{n_link} עם קישור כניסה</p>')
    body += "".join(secs) if secs else "<p>אין דוחות או שיחות קרובים.</p>"
    if past:
        body += f'<h2>שיחות שהתקיימו</h2>{table(past[::-1])}'
    body += ('<p class="fineprint">מקור: מאיה. לוח האירועים אינו כולל את קישור '
             'הכניסה — הוא מחולץ מגוף דיווח החברה, ולכן חברה שלא פרסמה קישור '
             'מסומנת ככזו במקום לנחש. חברה עם שתי שיחות באותו יום (עברית '
             'ואנגלית) מפרסמת בדרך כלל שני קישורים בדיווח אחד, ואי אפשר לדעת '
             'איזה שייך לאיזו — שניהם מוצגים. מועד הפרסום של הדוח הוא תאריך בלבד: '
             'הלוח אינו מציין שעה. בתמונת השבוע החברות מסודרות לפי שווי השוק במאיה, '
             'והלוגו נלקח מאתר החברה; חברה שהלוגו שלה לא נמצא מופיעה בשמה.</p>')
    return body + (otc.export_js() if secs else "")


TOPIC_MIN_ITEMS = 3
TOPIC_MIN_WORDS = 55


def topic_depth(pages: list[tuple[str, str]]) -> list[tuple[str, int, int]]:
    """אייטמים ומילים לאייטם — נספרים ב-HTML שנכתב לעמוד.

    **המדידה הזו חסרה כאן, ובגללה תוקן חמישה סבבים האובייקט הלא נכון.**
    `sector_depth` מודד את הסעיפים הענפיים בברייף; יואב קרא את עמודי
    הסקטור. שתי המדידות הראשונות אישרו שהכל תקין משום שהסתכלו על קובץ
    אחר לגמרי.

    **והספירה היא על ה-HTML ולא על הדאטה שהוזנה לרינדור.** אלה שני
    דברים שונים: קובץ סיכומים מלא ורינדור שנופל עליו נראים זהים
    למדידה שסופרת את הקובץ. הכלל שחוזר כאן כל הסבב הוא אותו כלל —
    מודדים את מה שהקורא רואה, לא את מה שהזנו לצינור.

    מקבלת (תווית, HTML של גוף העמוד).
    """
    out = []
    for label, html in pages:
        blocks = re.findall(r'<div class="topic-item">(.*?)</div>', html, re.S)
        if not blocks:
            lead = re.search(r'<p class="topic-lead">(.*?)</p>', html, re.S)
            n = len(re.sub(r"<[^>]+>", " ", lead.group(1)).split()) if lead else 0
            out.append((label, 0, n))
            continue
        words = []
        for blk in blocks:
            body = re.findall(r"<p>(.*?)</p>", blk, re.S)
            words.append(len(re.sub(r"<[^>]+>", " ", " ".join(body)).split()))
        out.append((label, len(blocks),
                    round(sum(words) / len(words)) if words else 0))
    return out


def topics_nav(topics: list[dict], counts: dict, current: str = "") -> str:
    links = []
    for t in topics:
        n = counts.get(t["slug"], 0)
        if not n:
            continue
        cls = ' class="cur"' if t["slug"] == current else ""
        links.append(f'<a href="topics/{t["slug"]}.html"{cls}>{t["label"]}'
                     f'<em>{n}</em></a>')
    return f'<nav class="topics">{"".join(links)}</nav>' if links else ""


# הסעיפים שדרישת העומק בהוראות חלה עליהם, והמינימום לכל אחד.
SECTOR_MIN = {
    'נדל"ן ובנייה': 6,
    "תעשייה וצריכה": 4,
    "פיננסים": 4,
    "אנרגיה ותשתיות": 4,
    "טכנולוגיה": 4,
}


def sector_depth(md: str) -> list[tuple[str, int, int, float, int]]:
    """אייטמים בסעיף, שורות גוף לאייטם, ומילים לאייטם.

    **שורות פיזיות אינן מודדות עומק.** פסקה תקינה במרקדאון נכתבת לרוב
    בשורה לוגית אחת, ולכן "0.8 שורות גוף" יכול לתאר גם אייטם רזה וגם
    אייטם מלא שנכתב ברצף. שתי המדידות הקודמות כאן טעו בדיוק כך — האחת
    ספרה כמות אייטמים, השנייה שורות — ושתיהן אישרו או פסלו בלי לגעת
    בשאלה כמה תוכן יש בפועל.

    ספירת המילים כוללת את הטקסט שאחרי הכותרת באותה שורה, כי בצורת
    התבליט הישנה שם יושב כל הגוף. אייטם בתבנית הנדרשת הוא 45–110 מילים;
    שורת תבליט טיפוסית בברייפים הישנים היא 25–45.
    """
    out = []
    cur = None
    items = 0
    bodies: list[int] = []
    words: list[int] = []
    body = 0
    wc = 0

    def flush_item():
        nonlocal body, wc
        if items:
            bodies.append(body)
            words.append(wc)
        body, wc = 0, 0

    def flush_sec():
        nonlocal cur, items, bodies, words
        if cur in SECTOR_MIN:
            avg_l = round(sum(bodies) / len(bodies), 1) if bodies else 0.0
            avg_w = round(sum(words) / len(words)) if words else 0
            out.append((cur, items, SECTOR_MIN[cur], avg_l, avg_w))
        cur, items, bodies, words = None, 0, [], []

    for line in md.split("\n"):
        h = re.match(r"^##\s+(.+?)\s*$", line)
        if h:
            flush_item()
            flush_sec()
            # גרשיים עבריים בכותרת ("## נדל״ן ובנייה") הם אותו סעיף. ב-27/11/2026 הנעילה
            # נמדדה כ"0 אייטמים בנדל"ן" כשהיו בה חמישה מלאים, כי המפתח כאן במירכאות.
            cur = h.group(1).strip().replace("״", '"')
            items = 0
            continue
        if cur not in SECTOR_MIN:
            continue
        if re.match(r"^###\s", line):
            continue
        head = re.match(r"^\s*(?:[-*]\s+)?\*\*([^*]{3,}?)\*\*(.*)$", line)
        # "בענף:" ו"בחברות:" הן שורות גוף מסומנות (CLAUDE.md, "הענף והחברות"), לא כותרת.
        if head and not head.group(1).strip().startswith(
                ("משמעות", "כיוון השפעה", "מקור", "בענף", "בחברות")):
            flush_item()
            items += 1
            # הטקסט שאחרי הכותרת באותה שורה הוא גוף לכל דבר, גם כשהוא
            # נכתב בצורת התבליט שאנחנו מנסים להחליף.
            wc = len(re.findall(r"\S+", head.group(2)))
            continue
        if line.strip():
            body += 1
            wc += len(re.findall(r"\S+", line))
    flush_item()
    flush_sec()
    # **סעיף שחסר כולו הוא הכשל הגדול מכולם, ולא היה נספר כלל.** מהדורת הנעילה
    # של 12/10/2026 יצאה בלי "## פיננסים" — בלי בנקים, ביטוח ואשראי — והבדיקה,
    # שעוברת רק על סעיפים שנמצאו, לא התריעה. סעיף חסר נרשם כאן כאפס אייטמים.
    seen = {sec for sec, *_ in out}
    out += [(sec, 0, need, 0.0, 0) for sec, need in SECTOR_MIN.items() if sec not in seen]
    return out


def _costs_notice() -> None:
    """עלות המודל של היום לפי עבודה, מ-output/costs/<יום>.jsonl.

    **בלי זה אין דרך לדעת לאן הלך הכסף.** הברייף והסיכומים לא דיווחו על עלותם
    כלל, והסימן הראשון לחריגה היה שהיתרה נגמרה והאתר נעצר.
    """
    import collections
    day = date.today().isoformat()
    path = ROOT / "output" / "costs" / f"{day}.jsonl"
    if not path.exists():
        return
    by_job: dict[str, float] = collections.defaultdict(float)
    n = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        by_job[str(r.get("job") or "אחר")] += float(r.get("usd") or 0)
        n += 1
    if not by_job:
        return
    total = sum(by_job.values())
    parts = " · ".join(f"{j} ${v:.2f}" for j, v in sorted(by_job.items(), key=lambda x: -x[1]))
    print(f"::notice::עלות מודל היום ({day}): ${total:.2f} ב-{n} קריאות — {parts}")
    import os
    if total > float(os.environ.get("COST_ALERT_USD") or 25):
        print(f"::warning title=עלות המודל חורגת::${total:.2f} היום, מעל הסף. "
              "הפירוט ב-output/costs/ בריפו התוכן.")


# **הפקת ברייף בלחיצה — לבעלים בלבד.** הפקד מוסתר כברירת מחדל ונחשף רק אחרי
# ש-/api/brief אישר בעלות; בלי אישור אין כפתור, ובלי אסימון הפעלה הכפתור אומר
# מה להגדיר. ההרשאה נאכפת בשרת, לא כאן — ההסתרה היא נוחות ולא הגנה.
RUN_BRIEF = """<section class="runbrief" id="runbrief" hidden>
  <label for="rb-ed">ברייף ורענון כל האתר</label>
  <select id="rb-ed"></select>
  <button type="button" id="rb-go">הפק</button>
  <span class="msg" id="rb-msg"></span>
</section>
<script>
(function () {
  "use strict";
  var box = document.getElementById("runbrief");
  if (!box) { return; }
  var sel = document.getElementById("rb-ed"), go = document.getElementById("rb-go"),
      msg = document.getElementById("rb-msg");
  function say(t, cls) { msg.textContent = t || ""; msg.className = "msg" + (cls ? " " + cls : ""); }
  fetch("/api/brief", { headers: { Accept: "application/json" }, credentials: "same-origin" })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (d) {
      if (!d || !d.owner) { return; }
      (d.editions || []).forEach(function (e) {
        var o = document.createElement("option");
        o.value = e.value; o.textContent = e.label; sel.appendChild(o);
      });
      box.hidden = false;
      if (!d.ready) { go.disabled = true; say(d.setup || "לא הוגדר אסימון הפעלה", "warn"); }
      else if (d.mode === "queued") { say("הבקשה תיתבע " + (d.wait || "בפעימה הקרובה") + " — להתחלה מיידית נדרש אסימון", "warn"); }
    })
    .catch(function () { /* לא בעלים, או אין רשת — הפקד פשוט אינו מוצג */ });
  go.addEventListener("click", function () {
    go.disabled = true;
    say("מפעיל…");
    fetch("/api/brief", {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ edition: sel.value })
    }).then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        say(res.d.message || res.d.error || (res.ok ? "הופעל" : "נכשל"), res.ok ? "ok" : "warn");
        setTimeout(function () { go.disabled = false; }, res.ok ? 60000 : 3000);
      })
      .catch(function () { say("הבקשה נכשלה", "warn"); go.disabled = false; });
  });
})();
</script>"""


def main() -> int:
    cfg = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    site_title = cfg.get("site", {}).get("title", "TLV TASE View")
    topics = cfg.get("topics") or []

    # שלוש מהדורות ביום: brief_<date>.md (בוקר, שם היסטורי) ו-brief_<date>-<edition>.md.
    # המיון הוא לפי (תאריך, סדר המהדורה) כדי שהחדשה ביותר תהיה ראשונה.
    # סדר כרונולוגי בתוך היום: מהדורת הלילה נכתבת ב-00:00 ולכן היא הראשונה,
    # לא האחרונה. מיון הפוך שהניח night>morning הציג ברייף ישן כעדכני ביותר.
    ED_ORDER = {"night": 0, "": 1, "morning": 1, "midday": 2, "close": 3}
    ED_HE = {"": "בוקר", "morning": "בוקר", "midday": "צהריים", "close": "נעילה", "night": "לילה"}
    found = []
    for f in ROOT.glob("output/brief_*.md"):
        m = re.match(r"brief_(\d{4}-\d{2}-\d{2})(?:-(morning|midday|close|night))?\.md$", f.name)
        if m:
            found.append((m.group(1), ED_ORDER.get(m.group(2) or "", 0), m.group(2) or "", f))
    found.sort(key=lambda x: (x[0], x[1]), reverse=True)
    briefs = [f for _, _, _, f in found]
    if briefs:
        # נמדד על הברייף העדכני ביותר בלבד — הוא זה שהקורא רואה.
        try:
            _depth = sector_depth(briefs[0].read_text(encoding="utf-8"))
        except OSError:
            _depth = []
        if _depth:
            # **מספר בלי שם הקובץ אינו ניתן לאימות.** ביום שיש בו שלוש
            # מהדורות, המיון בוחר אחת מהן — ומדידה שחוזרת זהה אחרי הפקה
            # חדשה נראית כאילו התיקון לא תפס, בזמן שהיא פשוט נמדדה על
            # קובץ אחר. שם הקובץ מסיר את הספק.
            print(f"::notice::עומק הסעיפים הענפיים ב-{briefs[0].name} "
                  "(אייטמים · שורות גוף · מילים לאייטם): "
                  + " · ".join(f"{n} {c}×{a}ש׳×{w}מ׳"
                               for n, c, _, a, w in _depth))
            _few = [f"{n} {c}/{mn} אייטמים" for n, c, mn, _, _w in _depth if c < mn]
            # **המילים הן המדד, לא השורות.** אייטם בתבנית הנדרשת הוא
            # 45 מילים ומעלה; שורת תבליט טיפוסית קצרה מזה בהרבה.
            _thin = [f"{n} {w} מילים" for n, c, _, _a, w in _depth if c and w < 55]
            if _few or _thin:
                print("::warning title=סעיפים ענפיים מתחת לרף::"
                      + " · ".join(_few + _thin)
                      + " — הרף: 5 אייטמים בנדל\"ן ובנייה, 3 בשאר, "
                        "ו-55 מילים ומעלה לכל אייטם.")
    slugs = {f: (d + ("-" + e if e else "")) for d, _, e, f in found}
    ed_of = {f: ED_HE.get(e, "בוקר") for d, _, e, f in found}

    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "briefs").mkdir(parents=True)
    shutil.copy(STYLE, OUT / "style.css")
    # הלוגו של החשבון לתמונות הייצוא (export_card.js, emblem) — באותו מקור כמו העמוד,
    # כדי שהקנבס לא "יוכתם" ויוכל לייצא.
    shutil.copy(STYLE.parent / "brand.jpg", OUT / "brand.jpg")

    # **השפעה על מניות נטען לפני כל העמודים** — הכותרות, הדיווחים והרגולציה מקשרים
    # לכרטיס של אותו אירוע ("מה זה עושה למניה ←"), ועמוד הבית מציג את הבולטים.
    _imp = impact.load()
    IMPACT_LINKS.clear()
    IMPACT_LINKS.update(impact.links(_imp))
    digest.IMPACT = IMPACT_LINKS
    gov.IMPACT = IMPACT_LINKS

    # --- עמודי נושאים -----------------------------------------------------
    news = load_news()
    calls = load_calls()
    # מאותחלים כאן ולא בענף: עמוד הנחיתה נבנה גם בפריסה שאין בה
    # ברייפים, ובלי האתחול הוא נופל על משתנה לא מוגדר.
    markets = te = None
    all_reports = []
    topic_sums, topic_sums_day = load_topic_summaries()
    counts = {}
    for r in news:
        for s in r.get("topics") or []:
            counts[s] = counts.get(s, 0) + 1
    (OUT / "topics").mkdir(exist_ok=True)
    _built_topics, _topic_pages = [], []
    for tp in topics:
        rows = [r for r in news if tp["slug"] in (r.get("topics") or [])]
        if not rows:
            continue
        comps = ", ".join(tp.get("companies") or [])
        body = (f'<h1>{tp["label"]}</h1>'
                + (f'<p class="stamp">חברות כיסוי שנוגעות בנושא: {comps}</p>' if comps else "")
                + f'<p class="stamp">{len(rows)} אייטמים מ-14 הימים האחרונים</p>'
                + topics_nav(topics, counts, tp["slug"]).replace('topics/', '')
                + topic_summary_html(tp["slug"], topic_sums, topic_sums_day)
                + f'<ul class="news">{news_items_html(rows)}</ul>')
        (OUT / "topics" / f'{tp["slug"]}.html').write_text(
            PAGE.format(title=f'{tp["label"]} · {site_title}', site_title=site_title,
                        root="../", body=body), encoding="utf-8")
        _built_topics.append(tp)
        _topic_pages.append((tp["label"], body))

    if _built_topics:
        _td = topic_depth(_topic_pages)
        print(f"::notice::עומק עמודי הסקטור (סיכום מ-{topic_sums_day or 'אין קובץ'}, "
              f"{len(_built_topics)} עמודים): "
              + " · ".join(f"{n} {c}×{w}מ׳" for n, c, w in _td))
        # **קובץ סיכום ישן מרנדר בלי להיכשל.** load_topic_summaries בוחר
        # את הקובץ החדש ביותר שקיים, ולכן כשל של summarize_topics.py
        # מציג את הסיכום של אתמול — או של לפני חודש — בעמוד שנראה תקין
        # לגמרי. הפער בין תאריך הסיכום להיום הוא הסימן היחיד לכך.
        _stale = 0
        if topic_sums_day:
            try:
                _stale = (date.today() - date.fromisoformat(topic_sums_day)).days
            except ValueError:
                _stale = 0
        _msgs = []
        if not topic_sums:
            _msgs.append("אין קובץ סיכומים כלל — כל עמודי הסקטור הם רשימת "
                         "כותרות בלי תמונת מצב")
        elif _stale > 1:
            _msgs.append(f"הסיכום האחרון הוא מ-{topic_sums_day}, לפני {_stale} ימים "
                         "— summarize_topics.py לא כתב קובץ חדש")
        _thin = [f"{n} {c} אייטמים" for n, c, _w in _td if c < TOPIC_MIN_ITEMS]
        _short = [f"{n} {w} מילים" for n, c, w in _td
                  if c >= TOPIC_MIN_ITEMS and w < TOPIC_MIN_WORDS]
        _missing = [tp["label"] for tp in _built_topics
                    if not (topic_sums.get(tp["slug"]) or {})]
        if _missing:
            _msgs.append("בלי סיכום: " + ", ".join(_missing))
        if _thin or _short:
            _msgs.append(" · ".join(_thin + _short))
        if _msgs:
            print("::warning title=עמודי סקטור מתחת לרף::" + " — ".join(_msgs)
                  + f" (הרף: {TOPIC_MIN_ITEMS} אייטמים ו-{TOPIC_MIN_WORDS} "
                    "מילים לאייטם).")

    entries = []
    for p in briefs:
        slug = slugs[p]
        md_text = p.read_text(encoding="utf-8")
        title = brief_title(md_text, f"ברייף {slug}")
        (OUT / "briefs" / f"{slug}.html").write_text(
            PAGE.format(title=title, site_title=site_title, root="../", body=_render_brief(md_text)),
            encoding="utf-8")
        entries.append((slug, f"{title}" if ed_of[p] in title else f"{title} · {ed_of[p]}"))

    if entries:
        latest_slug, latest_title = entries[0]
        latest_date = latest_slug[:10]
        raw_dir = ROOT / "data" / "raw" / latest_date
        markets = load_published("markets", latest_date, raw_dir / "markets.json")
        te = load_published("te", latest_date, raw_dir / "te.json")
        reports = load_reports()
        # חותמת לפי תאריך הברייף ולא לפי שעת הבנייה: בנייה חוזרת בלי ברייף חדש
        # הייתה מציגה "עודכן עכשיו" מעל תוכן של אתמול.
        d_disp = f"{latest_date[8:10]}/{latest_date[5:7]}/{latest_date[:4]}"
        age = (datetime.now().date() - datetime.strptime(latest_date, "%Y-%m-%d").date()).days
        # "בן 1 ימים" אינו עברית. שתי הצורות הראשונות מיוחדות.
        age_he = {1: "מאתמול", 2: "בן יומיים"}.get(age, f"בן {age} ימים")
        stale_note = "" if age <= 0 else f' <b class="stale">ברייף {age_he}</b>'
        body = "\n".join(filter(None, [
            f'<div class="dash-head"><h1>{latest_title}</h1>'
            f'<span class="stamp">ברייף ל-{d_disp}{stale_note} · נבנה {datetime.now():%d/%m %H:%M}</span></div>',
            RUN_BRIEF,
            sources_panel(latest_date, raw_dir),
            topics_nav(topics, counts),
            markets_strip(markets, te),
            reports_panel(reports),
            impact.home(_imp),
            calls_panel(calls, date.today().isoformat()),
            world_panel(markets, te),
            indicators_panel(te),
            calendar_panel(te),
            '<hr class="sep">',
            _render_brief(briefs[0].read_text(encoding="utf-8")),
            '<hr class="sep">',
            archive_panel(entries),
        ]))
    else:
        latest_title = site_title
        body = "<p>אין עדיין ברייפים ב-output/.</p>"

    (OUT / "index.html").write_text(
        PAGE.format(title=latest_title, site_title=site_title, root="", body=body),
        encoding="utf-8")

    items = "\n".join(f'<li><a href="briefs/{d}.html">{t}</a></li>' for d, t in entries)
    (OUT / "archive.html").write_text(
        PAGE.format(title=f"ארכיון · {site_title}", site_title=site_title, root="",
                    body=f'<h1>ארכיון</h1><ul class="archive">{items}</ul>'
                         if items else "<h1>ארכיון</h1><p>ריק.</p>"),
        encoding="utf-8")

    all_reports = load_reports()
    if all_reports:
        lvl3 = [r for r in all_reports if (r.get("materiality") or 1) >= 3]
        cov = [r for r in all_reports if r.get("coverage")]
        comps = len({c for r in all_reports for c in (r.get("companies") or [])})
        head = (
            '<h1>דיווחים וסיכומי דוחות</h1>'
            '<p class="stamp">כל דיווח מהותי שמתפרסם במאיה — <b>מכל חברה נסחרת</b>, '
            'לא רק מחברות הכיסוי. הניטור רץ כל רבע שעה בשעות המסחר, מוריד את גוף '
            'הדוח (כולל ה-PDF המצורף) ומסכם אותו.</p>'
            f'<p class="stamp">{len(all_reports)} דיווחים · {comps} חברות · '
            f'{len(lvl3)} ברמת מהותיות 3 · {len(cov)} של חברות כיסוי</p>')
        body = head
        if lvl3:
            body += ('<h2>מהותיים</h2>'
                     f'<ul class="reports">{reports_rows(lvl3, day_separators=True)}</ul>')
        rest = [r for r in all_reports if (r.get("materiality") or 1) < 3]
        if rest:
            body += ('<h2>שאר הדיווחים</h2>'
                     f'<ul class="reports">{reports_rows(rest, day_separators=True)}</ul>')
    else:
        body = ('<h1>דיווחים וסיכומי דוחות</h1>'
                '<p>אין עדיין סיכומים. הניטור רץ בשעות המסחר, שני–שישי.</p>')
    (OUT / "reports.html").write_text(
        PAGE.format(title=f"דיווחים וסיכומי דוחות · {site_title}",
                    site_title=site_title, root="", body=body), encoding="utf-8")

    # --- עמודי חיפוש -------------------------------------------------------
    # פרגמנטים סטטיים עם ה-JS שלהם, נעטפים ב-PAGE כדי לשמור ניווט ועיצוב אחידים.
    # ה-JS מכיל סוגריים מסולסלים, אבל הוא נכנס כערך ל-format ולא עובר עיבוד שני.
    # אינדקס הדוחות נטען ע"י filings.html מהדפדפן, ולכן חייב להיפרס לצד הדף.
    filings_src = ROOT / "output" / "filings"
    if filings_src.is_dir():
        shutil.copytree(filings_src, OUT / "filings")
        # הסקירות נשמרות כ-markdown ומרונדרות כאן ל-HTML. רינדור בדפדפן
        # היה מחייב ספריית markdown בצד הלקוח בשביל טבלת המספרים, ו-
        # wrap_tables — שנותן לה גלילה במובייל — רץ ממילא רק כאן.
        # מפת הדוחות שמותר לסקור לפי דרישה. ה-Function קוראת ממנה את
        # נתיב ה-PDF ואת שם החברה, ולכן היא גם מה שאוכף שרק דוח כספי של
        # חברת כיסוי יכול להוציא כסף — הדפדפן שולח מזהה, לא נתיב.
        try:
            sys.path.insert(0, str(ROOT / "ingest"))
            from _filings import reviewable
            pdfmap = {}
            _all_filings = []
            for f in sorted((ROOT / "output" / "filings").glob("[0-9][0-9][0-9][0-9].jsonl")):
                for line in f.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    r = json.loads(line)
                    _all_filings.append(r)
                    if reviewable(r):
                        m = {"p": r["p"], "d": r.get("d"), "t": r.get("t"),
                             "c": r.get("c")}
                        # pv — הקובץ שונה ממה שהכלל הישן בחר, ולכן ה-Function
                        # לא תגיש סקירה שנשמרה לפני התיקון; n — שם הקובץ,
                        # כדי שהמודל ידע מה קיבל כשיש בדיווח כמה קבצים.
                        if r.get("pv"):
                            m["pv"] = r["pv"]
                        if r.get("pn"):
                            m["n"] = r["pn"]
                        pdfmap[str(r["id"])] = m
            (OUT / "filings" / "pdfmap.json").write_text(
                json.dumps(pdfmap, ensure_ascii=False), encoding="utf-8")
            # **מונה שאומר מה נכנס בפועל.** "נבנה בהצלחה" אינו מבטיח
            # שהאינדקס עדכני — הוא היה ירוק גם כשהדוחות לא נשמרו כלל.
            newest = max((r.get("d") or "" for r in _all_filings), default="—")
            print(f"::notice::אינדקס הדוחות: {len(_all_filings):,} דיווחים, "
                  f"האחרון {newest} · מהם ניתנים לסקירה {len(pdfmap):,}")
        except Exception as e:  # noqa: BLE001
            print(f"  ::warning::מפת הדוחות לא נבנתה ({type(e).__name__}) — "
                  f"סקירה לפי דרישה לא תעבוד")

        rev = OUT / "filings" / "reviews"
        if rev.is_dir():
            n = nx = 0
            # פוסט ל-X לבעלים בסוף הסקירה (scripts/x_threads.py). הסקירה נטענת לעמוד
            # הדוחות בלחיצה, ולכן החשיפה לבעלים נעשית שם אחרי ההכנסה (pages/filings.html)
            posts = share.load_posts(ROOT / "output" / "x" / "filings.json")
            for md in rev.glob("*.md"):
                body = md.read_text(encoding="utf-8")
                # שורת המטא הראשונה היא הערת HTML ואינה חלק מהסקירה
                if body.startswith("<!--"):
                    body = body.split("-->", 1)[-1].lstrip()
                post = share.post_block(f"xf-{md.stem}", posts.get(md.stem), ["הדוח במאיה"])
                nx += bool(post)
                md.with_suffix(".html").write_text(render(body) + post, encoding="utf-8")
                md.unlink()
                n += 1
            print(f"  סקירות דוחות: {n}, מהן עם פוסט ל-X: {nx}")

    frag = PAGES / "landing.html"
    if frag.exists():
        upcoming = [c for c in calls if (c.get("date") or "") >= date.today().isoformat()]
        body = (frag.read_text(encoding="utf-8")
                .replace("{previews}", preview_blocks(markets, te, all_reports or [], upcoming))
                .replace("{facts}", landing_facts()))
        (OUT / "landing.html").write_text(
            LANDING.format(title=f"{site_title} · מחקר יומי על הבורסה בתל אביב",
                           desc="שלוש סקירות ביום על הבורסה בתל אביב, ניטור דיווחי "
                                "מאיה, חיפוש דוחות כספיים ועסקאות נדל\"ן.",
                           site_title=site_title, body=body),
            encoding="utf-8")

    frag = PAGES / "login.html"
    if frag.exists():
        (OUT / "login.html").write_text(
            AUTH.format(title=f"כניסה · {site_title}", site_title=site_title,
                        body=frag.read_text(encoding="utf-8")),
            encoding="utf-8")

    for name, title in (("deals", "חיפוש עסקאות נדל\"ן"),
                        ("filings", "חיפוש דוחות כספיים"),
                        ("account", "החשבון שלי")):
        frag = PAGES / f"{name}.html"
        if frag.exists():
            (OUT / f"{name}.html").write_text(
                PAGE.format(title=f"{title} · {site_title}", site_title=site_title,
                            root="", body=frag.read_text(encoding="utf-8")),
                encoding="utf-8")

    # נתוני הלמ"ס: מדדים, לוח פרסומים, הודעות והניתוחים שלהן. הנתונים
    # מגיעים מצנרת cbs-watch; העמוד נבנה בכל בנייה, כך שכל צנרת שפורסת
    # מציגה את הגרסה האחרונה שנשמרה בריפו התוכן.
    _cbs = cbsdata.load()
    (OUT / "cbs.html").write_text(
        PAGE.format(title=f'נתוני הלמ"ס · {site_title}', site_title=site_title,
                    root="", body=cbsdata.page(_cbs)),
        encoding="utf-8")
    for _line in cbsdata.report(_cbs):
        print(_line)

    # גיליון ענף הרכב: כותרות ומגמות מישראל ומהעולם, דרך החברות בשרשרת.
    # הנתונים מצנרת auto-watch; כמו עמוד הלמ"ס, נבנה בכל בנייה.
    _auto = autonews.load()
    (OUT / "auto.html").write_text(
        PAGE.format(title=f"ענף הרכב · {site_title}", site_title=site_title,
                    root="", body=autonews.page(_auto)),
        encoding="utf-8")
    for _line in autonews.report(_auto):
        print(_line)

    # עמודי הרגולציה: 17 משרדים ורשויות, ועמוד ראשי שמרכז אותם (site/gov.py)
    _gov = gov.load()
    (OUT / gov.HUB).write_text(
        PAGE.format(title=f"רגולציה · {site_title}", site_title=site_title, root="",
                    body=gov.hub(_gov)),
        encoding="utf-8")
    for _o in _gov["cfg"].get("offices") or []:
        (OUT / _o["page"]).write_text(
            PAGE.format(title=f"{_o['name']} · {site_title}", site_title=site_title,
                        root="", body=gov.page(_gov, _o["key"])),
            encoding="utf-8")
    for _line in gov.report(_gov):
        print(_line)

    # השפעה על מניות: מה דיווח, ידיעה או החלטת רגולטור עושים למניה מסוימת (site/impact.py)
    (OUT / impact.PAGE).write_text(
        PAGE.format(title=f"השפעה על מניות · {site_title}", site_title=site_title,
                    root="", body=impact.page(_imp)),
        encoding="utf-8")
    for _line in impact.report(_imp):
        print(_line)

    # עמוד הכותרות: מה מהותי מהחדשות בארץ ובעולם, כל שלוש שעות (site/digest.py)
    _dg = digest.load()
    (OUT / "headlines.html").write_text(
        PAGE.format(title=f"כותרות · {site_title}", site_title=site_title,
                    root="", body=digest.page(_dg)),
        encoding="utf-8")
    for _line in digest.report(_dg):
        print(_line)

    # עמוד הסחורות: מחירים לפי אזור, עקומי חוזים, דשנים, עסקאות וחברות.
    # הנתונים מצנרת commodities-watch; נבנה בכל בנייה, כמו גיליון הרכב.
    _commod = commodities.load()
    (OUT / "commodities.html").write_text(
        PAGE.format(title=f"סחורות · {site_title}", site_title=site_title,
                    root="", body=commodities.page(_commod)),
        encoding="utf-8")
    for _line in commodities.report(_commod):
        print(_line)

    # רשימת הכיסוי. הרשימה עצמה היא HTML מלא ונקראת גם בלי JS; עמודת
    # החשיבות נטענת בדפדפן מ-/api/importance ומוצגת לבעלים בלבד.
    _cov = coverlist.load()
    (OUT / "coverage.html").write_text(
        PAGE.format(title=f"רשימת הכיסוי · {site_title}", site_title=site_title,
                    root="", body=coverlist.page(_cov)),
        encoding="utf-8")
    _cos = _cov.get("companies") or []
    _nomaya = [c.get("name_he") or "?" for c in _cos if not c.get("maya_company_id")]
    print(f"::notice::רשימת הכיסוי: {len(_cos)} חברות")
    _costs_notice()
    if _nomaya:
        # maya_pull ו-maya_watch מדלגים בשקט על חברה בלי מזהה מאיה, ולכן
        # החוסר נאמר כאן — אחרת חברה חדשה פשוט אינה מקבלת דיווחים.
        print("::warning title=חברות כיסוי בלי מזהה מאיה::"
              + ", ".join(_nomaya[:15])
              + (f" ועוד {len(_nomaya) - 15}" if len(_nomaya) > 15 else "")
              + " — הדיווחים שלהן אינם נמשכים. להריץ ingest/resolve_tase_ids.py.")

    _nadlan_rows = nadlan.load()
    (OUT / "nadlan.html").write_text(
        PAGE.format(title=f"שוק הדיור · {site_title}", site_title=site_title,
                    root="", body=nadlan.page(_nadlan_rows)),
        encoding="utf-8")

    # שתי שכבות בעמוד אחד: הסקירה של הבורסה נותנת שלמות, מאיה נותנת
    # זהויות. הפרדתן לשני עמודים הייתה מחייבת את הקורא להצליב בעצמו.
    yr = str(date.today().year)
    _otc_rows = otc.load()
    # אותן רשומות משמשות פעמיים: כגוף הסעיף של מאיה, וכמקור הזהויות
    # לתקציר לציוץ — סקירת הבורסה עצמה אינה נושאת שמות.
    _off_rows = offex.load_offex()
    # עסקאות מתואמות מ-GTO (ingest/gto_pull.py, רץ מקומית) — לשוניות באותו עמוד.
    _jumbo_rows = jumbo.load()
    (OUT / "offex.html").write_text(
        PAGE.format(title=(f"עסקאות מחוץ לבורסה{' ומתואמות' if _jumbo_rows else ''}"
                           f" · {site_title}"), site_title=site_title,
                    root="", body=otc.page(_otc_rows,
                                           offex.page(_off_rows, yr, head=False),
                                           yr, _off_rows, _jumbo_rows)),
        encoding="utf-8")
    # **מה נבנה בפועל, ולא רק שהבנייה הצליחה.** העמוד הזה נראה תקוע
    # במשך ימים בזמן שהקובץ היה מעודכן, כי היום הפתוח לא רונדר. שורה
    # שאומרת איזה יום נמצא בקובץ ואיזה יום מוצג הופכת את הפער הזה לגלוי
    # מיד, בלי גישה ללוגים ובלי לפתוח את העמוד עצמו.
    if _otc_rows:
        _a = otc.analyse(_otc_rows, yr)
        _open = "כן" if _a["latest"] != _a["ref"] else "אין יום פתוח"
        print(f"::notice::עסקאות מחוץ לבורסה: היום האחרון בקובץ {_a['latest']}, "
              f"היום השלם האחרון {_a['ref']}, סעיף יום פתוח: {_open}")
    else:
        print("::warning::עסקאות מחוץ לבורסה: הקובץ ריק")
    # **המתואמות נאספות במחשב מקומי ולא בענן**, ולכן הן יכולות להתיישן בשקט
    # כשהמחשב כבוי. השורה הזו אומרת מתי נאספו לאחרונה.
    if _jumbo_rows:
        _jl = max(r["date"] for r in _jumbo_rows)
        _jd = [r for r in _jumbo_rows if r["date"] == _jl]
        print(f"::notice::עסקאות מתואמות: היום האחרון {_jl} "
              f"({'סיום מסחר' if all(r.get('final') for r in _jd) else 'חלקי'}), "
              f"{len(_jd)} ניירות, {sum(r['value'] for r in _jd) / 1e6:,.1f} מ׳ ₪")
    else:
        print("::notice::עסקאות מתואמות: אין נתונים (output/jumbo ריק) — הלשוניות אינן מוצגות")

    # לוגואים של החברות לתמונת השבוע (ingest/logos_pull.py) — באותו מקור כמו העמוד, כדי
    # שהקנבס לא "יוכתם" ויוכל לייצא. בלי המניפסט: כתובות המקור אינן צריכות להיות באתר.
    _logos = ROOT / "output" / "logos"
    if _logos.is_dir():
        shutil.copytree(_logos, OUT / "logos", dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("manifest.json"))
    (OUT / "calls.html").write_text(
        PAGE.format(title=f"שיחות ועידה ודוחות · {site_title}", site_title=site_title,
                    root="", body=calls_page(calls, date.today().isoformat(), load_report_dates())),
        encoding="utf-8")

    # שכבת ה-JSON של שרת ה-MCP (site/functions/api/mcp/). נבנית מאותם
    # אובייקטים שהעמודים נבנו מהם, ולכן הכלי והאתר אומרים אותו דבר.
    _ed_raw = {f: e for _d, _o, e, f in found}
    _mcp_counts = mcp_data.export(
        OUT,
        briefs=[(slugs[p], _ed_raw[p], entries[i][1], p) for i, p in enumerate(briefs)],
        markets=markets, te=te, reports=all_reports or [], calls=calls,
        coverage=_cov, nadlan_rows=_nadlan_rows, otc_rows=_otc_rows,
        offex_rows=_off_rows, jumbo_rows=_jumbo_rows,
        topic_sums=topic_sums, topic_day=topic_sums_day, topics_cfg=topics,
        digest=_dg, cbs=_cbs, commod=_commod)
    print("::notice::שכבת ה-MCP: "
          + " · ".join(f"{k} {v}" for k, v in _mcp_counts.items()))

    # התמלילים והלוח הם שני חצאים של אותו נושא: הלוח אומר מתי, התמליל
    # אומר מה נאמר. הופרדו לשני עמודים כי הלוח נצרך לפני השיחה והתמליל
    # אחריה, ואיחודם היה מציג לקורא חצי לא רלוונטי בכל פעם.
    tr_rows = transcripts.load()
    cr_rows = callreviews.load()
    (OUT / "transcripts.html").write_text(
        PAGE.format(title=f"תמלולי שיחות משקיעים · {site_title}",
                    site_title=site_title, root="",
                    body=transcripts.index(tr_rows)),
        encoding="utf-8")

    # עמוד לכל שיחה. root="../" כי הם יושבים בתת-תיקייה, והניווט העליון
    # חייב להמשיך להצביע לשורש.
    if tr_rows:
        (OUT / "transcripts").mkdir(exist_ok=True)
        for fname, title, tbody in transcripts.pages(tr_rows, render, callreviews.by_did(cr_rows)):
            (OUT / "transcripts" / fname).write_text(
                PAGE.format(title=f"{title} · {site_title}",
                            site_title=site_title, root="../", body=tbody),
                encoding="utf-8")
        print(f"::notice::תמלולי שיחות שנבנו לאתר: {len(tr_rows)}")

    # דוח ושיחה: הסקירה המשולבת של הדוח ושל שיחת הוועידה (ingest/call_reviews.py).
    # נבנה תמיד, גם ריק, כדי שהקישור בניווט לא יוביל ל-404 לפני הסקירה הראשונה.
    (OUT / "results.html").write_text(
        PAGE.format(title=f"דוח ושיחה · {site_title}", site_title=site_title, root="",
                    body=callreviews.index(cr_rows)),
        encoding="utf-8")
    if cr_rows:
        (OUT / "results").mkdir(exist_ok=True)
        for fname, title, cbody in callreviews.pages(cr_rows, render):
            (OUT / "results" / fname).write_text(
                PAGE.format(title=f"{title} · {site_title}",
                            site_title=site_title, root="../", body=cbody),
                encoding="utf-8")
        print(f"::notice::דוח ושיחה: {len(cr_rows)} סקירות, "
              f"{sum(1 for r in cr_rows if callreviews.post(r))} עם פוסט ל-X")

    # השיחות של הבעלים עם חברות — הקלטות שתומללו במחשב שלו. נבנה תמיד, גם ריק,
    # כדי שהקישור בניווט לא יוביל ל-404 לפני ההקלטה הראשונה. **לבעלים בלבד**:
    # השער ב-functions/_middleware.js. הלוג ציבורי — ולכן ספירות בלבד.
    mt_rows = meetings.load()
    (OUT / "meetings.html").write_text(
        PAGE.format(title=f"השיחות שלי · {site_title}", site_title=site_title, root="",
                    body=meetings.index(mt_rows)),
        encoding="utf-8")
    if mt_rows:
        (OUT / "meetings").mkdir(exist_ok=True)
        for fname, title, mbody in meetings.pages(mt_rows, render):
            (OUT / "meetings" / fname).write_text(
                PAGE.format(title=f"{title} · {site_title}",
                            site_title=site_title, root="../", body=mbody),
                encoding="utf-8")
        print(f"::notice::השיחות שלי: {len(mt_rows)} הקלטות, "
              f"{sum(1 for r in mt_rows if r.get('summary'))} עם סקירה")

    # מתחרים ומגמות לאחזקות התעשייתיות של הקרן (site/peers.py). נבנה תמיד, גם ריק.
    # **לבעלים בלבד** — השער ב-functions/_middleware.js. הלוג ציבורי — ולכן ספירות בלבד.
    pr = peerspage.load()
    (OUT / "peers.html").write_text(
        PAGE.format(title=f"מתחרים ומגמות · {site_title}", site_title=site_title, root="",
                    body=peerspage.index(pr)),
        encoding="utf-8")
    print(f"::notice::מתחרים ומגמות: {len(pr['cards'])} תובנות ב-{peerspage.DAYS} ימים, "
          f"{len(pr['recent'])} ידיעות מהותיות ב-48 שעות")

    # site/functions/ נשאר מחוץ ל-dist בכוונה: הוא קוד שרץ לפני כל בקשה,
    # לא נכס סטטי. העתקה לתוך תיקיית הפריסה גרמה לו להיות שניהם בו-זמנית,
    # ואז הוא הועלה כקובץ ולא הופעל. wrangler רץ מ-site/ ומוצא אותו שם.

    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    print(f"נבנה {OUT} | {len(entries)} ברייפים | "
          f"{datetime.now().isoformat(timespec='seconds')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
