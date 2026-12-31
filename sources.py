"""各社の金買取価格の取得定義。

取得対象は金（K24スクラップ・K18）、プラチナ（Pt1000・Pt900）、銀（Sv1000・Sv925）の
1gあたり買取価格。
サイト構造が変わったらこのファイルだけ直せばよいようにしている。
"""

import json
import re

# 取得する純度。各金属とも「純」と「一番流通している純度」の2本立て。
PURITIES = ("k24", "k18", "pt1000", "pt900", "sv1000", "sv925")

# 公開物のバックエンドなので、ブラウザを装わず名乗る。
# 相手がこちらを識別して、必要ならrobots.txtやWAFで制御できる状態にしておくため。
# 名乗る以上、相手がこちらに連絡できる先を示す必要がある。
# 行き先は support.html。「サイト運営者の方へ」の節に取得頻度と停止依頼の窓口を書いてある。
# Pagesを立てたら下の1行を実際のURLに差し替えること（末尾は /support.html）。
CONTACT_URL = "https://example.github.io/kikinzoku-souba/support.html"  # TODO: 公開後に差し替え
UA = "KikinzokuSoubaBot/0.1 (+%s)" % CONTACT_URL


def _num(s):
    """'23,462' や '23462.00' を int にする。"""
    return int(round(float(str(s).replace(",", "").replace("　", "").strip())))


# --- なんぼや（現在は不使用）---
# robots.txt が Disallow: /ajax としており、下のJSONはその配下にある。
# 許可が取れたら SOURCES に戻す。それまで使わない。
# --- なんぼや -------------------------------------------------------------
# 価格表はJSで描画されるが、チャート用のJSON APIが公開されているのでそれを使う。
# 2013年からの全履歴が入っているので、過去データもここから取れる。

def parse_nanboya(pages):
    out = {}
    for purity, body in pages.items():
        meta = json.loads(body)["meta"]["latest"]
        out[purity] = {
            "price": _num(meta["buying_price"]),
            "diff": _num(meta["buying_price_diff"]) if meta.get("buying_price_diff") else None,
            "date": meta.get("recorded_on"),
        }
    return out


# --- 買取大吉（現在は不使用） ---------------------------------------------
# 純度ごとのページに「◯◯金相場」の大きな数字がある。point1 がその純度の価格。
# パーサ自体は生きている。日本のIPからなら今も200で取れる。
# GitHub Actions（海外のデータセンター）からだと403になるため SOURCES から外した。
# 詳しい経緯は EXCLUDED の該当エントリを参照。

_DAIKICHI = re.compile(r'p-gold-market-content-point1">([\d,]+)\s*<span>円/g')


def parse_daikichi(pages):
    out = {}
    for purity, body in pages.items():
        m = _DAIKICHI.search(body)
        if m:
            out[purity] = {"price": _num(m.group(1)), "diff": None, "date": None}
    return out


# --- おたからや -----------------------------------------------------------
# 純度別のリスト。purity-type と rate-price が対で並ぶ。

_OTAKARAYA_LABEL_RE = re.compile(r'purity-type">([^<]+)</p>')
_OTAKARAYA_PRICE = re.compile(r'rate-price">([\d,]+)<span')
_OTAKARAYA_DIFF = re.compile(r'diff-rate-(plus|minus)[^>]*>([+-]?[\d,]+)円')
_OTAKARAYA_DATE = re.compile(r'(\d{4})年(\d{2})月(\d{2})日\s*\d{2}:\d{2}\s*更新')

_OTAKARAYA_LABEL = {
    "24金(K24･純金)": "k24",
    "24金(K24・純金)": "k24",
    "18金(K18)": "k18",
    "プラチナ1000(Pt1000)": "pt1000",
    "プラチナ900(Pt900)": "pt900",
    "シルバー1000(Sv1000)": "sv1000",
    "シルバー925(Sv925)": "sv925",
}


