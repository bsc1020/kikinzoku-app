#!/usr/bin/env python3
"""data/latest.json から表示用HTMLを組み立てる。

  python3 render.py

出力は2つ。中身は同じで、外側の有無だけが違う。
  index.html    … <html>から始まる単体ファイル。ブラウザで直接開ける／Pagesに置ける
  artifact.html … 本文だけの断片。Artifactなど外側を用意してくれる環境に貼る用

データはJSONをそのまま埋め込む（fetchだとローカルで開いたときCORSで読めないため）。
"""

import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# 相場表（マーケットボード）の見た目に寄せる。
# 金額は等幅のタブular数字で桁を揃え、色は金の一色だけに絞る。
BODY = """<title>貴金属相場表</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Roboto+Mono:wght@400;500;600&display=swap">
<style>
  :root {
    --bg: #f7f4ee;
    --card: #fffefb;
    --ink: #1f1c16;
    --muted: #7a736a;
    --faint: #a49c90;
    --line: #e6dfd2;
    --line-soft: #f0ebe1;
    --gold: #9a7414;
    --gold-soft: #f5edda;
    --up: #b23a2b;
    --down: #2a6b80;
    /* 数字用。ゼロに斜線やドットが入らない書体を選んでいる */
    --mono: "Roboto Mono", ui-monospace, "SF Mono", Menlo, monospace;
    --sans: -apple-system, BlinkMacSystemFont, "Hiragino Sans", "Noto Sans JP",
            "Yu Gothic", sans-serif;
  }
  @media (prefers-color-scheme: dark) {
    :root:not([data-theme="light"]) {
      --bg: #15140f;
      --card: #1e1c17;
      --ink: #eeeae0;
      --muted: #9a9287;
      --faint: #6f695e;
      --line: #322e26;
      --line-soft: #26231d;
      --gold: #d4ab4c;
      --gold-soft: #302819;
      --up: #e07a63;
      --down: #71b3c9;
    }
  }
  :root[data-theme="dark"] {
    --bg: #15140f;
    --card: #1e1c17;
    --ink: #eeeae0;
    --muted: #9a9287;
    --faint: #6f695e;
    --line: #322e26;
    --line-soft: #26231d;
    --gold: #d4ab4c;
    --gold-soft: #302819;
    --up: #e07a63;
    --down: #71b3c9;
  }

  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font-family: var(--sans);
    line-height: 1.7;
    -webkit-font-smoothing: antialiased;
  }
  .wrap {
    max-width: 680px;
    margin: 0 auto;
    padding: 40px 16px 72px;
  }

  header { margin-bottom: 28px; }
  .eyebrow {
    font-family: var(--mono);
    font-size: 11px;
    letter-spacing: .16em;
    text-transform: uppercase;
    color: var(--gold);
    margin: 0 0 6px;
  }
  h1 {
    font-size: clamp(24px, 6vw, 30px);
    line-height: 1.25;
    margin: 0 0 8px;
    letter-spacing: .01em;
    text-wrap: balance;
  }
  .meta { color: var(--muted); font-size: 13px; margin: 0; }
  .meta b { font-weight: 600; color: var(--ink); }

  .tabs {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    column-gap: 18px;
    margin: 28px 0 20px;
    border-bottom: 1px solid var(--line);
  }
  .tabgroup {
    font-size: 11px;
    color: var(--faint);
    align-self: center;
  }
  .tabgroup + .tab { margin-left: -12px; }
  .tab {
    appearance: none;
    border: 0;
    background: none;
    padding: 10px 2px;
    cursor: pointer;
    font-family: var(--sans);
    font-size: 14px;
    font-weight: 600;
    color: var(--muted);
    border-bottom: 2px solid transparent;
    margin-bottom: -1px;
  }
  .tab[aria-selected="true"] { color: var(--gold); border-bottom-color: var(--gold); }
  .tab:focus-visible { outline: 2px solid var(--gold); outline-offset: 2px; }

  /* 差額がこのページの結論なので、ここだけ大きく取る */
  .spread {
    background: var(--gold-soft);
    border-radius: 3px;
    padding: 18px 20px;
    margin-bottom: 28px;
  }
  .spread .label {
    font-family: var(--mono);
    font-size: 10px;
    letter-spacing: .14em;
    text-transform: uppercase;
    color: var(--gold);
    display: block;
    margin-bottom: 2px;
  }
  .spread .big {
    font-family: var(--mono);
    font-size: clamp(30px, 8vw, 40px);
    font-weight: 600;
    line-height: 1.1;
    font-variant-numeric: tabular-nums;
  }
  .spread .big small { font-size: 15px; font-weight: 400; margin-left: 2px; }
  .spread .note { font-size: 13px; color: var(--muted); margin: 6px 0 0; }
  .spread .note b { color: var(--ink); font-family: var(--mono); font-weight: 600; }


  .board { border-top: 1px solid var(--line); }
  .row {
    display: grid;
    grid-template-columns: 22px 1fr auto;
    gap: 0 12px;
    align-items: baseline;
    padding: 16px 0 16px 12px;
    border-bottom: 1px solid var(--line-soft);
    border-left: 2px solid transparent;
  }
  .row.top { border-left-color: var(--gold); background: var(--card); }
  .rank {
    font-family: var(--mono);
    font-size: 12px;
    color: var(--faint);
    font-variant-numeric: tabular-nums;
  }
  .co { min-width: 0; }
  .co a { color: inherit; text-decoration: none; border-bottom: 1px solid var(--line); }
  .co a:hover { border-bottom-color: var(--gold); color: var(--gold); }
  .chip {
    display: inline-block;
    margin-left: 8px;
    padding: 1px 7px;
    border-radius: 2px;
    background: var(--gold);
    color: var(--card);
    font-family: var(--mono);
    font-size: 10px;
    font-weight: 600;
    letter-spacing: .06em;
    vertical-align: 2px;
  }
  .asof { display: block; font-size: 11px; color: var(--faint); line-height: 1.5; }
  .note { display: block; font-size: 11px; color: var(--faint); line-height: 1.5; }
  .calc { font-size: 9px; vertical-align: 3px; margin-left: 1px; }
  .nums { text-align: right; white-space: nowrap; }
  .price {
    font-family: var(--mono);
    font-size: 21px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }
  .price small { font-size: 12px; font-weight: 400; color: var(--muted); margin-left: 1px; }
  .diff {
    display: block;
    font-family: var(--mono);
    font-size: 12px;
    font-variant-numeric: tabular-nums;
    color: var(--faint);
    line-height: 1.5;
  }
  .diff.up { color: var(--up); }
  .diff.down { color: var(--down); }
  .row.failed { color: var(--faint); }
  .row.failed .nums { font-size: 12px; }

  footer {
    margin-top: 36px;
    padding-top: 20px;
    border-top: 1px solid var(--line);
    font-size: 12px;
    color: var(--muted);
    line-height: 1.8;
  }
  footer p { margin: 0 0 10px; }
  footer .links { color: var(--faint); }
  footer .links a { color: var(--muted); text-underline-offset: 3px; }
</style>

<div class="wrap">
  <header>
    <p class="eyebrow">Buyback rates</p>
    <h1>貴金属相場表</h1>
    <p class="meta">買取業者<b>__N__社</b>の1gあたり買取価格（金・プラチナ・銀） ／ 取得 __FETCHED__</p>
  </header>

  <div class="tabs" role="tablist">
    <span class="tabgroup">金</span>
    <button class="tab" role="tab" type="button" id="tab-k24"
            data-purity="k24" aria-selected="true">K24</button>
    <button class="tab" role="tab" type="button" id="tab-k18"
            data-purity="k18" aria-selected="false">K18</button>
    <span class="tabgroup">プラチナ</span>
    <button class="tab" role="tab" type="button" id="tab-pt1000"
            data-purity="pt1000" aria-selected="false">Pt1000</button>
    <button class="tab" role="tab" type="button" id="tab-pt900"
            data-purity="pt900" aria-selected="false">Pt900</button>
    <span class="tabgroup">銀</span>
    <button class="tab" role="tab" type="button" id="tab-sv1000"
            data-purity="sv1000" aria-selected="false">Sv1000</button>
    <button class="tab" role="tab" type="button" id="tab-sv925"
            data-purity="sv925" aria-selected="false">Sv925</button>
  </div>

  <section class="spread">
    <span class="label">価格差</span>
    <div class="big" id="gap">—</div>
  </section>

  <div class="board" id="board"></div>

  <footer>
    <p>各社が自社サイトで公表している値をそのまま並べたものです。実際の査定額を保証するものではありません。
       売却前に必ずリンク先で最新の価格をご確認ください。</p>
    <p><span class="calc">*</span> の付いた前日比は、その社が前日比を公表していないため、
       当サイトが保存している前日の価格から計算した値です。</p>
__LINKS__
  </footer>
</div>

<script>
const DATA = __DATA__;
const yen = n => n.toLocaleString("ja-JP");

function render(purity) {
  const rows = [];
  const failed = [];
  for (const s of DATA.sources) {
    const p = s.purities[purity];
    if (p && p.price) rows.push(Object.assign({ name: s.name, site: s.site, note: s.note }, p));
    else failed.push(s);
  }
  rows.sort((a, b) => b.price - a.price);


  const gapEl = document.getElementById("gap");
  if (rows.length > 1) {
    const gap = rows[0].price - rows[rows.length - 1].price;
    gapEl.innerHTML = yen(gap) + '<small>円/g</small>';
  } else {
    gapEl.textContent = "—";
  }

  const board = document.getElementById("board");
  board.innerHTML = "";
  rows.forEach((r, i) => {
    const row = document.createElement("div");
    row.className = "row" + (i === 0 ? " top" : "");

    let diff = '<span class="diff">前日比 —</span>';
    if (r.diff !== null && r.diff !== undefined) {
      const cls = r.diff > 0 ? " up" : r.diff < 0 ? " down" : "";
      const sign = r.diff > 0 ? "+" : "";
      // 自社が公表した値か、こちらで計算した値かは区別して出す
      const calc = r.diff_source === "computed" ? '<span class="calc">*</span>' : "";
      diff = '<span class="diff' + cls + '">前日比 ' + sign + yen(r.diff) + "円" + calc + "</span>";
    }
    const asof = r.date ? '<span class="asof">' + r.date + " 時点</span>" : "";
    const note = r.note ? '<span class="note">' + r.note + "</span>" : "";

    row.innerHTML =
      '<span class="rank">' + (i + 1) + "</span>" +
      '<span class="co"><a href="' + r.site + '" target="_blank" rel="noopener">'
        + r.name + "</a>"
        + (i === 0 ? '<span class="chip">最高</span>' : "") + asof + note + "</span>" +
      '<span class="nums"><span class="price">' + yen(r.price)
        + "<small>円</small></span>" + diff + "</span>";
    board.appendChild(row);
  });

  // 値が無い社も必ず出す。黙って省くと、載っていない業者が
  // 高いのか安いのか読み手に分からなくなる。
  // 「その純度を公表していない」のか「取得に失敗した」のかは別物なので書き分ける。
  failed.forEach(s => {
    const row = document.createElement("div");
    row.className = "row failed";
    const why = s.error ? "取得できませんでした"
      : Object.keys(s.purities).length ? "この純度は公表なし"
      : "取得できませんでした";
    row.innerHTML = '<span class="rank">—</span><span class="co">' + s.name
      + '</span><span class="nums">' + why + '</span>';
    board.appendChild(row);
  });
}

document.querySelectorAll(".tab").forEach(t => {
  t.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach(x =>
      x.setAttribute("aria-selected", String(x === t)));
    render(t.dataset.purity);
  });
});


render("k24");
</script>
"""

