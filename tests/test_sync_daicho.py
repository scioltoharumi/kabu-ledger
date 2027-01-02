"""非公開の台帳へ送る値（tools/sync_daicho.py）の回帰テスト。

見るのは「評価の線引き」「分割の調整」「判定スタンプを台帳へ持ち込まないこと」
「書く先が auto_* と meta だけであること」。通信はしない。
実データ側は「計算が通ること」だけを見る（翌週かならず落ちる検査を置かない）。

実行:
  python tests/test_sync_daicho.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import sync_daicho as D  # noqa: E402


def test_grade_thresholds():
    assert D.grade_c(10, 25) == "◎" and D.grade_c(9.9, 40) == "○"
    assert D.grade_c(5, -3) == "△" and D.grade_c(-1, -1) == "×" and D.grade_c(None, 30) is None
    assert D.grade_a(15, [1, 1, 1], 15) == "◎" and D.grade_a(15, [-1, 1, 1], 20) == "○"
    assert D.grade_a(30, [1, 1, 1], 14.9) == "○" and D.grade_a(30, [1, 1, 1]) == "○", "ROE が足りない・不明なら ◎ を付けない"
    assert D.grade_a(40, [1, 1, -1]) == "×", "直近が最終赤字なら伸び率に関係なく ×"
    assert D.grade_a(20, []) == "○", "最終損益が未照合のときは ◎ を付けない"
    assert D.grade_a(None, [1, 1, 1]) is None
    assert [D.grade_n(v) for v in (85, 75, 60, 59.9)] == ["◎", "○", "△", "×"]
    assert D.grade_v(1.5, 5.1) == "◎" and D.grade_v(1.5, 5) == "○" and D.grade_v(1.2, 0) == "○"
    assert D.grade_v(2.0, -5) == "×", "出来高を伴った下げは ×"
    assert D.grade_v(1.0, -20) == "△" and D.grade_v(0.79, 10) == "×"
    assert [D.grade_l(v) for v in (0, 10, -10, 19, -19, 20, 40, -20)] == ["◎", "◎", "◎", "○", "○", "△", "×", "×"]
    assert [D.grade_m(v, 33) for v in (1, 8, 9, 16, 17, 25, 26)] == ["◎", "◎", "○", "○", "△", "△", "×"]
    assert D.grade_m(None, 33) is None
    assert D.shift("◎", 1) == "◎" and D.shift("○", -1) == "△" and D.shift("×", -1) == "×" and D.shift(None, 1) is None


def test_institution_names():
    for n in ("日本カストディ銀行(信託口)", "野村證券株式会社", "BNY GCM CLIENT ACCOUNT", "光通信投信"):
        assert D.is_institution(n), n
    for n in ("山尾幸弘", "従業員持株会", "ベル投資事業有限責任組合1", "東京電力パワーグリッド"):
        assert not D.is_institution(n), n


def test_score_counts_points_and_ignores_missing():
    cs = {k: {"grade": g} for k, g in zip("CANVL", ["◎", "○", "△", "×", None])}
    assert D.score(cs) == 6
    assert D.score({k: {"grade": None} for k in "CANVL"}) is None


def test_split_adjust_rescales_only_before_the_split():
    rows = [{"date": "2026-09-25", "close": 12930.0, "volume": 100.0},
            {"date": "2026-09-28", "close": None, "volume": 500.0},
            {"date": "2026-09-29", "close": 2543.0, "volume": 500.0}]
    out = D.adjust(rows, [("2026-09-28", 5.0)])
    assert out[0]["close"] == 2586.0 and out[0]["volume"] == 500.0
    assert out[1]["close"] is None and out[2]["close"] == 2543.0
    assert rows[0]["close"] == 12930.0, "元の行は書き換えない"


def test_price_stats_needs_enough_days():
    rows = [{"date": f"2026-01-{i + 1:02d}", "close": 100.0 + i, "volume": 10.0} for i in range(20)]
    ps = D.price_stats(rows)
    assert ps["close"] == 119.0 and ps["vs_high_pct"] == 100.0
    assert ps["chg_6m_pct"] is None and "vol_ratio" not in ps, "日数が足りなければ出さない"
    assert D.price_stats([]) == {}


def test_real_data_builds_and_keeps_stamps_out():
    p = D.build_payload()
    assert p["stocks"], "銘柄が1つも無い"
    for s in p["stocks"]:
        if s["watch"] == "excluded":
            assert set(s["metrics"]) <= {"frozen_since"}, f"{s['code']}: 対象外に評価を付けない（止めた日だけ送る）"
            continue
        cs = s["metrics"]["canslim"]
        assert set(cs) == set(D.ORDER)
        assert all(v["grade"] in (None, "◎", "○", "△", "×") for v in cs.values())
    assert all("- 判定:" not in w["md"] and "判定: 「" not in w["md"] for w in p["weekly"]), "判定スタンプの行を台帳へ送らない"
    assert all("stamp" not in w["facts"] for w in p["weekly"])


def test_last_note_keeps_the_week_it_was_written():
    machine = {"heading": "2027-W01（2027-01-04 週）", "week": "2027-W01", "md": "- 株価: 週間 +1.0%"}
    old = {"heading": "2026-W53（2026-12-28 週）", "week": "2026-W53", "md": "**小高く終えた週。**\n\n- 株価: …"}
    assert D.last_note([machine, old]) == {"text": "小高く終えた週。", "week": "2026-W53", "day": "2026-12-28"}
    assert D.last_note([machine]) is None


def test_writes_only_auto_tables():
    p = {"stocks": [{"code": "1", "name": "n", "market": "", "sector": "", "watch": "active",
                     "watch_reason": "", "public_url": "", "metrics": {}}],
         "weekly": [{"code": "1", "heading": "h", "week": "2026-W01", "md": "", "facts": {}}],
         "market": {}, "rules": {}, "labels": {}, "order": [], "week": "2026-W01", "discover": {"candidates": []}}
    for sql, _params in D.statements(p, 0):
        assert sql.startswith(("INSERT INTO auto_stocks ", "INSERT INTO auto_weekly ", "INSERT INTO meta ")), sql
        assert "DELETE" not in sql and "DROP" not in sql


def main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  PASS  {name}")
        except AssertionError as e:
            failed += 1
            print(f"  FAIL  {name}: {e}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"  ERROR {name}: {type(e).__name__}: {e}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