def parse_otakaraya(pages):
    body = pages["all"]
    date = None
    m = _OTAKARAYA_DATE.search(body)
    if m:
        date = "%s-%s-%s" % m.groups()

    # 純度ラベルの位置で区切り、その区間の中だけを見る。
    # （区間を固定文字数で切ると隣の純度の値を拾ってしまう）
    labels = list(_OTAKARAYA_LABEL_RE.finditer(body))
    out = {}
    for i, m in enumerate(labels):
        key = _OTAKARAYA_LABEL.get(m.group(1).strip())
        if not key or key in out:
            continue
        end = labels[i + 1].start() if i + 1 < len(labels) else len(body)
        chunk = body[m.end():end]
        p = _OTAKARAYA_PRICE.search(chunk)
        if not p:
            continue
        d = _OTAKARAYA_DIFF.search(chunk)
        diff = None
        if d:
            diff = _num(d.group(2)) * (-1 if d.group(1) == "minus" else 1)
        out[key] = {"price": _num(p.group(1)), "diff": diff, "date": date}
    return out


# --- まねきや -------------------------------------------------------------
# other-name / other-price が対で並ぶ素直なHTML。

_MANEKIYA = re.compile(
    r'other-name">((?:K|Pt|Sv)[\d.]+)[^<]*(?:<[^>]+>[^<]*)*?</p>.*?other-price">([\d,]+)円',
    re.S,
)


def parse_manekiya(pages):
    out = {}
    for name, price in _MANEKIYA.findall(pages["all"]):
        key = name.lower().replace(".", "_")
        if key in PURITIES and key not in out:
            out[key] = {"price": _num(price), "diff": None, "date": None}
    return out


# --- ブラリバ（現在は不使用）---
# 規約の禁止事項に「自動生成されたブランド品価格比較サイト…を構築・運営する目的での
# スクレイピング」が明記されており、本プロジェクトが該当する。
# 許可が取れたら SOURCES に戻す。それまで使わない。
# --- ブラリバ -------------------------------------------------------------
# 2026年11月にページが作り直され、価格が window.METAL_SIMULATOR_DATA という
# JSONで埋め込まれる方式になった。前日比も入っているし、HTMLのクラス名に
# 依存しないぶん以前より頑丈なので、こちらを読む。

_BRANDREVALUE_JSON = re.compile(r"window\.METAL_SIMULATOR_DATA\s*=\s*(\{.*?\});", re.S)
# 更新日時は「2026年11月20日(金)10:09更新」。クラス名には依存させない。
_BRANDREVALUE_DATE = re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日\([月火水木金土日]\)\s*\d{1,2}:\d{2}\s*更新")


def parse_brandrevalue(pages):
    body = pages["all"]

    date = None
    m = _BRANDREVALUE_DATE.search(body)
    if m:
        y, mo, d = m.groups()
        date = "%s-%02d-%02d" % (y, int(mo), int(d))

    j = _BRANDREVALUE_JSON.search(body)
    if not j:
        raise ValueError("METAL_SIMULATOR_DATA が見つかりません")
    prices = json.loads(j.group(1))["prices"]

    out = {}
    for group in ("au_scrap", "pt_scrap", "ag_scrap"):
        for row in prices.get(group, []):
            key = row["name"].lower().replace(".", "_")
            if key in PURITIES and key not in out:
                out[key] = {
                    "price": _num(row["price"]),
                    "diff": _num(row["diff"]) if row.get("diff") else None,
                    "date": date,
                }
    return out


# --- バイセル -------------------------------------------------------------
# li に data-metal="k24" が振ってあるので純度の取り違えが起きにくい。
# なお金の相場ページは買取専用ドメイン(kaitori-buysell-one.com)側にある。

_BUYSELL_DATE = re.compile(r'id="goldPricesDate">\s*(\d{4})年(\d{1,2})月(\d{1,2})日')


def parse_buysell(pages):
    body = pages["all"]
    date = None
    m = _BUYSELL_DATE.search(body)
    if m:
        y, mo, d = m.groups()
        date = "%s-%02d-%02d" % (y, int(mo), int(d))

    out = {}
    for key in PURITIES:
        p = re.search(
            r'data-metal="%s"[^>]*>.*?data-price>([\d,]+)' % key, body, re.S
        )
        if p:
            out[key] = {"price": _num(p.group(1)), "diff": None, "date": date}
    return out


