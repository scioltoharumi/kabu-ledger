"""図の札（digests/{code}.yaml）。レポートの各節の先頭に置く「要点1行＋図の札」。

2027-01-02 マスター指示「テキストが多いと全く読まない。グラフィカルに、端的に」。
文章（reports/{code}.md）は記録として残し、ページでは畳む。札が表の顔になる。

**札は新しい事実を書く場所ではない。** 札に出す数字は必ずレポート本文にあり、
本文で付いている記号（✓※†）をそのまま mark に写す。validate がどちらも機械で確かめる。

body_as_of（YYYY-MM）は、畳んだ本文4節がいつまでに書かれたか。本文を見直したら直す。
sections の鍵は report.SECTIONS と同じ（company / financials / outlook / price）。
札の種類（kind）:
  share   全体に占める割合      label, value(%)
  change  前 → 後              label, from, to, unit, tone
  bars    横棒の比較            label, unit, items[{name, value, mark}]
  stat    大きな数字1つ         label, value(文字列), tone, note
  flow    流れ（数字を入れない） label, steps[文字列]
  point   言葉の札（リスク等）   label, tone, note
"""
from __future__ import annotations

import html
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = ("company", "financials", "outlook", "price")
KINDS = ("share", "change", "bars", "stat", "flow", "point")
TONES = ("good", "bad", "watch", "flat")
TONE_MARK = {"good": "▲", "bad": "▼", "watch": "!", "flat": "―"}
MARKS = ("", "✓", "※", "†")
MAX_LEAD, MAX_POINT, MAX_LABEL, MAX_NOTE, MAX_STEP, MAX_NAME = 40, 34, 16, 28, 10, 10
MIN_CARDS, MAX_CARDS = 2, 5
NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
# 数字の直後に来うる単位。この後ろに記号（✓※†）があるかを見る
UNIT = r"(?:億円|百万円|万円|千株|万株|円|株|倍|%|％|名|人|社|件|か月|年|日|ポイント|pt|程度|超|強|弱|\*\*|\s)*"


def load(code: str, root: Path = ROOT) -> dict | None:
    path = root / "digests" / f"{code}.yaml"
    if not path.exists():
        return None
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _num(x) -> str:
    """比べるための正規形。7,800 / 7800 / 7800.0 を同じにする。符号は見ない。"""
    v = abs(float(str(x).replace(",", "").replace("△", "").replace("−", "-").replace("+", "")))
    return f"{v:g}" if v < 1e6 else str(v)


def body_numbers(text: str) -> dict[str, set[str]]:
    """本文の数字 → その直後に付いていた記号の集合（無印は空文字）。"""
    out: dict[str, set[str]] = {}
    for m in NUM_RE.finditer(text):
        tail = re.match(UNIT + r"([✓※†]?)", text[m.end():])
        out.setdefault(_num(m.group()), set()).add(tail.group(1) if tail else "")
    return out


def _text_numbers(s) -> list[str]:
    return [_num(m) for m in NUM_RE.findall(str(s or ""))]


def validate(data: dict, report_text: str) -> list[str]:
    """問題の一覧。空なら合格。"""
    errs: list[str] = []
    nums = body_numbers(report_text)

    def length(where, name, value, limit, required=True):
        s = str(value or "").strip()
        if required and not s:
            errs.append(f"{where}: {name} が無い")
        if len(s) > limit:
            errs.append(f"{where}: {name} が {len(s)}字（上限 {limit}字）。短く言い切る — 「{s}」")

    def known(where, values, mark=None):
        for n in values:
            if n not in nums:
                errs.append(f"{where}: 数字 {n} がレポート本文に無い。札に新しい事実を書かない")
            elif mark is not None:
                want = nums[n] - {""}
                if mark not in MARKS:
                    errs.append(f"{where}: mark は {MARKS} のどれか — {mark!r}")
                elif want and mark not in want:
                    errs.append(f"{where}: 数字 {n} は本文で {'/'.join(sorted(want))} が付いている。mark に写す")

    length("lead", "lead", data.get("lead"), MAX_LEAD)
    known("lead", _text_numbers(data.get("lead")))
    if not re.match(r"^\d{4}-\d{2}$", str(data.get("body_as_of") or "")):
        errs.append("body_as_of（本文4節をいつまでに書いたか。YYYY-MM）が無い")
    secs = data.get("sections") or {}
    for key in SECTIONS:
        sec = secs.get(key)
        if not isinstance(sec, dict):
            errs.append(f"{key}: 札が無い")
            continue
        length(key, "point", sec.get("point"), MAX_POINT)
        known(key, _text_numbers(sec.get("point")))
        cards = sec.get("cards") or []
        if not MIN_CARDS <= len(cards) <= MAX_CARDS:
            errs.append(f"{key}: 札は {MIN_CARDS}〜{MAX_CARDS}枚（今 {len(cards)}枚）")
        if cards and all(c.get("kind") == "point" for c in cards):
            errs.append(f"{key}: 言葉の札（point）だけになっている。図か数字の札を1枚は入れる")
        for i, c in enumerate(cards, 1):
            w, kind = f"{key} {i}枚目", c.get("kind")
            if kind not in KINDS:
                errs.append(f"{w}: kind は {KINDS} のどれか — {kind!r}")
                continue
            length(w, "label", c.get("label"), MAX_LABEL)
            length(w, "note", c.get("note"), MAX_NOTE, required=False)
            known(w, _text_numbers(c.get("label")) + _text_numbers(c.get("note")))
            if kind in ("change", "stat", "point") and c.get("tone", "flat") not in TONES:
                errs.append(f"{w}: tone は {TONES} のどれか")
            mark = str(c.get("mark") or "")
            try:
                if kind == "share":
                    if not 0 <= float(c["value"]) <= 100:
                        errs.append(f"{w}: 割合が 0〜100 の外")
                    known(w, [_num(c["value"])], mark)
                elif kind == "change":
                    known(w, [_num(c["from"]), _num(c["to"])], mark)
                elif kind == "bars":
                    items = c["items"]
                    if not 2 <= len(items) <= 6:
                        errs.append(f"{w}: 横棒は2〜6本")
                    for it in items:
                        length(w, "name", it.get("name"), MAX_NAME)
                        known(w, [_num(it["value"])], str(it.get("mark") or ""))
                elif kind == "stat":
                    length(w, "value", c.get("value"), 12)
                    known(w, _text_numbers(c.get("value")), mark)
                elif kind == "flow":
                    steps = c["steps"]
                    if not 2 <= len(steps) <= 5:
                        errs.append(f"{w}: 流れは2〜5段")
                    for s in steps:
                        length(w, "step", s, MAX_STEP)
                        if re.search(r"\d", str(s)):
                            errs.append(f"{w}: 流れ図に数字を入れない — {s}")
            except (KeyError, TypeError, ValueError) as e:
                errs.append(f"{w}: {kind} に要る項目が無いか、数字でない（{type(e).__name__}: {e}）")
    return errs


