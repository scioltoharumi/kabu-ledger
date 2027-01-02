"""台帳の見た目。build.py を小さく保つために分離している。

方針（v3.0）:
  - 落ち着いた紙面調。読み物としてのレポートが主役
  - スマホ閲覧を一級市民とする
  - 表は横スクロールを内側に閉じ込め、ページ本体は横に流れない
  - 「字の壁」対策。背景とカードの2層で面を作り、重要数値は
    KPI タイル（.kpi-tile）で大きく出す。表はゼブラで行を追いやすくする。
    検証状態の印（未検証・手書き等）の見え方は変えない（隠せないことが目的）
  - v3.0: 全ページ共通の固定ヘッダー・一覧の判定/前週末比/スパークライン。
    一覧のフィルターはカスケードの教訓（下記）を踏まえ、隠す規則を
    **スタイルシート末尾に !important で1本だけ**置く

カスケードの教訓（2026-08-29 のフィルター不発）:
  `tr.row-excluded{display:none}` と スマホ用の `.list-table tr{display:block}` は
  同じ詳細度 (0,1,1) で、**後に書いたスマホ用が勝つ**。結果、640px 以下では
  フィルターが完全に無効だった（スマホ閲覧が一級市民のサイトで）。
  display を条件で切り替える規則は、必ず末尾 + !important で置くこと。
"""

