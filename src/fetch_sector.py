"""東証33業種別株価指数の週足を取り、data/sectors/weekly.csv に積む。

CAN-SLIM の M を「市場全体」ではなく「その株の業種」で見るための値（2027-01-02 マスター承認）。
取得元は data/sources.yaml の sector_index だけ。1出典なので status は SINGLE_SOURCE。
**確定した週だけ**を積む（進行中の週は値が動くので append-only と両立しない）。
ページの題名が業種名で始まらなければ、その業種は欠測にする（指数コードの取り違え対策）。

  python src/fetch_sector.py            33業種
  python src/fetch_sector.py --sector 電気機器
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
import yaml
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
JST = timezone(timedelta(hours=9))
FIELDS = ["date", "sector", "index_code", "close", "status", "source", "source_url", "fetched_at"]
OUT = ROOT / "data" / "sectors" / "weekly.csv"


def _num(text: str) -> float | None:
    try:
        return float(str(text).replace(",", "").strip())
    except ValueError:
        return None


def _date(text: str) -> str | None:
    parts = str(text).strip().split("/")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    return f"20{int(parts[0]):02d}-{int(parts[1]):02d}-{int(parts[2]):02d}"


def parse_weekly(html: str, title_head: str, selector: str) -> list[tuple[str, float]] | None:
    """[(週の最終営業日, 終値)]。題名が業種名で始まらなければ None（取り違え）。"""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else ""
    if not title.startswith(title_head + "の"):
        return None
    table = soup.select_one(selector)
    out = []
    for tr in (table.find_all("tr") if table else []):
        cells = [c.get_text(strip=True) for c in tr.find_all(["th", "td"])]
        if len(cells) >= 5:
            d, close = _date(cells[0]), _num(cells[4])
            if d and close is not None:
                out.append((d, close))
    return out


def week_start(now: datetime) -> str:
    """今週の月曜（JST）。これより前の日付の行だけが確定した週。"""
    return (now.date() - timedelta(days=now.weekday())).isoformat()


def append_only(path: Path, rows: list[dict]) -> int:
    existing = set()
    if path.exists():
        with path.open(encoding="utf-8", newline="") as f:
            existing = {(r["date"], r["sector"]) for r in csv.DictReader(f)}
    new = sorted((r for r in rows if (r["date"], r["sector"]) not in existing),
                 key=lambda r: (r["date"], r["index_code"]))
    if not new:
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    header = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        if header:
            w.writeheader()
        w.writerows(new)
    return len(new)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sector", help="1業種だけ取得する（動作確認用）")
    args = ap.parse_args()
    cfg = yaml.safe_load((ROOT / "data" / "sources.yaml").read_text(encoding="utf-8"))
    pol, sc = cfg["fetch_policy"], cfg["sector_index"]
    now = datetime.now(JST)
    limit = week_start(now)
    rows, failed = [], []
    for i, sector in enumerate(sc["sectors"]):
        if args.sector and sector != args.sector:
            continue
        index_code = f"{sc['first_code'] + i:04d}"
        url = sc["url"].format(index_code=index_code)
        try:
            r = requests.get(url, headers={"User-Agent": pol["user_agent"]}, timeout=pol["timeout_sec"])
            r.encoding = "utf-8"
            parsed = parse_weekly(r.text, (sc.get("title_alias") or {}).get(sector, sector), sc["table_selector"]) if r.status_code == 200 else None
        except requests.RequestException:
            parsed = None
        if not parsed:
            failed.append(sector)
        else:
            rows += [{"date": d, "sector": sector, "index_code": index_code, "close": close,
                      "status": "SINGLE_SOURCE", "source": "kabutan", "source_url": url,
                      "fetched_at": now.isoformat()} for d, close in parsed if d < limit]
        time.sleep(pol["interval_sec"])
    added = append_only(OUT, rows)
    print(f"業種指数: {len(rows)}行を確認 → {added}件を追記")
    if failed:
        print(f"要確認: 業種指数の取得失敗 {', '.join(failed)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
