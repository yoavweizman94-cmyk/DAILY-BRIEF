# -*- coding: utf-8 -*-
"""ניטור רציף של דיווחי מאיה — שולף כל דיווח חדש עם גוף הדוח.

רץ תדיר (ולא פעם ביום כמו maya_pull), ומזהה דיווחים שטרם נראו דרך
`reported_ids` ב-state.sqlite תחת המקור "maya_watch". כל דיווח חדש נשלף
עם גוף הדוח מ-mayafiles, ומסומן אם הוא מועמד לסיכום.

מדיניות הסיכום (config/sources.yaml → maya_watch):
  scope: coverage | material | all
    coverage — רק חברות הכיסוי (~14 ליום)
    material — חברות הכיסוי + טפסים מהותיים בכל הבורסה (ברירת מחדל)
    all      — כל דיווח בבורסה (~100–175 ליום; עלות LLM גבוהה משמעותית)

פלט: data/raw/<YYYY-MM-DD>/maya_new.jsonl — רק החדשים מהריצה הזו.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parent))
from _maya_api import MayaSession, BASE
from _maya_doc import fetch_text
from _state import connect, filter_new

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from summarize_reports import CATCHUP_DAYS, MAX_PER_RUN, pending_since, published_ids  # noqa: E402

IL_TZ = ZoneInfo("Asia/Jerusalem")
REPORTS = ROOT / "output" / "reports"


def window_start(now: datetime, lookback_h: int, since: str | None) -> datetime:
    """תחילת החלון: שש שעות אחורה — או הדיווח הוותיק ביותר שעוד חייב סיכום, אם הוא מוקדם
    יותר (summarize_reports.PENDING). לכל היותר CATCHUP_DAYS: תקלה ארוכה מזה אינה הופכת
    כל מחזור למשיכה של שבועות."""
    start = now - timedelta(hours=lookback_h)
    try:
        owed = datetime.fromisoformat(since) if since else None
    except ValueError:
        owed = None
    if owed is None:
        return start
    if owed.tzinfo is None:
        owed = owed.replace(tzinfo=IL_TZ)
    return max(min(start, owed), now - timedelta(days=CATCHUP_DAYS))


def load_coverage() -> dict[int, dict]:
    data = yaml.safe_load((ROOT / "config" / "companies.yaml").read_text(encoding="utf-8"))
    return {int(c["maya_company_id"]): {"name_he": c["name_he"], "sector": c.get("sector")}
            for c in data["companies"] if c.get("maya_company_id")}


def main() -> int:
    cfg = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    wcfg = cfg.get("maya_watch") or {}
    scope = wcfg.get("scope", "material")
    material_forms = set(wcfg.get("material_forms") or [])
    lookback_h = int(wcfg.get("lookback_hours", 6))

    coverage = load_coverage()
    now = datetime.now(IL_TZ)
    recent = now - timedelta(hours=lookback_h)
    since = window_start(now, lookback_h, pending_since(REPORTS))
    done = published_ids(REPORTS, now.date().isoformat())

    maya = MayaSession()
    raw = maya.reports_days(since.date(), now.date())

    fresh_window = []
    for it in raw:
        try:
            pub = datetime.fromisoformat(it["publishDate"]).replace(tzinfo=IL_TZ)
        except Exception:
            continue
        if pub >= since:
            fresh_window.append((it, pub))

    def wanted(it: dict) -> bool:
        if scope == "all":
            return True
        hit = any(c.get("companyId") in coverage for c in (it.get("companies") or []))
        return hit or (scope != "coverage" and (it.get("formId") or "").strip() in material_forms)

    con = connect()
    new_ids = filter_new(con, "maya_watch", [str(i["id"]) for i, _ in fresh_window])
    con.close()
    # **נראה אינו סוכם.** new_ids אומר מתי הדיווח נראה לראשונה; מה שנראה אתמול ולא סוכם —
    # יתרה ריקה, תקרת המחזור, חצות — נחשב "ישן" ונעלם. לכן מועמד לסיכום נבחר לפי מה
    # שפורסם בפועל. החדשים קודמים לחוב, והגוף נמשך רק למה שהמחזור הזה יכול לסכם.
    owed = [(i, p) for i, p in fresh_window if wanted(i) and str(i["id"]) not in done]
    owed.sort(key=lambda x: (x[1] < recent, x[1]))
    todo_ids = {str(i["id"]) for i, _ in owed[:MAX_PER_RUN]}
    new_items = owed + [(i, p) for i, p in fresh_window if not wanted(i) and str(i["id"]) in new_ids]

    rows, fetched = [], 0
    for it, pub in new_items:
        hits = [c for c in (it.get("companies") or []) if c.get("companyId") in coverage]
        form = (it.get("formId") or "").strip()
        summarize = wanted(it)

        text, file_url = ("", None)
        if str(it["id"]) in todo_ids:
            text, file_url = fetch_text(maya._s, it)
            fetched += 1

        rows.append({
            "id": str(it["id"]),
            "ts": pub.isoformat(timespec="seconds"),
            "title": (it.get("title") or "").strip(),
            "form_id": form,
            "is_priority": bool(it.get("isPriority")),
            "url": f"{BASE}/he/reports/{it['id']}",
            "file_url": file_url,
            "companies": [c.get("name") for c in (it.get("companies") or [])],
            "coverage": [coverage[c["companyId"]]["name_he"] for c in hits],
            "sectors": sorted({coverage[c["companyId"]]["sector"] for c in hits}),
            "summarize": summarize,
            "body": text,
        })

    out_dir = ROOT / "data" / "raw" / date.today().isoformat()
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "maya_new.jsonl"
    with path.open("a", encoding="utf-8", newline="\n") as f:   # append: מספר ריצות ביום
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    cov = sum(1 for r in rows if r["coverage"])
    print(f"נכתב {path} | חלון מ-{since:%d/%m %H:%M}: {len(fresh_window)} דיווחים, "
          f"{len(owed)} בלי סיכום, {fetched} נשלפו לסיכום ({cov} של חברות כיסוי) | scope={scope}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