# --- ゴールドプラザ -------------------------------------------------------
# 純度ごとのクラス名が _k24 / _pt900 のようにこちらのキーとそのまま一致していて、
# 前日比も data-grd-change 属性で取れる。7社の中で一番素直な構造。

_GOLDPLAZA_DATE = re.compile(r'date_str">\s*(\d{4})年(\d{1,2})月(\d{1,2})日')


def parse_goldplaza(pages):
    body = pages["all"]

    date = None
    m = _GOLDPLAZA_DATE.search(body)
    if m:
        y, mo, d = m.groups()
        date = "%s-%02d-%02d" % (y, int(mo), int(d))

    out = {}
    for key in PURITIES:
        # class="_k18"> の閉じカッコまで含めて、_k18wg を拾わないようにする
        price = re.search(r'class="_%s">\s*([\d,]+)\s*円' % key, body)
        if not price:
            continue
        diff = re.search(r'data-grd-change="%s"[^>]*>\s*([+-]?[\d,]+)\s*<' % key, body)
        out[key] = {
            "price": _num(price.group(1)),
            "diff": _num(diff.group(1)) if diff else None,
            "date": date,
        }
    return out


# --- エコリング（現在は不使用）---
# 名乗るUAには403を返し、ブラウザを装ったUAには200を返す。
# 自動取得を拒否する意思表示なので、偽装してまで取得しない。
# --- エコリング -----------------------------------------------------------
# 純度が列、価格が行の横並びテーブル。表ごとにラベルと値を突き合わせる。
# （表をまたいで位置で対応づけると、銀の表がSV925→SV1000の順なので入れ替わる）
#
# 注意: ここの金額はブラリバの公表値と全純度で一致する。同じ価格ソースと思われるので、
# 「独立した8社目」ではない。画面にもその旨を出すこと。

_ECORING_TABLE = re.compile(r"<table[^>]*>.*?</table>", re.S)
_ECORING_TH = re.compile(r"<th[^>]*>(.*?)</th>", re.S)
_ECORING_VAL = re.compile(r'fs-l">([\d,]+)</span>')
_ECORING_DIFF = re.compile(r"前日比\s*<span[^>]*>\s*([+-]?[\d,]+)")
_ECORING_DATE = re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日\s*更新")


def parse_ecoring(pages):
    body = pages["all"]

    date = None
    m = _ECORING_DATE.search(body)
    if m:
        y, mo, d = m.groups()
        date = "%s-%02d-%02d" % (y, int(mo), int(d))

    out = {}
    for table in _ECORING_TABLE.findall(body):
        labels = [
            re.sub(r"<[^>]+>", "", x).strip() for x in _ECORING_TH.findall(table)
        ]
        values = _ECORING_VAL.findall(table)
        diffs = _ECORING_DIFF.findall(table)
        for i, label in enumerate(labels):
            if i >= len(values):
                break
            key = label.lower().replace(".", "_")
            if key not in PURITIES or key in out:
                continue
            out[key] = {
                "price": _num(values[i]),
                "diff": _num(diffs[i]) if i < len(diffs) else None,
                "date": date,
            }
    return out


# --- ジュエルカフェ -------------------------------------------------------
# ページ上部の大きな相場表示は「国内取引市場の金相場」で、同社も
# 「店頭買取価格とは異なります」と明記している。そちらではなく、
# ページに埋め込まれた goldChartDailyRows（2016年からの日次データ）の
# 純度別フィールドを読む。こちらが自社の買取価格。
#
# gold_price = 市場相場、k24_price などが純度別の買取価格。別物なので取り違えないこと。

_JEWELCAFE_ROWS = re.compile(r"goldChartDailyRows\s*=\s*(\[.*?\]);", re.S)


