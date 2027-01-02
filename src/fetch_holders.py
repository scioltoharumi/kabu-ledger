"""大口の動き（大株主の上位・大量保有報告書）を取り、data/holders/ に積む。

CAN-SLIM の I（機関投資家の動き）を、出来高と合わせて「需給」として見るための値
（2027-01-02 マスター承認）。取得元は data/sources.yaml の holders だけ。
1出典なので status は SINGLE_SOURCE。**数字の解釈はしない**（誰が機関かの分類は使う側）。

  data/holders/top/{code}.csv      period, holder, rank, pct     半年ごとの大株主の上位
  data/holders/reports/{code}.csv  date, holder, before_pct, after_pct, shares  5%ルールの報告

  python src/fetch_holders.py            監視中の全銘柄
  python src/fetch_holders.py --code 9344
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
import yaml
from bs4 import BeautifulSoup

import yamlio as Y

ROOT = Path(__file__).resolve().parents[1]
JST = timezone(timedelta(hours=9))
TOP_FIELDS = ["period", "code", "holder", "rank", "pct", "status", "source_url", "fetched_at"]
REP_FIELDS = ["date", "code", "holder", "before_pct", "after_pct", "shares", "status", "source_url", "fetched_at"]
RANK_RE = re.compile(r"(\d+)\s*位\s*([\d.]+)\s*%")
PERIOD_RE = re.compile(r"^(\d{4})/(\d{1,2})$")
YEAR_RE = re.compile(r"(\d{4})年に報告義務発生")
CHANGE_RE = re.compile(r"([\d.]+)\s*→\s*([\d.]+)\s*%")
MD_RE = re.compile(r"^(\d{1,2})/(\d{1,2})$")


def _cells(tr) -> list[str]:
    return [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]


def parse_top(html: str, selector: str) -> list[dict]:
    """大株主の表 → [{period, holder, rank, pct}]。期は 2026/06 → 2026-06。"""
    table = BeautifulSoup(html, "html.parser").select_one(selector)
    if not table:
        return []
    trs = table.find_all("tr")
    if not trs:
        return []
    periods = []
    for h in _cells(trs[0])[1:]:
        m = PERIOD_RE.match(h)
        periods.append(f"{m.group(1)}-{int(m.group(2)):02d}" if m else None)
    out = []
    for tr in trs[1:]:
        cells = _cells(tr)
        if len(cells) < 2 or not cells[0]:
            continue
        for period, cell in zip(periods, cells[1:]):
            m = RANK_RE.search(cell)
            if period and m:
                out.append({"period": period, "holder": cells[0], "rank": int(m.group(1)), "pct": float(m.group(2))})
    return out


def parse_reports(html: str, selector: str) -> list[dict]:
    """大量保有の表 → [{date, holder, before_pct, after_pct, shares}]。年は見出し行から補う。"""
    table = BeautifulSoup(html, "html.parser").select_one(selector)
    out, year = [], None
    for tr in (table.find_all("tr") if table else []):
        cells = _cells(tr)
        if len(cells) == 1:
            m = YEAR_RE.search(cells[0])
            year = int(m.group(1)) if m else year
            continue
        if len(cells) < 4 or year is None:
            continue
        md, ch = MD_RE.match(cells[0]), CHANGE_RE.search(cells[2])
        if md and ch:
            out.append({"date": f"{year}-{int(md.group(1)):02d}-{int(md.group(2)):02d}", "holder": cells[1],
                        "before_pct": float(ch.group(1)), "after_pct": float(ch.group(2)), "shares": cells[3]})
    return out


def append_only(path: Path, rows: list[dict], fields: list[str], key: tuple[str, str]) -> int:
    existing = set()
    if path.exists():
        with path.open(encoding="utf-8", newline="") as f:
            existing = {(r[key[0]], r[key[1]]) for r in csv.DictReader(f)}
    seen, new = set(), []
    for r in sorted(rows, key=lambda r: (r[key[0]], r[key[1]])):
        k = (r[key[0]], r[key[1]])
        if k not in existing and k not in seen:
            seen.add(k)
            new.append(r)
    if not new:
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    header = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        if header:
            w.writeheader()
        w.writerows(new)
    return len(new)


def _get(url: str, pol: dict) -> str | None:
    try:
        r = requests.get(url, headers={"User-Agent": pol["user_agent"]}, timeout=pol["timeout_sec"])
        r.encoding = "utf-8"
        return r.text if r.status_code == 200 else None
    except requests.RequestException:
        return None
    finally:
        time.sleep(pol["interval_sec"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", help="1銘柄だけ取得する（動作確認用）")
    args = ap.parse_args()
    cfg = yaml.safe_load((ROOT / "data" / "sources.yaml").read_text(encoding="utf-8"))
    master = yaml.safe_load((ROOT / "data" / "master.yaml").read_text(encoding="utf-8"))
    pol, hc = cfg["fetch_policy"], cfg["holders"]
    stocks = ([s for s in master["stocks"] if str(s["code"]) == args.code]
              if args.code else Y.watched_stocks(master))
    failed = []
    for s in stocks:
        code = str(s["code"])
        now = datetime.now(JST).isoformat()
        url = hc["top"]["url"].format(code=code)
        html = _get(url, pol)
        if html is None:
            failed.append(code)
            continue
        base = {"code": code, "status": "SINGLE_SOURCE", "fetched_at": now}
        top = [{**r, **base, "source_url": url} for r in parse_top(html, hc["top"]["table_selector"])]
        n_top = append_only(ROOT / "data" / "holders" / "top" / f"{code}.csv", top, TOP_FIELDS, ("period", "holder"))
        n_rep, reps = 0, []
        m = re.search(hc["reports"]["ecode_link"], html)
        if m:
            rurl = hc["reports"]["url"].format(ecode=m.group(1))
            rhtml = _get(rurl, pol)
            if rhtml is not None:
                reps = [{**r, **base, "source_url": rurl} for r in parse_reports(rhtml, hc["reports"]["table_selector"])]
                n_rep = append_only(ROOT / "data" / "holders" / "reports" / f"{code}.csv", reps, REP_FIELDS, ("date", "holder"))
        print(f"{code} {s['name']}: 大株主 {len(top)}行 → {n_top}件を追記／大量保有 {len(reps)}行 → {n_rep}件を追記")
    if failed:
        print(f"要確認: 大株主の取得失敗 {', '.join(failed)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