CSS = """
:root{--paper:#f5f4f0;--card:#ffffff;--ink:#1c1c1a;--dim:#5f5e58;--rule:#dedcd4;
--soft:#f0eee8;--accent:#23548c;--accent-soft:#eef3f9;--warn:#8a5a00;
--danger:#9a3324;--good:#1f6f43;--flag:#7a4f9a;
--pos:#1d5fae;--neg:#b32e2e;
--shadow:0 1px 2px rgba(28,28,26,.05);--shadow-2:0 2px 8px rgba(28,28,26,.07)}
*{box-sizing:border-box}
body{background:var(--paper);color:var(--ink);margin:0;
font-family:"Hiragino Kaku Gothic ProN","Yu Gothic","Noto Sans JP",sans-serif;
line-height:1.85;font-size:15.5px;-webkit-text-size-adjust:100%}
main{max-width:52rem;margin:0 auto;padding:1.6rem 1.25rem 4rem}
/* 全ページ共通の固定ヘッダー。どのページからでも1タップで台帳へ戻れる */
.site{position:sticky;top:0;z-index:30;background:var(--paper);
border-bottom:1px solid var(--rule)}
@supports (backdrop-filter:blur(8px)){
.site{background:color-mix(in srgb,var(--paper) 86%,transparent);
backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px)}}
/* ヘッダーは全幅（ブランド左端・ナビ右端）。本文列の幅がページごとに
   違っても（52rem / wide 74rem）、ヘッダーだけはどのページでも同じ見え方 */
.site-in{margin:0 auto;display:flex;align-items:center;
gap:.4rem .9rem;padding:.5rem 1.5rem;flex-wrap:wrap}
.brand{font-weight:700;color:var(--ink);text-decoration:none;font-size:.95rem;
letter-spacing:.02em;white-space:nowrap}
.brand:hover{color:var(--accent)}
.site nav{margin:0 0 0 auto;display:flex;gap:.4rem;flex-wrap:wrap}
h1{font-size:1.7rem;font-weight:700;letter-spacing:.02em;margin:0 0 .4rem;line-height:1.35}
h2{font-size:1.15rem;font-weight:700;margin:3rem 0 1rem;padding:.15rem 0 .15rem .7rem;
border-left:4px solid var(--accent);border-bottom:0;line-height:1.5}
h3{font-size:1rem;font-weight:700;margin:2rem 0 .4rem;color:var(--ink)}
h4{font-size:.92rem;font-weight:700;margin:1.4rem 0 .3rem;color:var(--dim)}
p{margin:.7rem 0}
.lede{color:var(--dim);margin:0 0 1.5rem;font-size:.92rem}
nav{font-size:.82rem;color:var(--dim)}
nav a{display:inline-block;padding:.16rem .7rem;
background:var(--card);border:1px solid var(--rule);border-radius:999px;
text-decoration:none;color:var(--dim)}
nav a:hover{color:var(--ink);border-color:var(--ink)}
nav a:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch;margin:1rem 0;
background:var(--card);border:1px solid var(--rule);border-radius:6px;
box-shadow:var(--shadow)}
.scroll table{margin:0}
table{width:100%;border-collapse:collapse;margin:1rem 0;font-size:.88rem}
th,td{text-align:left;padding:.55rem .7rem;border-bottom:1px solid var(--rule);
vertical-align:top}
thead th{font-weight:700;color:var(--dim);font-size:.76rem;letter-spacing:.04em;
white-space:nowrap;background:var(--soft);border-bottom:1px solid var(--rule)}
tbody tr:last-child td{border-bottom:0}
/* ゼブラ。行を目で追いやすくする（一覧表はホバー色があるので除外） */
table:not(.list-table) tbody tr:nth-child(even) td{background:#faf9f6}
/* 1列目を折り返さないのは、日付・コードのような短い見出し列だけを想定している。
   本文が入る列にかかると表が画面外まで伸び、他の列が押し出されて行が縦に潰れる。
   本文を持つ表（一覧・Markdown 由来）は .prose-table を付けて折り返させる。 */
td:first-child{white-space:nowrap}
.prose-table td{white-space:normal;overflow-wrap:anywhere}
blockquote{margin:1.2rem 0;padding:.9rem 1.1rem;background:var(--accent-soft);
border-left:3px solid var(--accent);border-radius:0 6px 6px 0;font-size:.92rem}
blockquote p{margin:.3rem 0}
ul,ol{margin:.7rem 0;padding-left:1.4rem}
li{margin:.35rem 0}
code{font-family:ui-monospace,"SF Mono",Menlo,monospace;font-size:.85em;
background:var(--soft);padding:.08rem .32rem;border-radius:2px;overflow-wrap:anywhere}
pre{background:var(--soft);padding:.9rem;overflow-x:auto;font-size:.82rem;
line-height:1.6;border-radius:6px}
pre code{background:none;padding:0}
a{color:var(--accent);text-decoration:underline;text-underline-offset:2px;
text-decoration-color:var(--rule);overflow-wrap:anywhere}
a:hover{text-decoration-color:var(--accent)}
hr{border:0;border-top:1px solid var(--rule);margin:2.5rem 0}
footer{margin-top:4rem;padding-top:1rem;border-top:1px solid var(--rule);
color:var(--dim);font-size:.78rem}

/* KPI タイル。重要数値を大きく・囲って出す（値はすべて data/ 由来。
   採用値でないものはラベルに（参考）等を必ず併記する） */
.kpi{display:grid;grid-template-columns:repeat(auto-fit,minmax(9.5rem,1fr));
gap:.7rem;margin:1.3rem 0 1.8rem}
.kpi-tile{background:var(--card);border:1px solid var(--rule);border-radius:8px;
padding:.75rem .9rem .7rem;box-shadow:var(--shadow)}
.kpi-tile .k-label{display:block;font-size:.72rem;font-weight:700;
color:var(--dim);letter-spacing:.05em;margin-bottom:.15rem}
.kpi-tile .k-value{display:block;font-size:1.45rem;font-weight:700;
line-height:1.3;font-variant-numeric:tabular-nums;letter-spacing:.01em;
white-space:nowrap}
.kpi-tile .k-sub{display:block;font-size:.72rem;color:var(--dim);margin-top:.1rem;
overflow-wrap:anywhere}
.kpi-tile .k-value-sm{font-size:1.02rem;padding:.2rem 0 .15rem}
/* トップのタイルは銘柄名を並べるので、sub を読める大きさ・行間にする */
.kpi-index .k-sub{font-size:.76rem;line-height:1.75}
.kpi-index .k-value .k-value-sm{white-space:normal}
.kpi-index a{color:var(--ink)}
.kpi-index .nw{white-space:nowrap}
.k-unit{font-size:.8rem;font-weight:700;color:var(--dim);margin-left:.1rem}
/* 騰落の色。図（.viz）と同じ意味づけ＝青が改善・赤が悪化（符号も必ず併記する。
   色だけに意味を持たせない） */
.chg-pos{color:var(--pos)}
.chg-neg{color:var(--neg)}

/* 図の札（digests/）。文章の代わりに節の先頭へ置く */
.dg-point-line{font-size:1.08rem;font-weight:700;line-height:1.55;margin:.2rem 0 .8rem}
.dg{display:grid;grid-template-columns:repeat(auto-fit,minmax(9.5rem,1fr));gap:.6rem;margin:0 0 1rem}
.dg-c{background:var(--card);border:1px solid var(--rule);border-radius:10px;padding:.7rem .85rem;min-width:0}
.dg-3{grid-template-columns:repeat(3,1fr)}.dg-3 .dg-c{padding:.55rem .6rem}.dg-3 .dg-v{font-size:1.2rem}
.dg-lead{margin-top:0}
.dg-wide,.dg-point{grid-column:1/-1}
.dg-l{font-size:.76rem;font-weight:700;color:var(--dim);line-height:1.5}
.dg-n{font-size:.78rem;color:var(--dim);line-height:1.5;margin-top:.15rem}
.dg-v{font-size:1.6rem;font-weight:700;line-height:1.35;font-variant-numeric:tabular-nums}
.dg-v small{font-size:.9rem}.dg-m{font-size:.62rem;font-weight:400;color:var(--dim);margin-left:.1rem}
.dg-bar{height:.8rem;border-radius:4px;background:var(--soft);overflow:hidden;min-width:0}
.dg-bar i{display:block;height:100%;background:var(--accent);border-radius:4px}
.dg-bar i.old{background:#b9b6ab}.dg-bar i.neg{background:var(--neg)}
.dg-row{display:grid;grid-template-columns:minmax(1.4rem,auto) 1fr auto;gap:.6rem;align-items:center;font-size:.82rem;margin:.35rem 0}
.dg-row span{min-width:1.4rem;max-width:7.5rem;line-height:1.35}.dg-row b{font-variant-numeric:tabular-nums;white-space:nowrap}
.dg-bars .dg-row{grid-template-columns:5.6rem 1fr minmax(5.4rem,auto)}.dg-bars b{text-align:right}
.dg-flow{display:flex;flex-wrap:wrap;gap:.35rem;align-items:center;margin-top:.35rem}
.dg-flow span{background:var(--accent-soft);border:1px solid var(--accent);border-radius:8px;padding:.25rem .6rem;font-size:.84rem;font-weight:700}
.dg-flow i{font-style:normal;color:var(--accent)}
.dg-v.t-good{color:var(--pos)}.dg-v.t-bad{color:var(--neg)}.dg-v.t-watch{color:var(--warn)}
.dg-bar i.t-good{background:var(--pos)}.dg-bar i.t-bad{background:var(--neg)}.dg-bar i.t-watch{background:var(--warn)}
.dg-point{display:flex;gap:.7rem;align-items:center;border-left:5px solid var(--rule)}
.dg-point.t-good{border-left-color:var(--pos)}.dg-point.t-bad{border-left-color:var(--neg)}.dg-point.t-watch{border-left-color:#d79a1e}
.dg-ic{flex:none;width:1.7rem;height:1.7rem;border-radius:50%;display:grid;place-items:center;font-weight:700;font-size:.85rem;background:var(--soft);color:var(--dim)}
.t-good .dg-ic{background:#e3ecf8;color:var(--pos)}.t-bad .dg-ic{background:#f7e5e1;color:var(--neg)}.t-watch .dg-ic{background:#f8ecd4;color:var(--warn)}
.dg-pl{font-weight:700;font-size:.92rem;line-height:1.45}
details.more{margin:.6rem 0 1.4rem;background:transparent;border-style:dashed}
details.more>summary{font-weight:400}
details.viz-from{margin:.3rem 0 0;border:0;background:none;padding:0}
details.viz-from>summary{font-size:.7rem;font-weight:400}

/* 銘柄カード（一覧） */
.card{border:1px solid var(--rule);border-radius:8px;padding:1.1rem 1.2rem;
margin:1.1rem 0;background:var(--card);box-shadow:var(--shadow)}
.card h3{margin:0 0 .1rem;font-size:1.1rem}
.card .meta{color:var(--dim);font-size:.78rem;margin:0 0 .7rem}
.card .oneline{font-size:.95rem;margin:.5rem 0 .8rem}
.card .week{background:var(--soft);padding:.6rem .8rem;border-radius:6px;
font-size:.86rem;margin:.6rem 0 0}
.card .week .wk{font-weight:700;font-size:.78rem;color:var(--dim);
display:block;margin-bottom:.2rem}
.flag{display:inline-block;padding:.08rem .55rem;border-radius:999px;font-size:.72rem;
font-weight:700;color:#fff;background:var(--flag);margin-left:.4rem;
vertical-align:middle}
.pill{display:inline-block;padding:.08rem .55rem;border-radius:999px;font-size:.72rem;
font-weight:700;background:var(--soft);color:var(--dim);margin-right:.4rem}
.pill-warn{background:#f8ecd4;color:var(--warn)}
.pill-danger{background:#f7e5e1;color:var(--danger)}
.pill-good{background:#e2efe6;color:var(--good)}
.none{color:var(--dim);font-size:.9rem;padding:1rem;background:var(--soft);
border-radius:6px}
.num{font-variant-numeric:tabular-nums;
font-family:ui-monospace,"SF Mono",Menlo,monospace}
/* 数値セルは桁の途中で折り返さない（.prose-table の overflow-wrap:anywhere が
   数字にも効いて「1桁ずつ縦に落ちる」のを防ぐ。幅が足りない表は .scroll が
   横スクロールで受ける） */
td.num,th.num{white-space:nowrap;overflow-wrap:normal}
/* 週次アップデートの1エントリ＝1カード。長い時系列を面で区切る */
.upd{background:var(--card);border:1px solid var(--rule);border-left:3px solid var(--accent);
border-radius:6px;padding:1rem 1.2rem;margin:1.1rem 0;box-shadow:var(--shadow)}
.upd h3{display:inline-block;margin:0 0 .5rem;font-size:.8rem;font-weight:700;
color:var(--accent);background:var(--accent-soft);padding:.12rem .7rem;
border-radius:999px}
.upd h4{margin-top:1rem}

/* 図。色は dataviz のバリデータで検証済み（light 面 #fdfdfc 上で全項目 PASS）。
   黒字=青 / 赤字=赤。「黒字=緑」は赤緑色覚で赤との ΔE が 4.1 しかなく採らない。 */
.viz{margin:1.6rem 0;background:var(--card);border:1px solid var(--rule);
border-radius:8px;padding:1rem 1rem .8rem;box-shadow:var(--shadow);
--viz-pos:#2a78d6;--viz-neg:#d03b3b;--viz-grid:#e1e0d9;--viz-axis:#c3c2b7;
--viz-ink:#0b0b0b;--viz-muted:#898781;--viz-surface:#ffffff}
.viz svg{width:100%;height:auto;display:block;overflow:visible}
.viz figcaption{color:var(--dim);font-size:.82rem;margin-top:.5rem;line-height:1.7}
/* 図の出所。検証済みか手書きかを図と一緒に必ず見せる（同じ見た目で並べない） */
.viz-src{color:var(--dim);font-size:.74rem;line-height:1.6;margin:.45rem 0 0;
padding:.35rem .55rem;background:var(--soft);border-left:2px solid var(--good);
border-radius:2px;overflow-wrap:anywhere}
.viz-src-hand{border-left-color:var(--warn);background:#f8ecd4;color:var(--warn)}
/* 一覧のフィルター（checkbox + label + 兄弟セレクタ。JS なし）。
   既定は対象外を隠し、ボタンで出す。隠した行は Ctrl+F でも当たらないので、
   ボタンのラベルに件数を必ず出す（build.py 側で組み立てている）。
   ★行を隠す規則そのものは**スタイルシート末尾**にある（カスケードの教訓） */
.list-wrap{position:relative}
.filter-toggle{position:absolute;opacity:0;width:1px;height:1px;pointer-events:none}
.list-toolbar{display:flex;align-items:center;gap:.5rem .8rem;flex-wrap:wrap;
margin:1rem 0 .2rem}
.filter-btn{display:inline-flex;align-items:center;gap:.45rem;cursor:pointer;
user-select:none;padding:.34rem .9rem;border:1px solid var(--rule);
border-radius:999px;background:var(--card);color:var(--dim);
font-size:.8rem;font-weight:700;line-height:1.6;box-shadow:var(--shadow);
transition:background .12s ease,color .12s ease,border-color .12s ease}
.filter-btn::before{content:"";width:.55rem;height:.55rem;border-radius:50%;
background:var(--rule);transition:background .12s ease}
.filter-btn:hover{background:var(--soft);color:var(--ink)}
/* トグルの input は自分の label の**直前**に置く（build.py の _toggle が正）。
   見た目は隣接セレクタ + で自分の label だけに効かせる。
   行の表示・非表示は末尾の :has() 規則が担う */
.filter-toggle:focus-visible+.filter-btn{
outline:2px solid var(--accent);outline-offset:2px}
.filter-toggle:checked+.filter-btn{background:var(--accent-soft);
border-color:var(--accent);color:var(--accent)}
.filter-toggle:checked+.filter-btn::before{background:var(--accent)}
.filter-btn .f-off{display:none}
.filter-toggle:checked+.filter-btn .f-on{display:none}
.filter-toggle:checked+.filter-btn .f-off{display:inline}
/* 絞り込みチップ。既定=表示（checked）なので、checked を強調色にせず
   「外した（隠している）」側を消し込みの見た目にする */
.filter-btn.chip{padding:.16rem .6rem;font-size:.74rem;box-shadow:none;
margin:0}
.filter-toggle:checked+.filter-btn.chip{background:var(--card);
border-color:var(--rule);color:var(--dim)}
.filter-toggle:checked+.filter-btn.chip::before{background:var(--good)}
.filter-toggle:not(:checked)+.filter-btn.chip{opacity:.5;border-style:dashed;
text-decoration:line-through}
.list-filters{margin:.1rem 0 .2rem;gap:.35rem .45rem}
.fl-cap{font-size:.72rem;font-weight:700;color:var(--dim);margin-left:.3rem}
.fl-cap:first-child{margin-left:0}
.filter-note{font-size:.74rem;color:var(--dim);line-height:1.7;flex:1 1 16rem}
/* 表示中の対象外行は「凍った記録」だと分かる見た目にする（PC・スマホ共通） */
tr.row-excluded td{background:#f6f3ea}
.list-table tr.row-excluded:hover td{background:#f6f3ea}
tr.row-excluded .nm a{color:var(--dim)}
/* 一覧の判定スタンプと前週末比・スパークライン */
.stamp{display:inline-block;padding:.1rem .6rem;border-radius:6px;
font-size:.76rem;font-weight:700;background:var(--soft);color:var(--dim);
border:1px solid var(--rule);margin-top:.4rem}
.stamp-buy{background:#e2efe6;color:var(--good);border-color:#bcd9c6}
.stamp-sell{background:#f7e5e1;color:var(--danger);border-color:#e5c0b8}
.stamp-hot{background:#f8ecd4;color:var(--warn);border-color:#e6d3a8}
.wchg{display:block;font-size:.78rem;font-weight:700;margin-top:.25rem}
/* チャート形状（6か月・画像判定※）。一覧の独立した列と銘柄ページのタイルに出す */
.shape-cell .shape-img{display:block;width:6.5rem;max-width:100%;height:auto;border-radius:4px}
/* 分類語は枠付きのバッジ。色調は上向き／下向き／横ばいの3つだけで、語が常に見える */
.shape-cell .shape-nm{display:inline-block;margin-top:.3rem;padding:.12rem .55rem;
border-radius:6px;border:1.5px solid var(--rule);font-weight:700;font-size:.86rem;
line-height:1.35;background:var(--card);color:var(--ink)}
.shape-cell .shape-nm.tone-up{border-color:#8fc4a4;background:#e9f4ec;color:var(--good)}
.shape-cell .shape-nm.tone-down{border-color:#e0a89c;background:#f9e9e5;color:var(--danger)}
.shape-cell .shape-nm.tone-flat{border-color:#cfcbbf;background:#f2f0ea;color:var(--ink)}
.shape-cell .shape-nm.tone-none{border-style:dashed;color:var(--dim);font-weight:600}
.shape-cell .shape-sub{display:block;font-size:.68rem;color:var(--dim);margin-top:.1rem}
/* 推定営業利益の列。項目を縦に積み、ラベルの途中で折らない */
.est-cell{display:block;font-size:.76rem;line-height:1.55;color:var(--ink)}
.est-cell .nb{display:block;white-space:nowrap}
.est-cell .op{font-weight:700;font-size:.86rem}
.est-cell .k-unit{font-size:.68rem}
.est-cell .pill{margin:.15rem 0 0 0}
.kpi-tile .shape-img{display:block;width:100%;max-width:12rem;height:auto;border-radius:4px;margin:.25rem 0 .1rem}
/* 推定と会社計画・市場予想の乖離（一覧）。コンパクト表示でも隠さない */
.est-line{display:block;font-size:.74rem;font-weight:700;color:var(--ink);
margin-top:.35rem;line-height:1.7;white-space:normal;cursor:help}
.est-line .k-unit{font-size:.68rem}
.est-line .pill{margin:0 0 0 .3rem}
.est-line .nb{white-space:nowrap}
/* 一覧の並び替え（推定由来の数値）。select は静的で、並べ替えだけを小さな
   スクリプトが行う。JS が無ければコード順のまま */
.list-sort-wrap{display:inline-flex;align-items:center;gap:.35rem;margin-left:.3rem}
.list-sort-label{font-size:.74rem;font-weight:700;color:var(--dim)}
.list-sort{font:inherit;font-size:.78rem;padding:.22rem .55rem;border:1px solid var(--rule);
border-radius:999px;background:#fff;color:var(--ink);max-width:100%;cursor:pointer}
.list-sort:hover{border-color:var(--ink)}

/* 監視対象から外した銘柄の注記。図の「手書き（未検証）」と同じ扱いで、
   同じ見た目のまま黙って並べない（消す方法は用意しない） */
.note-warn{border-left:3px solid var(--warn);background:#f8ecd4;color:var(--warn);
padding:.6rem .8rem;border-radius:3px;font-size:.86rem;line-height:1.8;margin:.9rem 0}
.viz-tick{fill:#898781;font-size:12px;font-family:inherit}
.viz-value{fill:#0b0b0b;font-size:13px;font-weight:700;font-family:inherit}
.viz-bar rect,.viz-dot circle{transition:opacity .12s ease}
.viz-bar:hover rect,.viz-dot:hover circle{opacity:.72}
.viz-bar,.viz-dot{cursor:default}
.viz-flow{list-style:none;margin:0;padding:0}
.viz-flow li{position:relative;border:1px solid var(--accent);background:var(--accent-soft);border-radius:8px;padding:.5rem .8rem;margin:0 0 1.35rem;line-height:1.45}
.viz-flow li:last-child{margin-bottom:.4rem}
.viz-flow li:not(:last-child)::after{content:"▼";position:absolute;left:50%;bottom:-1.25rem;transform:translateX(-50%);color:var(--accent);font-size:.75rem}
.viz-flow b{display:block;font-size:.95rem}.viz-flow span{color:var(--dim);font-size:.8rem}
.dg-v .vm{font-size:1.5rem;vertical-align:baseline;font-weight:700}
.viz-no{fill:#fff;font-size:20px;font-weight:700;font-family:inherit}
.viz-ev{list-style:none;padding:0;margin:.5rem 0;font-size:.84rem;line-height:1.5}
.viz-ev li{display:grid;grid-template-columns:1.5rem 4.6rem 1fr;gap:.35rem;margin:.25rem 0}
.viz-ev b{width:1.35rem;height:1.35rem;border-radius:50%;background:var(--ink);color:#fff;text-align:center;font-size:.72rem;line-height:1.35rem}
.viz-ev span:nth-child(2){color:var(--dim);font-variant-numeric:tabular-nums}

/* 検証状態の記号バッジ（✓=2ソース照合済み ※=未照合参考 †=一次情報から直接）。
   意味は title 属性（ブラウザ標準 tooltip）と about.html の凡例が持つ。
   上付き風に小さく出す。色: 照合済み=青（.chg-pos と同系）・参考=橙（警告系）・
   一次情報=グレー。色だけに意味を持たせない（記号そのものが常に見える） */
.vm{font-size:.7em;font-weight:700;vertical-align:super;line-height:1;
padding:0 .06em;cursor:help}
/* ✓（照合済み）は大半の数値に付くので沈める。注意を要する ※ と区別できる
   ことだけ残す（消すと、記号の無い計算値まで照合済みに見える。2026-09-23） */
.vm-ok{color:#aeaca4;font-weight:400;font-size:.6em}
.vm-ref{color:var(--warn)}
.vm-pri{color:var(--dim)}

/* 週次アップデートの古い週の折りたたみ。カード（.upd）より一段控えめにして
   「畳んであるだけで消えてはいない」ことを見せる */
details.upd-old{background:var(--soft);border-style:dashed;
box-shadow:none;padding:.5rem .8rem}
details.upd-old>summary{font-weight:400}

/* 折りたたみ（裏取りで「裏付けが取れた記述」を畳む。JSは使わない） */
details{margin:1rem 0;border:1px solid var(--rule);border-radius:6px;
padding:.5rem .8rem;background:var(--card)}
details summary{cursor:pointer;font-size:.88rem;font-weight:700;color:var(--dim)}
details[open] summary{margin-bottom:.4rem}

/* 銘柄ページの2大セクション（週次アップデート／会社概要）。既定は閉。
   #verify 等へのアンカーは、現行ブラウザが details を自動展開して届く */
details.sec{margin:1.6rem 0;padding:0;border:1px solid var(--rule);
border-radius:8px;background:var(--card);box-shadow:var(--shadow)}
details.sec>summary{list-style:none;cursor:pointer;margin:0;
padding:1.05rem 1.2rem;display:flex;align-items:baseline;gap:.6rem;
flex-wrap:wrap;color:var(--ink)}
details.sec>summary::-webkit-details-marker{display:none}
details.sec>summary::before{content:"▸";color:var(--accent);
font-size:1.05rem;line-height:1}
details.sec[open]>summary::before{content:"▾"}
details.sec[open]>summary{margin:0;border-bottom:1px solid var(--rule)}
details.sec .sec-title{font-size:1.12rem;font-weight:700}
details.sec .sec-hint{font-size:.76rem;color:var(--dim);font-weight:400}
details.sec>.sec-body{padding:.2rem 1.2rem 1.3rem}
details.sec>.sec-body>h2:first-child{margin-top:1.4rem}
details.sec>summary:hover .sec-title{color:var(--accent)}
/* 推定フォールド内の表は、狭い画面で潰して桁を折るより横スクロールさせる */
.est .scroll table{min-width:34rem}
/* 変数カード（推定）。表に長文メモを並べると他列が潰れて変数名が縦に折れる。
   メモ・出典はカードの中に畳み、クリックで開く */
.var-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(16rem,1fr));
gap:.6rem;margin:1rem 0}
details.var{margin:0;padding:0;border:1px solid var(--rule);border-radius:8px;
background:var(--card)}
details.var>summary{list-style:none;cursor:pointer;padding:.6rem .75rem .55rem;
display:flex;align-items:baseline;gap:.5rem;flex-wrap:wrap;margin:0}
details.var>summary::-webkit-details-marker{display:none}
details.var>summary::after{content:"▾";color:var(--dim);font-size:.72rem;
margin-left:auto}
details.var[open]>summary::after{content:"▴"}
details.var[open]>summary{margin:0}
details.var code{white-space:nowrap;overflow-wrap:normal;background:none;
padding:0;font-size:.78rem;color:var(--dim)}
details.var .v-seg{font-size:.68rem;color:var(--dim);width:100%;line-height:1.4}
details.var .v-val{font-weight:700;font-variant-numeric:tabular-nums;
font-size:1.08rem;white-space:nowrap}
details.var>div{margin:0 .75rem .6rem;padding-top:.5rem;font-size:.8rem;
color:var(--dim);line-height:1.75;border-top:1px dashed var(--rule);
overflow-wrap:anywhere}
/* PC では推定フォールドだけ、**開いたときに限り**本文列（52rem）より広く使う。
   閉じたままでも広げると、他のフォールドと左右が揃わず枠だけがはみ出して
   「崩れて」見える（2026-09-05 に実際に指摘された）。表・タイルに幅が要るのは
   開いたときだけなので、[open] で切る */
@media(min-width:1140px){
details.sec.sec-wide[open]{width:min(76rem,calc(100vw - 5rem));position:relative;
left:50%;transform:translateX(-50%)}
details.sec.sec-wide[open] .est .kpi{grid-template-columns:repeat(auto-fit,minmax(12rem,1fr))}
}

/* 読み取りの手がかり（図の下に置く短い注記） */
.readout{display:flex;flex-wrap:wrap;gap:.4rem .9rem;margin:.6rem 0 0;
font-size:.82rem;color:var(--dim)}
.readout b{color:var(--ink);font-weight:700}

/* 一覧表（銘柄が増えても詰まらないように） */
.list-table{width:100%;border-collapse:collapse;margin:1rem 0;font-size:.9rem}
.list-table th{font-size:.75rem;color:var(--dim);text-align:left;
padding:.5rem .6rem;border-bottom:1px solid var(--rule);white-space:nowrap;
background:var(--soft)}
.list-table td{padding:.85rem .6rem;border-bottom:1px solid var(--rule);
vertical-align:top}
.list-table tr:hover td{background:#f8f7f3}
/* 行全体がタップ領域（data-href。委譲スクリプトが拾う）。指す先が
   分かるよう、ホバーで銘柄名をリンク色にする */
.list-table tr[data-href]{cursor:pointer}
.list-table tr[data-href]:hover .nm a{color:var(--accent)}
.list-table .nm{font-weight:700;font-size:1.02rem}
.list-table .nm a{color:var(--ink);text-decoration-color:var(--rule)}
.list-table .sub{color:var(--dim);font-size:.76rem;display:block;margin-top:.15rem}
.list-table .one{color:var(--dim);font-size:.84rem;line-height:1.7;
display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:4;
overflow:hidden;margin-top:.4rem}
/* 「今週の動き」は概要文（.one）と同じ大きさ・色。指定が無いと表の .9rem・
   本文色を継いで、銘柄の説明より目立っていた（2026-09-23 マスター指摘） */
.list-table .wk-txt{display:block;color:var(--dim);font-size:.84rem;line-height:1.7}
.list-table .price{font-size:1.15rem;font-weight:700}
/* nowrap にすると、中の長いURLが分割不能トークンになってスマホ幅で
   ページ自体を横スクロールさせる（tools\\shot.ps1 の採寸で 623px > 500px）。 */
.ext{font-size:.72rem;color:var(--dim);text-decoration:none;
border:1px solid var(--rule);border-radius:999px;padding:.02rem .45rem;
margin-left:.35rem;white-space:normal;overflow-wrap:anywhere;
max-width:100%;display:inline-block}
.ext:hover{border-color:var(--ink);color:var(--ink)}
/* 列幅を固定し、余りを1列目（銘柄と概要）に渡す。auto レイアウトだと概要文の
   長さで毎週列幅が動き、右2列が潰れて行の高さがばらつく。 */
@media(min-width:641px){
.est-cell .op-l{display:none}   /* PC では列見出しが語を持つ */
.list-table{table-layout:fixed}
.list-table th:nth-child(2),.list-table td:nth-child(2){width:9.5rem}
.list-table th:nth-child(3),.list-table td:nth-child(3){width:7.5rem}
.list-table th:nth-child(4),.list-table td:nth-child(4){width:11rem}
.list-table th:nth-child(5),.list-table td:nth-child(5){width:12rem}
.list-table td:nth-child(2) .sub{white-space:nowrap}
}
/* PC の広い画面では**トップページ全体**（main.wide）を広く使う。
   一覧だけを translateX で広げると、見出し・KPI と左端が揃わず崩れて見える */
@media(min-width:1140px){
main.wide{max-width:74rem}
}

@media(max-width:640px){
body{font-size:15px}
h1{font-size:1.35rem}h2{font-size:1.05rem;margin-top:2.2rem}
table{font-size:.8rem}th,td{padding:.45rem .5rem}
.card{padding:.9rem 1rem}
.kpi{grid-template-columns:repeat(2,1fr);gap:.55rem}
.kpi-tile .k-value{font-size:1.25rem}
.upd{padding:.85rem 1rem}
details.sec>summary{padding:.85rem .9rem}
details.sec>.sec-body{padding:.2rem .9rem 1rem}
/* 一覧表はスマホでカード状に積む（横スクロールさせない） */
.list-table,.list-table tbody,.list-table tr,.list-table td{display:block;width:100%}
.list-table thead{display:none}
.list-table tr{border:1px solid var(--rule);border-radius:8px;
padding:.7rem .8rem;margin:.7rem 0;background:var(--card);box-shadow:var(--shadow)}
.list-table td{border:0;padding:.15rem 0}
.list-table td[data-l]::before{content:attr(data-l) "　";color:var(--dim);
font-size:.72rem;font-weight:700}
.list-table tr:hover td{background:transparent}
.viz{padding:.7rem .7rem .6rem}
.viz figcaption{font-size:.78rem}
.viz-tick{font-size:18px}.viz-value{font-size:22px}
.site-in{padding:.45rem .85rem}
main{padding:1.1rem .85rem 3rem}
}

/* ★表示切り替えの規則は必ずスタイルシートの末尾に置く（!important 併用）。
   スマホのカード積み替え（.list-table tr{display:block}）と同じ詳細度の
   display 規則は後勝ちで負けるため、位置と !important の両方で守る。
   トグルが増えたため、状態は :has() で引く（input が label の直前にあり、
   .scroll の兄弟ではないので兄弟セレクタでは届かない）。input が
   描画されないキーは :has が成立せず**表示側に倒れる**（隠れて消えない）。 */
/* 対象外: チェックが外れている間だけ隠す（既定＝隠す） */
.list-wrap:has(#f-excluded:not(:checked)) tr.row-excluded{display:none!important}
/* 判定・形状の絞り込み。チップを外すとその状態の行を隠す。
   キーは build.py の STAMP_KEYS / SHAPE_KEYS と一対（固定語彙・全キーぶん置く） */
.list-wrap:has(#f-st-buy:not(:checked)) tr.st-buy{display:none!important}
.list-wrap:has(#f-st-watch:not(:checked)) tr.st-watch{display:none!important}
.list-wrap:has(#f-st-probe:not(:checked)) tr.st-probe{display:none!important}
.list-wrap:has(#f-st-hot:not(:checked)) tr.st-hot{display:none!important}
.list-wrap:has(#f-st-sell:not(:checked)) tr.st-sell{display:none!important}
.list-wrap:has(#f-st-liq:not(:checked)) tr.st-liq{display:none!important}
.list-wrap:has(#f-st-trend:not(:checked)) tr.st-trend{display:none!important}
.list-wrap:has(#f-st-cloud:not(:checked)) tr.st-cloud{display:none!important}
.list-wrap:has(#f-st-other:not(:checked)) tr.st-other{display:none!important}
.list-wrap:has(#f-sh-upstop:not(:checked)) tr.sh-upstop{display:none!important}
.list-wrap:has(#f-sh-up:not(:checked)) tr.sh-up{display:none!important}
.list-wrap:has(#f-sh-surge:not(:checked)) tr.sh-surge{display:none!important}
.list-wrap:has(#f-sh-pullback:not(:checked)) tr.sh-pullback{display:none!important}
.list-wrap:has(#f-sh-range:not(:checked)) tr.sh-range{display:none!important}
.list-wrap:has(#f-sh-rebound:not(:checked)) tr.sh-rebound{display:none!important}
.list-wrap:has(#f-sh-plunge:not(:checked)) tr.sh-plunge{display:none!important}
.list-wrap:has(#f-sh-down:not(:checked)) tr.sh-down{display:none!important}
.list-wrap:has(#f-sh-downstop:not(:checked)) tr.sh-downstop{display:none!important}
.list-wrap:has(#f-sh-none:not(:checked)) tr.sh-none{display:none!important}
/* コンパクト表示（既定=ON。build.py が checked で出す）: 概要文・外部リンク・
   スパークラインを畳み、1行1銘柄で 20〜30 銘柄を見渡せるようにする */
.list-wrap:has(#v-compact:checked) .one,
.list-wrap:has(#v-compact:checked) .ext{display:none!important}
/* セルの中身を流し込んで行高を最小にする（.sub/.wchg は通常 block）。
   終値セルは nowrap のままだと固定列幅を突き抜けて隣に重なるので折り返す。
   繰り返しの日付・週ラベル（全行同じ）はこの表示では出さない */
.list-wrap:has(#v-compact:checked) .list-table .sub{display:inline!important;
margin:0 0 0 .5rem}
.list-wrap:has(#v-compact:checked) td[data-l="終値・判定"]{white-space:normal;
overflow-wrap:normal}
.list-wrap:has(#v-compact:checked) td[data-l="終値・判定"] .sub{display:none!important}
.list-wrap:has(#v-compact:checked) td[data-l="今週"] .sub{display:none!important}
.list-wrap:has(#v-compact:checked) .wk-txt{display:-webkit-box;
-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}
.list-wrap:has(#v-compact:checked) .wchg{display:inline-block!important;margin:0}
.list-wrap:has(#v-compact:checked) .stamp{display:inline-block!important;
margin:0;padding:.02rem .5rem}
.list-wrap:has(#v-compact:checked) .stamp .st-p{display:none}
.list-wrap:has(#v-compact:checked) .shape-cell .shape-img{width:4.5rem}
.list-wrap:has(#v-compact:checked) .shape-cell .shape-nm{font-size:.78rem;margin-top:.2rem;padding:.06rem .45rem}
.list-wrap:has(#v-compact:checked) .shape-cell .shape-sub{display:none}
.list-wrap:has(#v-compact:checked) .list-table .nm{font-size:.95rem}
.list-wrap:has(#v-compact:checked) .list-table .price{font-size:1rem;
margin-right:.5rem}
@media(min-width:641px){
.list-wrap:has(#v-compact:checked) .list-table td{padding:.4rem .6rem}
.list-wrap:has(#v-compact:checked) .list-table th:nth-child(2),
.list-wrap:has(#v-compact:checked) .list-table td:nth-child(2){width:12.5rem}
}
@media(max-width:640px){
/* スマホのコンパクトはカードの見出しラベルと余白も詰める */
.list-wrap:has(#v-compact:checked) .list-table td[data-l]::before{content:none}
.list-wrap:has(#v-compact:checked) .list-table tr{padding:.5rem .75rem;
margin:.45rem 0}
}

/* --- 前提知識（knowledge.html） -------------------------------------------
   左カラム＝分類ツリー、右＝記事。表示切替は :target のみ（JSなし）。
   どの記事も選ばれていないときは一覧（.kb-home）が出る。 */
.kb-wrap{display:grid;grid-template-columns:14.5rem minmax(0,1fr);
gap:1.4rem;align-items:start}
@media(max-width:760px){.kb-wrap{grid-template-columns:1fr}}
.kb-side{position:sticky;top:3.4rem;background:var(--card);
border:1px solid var(--rule);border-radius:8px;padding:.9rem 1rem;
font-size:.85rem;max-height:calc(100vh - 4.4rem);overflow-y:auto}
@media(max-width:760px){.kb-side{position:static;max-height:none}}
.kb-side .kb-cat{font-weight:700;margin:.8rem 0 .15rem;color:var(--ink)}
.kb-side .kb-cat:first-child{margin-top:0}
.kb-side .kb-cat.d1{margin-left:.6rem;font-size:.8rem;color:var(--dim)}
.kb-side .kb-cat.d2{margin-left:1.2rem;font-size:.8rem;color:var(--dim)}
.kb-side a{display:block;background:none;border:0;border-radius:0;
border-left:2px solid var(--rule);margin:.12rem 0 .12rem .35rem;
padding:.2rem .55rem;color:var(--accent);text-decoration:none;
font-size:.85rem;line-height:1.5}
.kb-side a:hover{border-left-color:var(--accent);color:var(--ink)}
.kb-article{display:none;scroll-margin-top:3.6rem}
.kb-article:target{display:block}
.kb-main:has(.kb-article:target) .kb-home{display:none}
.kb-crumb{font-size:.78rem;color:var(--dim);margin:0 0 .6rem}
.kb-crumb .kb-date{margin-left:.8rem}
.kb-index{padding-left:1.2rem}
.kb-index li{margin:.6rem 0}
.kb-index .kb-crumb{margin:0}
/* 図（手描きSVG）。狭い画面では横スクロールで原寸を保つ */
.kb-figure{margin:1.2rem 0 0;background:var(--card);
border:1px solid var(--rule);border-radius:6px;padding:1rem .9rem .5rem}
.kb-fig-scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
.kb-fig-scroll svg{display:block;min-width:760px;width:100%;height:auto}
.kb-figure figcaption{font-size:.8rem;color:var(--dim);
border-top:1px dashed var(--rule);margin-top:.7rem;
padding:.6rem .2rem .4rem;line-height:1.7}
.kb-kpis{display:flex;flex-wrap:wrap;gap:.6rem;margin:1.2rem 0 0}
.kb-kpi{flex:1 1 11rem;background:var(--card);border:1px solid var(--rule);
border-radius:6px;padding:.7rem .9rem}
.kb-kpi .v{font-weight:700;font-size:1.05rem;font-variant-numeric:tabular-nums}
.kb-kpi .l{font-size:.76rem;color:var(--dim);line-height:1.6;margin-top:.15rem}
.kb-src,.kb-srcs{font-size:.72rem;color:var(--dim)}
.kb-srcs{padding-left:1.2rem}
.kb-srcs li{margin:.3rem 0;overflow-wrap:anywhere}
.kb-note{background:var(--soft);border-left:3px solid var(--warn);
padding:.7rem 1rem;border-radius:0 6px 6px 0;font-size:.86rem;margin:1.2rem 0 0}
.kb-eq{display:flex;flex-wrap:wrap;gap:.5rem;align-items:stretch;
justify-content:center;background:var(--card);border:1px solid var(--rule);
border-radius:6px;padding:1rem;margin:1.2rem 0 0}
.kb-eq .term{flex:1 1 9rem;max-width:14rem;text-align:center;
padding:.7rem .5rem;border:1px dashed var(--rule);border-radius:6px}
.kb-eq .term.hot{border:1.5px solid var(--accent);background:var(--accent-soft)}
.kb-eq .op{align-self:center;font-size:1.4rem;color:var(--dim)}
.kb-eq .t-name{font-weight:700}
.kb-eq .t-desc{font-size:.76rem;color:var(--dim);margin-top:.2rem;line-height:1.6}
.kb-vs{display:grid;grid-template-columns:1fr 1fr;gap:.8rem;margin:1.2rem 0 0}
@media(max-width:640px){.kb-vs{grid-template-columns:1fr}}
.kb-vs .col{background:var(--card);border:1px solid var(--rule);
border-radius:6px;padding:.9rem 1rem}
.kb-vs .col.hot{border-color:var(--accent)}
.kb-vs .tag{font-size:.72rem;letter-spacing:.1em;color:var(--dim)}
.kb-vs .col.hot .tag{color:var(--accent)}
.kb-vs h3{margin:.3rem 0 .4rem}
.kb-vs ul{margin:0;padding-left:1.2em;font-size:.84rem;color:var(--dim)}
.kb-vs li{margin:.3em 0}
.kb-vs .q{margin-top:.7rem;padding-top:.5rem;
border-top:1px dashed var(--rule);font-size:.85rem}
.kb-layers{display:flex;flex-direction:column;gap:.6rem;margin:1.2rem 0 0}
.kb-layer{background:var(--card);border:1px solid var(--rule);
border-left-width:4px;border-radius:6px;padding:.8rem 1rem}
.kb-layer.v-takes{border-left-color:var(--good)}
.kb-layer.v-open{border-left-color:var(--warn)}
.kb-layer.v-pass,.kb-layer.v-out{border-left-color:var(--dim)}
.kb-layer .who{font-size:.78rem;color:var(--dim);margin-top:.1rem}
.kb-layer .why{font-size:.85rem;margin-top:.35rem}
.kb-pill{display:inline-block;font-size:.68rem;font-weight:700;
padding:.1rem .6rem;border-radius:999px;white-space:nowrap;
vertical-align:.1em;background:var(--soft)}
.kb-pill.p-takes{color:var(--good)}
.kb-pill.p-open{color:var(--warn)}
.kb-pill.p-pass,.kb-pill.p-out{color:var(--dim)}
.kb-cands{display:grid;grid-template-columns:repeat(auto-fit,minmax(11rem,1fr));
gap:.6rem;margin:1.2rem 0 0}
.kb-cand{background:var(--card);border:1px solid var(--rule);
border-radius:6px;padding:.7rem .9rem}
.kb-cand .code{font-size:.72rem;color:var(--accent);font-weight:700}
.kb-cand .nm{font-weight:700;margin:.1rem 0 .3rem}
.kb-cand p{font-size:.78rem;color:var(--dim);margin:0;line-height:1.65}
"""