def parse_jewelcafe(pages):
    m = _JEWELCAFE_ROWS.search(pages["all"])
    if not m:
        raise ValueError("goldChartDailyRows が見つかりません")
    rows = json.loads(m.group(1))
    if not rows:
        raise ValueError("日次データが空です")
    last = rows[-1]

    date = (last.get("gold_time") or "")[:10] or None

    out = {}
    for key in PURITIES:
        raw = last.get("%s_price" % key)
        if raw in (None, ""):
            continue
        # 前日比は市場相場のぶんしか無いので、純度別はこちらで計算する
        out[key] = {"price": _num(raw), "diff": None, "date": date}
    return out


# --- 七福神 ---------------------------------------------------------------
# 昔ながらのtableだが abbr 属性に純度が入っていて逆に取りやすい。

_SHICHIFUKUJIN = re.compile(
    r'abbr="((?:K|Pt|SV|Sv)[\s\u3000]*[\d.]+)[^"]*"[^>]*>[^<]*</td>\s*<td[^>]*>([\d,]+)\s*円', re.S
)


def parse_shichifukujin(pages):
    out = {}
    for name, price in _SHICHIFUKUJIN.findall(pages["all"]):
        key = re.sub(r"[\s\u3000]+", "", name).lower().replace(".", "_")
        if key in PURITIES and key not in out:
            out[key] = {"price": _num(price), "diff": None, "date": None}
    return out


# 買取大吉の定義。取得できるようになったら SOURCES の先頭に戻すだけでよい。
_DAIKICHI_ENTRY = {
    "id": "daikichi",
    "name": "買取大吉",
    "site": "https://www.kaitori-daikichi.jp/list/gold/souba/",
    # 大吉は「純」の側のページが無い（プラチナはPt900/Pt850、銀はSv925のみ）。
    "pages": {
        "k24": "https://www.kaitori-daikichi.jp/list/gold/k24/",
        "k18": "https://www.kaitori-daikichi.jp/list/gold/k18/",
        "pt900": "https://www.kaitori-daikichi.jp/list/gold/platinum/",
        "sv925": "https://www.kaitori-daikichi.jp/list/gold/silver/",
    },
    "parse": parse_daikichi,
}

# 買取大吉はここから外してある（上の _DAIKICHI_ENTRY 参照）。
SOURCES = [
    {
        "id": "otakaraya",
        "name": "おたからや",
        "site": "https://www.otakaraya.jp/gold/souba/",
        "pages": {"all": "https://www.otakaraya.jp/gold/souba/"},
        "parse": parse_otakaraya,
    },
    {
        "id": "manekiya",
        "name": "まねきや",
        "site": "https://manekiya.com/rate",
        "pages": {"all": "https://manekiya.com/rate"},
        "parse": parse_manekiya,
    },
    {
        "id": "buysell",
        "name": "バイセル",
        "site": "https://kaitori-buysell-one.com/gold/",
        "pages": {"all": "https://kaitori-buysell-one.com/gold/"},
        "parse": parse_buysell,
    },
    {
        "id": "goldplaza",
        "name": "ゴールドプラザ",
        "site": "https://goldplaza.jp/gold/rate",
        "pages": {"all": "https://goldplaza.jp/gold/rate"},
        "parse": parse_goldplaza,
    },
    {
        "id": "jewelcafe",
        "name": "ジュエルカフェ",
        "site": "https://jewel-cafe.jp/kaitori/gold/",
        "pages": {"all": "https://jewel-cafe.jp/kaitori/gold/"},
        "parse": parse_jewelcafe,
    },
    {
        "id": "shichifukujin",
        "name": "七福神",
        "site": "https://kikinzokukaitori.jp/gold/",
        "pages": {"all": "https://kikinzokukaitori.jp/gold/"},
        "parse": parse_shichifukujin,
    },
]

