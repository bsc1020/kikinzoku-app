#!/usr/bin/env python3
"""各社の貴金属買取価格を取得して data/ に保存する。

  python3 scrape.py          取得して保存する
  python3 scrape.py --check  保存済みの latest.json を見て、失敗した社があれば異常終了する

data/YYYY-MM-DD.json に当日分を、data/latest.json に最新分を書く。

前日比を公表していない社には、貯めてある前日のデータから自分で計算して入れる。
公表値と自動計算を混ぜたままにすると後で区別できなくなるので、
どちらなのかを diff_source に残す（"published" / "computed"）。
取得に失敗した社は price を null にして error を残す。
前日の値で穴埋めは絶対にしない（古い値を黙って表示するのが一番まずいため）。

--check を取得とは別ステップにしているのは、1社こけた日でも
残りのデータは保存・公開したうえで、失敗にはちゃんと気づけるようにするため。
"""

import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.request

from sources import EXCLUDED, REFERENCES, SOURCES, UA

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
JST = datetime.timezone(datetime.timedelta(hours=9))


def fetch(url, timeout=25, allow_status=()):
    """ページを取ってくる。

    allow_status に入れたステータスコードは、エラーでも本文を読む。
    田中貴金属がサイト停止中(503)で、その停止ページ自体に価格表が載っているため。
    """
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            raw = res.read()
    except urllib.error.HTTPError as e:
        if e.code not in allow_status:
            raise
        raw = e.read()
    return raw.decode("utf-8", errors="replace")


# 先方のサーバーが一時的に落ちることは普通にある（実際にエコリングが504を返した日がある）。
# 1回こけただけで「取得失敗」にすると、翌朝ニセの警報が飛ぶので少し待って入れ直す。
# 構造が変わって解析できないときは何度やっても同じなので、ここでは再試行しない。
FETCH_ATTEMPTS = 3
RETRY_WAIT_SECONDS = 20


def fetch_and_parse(src):
    for attempt in range(1, FETCH_ATTEMPTS + 1):
        try:
            pages = {}
            for key, url in src["pages"].items():
                pages[key] = fetch(url, allow_status=src.get("allow_status", ()))
                time.sleep(1)  # 相手のサーバーに負荷をかけない
        except Exception as e:  # noqa: BLE001 - 通信まわりはまとめて再試行する
            if attempt == FETCH_ATTEMPTS:
                raise
            print("    %s 取得に失敗(%d回目): %s — %d秒後に再試行"
                  % (src["name"], attempt, e, RETRY_WAIT_SECONDS), file=sys.stderr)
            time.sleep(RETRY_WAIT_SECONDS)
            continue
        return src["parse"](pages)


def collect(sources=None, kind="社"):
    results = []
    for src in sources if sources is not None else SOURCES:
        entry = {"id": src["id"], "name": src["name"], "site": src["site"]}
        for key in ("note", "label"):
            if src.get(key):
                entry[key] = src[key]
        try:
            parsed = fetch_and_parse(src)
            if not parsed:
                raise ValueError("価格を1件も抽出できませんでした")
            entry["purities"] = parsed
        except Exception as e:  # noqa: BLE001 - 1社こけても他社は続行する
            entry["purities"] = {}
            entry["error"] = "%s: %s" % (type(e).__name__, e)
            print("  ! %s 取得失敗: %s" % (src["name"], e), file=sys.stderr)
        else:
            k24 = parsed.get("k24", {}).get("price")
            print("  - %s K24=%s" % (src["name"], k24))
        results.append(entry)
    return results


# 前営業日との比較なので、土日祝をまたぐぶんの余裕を見る。
# これ以上離れた日のデータと比べたものは「前日比」とは呼べないので入れない。
MAX_DIFF_GAP_DAYS = 5


def previous_snapshot(today):
    """today より前で一番新しい日次ファイルを (日付, データ) で返す。"""
    best = None
    for name in os.listdir(DATA):
        if not name.endswith(".json") or name == "latest.json":
            continue
        try:
            day = datetime.date.fromisoformat(name[:-5])
        except ValueError:
            continue
        if day >= today:
            continue
        if best is None or day > best[0]:
            best = (day, name)
    if best is None:
        return None, None
    with open(os.path.join(DATA, best[1]), encoding="utf-8") as f:
        return best[0], json.load(f)


def fill_computed_diffs(payload, today):
    """前日比を公表していない社のぶんを、手元の前日データから計算して補う。"""
    for src in payload["sources"]:
        for p in src["purities"].values():
            if p.get("diff") is not None:
                p["diff_source"] = "published"

    prev_day, prev = previous_snapshot(today)
    if prev is None:
        print("前日のデータが無いため、前日比の計算は行いません。")
        return
    gap = (today - prev_day).days
    if gap > MAX_DIFF_GAP_DAYS:
        print("直近のデータが%d日前(%s)なので、前日比の計算は行いません。" % (gap, prev_day))
        return

    prev_prices = {
        s["id"]: {k: v["price"] for k, v in s["purities"].items()}
        for s in prev["sources"]
    }

    filled = 0
    for src in payload["sources"]:
        before = prev_prices.get(src["id"], {})
        for purity, p in src["purities"].items():
            if p.get("diff") is not None or purity not in before:
                continue
            p["diff"] = p["price"] - before[purity]
            p["diff_source"] = "computed"
            filled += 1
    print("前日比を%d件、%sのデータから計算しました。" % (filled, prev_day))


def check():
    """latest.json に失敗した社が残っていれば異常終了する（CIの通知用）。"""
    path = os.path.join(DATA, "latest.json")
    if not os.path.exists(path):
        print("data/latest.json がありません。", file=sys.stderr)
        return 1
    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    entries = data["sources"] + data.get("references", [])
    failed = [s for s in entries if s.get("error")]
    empty = [s for s in entries if not s.get("error") and not s["purities"]]
    for s in failed + empty:
        print("失敗: %s %s" % (s["name"], s.get("error", "")), file=sys.stderr)
    if failed or empty:
        print("%d社の取得に失敗しています。" % len(failed + empty), file=sys.stderr)
        return 1
    print("全%d件ぶんのデータが揃っています。" % len(entries))
    return 0


def main():
    if "--check" in sys.argv:
        return check()

    now = datetime.datetime.now(JST)
    print("取得開始 %s" % now.strftime("%Y-%m-%d %H:%M JST"))
    payload = {
        "fetched_at": now.isoformat(timespec="seconds"),
        "sources": collect(),
        "references": collect(REFERENCES),
        "excluded": EXCLUDED,
    }
    fill_computed_diffs(payload, now.date())

    os.makedirs(DATA, exist_ok=True)
    daily = os.path.join(DATA, now.strftime("%Y-%m-%d") + ".json")
    for path in (daily, os.path.join(DATA, "latest.json")):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        print("書き出し: %s" % os.path.relpath(path, HERE))

    ok = sum(1 for s in payload["sources"] if s["purities"])
    print("成功 %d / %d 社" % (ok, len(payload["sources"])))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
