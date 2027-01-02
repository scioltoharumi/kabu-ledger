"""非公開の投資台帳（Cloudflare D1「kabu-daicho」）へ、週次の計測結果を送る。

送るのは、このリポジトリで公開済みの data/ と reports/ から作った値だけ。
台帳側の本人の記入（保有・損切り値・注文・メモ）は**読まない・書かない**。
唯一読むのは「毎週調査」の印（どの銘柄に文章の一筆をかけるか。--research）。
書く先は auto_stocks・auto_weekly・meta の3つの表だけ（同じ銘柄・同じ週は上書き）。

  python tools/sync_daicho.py            送る
  python tools/sync_daicho.py --dry-run  送らずに、送る内容の要約だけ出す
  python tools/sync_daicho.py --research 台帳で「毎週調査」の印が付いた銘柄のコードを1行で出す（読むのは印だけ。
                                         台帳に届かなければ何も出さず警告する＝その週は全銘柄が機械の記録だけになる）
  python tools/sync_daicho.py --strict   送れなかったら exit 1（既定は警告だけで exit 0。
                                         台帳に届かなくても公開側の週次は止めない）

評価（CAN-SLIM＋出来高）は ◎○△× の4段階。線引きは GRADE_RULES に文章で持ち、
台帳の画面にもそのまま出す。**機械の計算であって推奨ではない。ゲートにも使わない。**
株価は照合が成立した終値（D53）、出来高は1出典の値。分割は corporate_actions.yaml で調整する
（生値の CSV は書き換えない）。

接続先は名前（kabu-daicho）で探す。アカウントやデータベースの ID はここに書かない。
認証は、環境のプロキシが api.cloudflare.com への通信に付ける（CLOUDFLARE_API_TOKEN があればそれを使う）。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chartdata as CD      # noqa: E402
import screen as S          # noqa: E402
import weekly_note as W     # noqa: E402
import yamlio as Y          # noqa: E402

DATA = ROOT / "data"
REPORTS = ROOT / "reports"
DB_NAME = "kabu-daicho"
API = "https://api.cloudflare.com/client/v4"
PUBLIC_BASE = "https://scioltoharumi.github.io/kabu-ledger/stock/"

GRADE_RULES = {
    "C": "◎ 売上+10%以上かつ営業利益+25%以上／○ どちらも増加／△ 片方だけ増加／× どちらも減少（直近四半期・前年同期比）",
    "A": "◎ 営業利益が3年平均で年+15%以上かつ3年連続の最終黒字／○ 年+5%以上かつ直近が最終黒字／△ 横ばい以上／× 減益または直近が最終赤字",
    "N": "◎ 過去1年の高値の85%以上／○ 75%以上／△ 60%以上／× 60%未満",
    "V": "◎ 出来高1.5倍以上かつ株価+5%超／○ 出来高1.2倍以上かつ株価が下げていない／△ 出来高が0.8倍以上／× 出来高が細っている、または出来高を伴って5%以上下げた（直近3か月÷その前の平均）",
    "L": "◎ 6か月の騰落率がTOPIXを10ポイント以上上回る／○ TOPIX以上／△ 10ポイント以内の下回り／× それより弱い",
}
POINTS = {"◎": 3, "○": 2, "△": 1, "×": 0}
RECENT, BASE_MAX, BASE_MIN, HALF_YEAR = 63, 250, 120, 120


# ---------------------------------------------------------------- データ

def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def load_actions() -> dict[str, list[tuple[str, float]]]:
    """銘柄ごとの分割 [(現れた日, 倍率)]。1:5 なら倍率 5。"""
    path = DATA / "corporate_actions.yaml"
    out: dict[str, list[tuple[str, float]]] = {}
    if not path.exists():
        return out
    for a in (Y.safe_load(path.read_text(encoding="utf-8")) or {}).get("actions") or []:
        if a.get("kind") != "split":
            continue
        m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)\s*$", str(a.get("ratio", "")))
        if m and float(m.group(1)) > 0:
            out.setdefault(str(a["code"]), []).append((str(a["date"]), float(m.group(2)) / float(m.group(1))))
    return out


def adjust(rows: list[dict], splits: list[tuple[str, float]]) -> list[dict]:
    """分割より前の日を、分割後の株数の物差しに直す（株価÷倍率・出来高×倍率）。"""
    out = []
    for r in rows:
        k = 1.0
        for day, ratio in splits:
            if r["date"] < day:
                k *= ratio
        out.append({"date": r["date"],
                    "close": None if r["close"] is None else r["close"] / k,
                    "volume": None if r["volume"] is None else r["volume"] * k})
    return out


def read_daily(path: Path) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            out.setdefault(row["code"], []).append(
                {"date": row["date"], "close": CD.adopted_close(row), "volume": _f(row.get("volume"))})
    for rows in out.values():
        rows.sort(key=lambda r: r["date"])
    return out


# ---------------------------------------------------------------- 評価

def _pct(cur, prev):
    if cur is None or prev is None or prev <= 0:
        return None
    return (cur / prev - 1.0) * 100.0


def _sign(v):
    return "—" if v is None else f"{v:+.0f}%"


def _series(code: str, metric: str, prefix: str) -> dict[str, float]:
    out = {}
    for f in CD.fundamentals(code)["facts"]:
        if (f.metric == metric and f.period.startswith(prefix)
                and f.value is not None and str(f.status).startswith("OK")):
            out[f.period] = f.value
    return out


def grade_c(sales_yoy, op_yoy) -> str | None:
    if sales_yoy is None or op_yoy is None:
        return None
    if sales_yoy >= 10 and op_yoy >= 25:
        return "◎"
    ups = (sales_yoy > 0) + (op_yoy > 0)
    return "○" if ups == 2 else "△" if ups == 1 else "×"


def grade_a(cagr, ni_last3: list[float]) -> str | None:
    if ni_last3 and ni_last3[-1] <= 0:
        return "×"
    if cagr is None:
        return None
    if not ni_last3:  # 最終損益が未照合のときは ◎ を付けない
        return "○" if cagr >= 5 else "△" if cagr >= 0 else "×"
    if cagr >= 15 and len(ni_last3) == 3 and all(v > 0 for v in ni_last3):
        return "◎"
    return "○" if cagr >= 5 else "△" if cagr >= 0 else "×"


def grade_n(vs_high) -> str | None:
    if vs_high is None:
        return None
    return "◎" if vs_high >= 85 else "○" if vs_high >= 75 else "△" if vs_high >= 60 else "×"


def grade_v(ratio, chg) -> str | None:
    if ratio is None or chg is None:
        return None
    if ratio >= 1.5 and chg <= -5:
        return "×"
    if ratio >= 1.5 and chg > 5:
        return "◎"
    if ratio >= 1.2 and chg >= 0:
        return "○"
    return "△" if ratio >= 0.8 else "×"


def grade_l(diff) -> str | None:
    if diff is None:
        return None
    return "◎" if diff >= 10 else "○" if diff >= 0 else "△" if diff >= -10 else "×"


def price_stats(rows: list[dict]) -> dict:
    closes = [(r["date"], r["close"]) for r in rows if r["close"] is not None]
    if not closes:
        return {}
    last_day, last = closes[-1]
    year_ago = f"{int(last_day[:4]) - 1}{last_day[4:]}"
    window = [v for d, v in closes if d >= year_ago]
    vals = [v for _d, v in closes]
    out = {"date": last_day, "close": last,
           "vs_high_pct": last / max(window) * 100.0,
           "chg_6m_pct": _pct(last, vals[-HALF_YEAR]) if len(vals) >= HALF_YEAR else None,
           "chg_3m_pct": _pct(last, vals[-RECENT]) if len(vals) >= RECENT else None}
    vols = [r["volume"] for r in rows if r["volume"]]
    if len(vols) >= RECENT + BASE_MIN:
        base = vols[-(RECENT + BASE_MAX):-RECENT]
        out["vol_ratio"] = (sum(vols[-RECENT:]) / RECENT) / (sum(base) / len(base))
    return out


def canslim(code: str, ps: dict, topix_6m) -> dict:
    out = {}
    q_op, q_rev = _series(code, "operating_income", "Q"), _series(code, "revenue", "Q")
    key = sorted(q_op)[-1] if q_op else None
    prev = S._prev_year_key(key) if key else None
    op_yoy = _pct(q_op.get(key), q_op.get(prev)) if key else None
    if key and op_yoy is None and q_op.get(prev) is not None and q_op[prev] <= 0 < q_op[key]:
        op_yoy = 999.0  # 前年同期が赤字で今期が黒字
    rev_yoy = _pct(q_rev.get(key), q_rev.get(prev)) if key else None
    out["C"] = {"grade": grade_c(rev_yoy, op_yoy),
                "text": f"{CD.period_label(key) if key else '—'}：売上 {_sign(rev_yoy)}、営業利益 {'黒字転換' if op_yoy == 999.0 else _sign(op_yoy)}"}

    fy_op, fy_ni = _series(code, "operating_income", "FY"), _series(code, "net_income", "FY")
    ks = sorted(fy_op)
    cagr = None
    if len(ks) >= 4 and fy_op[ks[-4]] > 0 and fy_op[ks[-1]] > 0:
        cagr = ((fy_op[ks[-1]] / fy_op[ks[-4]]) ** (1 / 3) - 1) * 100
    ni3 = [fy_ni[k] for k in sorted(fy_ni)[-3:]]
    out["A"] = {"grade": grade_a(cagr, ni3),
                "text": f"営業利益 3年平均 {_sign(cagr)}／年、"
                        + (f"最終黒字 {sum(v > 0 for v in ni3)}/{len(ni3)}期" if ni3 else "最終損益は未照合")}

    vh = ps.get("vs_high_pct")
    out["N"] = {"grade": grade_n(vh), "text": "—" if vh is None else f"過去1年の高値の {vh:.0f}%"}
    vr, c3 = ps.get("vol_ratio"), ps.get("chg_3m_pct")
    out["V"] = {"grade": grade_v(vr, c3),
                "text": f"出来高 {'—' if vr is None else f'{vr:.1f}倍'}※、株価3か月 {_sign(c3)}"}
    c6 = ps.get("chg_6m_pct")
    diff = None if c6 is None or topix_6m is None else c6 - topix_6m
    out["L"] = {"grade": grade_l(diff),
                "text": f"6か月 {_sign(c6)}（TOPIX {_sign(topix_6m)}）"}
    return out


def score(cs: dict) -> int | None:
    grades = [v["grade"] for v in cs.values()]
    return None if all(g is None for g in grades) else sum(POINTS[g] for g in grades if g)


# ---------------------------------------------------------------- 週次の文章

STAMP_RE = re.compile(r"判定: 「[^」]*」／")


def weekly_entries(code: str) -> list[dict]:
    """reports/{code}.md の週次アップデート節を、見出しごとに切り出す。判定スタンプは台帳に出さない。"""
    path = REPORTS / f"{code}.md"
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    span = W._find_updates_section(lines)
    if not span:
        return []
    out, cur = [], None
    for line in lines[span[0]:span[1]]:
        m = W.WEEK_HEAD_RE.match(line)
        if m:
            cur = {"heading": line[4:].strip(), "week": m.group(1), "lines": []}
            out.append(cur)
        elif cur is not None:
            if line.startswith("- 判定:"):
                if "／開示: " not in line:
                    continue
                line = "- 開示: " + line.split("／開示: ", 1)[1]
            cur["lines"].append(STAMP_RE.sub("", line))
    for e in out:
        e["md"] = "\n".join(e.pop("lines")).strip()
    return out


def first_sentence(md: str) -> str:
    m = re.search(r"^\*\*(.+?)\*\*", md, re.M)
    return m.group(1) if m else ""


# ---------------------------------------------------------------- 組み立て

def build_payload() -> dict:
    master = Y.safe_load((DATA / "master.yaml").read_text(encoding="utf-8"))
    daily = read_daily(DATA / "prices" / "daily.csv")
    actions = load_actions()
    topix_rows = read_daily(DATA / "indices" / "topix.csv").get("topix", [])
    tp = price_stats(topix_rows)
    tvals = [r["close"] for r in topix_rows if r["close"] is not None]
    market = {"date": tp.get("date"), "close": tp.get("close"),
              "ma200": sum(tvals[-200:]) / 200 if len(tvals) >= 200 else None,
              "chg_6m_pct": tp.get("chg_6m_pct")}
    week = W.default_week()
    stocks, weekly = [], []
    for s in sorted(master["stocks"], key=lambda x: str(x["code"])):
        code = str(s["code"])
        excluded = not Y.is_watched(s)
        metrics: dict = {}
        if not excluded:
            ps = price_stats(adjust(daily.get(code, []), actions.get(code, [])))
            facts = W.collect_one(code, s["name"], week)
            cs = canslim(code, ps, market["chg_6m_pct"])
            entries = weekly_entries(code)
            metrics = {
                "price": {"close": ps.get("close"), "date": ps.get("date"), "week_pct": facts.get("pct"),
                          "vs_high_pct": ps.get("vs_high_pct")},
                "canslim": cs, "score": score(cs),
                "flags": S.screen_one(code).get("flags", []),
                "summary": (first_sentence(entries[0]["md"]) if entries and entries[0]["week"] == week else "")
                or machine_summary(facts),
            }
            for e in entries:
                weekly.append({"code": code, **e,
                               "facts": {k: v for k, v in facts.items() if k != "stamp" and not k.startswith("_")}
                               if e["week"] == week else {}})
        stocks.append({"code": code, "name": s["name"], "market": s.get("market") or "",
                       "sector": s.get("sector") or "", "watch": "excluded" if excluded else "active",
                       "watch_reason": s.get("watch_reason") or "", "public_url": f"{PUBLIC_BASE}{code}.html",
                       "metrics": metrics})
    return {"week": week, "market": market, "rules": GRADE_RULES, "stocks": stocks, "weekly": weekly}


# ---------------------------------------------------------------- 送信

def _call(method: str, path: str, body=None):
    token = os.environ.get("CLOUDFLARE_API_TOKEN") or "proxy-injected"
    req = urllib.request.Request(API + path, method=method,
                                 data=None if body is None else json.dumps(body).encode("utf-8"),
                                 headers={"Authorization": f"Bearer {token}", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as res:
        out = json.loads(res.read().decode("utf-8"))
    if not out.get("success"):
        raise RuntimeError(str(out.get("errors")))
    return out["result"]


def find_db() -> str:
    for acc in _call("GET", "/accounts"):
        for db in _call("GET", f"/accounts/{acc['id']}/d1/database?name={DB_NAME}"):
            if db["name"] == DB_NAME:
                return f"/accounts/{acc['id']}/d1/database/{db['uuid']}/query"
    raise RuntimeError(f"D1「{DB_NAME}」が見つかりません")


def research_codes() -> list[str]:
    """台帳で「毎週調査」の印が付いた銘柄。読むのは research の表の印だけ。"""
    res = _call("POST", find_db(), {"sql": "SELECT code FROM research WHERE on_flag = 1 ORDER BY code"})
    return [str(r["code"]) for r in res[0]["results"]]


def machine_summary(facts: dict) -> str:
    """一筆の無い週の「今週の動き」。計測だけを並べる。"""
    if facts.get("pct") is None:
        return ""
    vol = str(facts.get("_volume_core") or "").split("（")[0]
    return f"週間 {facts['pct']:+.1f}%" + (f"、出来高 {vol}※" if vol else "") + "（機械の記録のみ）"


def statements(p: dict, now: int) -> list[tuple[str, list]]:
    j = lambda v: json.dumps(v, ensure_ascii=False, sort_keys=True)  # noqa: E731
    out = []
    for s in p["stocks"]:
        out.append((
            "INSERT INTO auto_stocks (code,name,market,sector,watch,watch_reason,public_url,metrics,updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(code) DO UPDATE SET name=excluded.name, market=excluded.market, "
            "sector=excluded.sector, watch=excluded.watch, watch_reason=excluded.watch_reason, "
            "public_url=excluded.public_url, metrics=excluded.metrics, updated_at=excluded.updated_at",
            [s["code"], s["name"], s["market"], s["sector"], s["watch"], s["watch_reason"], s["public_url"],
             j(s["metrics"]), now]))
    for w in p["weekly"]:
        out.append((
            "INSERT INTO auto_weekly (code,heading,week,md,facts,updated_at) VALUES (?,?,?,?,?,?) "
            "ON CONFLICT(code,heading) DO UPDATE SET md=excluded.md, "
            "facts=CASE WHEN excluded.facts='{}' THEN auto_weekly.facts ELSE excluded.facts END, "
            "updated_at=excluded.updated_at",
            [w["code"], w["heading"], w["week"], w["md"], j(w["facts"]), now]))
    for key in ("market", "rules", "week"):
        out.append(("INSERT INTO meta (key,value,updated_at) VALUES (?,?,?) ON CONFLICT(key) DO UPDATE SET "
                    "value=excluded.value, updated_at=excluded.updated_at", [key, j(p[key]), now]))
    return out


def send(p: dict) -> int:
    endpoint = find_db()
    stmts = statements(p, int(time.time() * 1000))
    for i in range(0, len(stmts), 40):
        _call("POST", endpoint, {"batch": [{"sql": sql, "params": params} for sql, params in stmts[i:i + 40]]})
    return len(stmts)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--research", action="store_true")
    args = ap.parse_args(argv)
    if args.research:
        try:
            print(" ".join(research_codes()))
        except (urllib.error.URLError, RuntimeError, OSError, KeyError, ValueError, IndexError) as e:
            print(f"WARN 台帳の「毎週調査」の印を読めませんでした（今週は一筆なし）: {e}", file=sys.stderr)
            return 1 if args.strict else 0
        return 0
    p = build_payload()
    active = [s for s in p["stocks"] if s["watch"] == "active"]
    print(f"対象週 {p['week']}／銘柄 {len(p['stocks'])}（うち対象 {len(active)}）／週次の文章 {len(p['weekly'])} 件")
    for s in active:
        cs = s["metrics"]["canslim"]
        print(f"  {s['code']} {''.join(cs[k]['grade'] or '—' for k in 'CANVL')} {s['metrics']['score']}点 {s['name']}")
    if args.dry_run:
        return 0
    try:
        n = send(p)
    except (urllib.error.URLError, RuntimeError, OSError, KeyError, ValueError) as e:
        print(f"WARN 台帳に送れませんでした（公開側の週次は続行してよい）: {e}", file=sys.stderr)
        return 1 if args.strict else 0
    print(f"台帳に送りました（{n} 文）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