# --- 田中貴金属（参考値） -------------------------------------------------
# ジュエリー買取サービス「RE:TANAKA」を運営しているが、ここで取るのは
# トップページの「店頭買取価格」＝地金（インゴット・コイン）の買取価格。
#
# これは他9社の「スクラップ買取価格」とは基準が違う（地金のほうが高い）。
# 同じ列に並べると、ネックレスを売る人が受け取れない額が1位に出てしまうので、
# 順位には入れず「参考: 地金ならいくらか」として別扱いにする。
#
# 2026年11月20日現在、田中貴金属はセキュリティ上の予防措置でサイトを停止しており、
# 停止中のページに価格表だけが載っている状態。サイト復旧後は構造が変わる可能性が高い。

_TANAKA_DATE = re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日")
# 数字と単位が <td>20,261<span>円/g</span></td> と分かれているので、
# タグを除去したあとの空白を許す
_TANAKA_BUY = re.compile(
    r"店頭買取価格\s*（税込）.*?([\d,]+)\s*円\s*/\s*g.*?([\d,]+)\s*円\s*/\s*g", re.S
)


def parse_tanaka(pages):
    body = re.sub(r"<[^>]+>", " ", pages["all"])

    date = None
    m = _TANAKA_DATE.search(body)
    if m:
        y, mo, d = m.groups()
        date = "%s-%02d-%02d" % (y, int(mo), int(d))

    m = _TANAKA_BUY.search(body)
    if not m:
        raise ValueError("店頭買取価格が見つかりません")
    return {
        "k24": {"price": _num(m.group(1)), "diff": None, "date": date},
        "pt1000": {"price": _num(m.group(2)), "diff": None, "date": date},
    }


# 順位には入れない参考値。地金の買取価格は、各社がその何％で買っているかの物差しになる。
# 画面に出さない方針になったので空にしている。
# 戻すときは下のコメントを外す（parse_tanaka はそのまま残してある）。
REFERENCES = []

_TANAKA_ENTRY = [
    {
        "id": "tanaka",
        "name": "田中貴金属",
        "site": "https://gold.tanaka.co.jp/retanaka/",
        "label": "地金（インゴット・コイン）の店頭買取価格",
        "note": (
            "ジュエリーのスクラップ買取価格ではないため順位には入れていません。"
            "各社がこの何％で買っているかの目安です"
        ),
        "pages": {"all": "https://gold.tanaka.co.jp/"},
        # サイト停止中は503を返すが、その停止ページに価格表が載っている
        "allow_status": (503,),
        "parse": parse_tanaka,
    },
]


# 取得対象外（理由つきで残す。載せない社があることは画面にも出す）
EXCLUDED = [
    {
        "name": "買取大吉",
        "site": "https://www.kaitori-daikichi.jp/list/gold/souba/",
        "reason": (
            "日本のIPからは200で取れるが、GitHub Actions（海外のデータセンター）からは"
            "403を返す。海外IPまたはクラウドからのアクセスを遮断していると見られる。"
            "収集はActions上で回す構成なので、継続して取得する手段がない"
        ),
    },
    {
        "name": "エコリング",
        "site": "https://www.eco-ring.com/categories/gold",
        "reason": (
            "名乗るUser-Agentには403を返し、ブラウザを装ったUAには200を返す。"
            "自動取得を拒否する意思表示と判断し、偽装してまでの取得はしない"
        ),
    },
    {
        "name": "ブラリバ",
        "site": "https://brandrevalue.com/cat/gold/24k",
        "reason": (
            "規約の禁止事項に「自動生成されたブランド品価格比較サイト等を構築・運営する"
            "目的でのスクレイピング」が明記されており、本プロジェクトが該当するため"
        ),
    },
    {
        "name": "なんぼや",
        "site": "https://nanboya.com/gold-kaitori/",
        "reason": (
            "robots.txt が /ajax 配下を Disallow としており、価格JSONがその配下にあるため。"
            "HTML側の価格はJavaScriptで描画されるので、robotsを守ると取得手段がない"
        ),
    },
    {
        "name": "コメ兵",
        "site": "https://komehyo.jp/kaitori/gold/",
        "reason": (
            "日次更新の相場（金・プラチナ・銀）を出しているが、WAFが自動アクセスを"
            "遮断しており取得できない。また純度別の内訳が無く「金（ゴールド）相場」1本のみ"
        ),
    },
]