# ---------------------------------------------------------------- 描画

def _e(x) -> str:
    return html.escape(str(x if x is not None else ""))


def _fmt(v) -> str:
    f = float(str(v).replace(",", ""))
    s = f"{abs(f):,.10g}" if abs(f) < 1e6 else f"{abs(f):,.0f}"
    return ("△" if f < 0 else "") + s


def _mark(m) -> str:
    return f'<sup class="dg-m">{_e(m)}</sup>' if m else ""


def _card(c: dict) -> str:
    kind, tone = c["kind"], c.get("tone", "flat")
    label = f'<div class="dg-l">{_e(c.get("label"))}</div>'
    note = f'<div class="dg-n">{_e(c["note"])}</div>' if c.get("note") else ""
    mark = _mark(c.get("mark"))
    if kind == "share":
        v = float(c["value"])
        body = (f'<div class="dg-v">{_fmt(v)}<small>%</small>{mark}</div>'
                f'<div class="dg-bar"><i style="width:{v:.1f}%"></i></div>')
    elif kind == "change":
        a, b = float(c["from"]), float(c["to"])
        top = max(abs(a), abs(b)) or 1
        unit = _e(c.get("unit"))
        body = "".join(
            f'<div class="dg-row"><span>{n}</span><div class="dg-bar"><i class="{cls}{" neg" if v < 0 else ""}" '
            f'style="width:{abs(v) / top * 100:.1f}%"></i></div><b>{_fmt(v)}{unit}{mark}</b></div>'
            for n, v, cls in (("前", a, "old"), ("後", b, f"t-{tone}")))
    elif kind == "bars":
        vals = [float(i["value"]) for i in c["items"]]
        top = max(abs(v) for v in vals) or 1
        unit = _e(c.get("unit"))
        body = "".join(
            f'<div class="dg-row"><span>{_e(i["name"])}</span><div class="dg-bar"><i class="{"neg" if v < 0 else ""}" '
            f'style="width:{abs(v) / top * 100:.1f}%"></i></div><b>{_fmt(v)}{unit}{_mark(i.get("mark"))}</b></div>'
            for i, v in zip(c["items"], vals))
    elif kind == "stat":
        body = f'<div class="dg-v t-{_e(tone)}">{_e(c["value"])}{mark}</div>'
    elif kind == "flow":
        body = '<div class="dg-flow">' + "<i>→</i>".join(f"<span>{_e(s)}</span>" for s in c["steps"]) + "</div>"
    else:
        return (f'<div class="dg-c dg-point t-{_e(tone)}"><span class="dg-ic">{TONE_MARK[tone]}</span>'
                f'<div><div class="dg-pl">{_e(c.get("label"))}</div>{note}</div></div>')
    wide = (" dg-wide" if kind in ("flow", "bars", "change") else "") + (" dg-bars" if kind == "bars" else "")
    return f'<div class="dg-c{wide}">{label}{body}{note}</div>'


def render_section(sec: dict) -> str:
    return (f'<p class="dg-point-line">{_e(sec.get("point"))}</p>'
            f'<div class="dg">{"".join(_card(c) for c in sec.get("cards") or [])}</div>')


def main(argv: list[str]) -> int:
    """python src/digest.py 1942 1944 … 札の検査（レポート本文との突き合わせ）。"""
    bad = 0
    for code in argv:
        data = load(code)
        errs = (["digests の yaml が無い"] if data is None
                else validate(data, (ROOT / "reports" / f"{code}.md").read_text(encoding="utf-8")))
        print(f"{code}: {'OK' if not errs else f'{len(errs)}件'}")
        for e in errs:
            print(f"  - {e}")
        bad += bool(errs)
    return 1 if bad else 0


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv[1:]))
