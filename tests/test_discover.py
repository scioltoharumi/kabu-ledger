"""新着候補の探索（src/discover.py）の回帰テスト。通信はしない。

見るのは「前年同期比の出し方」「決算の条件」「読みに行く順」「3条件のどれかが測れなければ
候補にしないこと」。実データ側は形だけを見る（翌週かならず落ちる検査を置かない）。

実行:
  python tests/test_discover.py
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import yaml  # noqa: E402

import discover as X  # noqa: E402

FIN = {"table_selector": "div.q table", "expect_header": ["決算期", "売上高", "営業益"]}
WEEK = {"table_selector": "table.w", "expect_header": ["日付", "始値", "高値", "安値", "終値"]}


def fin_html(rows: list[tuple]) -> str:
    head = "<tr>" + "".join(f"<th>{h}</th>" for h in ["決算期", "売上高", "営業益", "経常益", "最終益", "1株益", "率", "発表日"]) + "</tr>"
    body = "".join(f"<tr><th>連 {p}</th><td>{s}</td><td>{o}</td><td>0</td><td>0</td><td>0</td><td>0</td><td>{d}</td></tr>"
                   for p, s, o, d in rows)
    return f'<div class="q"><table>{head}<tr><td></td></tr>{body}<tr><th>前年同期比</th><td>+1</td></tr></table></div>'


QUARTERS = [("25.04-06", "1,000", "100", "25/08/10"), ("25.07-09", "1,000", "100", "25/11/10"),
            ("25.10-12", "1,000", "-50", "26/02/10"), ("26.01-03", "1,000", "100", "26/05/10"),
            ("26.04-06", "1,200", "150", "26/08/10"), ("26.07-09", "1,300", "140", "26/11/10")]


def test_yoy_compares_the_same_quarter_a_year_before():
    r = X.parse_finance(fin_html(QUARTERS), FIN)
    assert r["status"] == "OK" and r["period"] == "26.07-09" and r["announced"] == "2026-11-10"
    assert round(r["sales_yoy"]) == 30 and round(r["op_yoy"]) == 40 and round(r["op_prev_yoy"]) == 50
    assert r["turnaround"] is False


def test_turnaround_is_flagged_not_given_a_percentage():
    rows = QUARTERS[:1] + [("25.07-09", "1,000", "-20", "25/11/10")] + QUARTERS[2:]
    r = X.parse_finance(fin_html(rows), FIN)
    assert r["op_yoy"] is None and r["turnaround"] is True
    assert X.passes_c({**r, "status": "OK"})


def test_changed_fiscal_period_is_not_compared():
    rows = QUARTERS[:1] + [("25.08-10", "1,000", "100", "25/11/10")] + QUARTERS[2:]
    assert X.parse_finance(fin_html(rows), FIN)["status"] == "PERIOD_GAP"
    assert X.parse_finance(fin_html(QUARTERS[:4]), FIN)["status"] == "TOO_FEW_QUARTERS"


def test_changed_page_layout_is_an_error_not_an_empty_result():
    try:
        X.parse_finance(fin_html(QUARTERS).replace("営業益", "営業利益"), FIN)
    except ValueError:
        return
    raise AssertionError("見出しが変わったのに黙って読んだ")


def test_c_needs_both_growth_and_a_growing_previous_quarter():
    ok = {"status": "OK", "sales_yoy": "12.0", "op_yoy": "30.0", "op_prev_yoy": "5.0", "turnaround": "False"}
    assert X.passes_c(ok)
    assert not X.passes_c({**ok, "sales_yoy": "9.9"})
    assert not X.passes_c({**ok, "op_yoy": "24.9"})
    assert not X.passes_c({**ok, "op_prev_yoy": "-1.0"}), "1つ前の四半期が減益なら単発の跳ねとして外す"
    assert not X.passes_c({**ok, "op_prev_yoy": ""}), "測れないものは通さない"
    assert not X.passes_c({**ok, "status": "PERIOD_GAP"})


def test_scan_order_reads_unread_then_due_then_old():
    uni = [{"code": c} for c in ["1", "2", "3", "4"]]
    scan = {"2": {"scanned": "2026-12-20", "announced": "2026-11-10"},     # 新しい。読まない
            "3": {"scanned": "2026-11-01", "announced": "2026-08-10"},     # 次の決算が出たはず
            "4": {"scanned": "2026-11-20", "announced": "2026-11-10"}}     # 読み取りが古い
    assert X.scan_order(uni, scan, date(2027, 1, 2), 35) == ["1", "3", "4"]


def weeks(n: int, close: float = 100.0, volume: float = 100000.0) -> list[dict]:
    return [{"date": f"2026-{i:03d}", "close": close, "volume": volume} for i in range(n, 0, -1)]


def test_weekly_stats_needs_a_year_before_comparing_to_the_high():
    rows = weeks(60)
    rows[0]["close"], rows[30]["close"] = 90.0, 120.0
    for r in rows[:4]:
        r["volume"] = 200000.0
    st = X.weekly_stats(rows)
    assert round(st["vs_high_pct"]) == 75 and round(st["vol_ratio"], 1) == 2.0 and round(st["chg_3m_pct"]) == -10
    assert "vs_high_pct" not in X.weekly_stats(rows[:30]), "1年ぶん無いのに高値圏と言わない"
    assert X.weekly_stats(rows[:10]) == {}


def test_candidate_needs_every_condition_measured():
    u = {"code": "9999", "name": "n", "market": "グロース", "sector": "サービス業"}
    row = {"period": "26.07-09", "announced": "2026-11-10", "sales_yoy": "30", "op_yoy": "40", "turnaround": "False"}
    st = {"date": "2026-12-25", "close": 1000.0, "vs_high_pct": 90.0, "vol_ratio": 1.6, "chg_3m_pct": 10.0, "turnover_day": 5e7}
    c = X.candidate(u, row, st, 3e7)
    assert c and c["grades"] == {"C": "◎", "N": "◎", "V": "◎"}
    assert X.candidate(u, row, {**st, "turnover_day": 1e7}, 3e7) is None, "流動性ゲートが最上位"
    assert X.candidate(u, row, {**st, "vs_high_pct": 70.0}, 3e7) is None
    assert X.candidate(u, row, {**st, "vol_ratio": 1.0}, 3e7) is None
    assert X.candidate(u, row, {k: v for k, v in st.items() if k != "vs_high_pct"}, 3e7) is None, "未計算は通過扱いにしない"


def test_real_output_lists_only_unregistered_stocks():
    path = ROOT / "discover" / "candidates.json"
    if not path.exists():
        return
    out = json.loads(path.read_text(encoding="utf-8"))
    master = yaml.safe_load((ROOT / "data" / "master.yaml").read_text(encoding="utf-8"))
    known = {str(s["code"]) for s in master["stocks"]}
    cfg = yaml.safe_load((ROOT / "data" / "sources.yaml").read_text(encoding="utf-8"))["universe"]
    codes = [c["code"] for c in out["candidates"]]
    assert codes == sorted(codes), "行順を固定する"
    for c in out["candidates"]:
        assert c["code"] not in known, f"{c['code']}: 登録済みの銘柄を新着に出さない"
        assert c["sector"] in cfg["sectors"]
        assert set(c["grades"].values()) <= {"◎", "○"}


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