# フッターのリンクは index.html にだけ入れる。
# artifact.html は本文だけの断片で、同じ階層に privacy.html を置けないため
# （リンク切れになるくらいなら出さない）。
LINKS = """    <p class="links">
      <a href="privacy.html">プライバシーポリシー</a>　|
      <a href="support.html">サポート・お問い合わせ</a>
    </p>"""

PAGE = """<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
</head>
<body>
__BODY__
</body>
</html>
"""


def main():
    path = os.path.join(HERE, "data", "latest.json")
    if not os.path.exists(path):
        print("data/latest.json がありません。先に scrape.py を実行してください。", file=sys.stderr)
        return 1
    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    fetched = datetime.datetime.fromisoformat(data["fetched_at"])
    body = (
        BODY.replace("__DATA__", json.dumps(data, ensure_ascii=False))
        .replace("__N__", str(len(data["sources"])))
        .replace("__FETCHED__", fetched.strftime("%Y年%-m月%-d日 %H:%M"))
    )

    outputs = {
        "index.html": PAGE.replace("__BODY__", body).replace("__LINKS__", LINKS),
        "artifact.html": body.replace("__LINKS__", ""),
    }
    for name, html in outputs.items():
        with open(os.path.join(HERE, name), "w", encoding="utf-8") as f:
            f.write(html)
        print("書き出し: %s" % name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
