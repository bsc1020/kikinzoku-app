#!/usr/bin/env python3
"""data/latest.json からX投稿用のテキストを組み立てて標準出力に出す。

  python3 post_text.py           # K24（省略時）
  python3 post_text.py pt1000    # プラチナ
  python3 post_text.py sv1000    # 銀

投稿そのものは行わない（X APIのキーを入れてから繋ぎ込む）。
まずは中身を目で見て、文面が固まってから自動投稿にするのが安全。
"""

import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SITE_URL = ""  # 公開したら自分のサイトURLを入れる

LABELS = {
    "k24": ("金", "K24", "#金相場 #金買取"),
    "k18": ("金", "K18", "#金相場 #金買取"),
    "pt1000": ("プラチナ", "Pt1000", "#プラチナ相場 #プラチナ買取"),
    "pt900": ("プラチナ", "Pt900", "#プラチナ相場 #プラチナ買取"),
    "sv1000": ("銀", "Sv1000", "#銀相場 #シルバー買取"),
    "sv925": ("銀", "Sv925", "#銀相場 #シルバー買取"),
}


def main():
    purity = sys.argv[1].lower() if len(sys.argv) > 1 else "k24"
    if purity not in LABELS:
        print("純度は %s のいずれかを指定してください。" % " / ".join(LABELS), file=sys.stderr)
        return 1
    metal, name, tags = LABELS[purity]

    path = os.path.join(HERE, "data", "latest.json")
    if not os.path.exists(path):
        print("data/latest.json がありません。", file=sys.stderr)
        return 1
    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    rows = []
    for s in data["sources"]:
        p = s["purities"].get(purity)
        if p and p.get("price"):
            rows.append((p["price"], s["name"], p.get("diff")))
    if len(rows) < 2:
        print("比較できるデータが足りません。", file=sys.stderr)
        return 1
    # 価格だけで並べる（安定ソート）。タプル全体で比較すると同額のとき
    # 社名順で並びが変わり、ページ側の1位とズレる。
    rows.sort(key=lambda r: -r[0])

    today = datetime.datetime.fromisoformat(data["fetched_at"])
    top, low = rows[0], rows[-1]
    gap = top[0] - low[0]
    grams = 1000 if purity.startswith("sv") else 100  # ページ側の表示と揃える

    lines = [
        "【%s買取価格くらべ %d/%d】%s 1gあたり" % (metal, today.month, today.day, name),
        "",
        "最高 %s円 %s" % (f"{top[0]:,}", top[1]),
        "最安 %s円 %s" % (f"{low[0]:,}", low[1]),
        "差   %s円（%sgで%s円）" % (f"{gap:,}", f"{grams:,}", f"{gap * grams:,}"),
        "",
        "%d社の比較はこちら" % len(rows),
    ]
    if SITE_URL:
        lines.append(SITE_URL)
    lines.append(tags)

    text = "\n".join(lines)
    print(text)
    print("\n--- %d文字 ---" % len(text), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
