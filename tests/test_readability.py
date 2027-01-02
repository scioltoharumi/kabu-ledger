"""「文字ばかりのページ」を公開させないための検査（2027-01-02 マスター指示）。

生成した HTML のうち、**開いて見える文字**（閉じた details の中身を除いた文字）を数える。
大分類（details.sec）は読み手が最初に押す場所なので、その1段目は開いたものとして数える。
上限に当たったら、上限を緩めるのではなく、文章を札か図に置き換えるか畳む。

実行: python tests/test_readability.py
"""
from __future__ import annotations

import functools
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import digest as DG  # noqa: E402
import weekly_note as W  # noqa: E402
from test_layout import _built_docs as _build_once  # noqa: E402

MAX_BLOCK = 95          # 開いて見える1段落の上限
MAX_STOCK = 3000        # 銘柄ページ全体（図の下の一覧・数字の札を含む）
MAX_ARTICLE = 3600      # 前提知識ページ全体（記事2本と棚の案内の合計）


@functools.lru_cache(maxsize=1)
def _built_docs() -> Path:      # 生成は重いので1回だけ
    return _build_once()


class Visible(HTMLParser):
    BLOCK = {"p", "li", "td", "div", "figcaption"}
    VOID = {"br", "hr", "img", "input", "meta", "link", "wbr", "path", "line", "rect", "circle"}

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[tuple[str, str]] = []
        self.total, self.blocks, self._buf = 0, [], []

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        self._flush(tag)
        self.stack.append((tag, dict(attrs).get("class") or ""))

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        self._flush(tag)
        if all(t != tag for t, _ in self.stack):
            return
        while self.stack:
            if self.stack.pop()[0] == tag:
                break

    def _flush(self, tag):
        if tag in self.BLOCK:
            t = "".join(self._buf)
            if t:
                self.blocks.append(t)
            self._buf = []

    def _hidden(self) -> bool:
        seen_sec = False
        for i, (tag, cls) in enumerate(self.stack):
            if tag in ("style", "script", "title", "svg", "footer", "nav", "header"):
                return True
            if tag == "details":
                if "sec" in cls.split() and not seen_sec:
                    seen_sec = True          # 大分類の1段目は開いたものとして数える
                elif not any(t == "summary" for t, _ in self.stack[i:]):
                    return True
        return False

    def handle_data(self, data):
        t = "".join(data.split())
        if t and not self._hidden():
            self.total += len(t)
            self._buf.append(t)


def _read(path: Path) -> Visible:
    v = Visible()
    v.feed(path.read_text(encoding="utf-8"))
    return v


def test_stock_pages_are_not_walls_of_text():
    bad = []
    for p in sorted((_built_docs() / "stock").glob("*.html")):
        v = _read(p)
        if v.total > MAX_STOCK:
            bad.append(f"{p.name}: 開いて見える文字が {v.total}字（上限 {MAX_STOCK}字）")
        bad += [f"{p.name}: {len(b)}字の段落が開いたまま — {b[:40]}…" for b in v.blocks if len(b) > MAX_BLOCK]
    assert not bad, "\n".join(bad[:20])


def test_every_chart_is_drawn():
    """図を宣言したのに描けていないと、画面には図の代わりに長い断り書きが出る。"""
    bad = [p.name for p in sorted((_built_docs() / "stock").glob("*.html"))
           if "を描けなかった" in p.read_text(encoding="utf-8")]
    assert not bad, f"描けていない図がある: {bad}（charts の unit と source を確かめる）"


def test_other_pages_are_not_walls_of_text():
    docs = _built_docs()
    v = _read(docs / "knowledge.html")
    assert v.total <= MAX_ARTICLE, f"knowledge.html: 開いて見える文字が {v.total}字"
    for name in ("about.html", "data.html"):
        text = (docs / name).read_text(encoding="utf-8")
        head = text.split('<details class="sec"')[0].split("<main", 1)[1]
        v = Visible()
        v.feed("<main" + head)
        assert v.total <= 400, f"{name}: 畳む前の文字が {v.total}字"


def test_digest_refuses_invented_numbers_and_wrong_marks():
    card = {"kind": "stat", "label": "率", "value": "11.2%", "mark": "✓"}
    sec = {"point": "要点", "cards": [card, dict(card)]}
    d = {"lead": "一行", "body_as_of": "2026-09", "sections": {k: sec for k in DG.SECTIONS}}
    assert DG.validate(d, "利益率は 11.2%✓ だった") == []
    assert any("本文に無い" in e for e in DG.validate(d, "利益率は 9%✓ だった"))
    assert any("mark に写す" in e for e in DG.validate(d, "利益率は 11.2%※ だった"))
    d["lead"] = "あ" * (DG.MAX_LEAD + 1)
    assert any("短く言い切る" in e for e in DG.validate(d, "利益率は 11.2%✓ だった"))


def test_digest_needs_a_figure_not_only_words():
    words = {"point": "要点", "cards": [{"kind": "point", "label": "注意"}] * 2}
    d = {"lead": "一行", "body_as_of": "2026-09", "sections": {k: words for k in DG.SECTIONS}}
    assert any("言葉の札" in e for e in DG.validate(d, ""))


def test_weekly_note_has_length_limits():
    assert W.note_too_long({}) == []
    assert W.note_too_long({"summary": "あ" * 40, "interpretation": ["い" * 60, "う" * 60], "next_week": ["え" * 30]}) == []
    assert len(W.note_too_long({"summary": "あ" * 41, "interpretation": ["い" * 121], "next_week": ["え" * 31]})) == 3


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
