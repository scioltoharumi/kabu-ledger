"""新着候補の探索 — 台帳にまだ無い銘柄を、選んだ業種の全上場銘柄から機械で拾う。

    python src/discover.py                 # 週次の1回ぶん（決算の読み取りは scan_limit 社まで）
    python src/discover.py --limit 2000    # 初回など、まとめて読む
    python src/discover.py --no-fetch      # 取得せず、手元の読み取りから候補を組み直す

流れ（すべてコード。Claude は読まない＝トークンを使わない）:

    ① 東証の上場銘柄一覧 → 選んだ業種の銘柄（discover/universe.csv）
    ② 決算ページ → 直近四半期の売上・営業利益の前年同期比（discover/scan.csv。古い順に読み直す）
    ③ ②を通った銘柄だけ週足 → 1年高値との距離・出来高の増え方
    ④ 3条件がそろい、流動性ゲートを通った銘柄 → discover/candidates.json

**ここの数字は1つの取得元だけの参考値で、照合していない。** data/ には書かない。
候補は「有望」の名指しではなく、条件を機械で満たしたものの一覧。登録（master.yaml）は、
持ち主が台帳で「毎週調査」に入れたあと、週次ルーティンが intake の後半で行う。

条件（tools/sync_daicho.py の台帳の基準と同じ関数で判定する）:
    C  直近四半期: 売上 +10%以上 かつ 営業利益 +25%以上（黒字転換を含む）
       かつ 1つ前の四半期も営業増益（単発の跳ねを除く）
    N  1年高値の 75%以上
    需給  出来高が増え、株価が下げていない（grade_v が ○ 以上）
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import time
import unicodedata
from datetime import date, timedelta
from pathlib import Path

import requests
import yaml
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))
import sync_daicho as D  # noqa: E402  判定の基準は台帳と同じものを使う

OUT = ROOT / "discover"
SCAN_FIELDS = ["code", "scanned", "period", "announced", "sales_yoy", "op_yoy", "op_prev_yoy", "turnaround", "status"]
RECENT_W, BASE_W, QUARTER_W, YEAR_W = 4, 12, 13, 52   # 週足で数える窓


# ---------------------------------------------------------------- 取得

class Fetcher:
    def __init__(self, pol: dict) -> None:
        self.pol, self.count = pol, 0

    def get(self, url: str, binary: bool = False):
        for attempt in range(self.pol["retries"] + 1):
            try:
                r = requests.get(url, headers={"User-Agent": self.pol["user_agent"]}, timeout=self.pol["timeout_sec"])
                r.raise_for_status()
                self.count += 1
                time.sleep(self.pol["interval_sec"])
                return r.content if binary else r.text
            except Exception as e:  # noqa: BLE001
                if attempt == self.pol["retries"]:
                    print(f"  取得失敗: {url} ({type(e).__name__})", file=sys.stderr)
                time.sleep(self.pol["interval_sec"])
        return None


def num(text: str) -> float | None:
    t = str(text or "").replace(",", "").replace("＋", "+").replace("－", "-").strip()
    return float(t) if re.fullmatch(r"[+-]?\d+(\.\d+)?", t) else None


def cells(tr) -> list[str]:
    return [c.get_text(" ", strip=True) for c in tr.select("th,td")]


def check_header(got: list[str], want: list[str], what: str) -> None:
    got = [re.sub(r"\s+", "", g) for g in got[:len(want)]]
    if got != want:
        raise ValueError(f"{what} の見出しが想定と違う: {got}")


# ---------------------------------------------------------------- ① 母集団

def parse_universe(xlsx: bytes, cfg: dict) -> tuple[str, list[dict]]:
    import openpyxl
    rows = list(openpyxl.load_workbook(io.BytesIO(xlsx), read_only=True).worksheets[0].iter_rows(values_only=True))
    check_header([str(c) for c in rows[0]], cfg["list"]["expect_header"], "上場銘柄一覧")
    out = [{"code": str(r[1]), "name": unicodedata.normalize("NFKC", str(r[2])).strip(), "market": str(r[3]).split("（")[0], "sector": str(r[5])}
           for r in rows[1:] if r[3] in cfg["markets"] and r[5] in cfg["sectors"]]
    return str(rows[1][0]), sorted(out, key=lambda x: x["code"])


# ---------------------------------------------------------------- ② 決算

def yoy(cur: float | None, prev: float | None) -> float | None:
    if cur is None or prev is None or prev <= 0:
        return None
    return (cur - prev) / prev * 100.0


def parse_finance(html: str, cfg: dict) -> dict:
    """直近四半期と、その1つ前の四半期の前年同期比。表は新しい四半期が下。"""
    table = BeautifulSoup(html, "html.parser").select_one(cfg["table_selector"])
    if table is None:
        return {"status": "NO_TABLE"}
    trs = [cells(tr) for tr in table.select("tr")]
    check_header(trs[0], cfg["expect_header"], "四半期の表")
    q = []
    for c in trs[1:]:
        m = re.search(r"(\d{2})\.(\d{2})-(\d{2})", c[0]) if c and c[0] else None
        if m and len(c) >= 8:
            q.append({"period": m.group(0), "sales": num(c[1]), "op": num(c[2]), "announced": c[7]})
    if len(q) < 6:
        return {"status": "TOO_FEW_QUARTERS"}
    last, prev = q[-1], q[-2]
    base, base_prev = q[-5], q[-6]
    if not (last["period"][3:] == base["period"][3:] and prev["period"][3:] == base_prev["period"][3:]):
        return {"status": "PERIOD_GAP"}           # 決算期変更などで1年前の同じ四半期と並ばない
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{2})", last["announced"] or "")
    return {
        "status": "OK", "period": last["period"],
        "announced": f"20{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else "",
        "sales_yoy": yoy(last["sales"], base["sales"]), "op_yoy": yoy(last["op"], base["op"]),
        "op_prev_yoy": yoy(prev["op"], base_prev["op"]),
        # 前年同期が赤字かゼロで、今期が黒字。伸び率は計算できないが、利益は増えている
        "turnaround": bool(last["op"] is not None and base["op"] is not None and base["op"] <= 0 < last["op"]),
    }


def passes_c(row: dict) -> bool:
    """台帳の C が ◎ になる条件に、1つ前の四半期も営業増益であることを足したもの。"""
    s, o, p = (_f(row.get(k)) for k in ("sales_yoy", "op_yoy", "op_prev_yoy"))
    turn = str(row.get("turnaround")) in ("True", "1", "true")
    if row.get("status") != "OK" or s is None or s < 10:
        return False
    return (turn or (o is not None and o >= 25)) and (p is not None and p > 0)


def _f(v) -> float | None:
    try:
        return float(v) if v not in (None, "", "None") else None
    except ValueError:
        return None


def scan_order(universe: list[dict], scan: dict[str, dict], today: date, rescan_days: int) -> list[str]:
    """読みに行く順。未読 → 次の決算が出たはずの銘柄 → 読み取りが古い銘柄。"""
    def key(code: str):
        row = scan.get(code)
        if not row or not row.get("scanned"):
            return (0, "", code)
        scanned = row["scanned"]
        due = ""
        if row.get("announced"):
            due = (date.fromisoformat(row["announced"]) + timedelta(days=85)).isoformat()
        if due and scanned < due <= today.isoformat():
            return (1, scanned, code)
        if scanned <= (today - timedelta(days=rescan_days)).isoformat():
            return (2, scanned, code)
        return (9, scanned, code)
    return [c for c in sorted((u["code"] for u in universe), key=key) if key(c)[0] < 9]


# ---------------------------------------------------------------- ③ 週足

def parse_weekly(html: str, cfg: dict) -> list[dict]:
    table = BeautifulSoup(html, "html.parser").select_one(cfg["table_selector"])
    if table is None:
        return []
    trs = [cells(tr) for tr in table.select("tr")]
    check_header(trs[0], cfg["expect_header"], "週足の表")
    out = []
    for c in trs[1:]:
        m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{2})", c[0]) if c else None
        if m and len(c) >= 8:
            out.append({"date": f"20{m.group(1)}-{m.group(2)}-{m.group(3)}", "close": num(c[4]), "volume": num(c[7])})
    return out                                     # 新しい週が先頭


def weekly_stats(rows: list[dict]) -> dict:
    """週足（新しい順）から、台帳の N と需給に当たる数字を出す。分割は調整していない。"""
    rows = [r for r in rows if r["close"] is not None and r["volume"]]
    if len(rows) < RECENT_W + BASE_W:
        return {}
    recent, base = rows[:RECENT_W], rows[RECENT_W:RECENT_W + BASE_W]
    avg_vol = sum(r["volume"] for r in recent) / RECENT_W
    out = {"date": rows[0]["date"], "close": rows[0]["close"],
           "vol_ratio": avg_vol / (sum(r["volume"] for r in base) / BASE_W),
           "turnover_day": avg_vol * rows[0]["close"] / 5.0,
           "chg_3m_pct": (rows[0]["close"] / rows[QUARTER_W]["close"] - 1) * 100.0 if len(rows) > QUARTER_W else None}
    if len(rows) >= YEAR_W - 4:                    # ほぼ1年ぶんあるときだけ高値と比べる
        out["vs_high_pct"] = rows[0]["close"] / max(r["close"] for r in rows[:YEAR_W]) * 100.0
    return out


# ---------------------------------------------------------------- 入出力

def read_scan() -> dict[str, dict]:
    path = OUT / "scan.csv"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as fh:
        return {r["code"]: r for r in csv.DictReader(fh)}


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    OUT.mkdir(exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for r in sorted(rows, key=lambda x: x["code"]):
            w.writerow({k: ("" if r.get(k) is None else (f"{r[k]:.2f}" if isinstance(r[k], float) else r[k])) for k in fields})


def read_universe() -> list[dict]:
    path = OUT / "universe.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def r1(v):
    return None if v is None else round(v, 1)


def candidate(u: dict, row: dict, st: dict, min_turnover: float) -> dict | None:
    """3条件と流動性ゲートを通ったものだけ返す。1つでも測れなければ候補にしない。"""
    n = D.grade_n(st.get("vs_high_pct"))
    v = D.grade_v(st.get("vol_ratio"), st.get("chg_3m_pct"))
    if n not in ("◎", "○") or v not in ("◎", "○") or st.get("turnover_day", 0) < min_turnover:
        return None
    turn = str(row.get("turnaround")) in ("True", "1", "true")
    return {"code": u["code"], "name": u["name"], "market": u["market"], "sector": u["sector"],
            "period": row["period"], "announced": row.get("announced") or "",
            "sales_yoy": r1(_f(row["sales_yoy"])), "op_yoy": None if turn else r1(_f(row["op_yoy"])), "turnaround": turn,
            "close": st["close"], "date": st["date"], "vs_high_pct": r1(st["vs_high_pct"]),
            "vol_ratio": round(st["vol_ratio"], 2), "chg_3m_pct": r1(st["chg_3m_pct"]),
            "grades": {"C": "◎", "N": n, "V": v}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--show", action="store_true", help="候補の銘柄名と数字も出す（週次では付けない）")
    args = ap.parse_args(argv)

    src = yaml.safe_load((ROOT / "data" / "sources.yaml").read_text(encoding="utf-8"))
    cfg, pol = src["universe"], src["fetch_policy"]
    master = yaml.safe_load((ROOT / "data" / "master.yaml").read_text(encoding="utf-8"))
    known = {str(s["code"]) for s in master["stocks"]}
    min_turnover = float(master["liquidity_gate"]["min_avg_turnover_20d_jpy"])
    fx, today = Fetcher(pol), date.today()
    prev = json.loads((OUT / "candidates.json").read_text(encoding="utf-8")) if (OUT / "candidates.json").exists() else {}

    universe, list_date = read_universe(), prev.get("list_date", "")
    if not args.no_fetch:
        xlsx = fx.get(cfg["list"]["url"], binary=True)
        if xlsx:
            list_date, universe = parse_universe(xlsx, cfg)
            write_csv(OUT / "universe.csv", ["code", "name", "market", "sector"], universe)
    if not universe:
        print("FAIL 上場銘柄の一覧が取れず、手元にも無い", file=sys.stderr)
        return 1
    by_code = {u["code"]: u for u in universe}
    scan = {c: r for c, r in read_scan().items() if c in by_code}

    if not args.no_fetch:
        todo = scan_order(universe, scan, today, cfg["rescan_days"])[: args.limit or cfg["scan_limit"]]
        print(f"決算の読み取り: {len(todo)} 社（対象 {len(universe)} 社、読み取り済み {len(scan)} 社）")
        for i, code in enumerate(todo, 1):
            html = fx.get(cfg["finance"]["url"].format(code=code))
            try:
                res = parse_finance(html, cfg["finance"]) if html else {"status": "FETCH_FAILED"}
            except ValueError as e:
                print(f"FAIL {code}: {e}", file=sys.stderr)   # ページの形が変わった。黙って続けない
                return 1
            scan[code] = {"code": code, "scanned": today.isoformat(), **res}
            if i % 50 == 0:
                write_csv(OUT / "scan.csv", SCAN_FIELDS, list(scan.values()))   # 途中で止まっても読んだ分は残す
                print(f"  {i}/{len(todo)}", flush=True)
        write_csv(OUT / "scan.csv", SCAN_FIELDS, list(scan.values()))

    passed = [c for c, r in sorted(scan.items()) if c not in known and passes_c(r)]
    old = {c["code"]: c for c in prev.get("candidates", [])}
    cands = []
    print(f"決算の条件を通過: {len(passed)} 社 → 週足を確認")
    for code in passed:
        if args.no_fetch:
            if code in old:
                cands.append(old[code])
            continue
        html = fx.get(cfg["weekly"]["url"].format(code=code))
        try:
            rows = parse_weekly(html, cfg["weekly"]) if html else []
            st = weekly_stats(rows)
            # 出来高と値動きが条件に届くものだけ、2ページ目（1年高値）を読む
            if st and D.grade_v(st.get("vol_ratio"), st.get("chg_3m_pct")) in ("◎", "○") and st["turnover_day"] >= min_turnover:
                more = fx.get(cfg["weekly"]["paged_url"].format(code=code, page=2))
                st = weekly_stats(rows + (parse_weekly(more, cfg["weekly"]) if more else []))
        except ValueError as e:
            print(f"FAIL {code}: {e}", file=sys.stderr)
            return 1
        c = candidate(by_code[code], scan[code], st, min_turnover) if st else None
        if c:
            cands.append(c)

    out = {"list_date": list_date, "sectors": cfg["sectors"], "universe": len(universe),
           "scanned": sum(1 for r in scan.values() if r.get("status") == "OK"), "passed_c": len(passed),
           "as_of": max((c["date"] for c in cands), default=""),
           "candidates": sorted(cands, key=lambda c: c["code"])}
    OUT.mkdir(exist_ok=True)
    (OUT / "candidates.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(f"新着候補: {len(cands)} 社（取得 {fx.count} 回）")
    for c in out["candidates"] if args.show else []:   # 週次の Claude は候補を読まない・名指ししない
        op = "黒字転換" if c["turnaround"] else f"{c['op_yoy']:+.0f}%"
        print(f"  {c['code']} {c['name']}  売上 {c['sales_yoy']:+.0f}% 営業益 {op}  高値比 {c['vs_high_pct']:.0f}%  出来高 {c['vol_ratio']:.1f}倍")
    return 0


if __name__ == "__main__":
    sys.exit(main())
