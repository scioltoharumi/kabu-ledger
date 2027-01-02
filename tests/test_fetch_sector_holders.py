"""業種の指数（fetch_sector）と大口の動き（fetch_holders）の読み取りの回帰テスト。通信はしない。

実行: python tests/test_fetch_sector_holders.py
"""
from __future__ import annotations

import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import fetch_holders as FH  # noqa: E402
import fetch_sector as FS  # noqa: E402

WEEK = ('<title>{t}の週間株価</title><table class="k"><tr><th>日付</th><th>始値</th><th>高値</th><th>安値</th><th>終値</th></tr>'
        "<tr><th>26/12/25</th><td>1</td><td>2</td><td>1</td><td>7,485.40</td></tr></table>")
TOP = ('<table class="bs"><tr><th>大株主</th><th>2026/06</th><th>2025/12</th></tr>'
       "<tr><td>A信託銀行</td><td>1 位 38.53%</td><td></td></tr></table>")
REP = ('<table class="cs"><tr><th>義務発生</th><th>保有者</th><th>状況</th><th>株数</th></tr>'
       '<tr><td colspan="4">2025年に報告義務発生</td></tr>'
       "<tr><td>08/21</td><td>甲</td><td>-4.450% 28.64→ 24.19 %</td><td>122万株</td></tr></table>")


def test_sector_title_must_match():
    assert FS.parse_weekly(WEEK.format(t="電気機器"), "電気機器", "table.k") == [("2026-12-25", 7485.4)]
    assert FS.parse_weekly(WEEK.format(t="機械"), "電気機器", "table.k") is None, "別の業種の数字を入れない"


def test_current_week_is_not_final():
    assert FS.week_start(datetime(2026, 12, 30)) == "2026-12-28"


def test_holders_parse():
    assert FH.parse_top(TOP, "table.bs") == [{"period": "2026-06", "holder": "A信託銀行", "rank": 1, "pct": 38.53}]
    assert FH.parse_reports(REP, "table.cs") == [
        {"date": "2025-08-21", "holder": "甲", "before_pct": 28.64, "after_pct": 24.19, "shares": "122万株"}]
    assert FH.parse_top("<p>無し</p>", "table.bs") == [] and FH.parse_reports("", "table.cs") == []


def test_append_only_is_idempotent():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "x.csv"
        row = {"period": "2026-06", "holder": "A"}
        assert FH.append_only(p, [row, row], ["period", "holder"], ("period", "holder")) == 1
        before = p.read_bytes()
        assert FH.append_only(p, [row], ["period", "holder"], ("period", "holder")) == 0 and p.read_bytes() == before


def main() -> int:
    bad = 0
    for n, f in sorted(globals().items()):
        if n.startswith("test_") and callable(f):
            try:
                f()
                print(f"  PASS  {n}")
            except AssertionError as e:
                bad += 1
                print(f"  FAIL  {n}: {e}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
