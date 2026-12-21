# -*- coding: utf-8 -*-
"""בדיקת עשן לחוב הסיכומים של מאיה — בלי רשת ובלי מודל. הרצה: python scripts/maya_smoke.py

מדמה את 19–21/12/2026: היתרה אזלה בשבת, דיווחי יום ראשון לא סוכמו, והיא חזרה ביום שני.
בודק את maya_watch ואת summarize_reports יחד, על תיקייה זמנית ועל שעון קבוע.
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for d in ("ingest", "scripts"):
    sys.path.insert(0, str(ROOT / d))
import _state  # noqa: E402
import maya_watch as mw  # noqa: E402
import summarize_reports as sr  # noqa: E402

TZ = mw.IL_TZ
FAILS: list[str] = []


def check(name: str, ok: bool, got: object = "") -> None:
    print(("  ✓ " if ok else "  ✗ ") + name + ("" if ok else f" — התקבל {got}"))
    if not ok:
        FAILS.append(name)


class Clock(datetime):
    at = datetime(2026, 12, 19, 8, 0, tzinfo=TZ)

    @classmethod
    def now(cls, tz=None):
        return cls.at.astimezone(tz) if tz else cls.at.replace(tzinfo=None)


class Day(date):
    @classmethod
    def today(cls):
        return Clock.at.date()


class FakeMaya:
    items: list[dict] = []
    asked: list[tuple[date, date]] = []
    _s = None

    def reports_days(self, a, b, company_id=None):
        FakeMaya.asked.append((a, b))
        return [i for i in self.items
                if a <= datetime.fromisoformat(i["publishDate"]).date() <= b
                and datetime.fromisoformat(i["publishDate"]) <= Clock.at.replace(tzinfo=None)]


def report(n: int, at: datetime, cid: int = 1, form: str = "") -> dict:
    return {"id": n, "publishDate": at.replace(tzinfo=None).isoformat(), "title": f"דיווח {n}",
            "formId": form, "companies": [{"companyId": cid, "name": "חברה"}]}


CREDIT, SKIP = True, set()


def fake_summarize(batch, coverage):
    if not CREDIT:
        return [], list(batch)
    return [{"id": r["id"], "summary": "ס", "headline": "כ"} for r in batch if r["id"] not in SKIP], []


def check_calls() -> None:
    """summarize עצמו, מול תשובות קבועות של ה-API: מה חוב, מה נחצה, ומה לא נשלח שוב."""
    calls: list[int] = []

    def api(limit: int = 99, err: str = "", usd: float = 0.1, stop: str = "end_turn"):
        def ask(system, data, schema, *, info=None, **k):
            ids = [l.split("id=")[1].split(" ")[0] for l in data.splitlines() if l.startswith("--- דיווח id=")]
            calls.append(len(ids))
            info.update({"stop": "max_tokens" if len(ids) > limit else stop})
            if len(ids) > limit:
                return None, "התשובה נקטעה", usd
            return (None, err, usd) if err else ({"items": [{"id": i, "summary": "ס"} for i in ids]}, None, usd)
        return ask

    batch = [{"id": str(k), "title": "ת", "companies": []} for k in range(8)]
    real, patched = sr._api.ask_json, sr.summarize
    sr.summarize = REAL_SUMMARIZE          # החצייה קוראת לעצמה דרך שם המודול
    cases = (
        ("יתרה ריקה — חוב, קריאה אחת", api(err="credit balance is too low", usd=0.0), 0, 8, [8]),
        ("נקטע בשמונה — נחצה ומושלם", api(limit=4), 8, 0, [8, 4, 4]),
        ("נקטע גם בארבעה — נחצה שוב", api(limit=2), 8, 0, [8, 4, 2, 2, 4, 2, 2]),
        ("נקטע גם בודד — עוצר ואינו חוב", api(limit=0), 0, 0, [8, 4, 2, 1, 1, 2, 1, 1, 4, 2, 1, 1, 2, 1, 1]),
        ("סירוב ששולם עליו — אינו חוב", api(err="סירוב", stop="refusal"), 0, 0, [8]),
        ("פלט פגום ששולם עליו — אינו חוב", api(err="פלט שאינו JSON"), 0, 0, [8]),
    )
    try:
        for name, fn, n_items, n_owed, want in cases:
            calls.clear()
            sr._api.ask_json = fn
            items, owed = REAL_SUMMARIZE(batch, "")
            check(name, (len(items), len(owed), calls) == (n_items, n_owed, want), (len(items), len(owed), calls))
    finally:
        sr._api.ask_json, sr.summarize = real, patched


REAL_SUMMARIZE = sr.summarize


def cycle(root: Path, fetched: list[str]) -> int:
    """מחזור אחד כמו בענן: data/raw ריק, output/reports נשמר."""
    raw = root / "data" / "raw" / Day.today().isoformat()
    for f in raw.glob("*.jsonl") if raw.exists() else ():
        f.unlink()
    mw.fetch_text = lambda s, it: (fetched.append(str(it["id"])) or "גוף", None)
    assert mw.main() == 0
    rc = sr.main()
    src = raw / "maya_summaries.jsonl"
    if src.exists():                        # מה ש-publish_reports.py עושה
        with (root / "output/reports" / f"{Day.today().isoformat()}.jsonl").open("a", encoding="utf-8") as f:
            f.write(src.read_text(encoding="utf-8"))
    return rc


def main() -> int:
    global CREDIT
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "output/reports").mkdir(parents=True)
        (root / "config").mkdir()
        for f in ("sources.yaml",):
            (root / "config" / f).write_text((ROOT / "config" / f).read_text(encoding="utf-8"), encoding="utf-8")
        mw.ROOT = sr.ROOT = root
        mw.REPORTS = rep = root / "output/reports"
        _state.STATE = root / "state.sqlite"
        mw.datetime, mw.date, sr.date = Clock, Day, Day
        _state.date = Day
        mw.MayaSession = FakeMaya
        mw.load_coverage = lambda: {1: {"name_he": "חברה", "sector": "x"}}
        sr.coverage_list = lambda: ""
        sr.summarize = fake_summarize
        pend = lambda: sr.pending_since(rep)  # noqa: E731
        got = lambda: sr.published_ids(rep, Day.today().isoformat())  # noqa: E731

        sat, sun = datetime(2026, 12, 19, 7, 0, tzinfo=TZ), datetime(2026, 12, 20, 8, 0, tzinfo=TZ)
        FakeMaya.items = [report(1, sat)] + [report(100 + k, sun + timedelta(minutes=9 * k)) for k in range(70)] \
            + [report(900, sun, cid=7)]                       # חברה שאינה בכיסוי, טופס לא מהותי

        print("יתרה ריקה — שבת עד שני בבוקר")
        CREDIT = False
        for h in range(8, 8 + 50, 3):
            Clock.at = datetime(2026, 12, 19, 0, 0, tzinfo=TZ) + timedelta(hours=h)
            n: list[str] = []
            cycle(root, n)
        check("שום דבר לא סוכם", got() == set(), got())
        check("החוב נרשם מהדיווח הראשון", pend() == "2026-12-19T07:00:00+02:00", pend())
        check("מחזור שנכשל אינו מושך יותר מהתקרה", len(n) <= sr.MAX_PER_RUN, len(n))

        print("היתרה חזרה — שני 11:44, ועוד שלושה דיווחים חדשים")
        CREDIT = True
        Clock.at = datetime(2026, 12, 21, 11, 44, tzinfo=TZ)
        FakeMaya.items += [report(200 + k, Clock.at - timedelta(minutes=5 * (k + 1))) for k in range(3)]
        n = []
        cycle(root, n)
        check("החדשים קודמים לחוב", {"200", "201", "202"} <= set(n), n[:5])
        check("המחזור הראשון מגיע לתקרה", len(got()) == sr.MAX_PER_RUN, len(got()))
        check("החוב עוד רשום", pend() is not None, pend())
        runs = 1
        while pend() and runs < 9:
            Clock.at += timedelta(minutes=30)
            cycle(root, [])
            runs += 1
        want = {"1", "200", "201", "202"} | {str(100 + k) for k in range(70)}
        check("כל הדיווחים סוכמו, פעם אחת", got() == want, sorted(want - got())[:5])
        check("ב-3 מחזורים", runs == 3, runs)
        lines = sum(len(p.read_text(encoding="utf-8").splitlines()) for p in rep.glob("*.jsonl"))
        check("בלי תשלום כפול", lines == len(want), lines)
        check("דיווח שאינו בכיסוי לא סוכם", "900" not in got())

        print("מצב רגיל")
        FakeMaya.asked.clear()
        Clock.at += timedelta(hours=1)
        cycle(root, [])
        a, b = FakeMaya.asked[-1]
        check("החלון חזר לשש שעות", (Clock.at.date() - a).days == 0, (a, b))
        before = (rep / sr.PENDING).read_text(encoding="utf-8")
        cycle(root, [])
        check("מחזור ריק אינו משנה את הקובץ", (rep / sr.PENDING).read_text(encoding="utf-8") == before)

        print("דיווח שהמודל לא החזיר")
        SKIP.add("300")
        FakeMaya.items.append(report(300, Clock.at - timedelta(minutes=1)))
        cycle(root, [])
        check("אינו נרשם כחוב", pend() is None, pend())
        Clock.at += timedelta(hours=7)
        n = []
        cycle(root, n)
        check("אחרי שש שעות אינו נמשך שוב", "300" not in n, n)

        print("נראה לפני חצות ולא סוכם")
        CREDIT = False
        Clock.at = datetime(2026, 12, 22, 23, 50, tzinfo=TZ)
        FakeMaya.items.append(report(400, Clock.at - timedelta(minutes=5)))
        cycle(root, [])
        CREDIT = True
        Clock.at = datetime(2026, 12, 23, 0, 20, tzinfo=TZ)
        cycle(root, [])
        check("סוכם במחזור שאחרי חצות", "400" in got())

        print("קריאות שנכשלו")
        check_calls()

        print("קצוות")
        now = datetime(2026, 12, 21, 12, 0, tzinfo=TZ)
        check("החוב מוגבל לארבעה ימים", mw.window_start(now, 6, "2026-11-01T00:00:00+02:00") == now - timedelta(days=4))
        check("חוב חדש מהחלון אינו מקצר אותו", mw.window_start(now, 6, "2026-12-21T11:00:00+02:00") == now - timedelta(hours=6))
        check("ערך פגום = חלון רגיל", mw.window_start(now, 6, "אתמול") == now - timedelta(hours=6))
        (rep / sr.PENDING).write_text("{שבור", encoding="utf-8")
        check("קובץ פגום = אין חוב", pend() is None, pend())
        (rep / sr.PENDING).unlink()
        check("קובץ חסר = אין חוב", pend() is None, pend())
    print("הכול עבר" if not FAILS else f"נכשלו {len(FAILS)}: " + " · ".join(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
