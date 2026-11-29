#!/usr/bin/env python3
"""相信土地 believeland.tw 靜態網站產生器

用法：python3 build.py
讀取 data/ 內的資料，輸出整個網站到 dist/。
- data/site.json      網站設定（網域、經紀業名稱、聯絡方式、表單網址）
- data/projects.json  開發案資料
- data/news.json      每月新聞（排程任務自動更新）
- data/listings.json  上架物件（手動維護）
"""
import json, os, re, shutil, html, math, datetime
from urllib.parse import quote

ROOT = os.path.dirname(os.path.abspath(__file__))
D = lambda *p: os.path.join(ROOT, *p)
OUT = D('dist')

if os.environ.get('CF_PAGES') or os.environ.get('FETCH_AMENITIES'):
    import subprocess, sys
    try:
        subprocess.run([sys.executable, D('fetch_amenities.py')], timeout=150)
    except Exception as ex:
        print('周邊機能抓取略過：', ex)
CFG = json.load(open(D('data/site.json'), encoding='utf-8'))
P = json.load(open(D('data/projects.json'), encoding='utf-8'))
NEWS_ALL = json.load(open(D('data/news.json'), encoding='utf-8'))
NEWS = NEWS_ALL.get('projects', {})
NEWS_AT = NEWS_ALL.get('updatedAt', '')
LIST = json.load(open(D('data/listings.json'), encoding='utf-8'))
GOV = json.load(open(D('data/gov_sources.json'), encoding='utf-8'))
GOVK = {'plan': '計畫書圖', 'record': '審議／公聽會紀錄', 'page': '官方專頁', 'news': '政府新聞稿', 'report': '政府報告', 'agency': '主管機關', 'county': '縣市國土計畫', 'data': '開放資料'}
RANGES = {k: v for k, v in json.load(open(D('data/ranges.json'), encoding='utf-8')).items() if not k.startswith('_')} if os.path.exists(D('data/ranges.json')) else {}
COL = {}
for _f in sorted(os.listdir(D('data/columns'))):
    if _f.endswith('.json'): COL.update(json.load(open(D('data/columns/' + _f), encoding='utf-8')))
COL_PUB = '2026-11-28'
AMEN = json.load(open(D('data/amenities.json'), encoding='utf-8')) if os.path.exists(D('data/amenities.json')) else {}
ACAT = [('交通', '#2f6db0'), ('學校', '#7a4bb3'), ('醫療', '#d4502a'), ('購物', '#c9a227'), ('公共服務', '#2f8a57'), ('公園綠地', '#5a9e3a')]
SITE = CFG['site'].rstrip('/')
BRAND = CFG['brand']
TODAY = datetime.date.today().isoformat()

e = lambda v: html.escape(str(v if v is not None else ''), quote=True)
STEPS = ['都市計畫擬定', '公益必要性審議', '徵收公告', '補償・抵價地申請', '公共工程', '抵價地分配・標售', '發展成熟']
STAGE = {'pre': '開發前', 'mid': '開發中', 'post': '開發後'}
stage_of = lambda s: 'pre' if s <= 1 else 'mid' if s <= 4 else 'post'
REG = {'北部': ['臺北市', '新北市', '基隆市', '桃園市', '新竹縣', '新竹市', '宜蘭縣'],
       '中部': ['苗栗縣', '臺中市', '彰化縣', '南投縣', '雲林縣'],
       '南部': ['嘉義縣', '嘉義市', '臺南市', '高雄市', '屏東縣'],
       '東部': ['花蓮縣', '臺東縣']}
region_of = lambda c: next((r for r, cs in REG.items() if c in cs), '其他')
CSLUG = {'臺北市': 'taipei', '新北市': 'new-taipei', '基隆市': 'keelung', '桃園市': 'taoyuan', '新竹縣': 'hsinchu-county',
         '新竹市': 'hsinchu-city', '宜蘭縣': 'yilan', '苗栗縣': 'miaoli', '臺中市': 'taichung', '彰化縣': 'changhua',
         '南投縣': 'nantou', '雲林縣': 'yunlin', '嘉義縣': 'chiayi-county', '嘉義市': 'chiayi-city', '臺南市': 'tainan',
         '高雄市': 'kaohsiung', '屏東縣': 'pingtung', '花蓮縣': 'hualien', '臺東縣': 'taitung'}
COUNTIES = [c for r in REG.values() for c in r if any(p['county'] == c for p in P)]


def dkey(d):
    m = re.match(r'^(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?', str(d or ''))
    return f"{m.group(1)}-{(m.group(2) or '00').zfill(2)}-{(m.group(3) or '00').zfill(2)}" if m else ''


def news_of(pid):
    it = [x for x in (NEWS.get(pid, {}).get('items') or []) if x and x.get('title')]
    return sorted(it, key=lambda x: dkey(x.get('date')), reverse=True)


def is_recent(it):
    k = dkey(it.get('date'))
    if not k: return False
    base = datetime.date.fromisoformat((NEWS_AT or TODAY)[:10]) - datetime.timedelta(days=45)
    return k >= base.isoformat()


def safe_url(u):
    u = str(u or '')
    return u if u.startswith('https://') else ''


def pot(p):
    d, x, why = (p.get('pot') or [3, 3, ''])
    dev = max(0, min(100, round(d * 16 + [0, 3, 6, 8, 10, 12, 14][p['step']] - p['pen'] * .8)))
    base = max(0, min(100, round(x * 18 + [0, 2, 4, 6, 8, 10, 12][p['step']])))
    return {'dev': dev, 'base': base, 'pri': round(dev * .6 + (100 - base) * .4), 'why': why,
            'top': dev >= 60 and base <= 50}


ASSESS = {k: v for k, v in json.load(open(D('data/assess.json'), encoding='utf-8')).items() if not k.startswith('_')}
LV_TXT = {5: '中央核定或主辦的國家級建設', 4: '中央審議通過或直轄市主辦的重大案', 3: '縣市主辦、已列入國土計畫或區域計畫', 2: '地方構想、草案階段', 1: '僅有構想'}
ENV_TXT = {5: '目前未見明顯環境或法規限制', 4: '一般性限制，可依法處理', 3: '有需處理的環境、坡地或文資課題', 2: '有斷層、洪氾、環評等重大課題', 1: '重大限制，可能根本無法變更'}
PEN_F = {0: 4, 5: 3, 10: 2, 15: 2, 20: 1, 25: 1}
PEN_R = {0: 1, 5: 2, 10: 3, 15: 4, 20: 5, 25: 5}
TYPE_R = {'區段徵收': (3, '範圍內只能領回 40–50% 抵價地，配地抽籤'), '產業園區': (4, '多以價購或一般徵收取得，地主不一定能保有土地'),
          '市地重劃': (2, '所有權不移轉，扣除負擔後領回土地'), '特定區計畫': (3, '開發方式（區徵、重劃或個別變更）可能尚未確定'),
          '新訂擴大都計': (3, '開發方式與分期常未定案'), '活化計畫': (5, '不變更周邊土地分區，土地本身沒有轉換利益')}


def assess(p):
    """相信土地可行性與風險評分：每項 1–5 分，加總換算 0–100。規則公開於 /guide/risk/。"""
    a, s, pen = ASSESS[p['id']], p['step'], p['pen']
    d, x, why = (p.get('pot') or [3, 3, ''])
    pn = min(PEN_F, key=lambda k: abs(k - pen))
    t = TYPE_R.get(p['type'], (3, ''))
    F = [('法定程序進度', [1, 2, 3, 3, 4, 5, 5][s], f'目前第 {s + 1}/7 步「{STEPS[s]}」'),
         ('政策層級', a['lv'], LV_TXT[a['lv']]),
         ('地主與社會共識', PEN_F[pn], '未見公開反對或訴訟' if pen == 0 else '有公開爭議、陳情或地主意願不足'),
         ('環境與法規限制', a['env'], ENV_TXT[a['env']]),
         ('產業與人口動能', d, why or '—')]
    Rk = [('時程不確定', min(5, [5, 5, 4, 3, 2, 1, 1][s] + (1 if pen >= 15 else 0)), '越早期、爭議越大，越難預估完成時間'),
          ('價格已反映', x, '周邊地價與區域價格帶高低'),
          ('範圍內分配風險', 1 if s == 6 else t[0], '已完成配地，買的是建地本身' if s == 6 else t[1]),
          ('爭議與訴訟', PEN_R[pn], '未見公開爭議' if pen == 0 else '爭議程度越高，越可能延宕或縮減範圍'),
          ('市場承接', a['liq'], '區域買方與去化速度')]
    f = round(sum(v for _, v, _ in F) / 25 * 100)
    r = round(sum(v for _, v, _ in Rk) / 25 * 100)
    if s >= 5 and f >= 65: q = ('已開發・利多多已反映', 'post')
    elif f >= 65 and r <= 50: q = ('可行性高・風險可控', 'post')
    elif f >= 65: q = ('可行性高・價格或時程風險高', 'mid')
    elif r <= 50: q = ('可行性待觀察・風險不高', 'pre')
    else: q = ('高度不確定', 'acc')
    if s <= 1: tip = '屬長線卡位：資金需能放 8–15 年、可承受撤案或範圍調整，宜以小比例、範圍外 1–3 公里的外溢圈為主。'
    elif s <= 4: tip = '進入主要佈局窗口：可依都委會、土徵小組、徵收公告、開工等里程碑分批進場，留意抵價地配回位置。'
    else: tip = '已開發完成：利多大多已反映，適合自用、收租或買外溢圈農地，短線價差空間有限。'
    if p['type'] == '活化計畫': tip = '非土地變更型計畫，周邊農地不會因此轉為建地，不建議以開發題材投資。'
    return {'F': F, 'R': Rk, 'f': f, 'r': r, 'q': q, 'tip': tip, 'note': a['note']}


def score_card(p, full=True):
    A = assess(p)
    bar = lambda v, col: f'<span class="sbar"><i style="width:{v * 20}%;background:{col}"></i></span>'
    rows = lambda L, col: ''.join(f'<tr><td>{e(n)}</td><td class="n">{v}</td><td>{bar(v, col)}</td><td class="small muted">{e(t)}</td></tr>' for n, v, t in L)
    head = (f'<div class="sc-top"><div><span class="small muted">可行性</span><b style="color:var(--post)">{A["f"]}</b></div>'
            f'<div><span class="small muted">風險</span><b style="color:var(--acc)">{A["r"]}</b></div>'
            f'<div class="sc-q t-{A["q"][1]}">{e(A["q"][0])}</div></div>')
    if not full:
        return f'<div class="scard">{head}<p class="small" style="margin:8px 0 0">{e(A["tip"])}</p><p class="note">評分方法見<a href="/guide/risk/">農地開發潛力評估</a></p></div>'
    return (f'<section class="scard" id="assess"><h2 style="margin-top:0">可行性與風險評估</h2>{head}'
            f'<p><b>評分依據：</b>{e(A["note"])}。</p>'
            f'<div class="scroll"><table class="sct"><thead><tr><th>可行性子項</th><th>分數</th><th></th><th>依據</th></tr></thead><tbody>{rows(A["F"], "var(--post)")}</tbody></table></div>'
            f'<div class="scroll"><table class="sct"><thead><tr><th>風險子項（越高越危險）</th><th>分數</th><th></th><th>依據</th></tr></thead><tbody>{rows(A["R"], "var(--acc)")}</tbody></table></div>'
            f'<p><b>進場建議：</b>{e(A["tip"])}</p>'
            f'<p class="note">每項 1–5 分，加總換算 0–100。規則全部公開於<a href="/guide/risk/">農地開發潛力評估指南</a>；分數依公開資料判斷，不是投資建議，請搭配實價登錄、謄本與現勘。</p></section>')


# ===== 實價登錄農地行情 =====
PRICES = json.load(open(D('data/prices.json'), encoding='utf-8')) if os.path.exists(D('data/prices.json')) else {'_meta': {}, 'p': {}}
PHALF = PRICES['_meta'].get('halves', [])
PTOWN = {'tyaero': '大園區・蘆竹區', 'tamsui': '淡水區', 'fengjiang': '五股・泰山・新莊', 'puqian': '板橋區・中和區', 'bitan': '新店區', 'ankeng': '新店區',
         'shulin': '樹林區', 'shezi': '士林區', 'beishike': '北投區・士林區', 'taizhi': '竹北市・芎林鄉', 'hsp3': '竹東鎮・芎林鄉', 'mlhsr': '後龍鎮',
         'ylhsr': '宜蘭市', 'jiude': '烏日區', 'qianzhu': '烏日區', 'xinan': '烏日區', 'xiatian': '大里區', 'tucheng': '大里區', 'shengang': '神岡區',
         'tanzi': '潭子區', 'chhsr': '田中鎮', 'ylic': '溪湖鎮・埔心鄉', 'chic': '彰化市・和美・花壇・秀水', 'shuiwujin': '鹿港鎮・秀水鄉', 'chcity': '彰化市',
         'erlin': '二林鎮・芳苑鄉', 'zhongxing': '南投市', 'mailiao': '麥寮鄉', 'huwei': '虎尾鎮', 'huwei2': '虎尾鎮', 'cyseat': '太保市・朴子市',
         'machouhou': '鹿草鄉', 'jiabei': '嘉義市', 'cyind': '嘉義市', 'nanke': '善化・新市・安定', 'tntech': '中西區', 'shalun': '歸仁區',
         'qiaotou': '橋頭區・燕巢區', 'ns3': '橋頭區・楠梓區', 'dashe': '大社區', 'nuk': '楠梓區', 'k205': '鳳山區', 'pthsr': '屏東市',
         'hualien': '花蓮市・吉安鄉', 'taitung': '臺東市'}


def price_stats(pid):
    d = PRICES['p'].get(pid)
    if not d: return None
    w = d['w']
    n0, m0 = w['w0'][0], w['w0'][1]
    ok = lambda k: n0 >= 10 and w[k][0] >= 10 and w[k][1] > 0
    ch = lambda k: round((m0 / w[k][1] - 1) * 100, 1) if ok(k) else None
    c1, c3, c5 = ch('w1'), ch('w3'), ch('w5')
    cagr = round(((m0 / w['w5'][1]) ** (1 / 5) - 1) * 100, 1) if c5 is not None else None
    vol = round((n0 / w['w5'][0] - 1) * 100) if w['w5'][0] >= 10 else None
    lvl = '充足' if n0 >= 30 else '偏少' if n0 >= 10 else '不足'
    if n0 < 10: read = '近 12 個月農地成交不到 10 筆，行情參考性低，請以個案議價與鑑價為準。'
    elif c5 is None: read = '早期成交筆數不足，無法計算 5 年漲幅，僅供近期價位參考。'
    elif c5 >= 30 and c1 is not None and c1 < 0: read = '5 年漲幅明顯，但近 1 年已回落：題材大多已反映，市場進入量縮整理，宜等待回檔、分批議價，不追高。'
    elif c5 >= 30: read = '5 年漲幅明顯且近 1 年仍未轉弱：利多正在反映中，追價須設定上限並確認範圍內外位置。'
    elif c5 >= 10: read = '5 年溫和上漲，年化漲幅約與通膨加地價稅持有成本相當，屬穩健型，適合長期持有或自用。'
    elif c5 > -10: read = '5 年價格大致持平：開發題材尚未明顯反映到農地價格，若計畫進度確實推進，屬可觀察的低基期區。'
    else: read = '5 年價格下跌：區域農地需求偏弱或過去有炒作後回落，須特別確認計畫是否延宕、範圍是否縮減。'
    if n0 >= 10 and ((c1 is not None and abs(c1) >= 40) or (c5 is not None and c5 >= 100)): read += '漲跌幅特別大，可能是成交位置組成改變（例如較多臨路或近市區土地成交），請以個案比價確認。'
    if vol is not None and vol <= -40 and n0 >= 10: read += f'成交量比 5 年前少約 {-vol}%，流動性下降，出場時間可能拉長。'
    return {'n0': n0, 'm0': m0, 'p25': w['w0'][2], 'p75': w['w0'][3], 'w': w, 'c1': c1, 'c3': c3, 'c5': c5, 'cagr': cagr, 'vol': vol,
            'lvl': lvl, 'read': read, 'h': d['h'], 'area': d['area'], 'town': PTOWN.get(pid, '')}


pct = lambda v: '—' if v is None else f'<b style="color:{"var(--post)" if v >= 0 else "var(--acc)"}">{v:+.1f}%</b>'
PW = PRICES['_meta'].get('windows', {'w0': '2025/07–2026/06', 'w1': '2024/07–2025/06', 'w3': '2022/07–2023/06', 'w5': '2020/07–2021/06'})
PTO = PW['w0'].split('–')[1]
WLAB = [('w0', '近 12 個月', PW['w0']), ('w1', '1 年前', PW['w1']), ('w3', '3 年前', PW['w3']), ('w5', '5 年前', PW['w5'])]


def price_block(p, full=True):
    S = price_stats(p['id'])
    if not S or S['n0'] + sum(S['w'][k][0] for k in ('w1', 'w3', 'w5')) == 0:
        return (f'<section class="pblock" id="price"><h2>周邊農地行情（實價登錄）</h2><p class="note">{e(S["town"] if S else p["town"])}近 6 年實價登錄查無符合條件的農地買賣（多為都市計畫住商區），'
                f'行情請參考鄰近行政區或個案鑑價。<a href="/guide/prices/">分析方法</a></p></section>') if full else ''
    town = S['town']
    kp = (f'<div class="sc-top"><div><span class="small muted">近 12 個月中位數</span><b>{S["m0"]:,}<small> 元/坪</small></b></div>'
          f'<div><span class="small muted">1 年</span>{pct(S["c1"])}</div><div><span class="small muted">3 年</span>{pct(S["c3"])}</div>'
          f'<div><span class="small muted">5 年</span>{pct(S["c5"])}</div></div>')
    if not full:
        return f'<div class="scard">{kp}<p class="small" style="margin:8px 0 0">{e(S["read"])}</p><p class="note">{e(town)}農地，近 12 個月 {S["n0"]} 筆。<a href="/project/{p["id"]}/#price">看走勢圖</a>・<a href="/guide/prices/">分析方法</a></p></div>'
    rows = ''.join(f'<tr><td>{lab}<br><span class="small muted">{per}</span></td><td class="n">{S["w"][k][0]}</td><td class="n">{S["w"][k][1]:,}</td>'
                   f'<td class="n small">{S["w"][k][2]:,}–{S["w"][k][3]:,}</td><td class="n">{"—" if k == "w0" else pct(S["c" + k[1]])}</td></tr>'
                   if S['w'][k][0] else f'<tr><td>{lab}<br><span class="small muted">{per}</span></td><td class="n">0</td><td colspan="3" class="muted small">無成交</td></tr>' for k, lab, per in WLAB)
    trend = IG.ig_price_trend(p['name'], PHALF, S['h'], town)
    cg = f'5 年年化約 <b>{S["cagr"]:+.1f}%</b>。' if S['cagr'] is not None else ''
    return (f'<section class="pblock" id="price"><h2>周邊農地行情（實價登錄）</h2>{kp}'
            f'<p><b>行情解讀：</b>{e(S["read"])}{cg}</p>{trend}'
            f'<div class="scroll"><table class="ptab"><thead><tr><th>期間</th><th>筆數</th><th>中位數 元/坪</th><th>中間 50% 價格帶</th><th>至今漲跌</th></tr></thead><tbody>{rows}</tbody></table></div>'
            f'<p class="note">範圍：{e(p["county"])}{e(town)}全鄉鎮的農牧用地與都市計畫農業區土地買賣，已排除親友、特殊關係、持分、地上物、法拍等交易；成交面積中位數約 {S["area"] / 3.3058:,.0f} 坪。'
            f'行情為鄉鎮平均，<b>計畫範圍內、臨路、面寬好的土地通常明顯高於中位數</b>；樣本{S["lvl"]}。<a href="/guide/prices/">分析方法與全台比較</a></p></section>')


def plan_radius(p):
    m = re.search(r'([\d,\.]+)\s*公頃', p.get('area', ''))
    if not m: return 800, False
    ha = float(m.group(1).replace(',', ''))
    return round(math.sqrt(ha * 10000 / math.pi)), True


def hav(a, b, c, d):
    r = math.radians
    h = math.sin(r(c - a) / 2) ** 2 + math.cos(r(a)) * math.cos(r(c)) * math.sin(r(d - b) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


# ---------- 共用版型 ----------
BASE_CSS = open(D('src/base.css'), encoding='utf-8').read()
EXTRA_CSS = """
.crumb{font-size:14px;color:var(--mute);margin-bottom:10px}.crumb a{color:var(--mute)}
.lede{font-size:18px;max-width:42em}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:18px 0}
.kpis div{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px}.kpis b{display:block;font-size:26px;font-weight:900;line-height:1.15}.kpis span{font-size:14px;color:var(--mute)}
.pgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:14px}
.pcard{display:block;text-decoration:none;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px}.pcard:hover{border-color:var(--field)}
.pcard h3{margin:8px 0 4px;font-size:18px}
.news{padding:10px 0;border-bottom:1px solid var(--line)}.news a{font-weight:700}
.newtag{display:inline-block;font-size:12px;font-weight:700;color:#1b2a12;background:var(--rice);border-radius:6px;padding:0 6px;margin-left:4px}
.mapsvg{display:block;width:100%;height:auto;max-height:80vh}
.mapsvg a circle{transition:r .15s}.mapsvg a:hover circle.core,.mapsvg a:focus circle.core{stroke:var(--ink);stroke-width:1}
.foot a{color:var(--fieldInk)}.foot ul{list-style:none;padding:0;margin:6px 0}.foot li{margin:4px 0}
.fgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:20px}
.article h2{margin-top:36px}.article p,.article li{max-width:44em}
.risk-card ul{padding-left:1.1em;margin:8px 0}.risk-card li{margin:3px 0;font-size:15px}.risk-card .ex{font-size:14px;background:var(--soft);border-radius:8px;padding:8px 10px;margin-top:8px}
.formmsg{padding:12px 14px;border-radius:10px;background:var(--soft);margin-top:12px}
.chart{margin:0;max-width:760px}.charts2{align-items:start}.chart svg{display:block;width:100%;height:auto;color:var(--ink)}.chart figcaption{font-size:14px;color:var(--mute);margin-top:8px}
.charts2{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:20px;margin-top:16px}
#pmap{height:480px;border-radius:16px;border:1px solid var(--line);z-index:0}.fn{padding:8px 0;border-bottom:1px solid var(--line)}.fn .dot{margin-right:6px}
[hidden]{display:none!important}.hp{position:absolute;left:-9999px;width:1px;height:1px;overflow:hidden}
.seg{display:flex;gap:8px;flex-wrap:wrap}.seg label{display:flex;align-items:center;gap:8px;font-weight:700;min-height:44px;padding:0 14px;border:1px solid var(--line);border-radius:10px;background:var(--card);cursor:pointer}
.seg input{min-height:auto}
.tldr{background:var(--card);border:1px solid var(--line);border-left:5px solid var(--field);border-radius:12px;padding:14px 18px;margin:18px 0;max-width:46em}.tldr ul{margin:6px 0 0;padding-left:1.2em}.tldr li{margin:5px 0}
.qa h3{font-size:17px;margin:18px 0 4px}.qa p{margin:0}
.colmeta{font-size:14px;color:var(--mute)}.byline{font-size:14px;color:var(--mute);border-top:1px solid var(--line);margin-top:30px;padding-top:12px}
.colcard .k{font-size:14px;color:var(--mute);margin:6px 0 0}
"""
import ig as IG
EXTRA_CSS += IG.CSS + '''
.eyebrow{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:14px;color:var(--mute);margin:0 0 6px}
.related{margin-top:36px;padding-top:20px;border-top:1px solid var(--line)}.related h2{font-size:22px}
.ctab{display:flex;gap:16px;align-items:center;justify-content:space-between;flex-wrap:wrap;background:var(--field);color:var(--fieldInk);border-radius:16px;padding:18px 22px;margin-top:28px}.ctab h3{margin:0}.ctab p{margin:4px 0 0;opacity:.85}
.gcard{display:grid;grid-template-columns:48px 1fr;gap:4px 14px;align-items:start}.gcard .gi{grid-row:span 2;width:48px;height:48px;border-radius:14px;background:var(--field);display:grid;place-items:center}.gcard h3{margin:0}
.cols>div>h2{margin-top:28px}.locator{max-width:340px;margin:0}.ev7 li{grid-template-columns:44px 1fr;align-items:start}.ev7 .small{display:block;margin-top:4px}.scard{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px;margin:22px 0}.sc-top{display:flex;gap:18px;align-items:center;flex-wrap:wrap}.sc-top>div b{display:block;font-size:34px;font-weight:900;line-height:1}.sc-q{padding:6px 12px;border-radius:999px;font-weight:700;color:#fff;font-size:14px}.t-post{background:var(--post)}.t-mid{background:var(--mid)}.t-pre{background:var(--pre)}.t-acc{background:var(--acc)}.sct td{vertical-align:middle}.pblock{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px;margin:22px 0}.pblock h2{margin-top:0}.sc-top b small{font-size:13px;font-weight:400}.ptab td.n,.ptab th{white-space:nowrap}.t-gray{background:#8a948c}.kgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:12px 0}@media(max-width:640px){.sct td:nth-child(3),.sct th:nth-child(3){display:none}.sct td:first-child{white-space:nowrap}}.sbar{display:inline-block;width:90px;height:8px;border-radius:4px;background:var(--line)}.sbar i{display:block;height:100%;border-radius:4px}.rangefig img{display:block;width:100%;max-width:820px;height:auto;border-radius:10px;border:1px solid var(--line)}.ucard{display:flex;flex-direction:column;gap:8px}.ucard h3{margin:2px 0 0}.ucard>.tag{align-self:flex-start}.ucard .who{border-top:1px dashed var(--line);padding-top:8px;font-size:15px}.tabs{display:flex;gap:8px;flex-wrap:wrap;margin:16px 0}.tabs a{flex:1 1 220px;text-decoration:none;border:2px solid var(--line);border-radius:14px;padding:12px 16px;background:var(--card)}.tabs a.on{border-color:var(--field);box-shadow:0 0 0 2px var(--field) inset}.tabs b{display:block;font-size:17px}.fsec{grid-column:1/-1;font-size:16px;font-weight:900;margin:8px 0 -4px;padding-top:10px;border-top:1px solid var(--line)}.colhead{grid-template-columns:minmax(0,1fr) 340px}@media(max-width:860px){.colhead{grid-template-columns:minmax(0,1fr)}}
'''
GSC = (f'<meta name="google-site-verification" content="{e(CFG["gsc_verify"])}">\n' if CFG.get('gsc_verify') else '') + (f'<meta name="msvalidate.01" content="{e(CFG["bing_verify"])}">\n' if CFG.get('bing_verify') else '')
NAV = [('/', '開發動態'), ('/projects/', '開發案總覽'), ('/column/', '專欄'), ('/listings/', '物件與客需'), ('/guide/', '指南'), ('/partners/', '夥伴計畫'), ('/submit/', '刊登')]
LOGO = '<svg width="36" height="36" viewBox="0 0 36 36" aria-hidden="true"><rect x="1" y="1" width="34" height="34" rx="8" fill="#e8d36a"/><g fill="none" stroke="#1d4a33" stroke-linecap="round" stroke-linejoin="round"><path d="M10.5 8.5V27" stroke-width="3.4"/><path d="M10.5 9H16.6a4.1 4.1 0 0 1 0 8.2H10.5" stroke-width="3"/><path d="M10.5 17.2H17.6a4.9 4.9 0 0 1 0 9.8" stroke-width="3"/><path d="M10.5 27H28.5" stroke-width="3.4"/></g><path d="M26 12.2a3.4 3.4 0 0 1 3.4 3.4c0 2.6-3.4 6.2-3.4 6.2s-3.4-3.6-3.4-6.2a3.4 3.4 0 0 1 3.4-3.4z" fill="#d4502a"/><circle cx="26" cy="15.6" r="1.2" fill="#e8d36a"/></svg>'
FAVICON = '<svg xmlns="http://www.w3.org/2000/svg" width="36" height="36" viewBox="0 0 36 36"><rect x="1" y="1" width="34" height="34" rx="8" fill="#1d4a33"/><g fill="none" stroke="#e8d36a" stroke-linecap="round" stroke-linejoin="round"><path d="M10.5 8.5V27" stroke-width="3.4"/><path d="M10.5 9H16.6a4.1 4.1 0 0 1 0 8.2H10.5" stroke-width="3"/><path d="M10.5 17.2H17.6a4.9 4.9 0 0 1 0 9.8" stroke-width="3"/><path d="M10.5 27H28.5" stroke-width="3.4"/></g><path d="M26 12.2a3.4 3.4 0 0 1 3.4 3.4c0 2.6-3.4 6.2-3.4 6.2s-3.4-3.6-3.4-6.2a3.4 3.4 0 0 1 3.4-3.4z" fill="#d4502a"/><circle cx="26" cy="15.6" r="1.2" fill="#1d4a33"/></svg>'


def broker_line():
    return (f"{e(BRAND)}為全台區段徵收與土地開發的資訊整理及從業人員協作平台，<b>本身不經營不動產仲介或代銷業務</b>，不收取、不分配任何服務報酬。"
            "物件與客需由登錄夥伴及其所屬經紀業刊登並負責。")


def contact_html():
    return f'<li><a href="{e(CFG.get("operator_contact", "/submit/"))}">聯絡平台</a>・<a href="/legal/">平台規範與隱私權告知</a></li>'


def site_header(active):
    call = '<a class="btn" style="min-height:40px;background:var(--rice);color:#1b2a12;border:0;flex:none" href="/partners/#join">夥伴登錄</a>'
    nav = ''.join(f'<a href="{h}"{" class=on" if h == active else ""}>{t}</a>' for h, t in NAV)
    return (f'<header><div class="bar"><a class="logo" href="/">{LOGO}<span><b>{e(BRAND)}</b><small>{e(CFG.get("brand_en", ""))}・{e(CFG.get("tagline", ""))}</small></span></a>'
            f'<nav aria-label="主選單">{nav}</nav>{call}</div></header>')


def page(path, title, desc, body, jsonld=None, active='/', robots='index,follow', og_type='website', head_extra='', og=None):
    url = SITE + path
    ogi = f'{SITE}/assets/og/{og}.png' if og else f'{SITE}/assets/og.png'
    ld = ''
    for j in (jsonld or []):
        ld += '<script type="application/ld+json">' + json.dumps(j, ensure_ascii=False).replace('<', '\\u003c') + '</script>\n'
    return f"""<!DOCTYPE html>
<html lang="zh-Hant-TW">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<meta name="robots" content="{robots}{",max-image-preview:large" if robots.startswith("index") else ""}">
<link rel="canonical" href="{e(url)}">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="{e(BRAND)}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(url)}">
<meta property="og:image" content="{ogi}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{e(title)}">
<meta name="twitter:image" content="{ogi}">
<meta property="og:locale" content="zh_TW">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
{GSC}<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/site.css">
{head_extra}{ld}</head>
<body>
{site_header(active)}
<main>
{body}
</main>
<footer class="band foot" style="background:var(--field);color:var(--fieldInk);font-size:14px"><div class="wrap fgrid">
<div><b style="font-size:17px">{e(BRAND)}｜{e(CFG.get('tagline', ''))}</b><p>給各縣市經營區段徵收前、中、後期的土地開發與仲介從業人員：開發案情報、行情、物件與客需配對，一個平台。</p><p>{broker_line()}</p><ul>{contact_html()}</ul></div>
<div><b>依區域</b><ul>{''.join(f'<li><a href="/county/{CSLUG[c]}/">{e(c)}農地開發案</a></li>' for c in COUNTIES[:10])}</ul></div>
<div><b>&nbsp;</b><ul>{''.join(f'<li><a href="/county/{CSLUG[c]}/">{e(c)}農地開發案</a></li>' for c in COUNTIES[10:])}</ul></div>
<div><b>指南與規範</b><ul><li><a href="/guide/expropriation/">區段徵收與重劃差在哪</a></li><li><a href="/guide/risk/">開發潛力評估</a></li><li><a href="/guide/prices/">各開發區農地行情</a></li><li><a href="/guide/tax/">農地稅負一張圖</a></li><li><a href="/partners/">夥伴計畫與積分規則</a></li><li><a href="/legal/">平台規範與隱私權告知</a></li><li><a href="/about/">關於與免責聲明</a></li></ul></div>
</div><p class="wrap note" style="color:var(--fieldInk);opacity:.8;margin-top:18px">本網站提供資訊整理與試算，非投資建議；開發案資訊以政府公告為準。物件與客需由刊登人負責，平台不參與交易。新聞資料更新於 {e(NEWS_AT)}。</p></footer>
</body>
</html>"""


def range_fig(p, compact=False):
    """官方計畫範圍圖（擷取自政府文件）；沒有時給出查核指引。"""
    r = RANGES.get(p['id'])
    if r:
        return (f'<figure class="ig rangefig"><div class="ig-h"><span class="ig-b">官方計畫範圍圖</span><b>{e(p["name"])}</b></div>'
                f'<a href="{e(safe_url(r["u"]))}" target="_blank" rel="noopener"><img src="/assets/ranges/{e(r["img"])}" alt="{e(p["name"])}官方計畫範圍圖：{e(r["note"])}" loading="lazy"></a>'
                f'<figcaption><b>{e(r["note"])}</b></figcaption><p class="ig-src">圖片擷取自：{e(r["o"])}〈<a href="{e(safe_url(r["u"]))}" target="_blank" rel="noopener">{e(r["t"])}</a>〉第 {r["page"]} 頁。範圍以主管機關最新公告之計畫書圖為準。</p></figure>')
    if compact: return ''
    first = next((g for g in GOV.get(p['id'], []) if g['k'] in ('plan', 'record', 'county', 'page')), None)
    link = f'，可先參考<a href="{e(safe_url(first["u"]))}" target="_blank" rel="noopener">{e(first["t"])}</a>' if first else ''
    return f'<div class="note card" style="margin:12px 0"><b>官方計畫範圍圖整理中。</b>相信土地正逐案從計畫書圖擷取正式範圍{link}；或用下方「全國土地使用分區資料查詢系統」輸入地號查詢。</div>'


def hero(cb, eyebrow, title, lede, kpis=None):
    """所有頁面共用頁首：導覽路徑、分類標籤、標題、導言、關鍵數字。"""
    k = ('<div class="kpis">' + ''.join(f'<div><b>{v}</b><span>{e(l)}</span></div>' for v, l in kpis) + '</div>') if kpis else ''
    return f'{cb}<p class="eyebrow">{eyebrow}</p><h1>{e(title)}</h1><p class="lede muted">{e(lede)}</p>{k}'


def cta(title, sub, href, btn='前往'):
    return f'<div class="ctab"><div><h3>{e(title)}</h3><p>{e(sub)}</p></div><a class="btn" style="background:var(--rice);color:#1b2a12;border:0" href="{href}">{e(btn)} →</a></div>'


def related(items, title='延伸閱讀'):
    """items: [(href, title, sub)]"""
    if not items: return ''
    return f'<nav class="related" aria-label="{e(title)}"><h2>{e(title)}</h2><div class="pgrid">' + ''.join(f'<a class="pcard" href="{h}"><h3>{e(t)}</h3><p class="small muted" style="margin:0">{e(s)}</p></a>' for h, t, s in items) + '</div></nav>'


GUIDE_IC = {'/guide/expropriation/': 'grid', '/guide/risk/': 'scale', '/guide/tax/': 'coin', '/guide/family-office/': 'people', '/guide/prices/': 'tag'}


# ---------- 台灣地圖（SVG） ----------
OUTLINE = [[121.537, 25.297], [121.75, 25.15], [122.0, 25.01], [121.84, 24.86], [121.87, 24.6], [121.8, 24.45], [121.62, 23.98], [121.52, 23.6], [121.4, 23.1], [121.15, 22.75], [120.9, 22.35], [120.85, 21.9], [120.72, 21.93], [120.58, 22.37], [120.44, 22.47], [120.27, 22.6], [120.18, 22.88], [120.15, 23.0], [120.07, 23.15], [120.15, 23.38], [120.2, 23.78], [120.3, 23.93], [120.42, 24.07], [120.5, 24.27], [120.58, 24.4], [120.63, 24.5], [120.85, 24.7], [120.92, 24.85], [121.08, 25.05], [121.18, 25.08], [121.35, 25.12], [121.41, 25.18], [121.52, 25.29]]
X = lambda lng: (lng - 119.9) * 91.5
Y = lambda lat: (25.45 - lat) * 100


def map_svg(projects, view=(0, 0, 200, 370), highlight=None):
    vx, vy, vw, vh = view
    r = vw * .02
    land = 'M' + 'L'.join(f'{X(a):.1f} {Y(b):.1f}' for a, b in OUTLINE) + 'Z'
    ridge = 'M' + 'L'.join(f'{X(a):.1f} {Y(b):.1f}' for a, b in [[121.55, 24.9], [121.35, 24.4], [121.1, 23.9], [120.95, 23.4], [120.8, 22.9], [120.78, 22.3]])
    pins = ''
    for p in projects:
        s = stage_of(p['step'])
        x, y = X(p['lng']), Y(p['lat'])
        rr = r * 1.4 if p['id'] == highlight else r
        pins += (f'<a href="/project/{p["id"]}/" aria-label="{e(p["name"])}"><title>{e(p["name"])}（{STAGE[s]}）</title>'
                 f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rr * 2:.2f}" fill="var(--{s})" opacity=".22"/>'
                 f'<circle class="core" cx="{x:.1f}" cy="{y:.1f}" r="{rr:.2f}" fill="var(--{s})" stroke="#fff" stroke-width="{rr * .3:.2f}"/></a>')
    return (f'<svg class="mapsvg" viewBox="{vx} {vy} {vw} {vh}" role="img" aria-label="台灣開發案分布地圖">'
            f'<rect x="-50" y="-50" width="300" height="470" fill="var(--soft)"/>'
            f'<path d="{land}" fill="light-dark(#d9e6cf,#203a2a)" stroke="light-dark(#9db592,#3e6b4d)" stroke-width=".6"/>'
            f'<path d="{ridge}" fill="none" stroke="light-dark(#b7cba8,#2e5039)" stroke-width="2.2" stroke-linecap="round"/>{pins}</svg>')


def legend():
    return ('<div class="legend"><span><i class="dot" style="background:var(--pre)"></i>開發前（規劃・審議）</span>'
            '<span><i class="dot" style="background:var(--mid)"></i>開發中（公告・工程）</span>'
            '<span><i class="dot" style="background:var(--post)"></i>開發後（配地・成熟）</span></div>')


def tag(p):
    s = stage_of(p['step'])
    return f'<span class="tag t-{s}">{STAGE[s]}</span>'


def pcard(p):
    n = news_of(p['id'])
    latest = f'<p class="small" style="margin:6px 0 0">最新：{e(n[0]["title"])}{"<span class=newtag>新</span>" if is_recent(n[0]) else ""}</p>' if n else ''
    return (f'<a class="pcard" href="/project/{p["id"]}/">{tag(p)} <span class="small muted">{e(p["county"])}・{e(p["town"])}</span>'
            f'<h3>{e(p["name"])}</h3><span class="small muted">{e(p["type"])}・目前：{STEPS[p["step"]]}</span>{latest}</a>')


def news_html(items, limit=6):
    if not items: return '<p class="note">目前尚無收錄報導，每月 1 日自動更新。</p>'
    out = ''
    for it in items[:limit]:
        u = safe_url(it.get('url'))
        t = f'<a href="{e(u)}" target="_blank" rel="nofollow noopener noreferrer">{e(it["title"])}</a>' if u else f'<b>{e(it["title"])}</b>'
        summ = '<p class="small muted" style="margin:2px 0 0">' + e(it['summary']) + '</p>' if it.get('summary') else ''
        newt = '<span class=newtag>新</span>' if is_recent(it) else ''
        out += (f'<div class="news"><span class="small muted">{e(it.get("date"))}・{e(it.get("source"))}</span>'
                f'{newt}<br>{t}{summ}</div>')
    return out


def crumbs(items):
    html_ = ' › '.join(f'<a href="{h}">{e(t)}</a>' if h else e(t) for t, h in items)
    ld = {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i + 1, 'name': t, **({'item': SITE + h} if h else {})} for i, (t, h) in enumerate(items)]}
    return f'<div class="crumb" role="navigation" aria-label="導覽路徑">{html_}</div>', ld


ORG = {'@context': 'https://schema.org', '@type': 'Organization', 'name': BRAND, 'url': SITE + '/', 'areaServed': '台灣',
       'description': '全台區段徵收與土地開發資訊整理及從業人員協作平台'}

PAGES = []  # (path, lastmod, priority)
OGQ = {}  # slug -> (title, sub, color)


def og(slug, title, sub, col='#1d4a33'):
    OGQ[slug] = (title, sub, col)
    return slug


def write(path, content, lastmod=None, prio='0.6', sitemap=True):
    fp = os.path.join(OUT, path.lstrip('/'))
    if path.endswith('/'): fp = os.path.join(fp, 'index.html')
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    open(fp, 'w', encoding='utf-8').write(content)
    if sitemap: PAGES.append((path, lastmod or NEWS_AT or TODAY, prio))



# ---------- SEO 圖表（伺服器端產生的 SVG，文字可被搜尋引擎讀取） ----------
SC = {'pre': '#2f6db0', 'mid': '#d4502a', 'post': '#2f8a57'}
_cid = [0]


def _nid():
    _cid[0] += 1
    return f'c{_cid[0]}'


def figure(svg, caption):
    return f'<figure class="chart">{svg}<figcaption>{e(caption)}</figcaption></figure>'


def svg_open(w, h, title, desc):
    i = _nid()
    return (f'<svg viewBox="0 0 {w} {h}" role="img" aria-labelledby="{i}t {i}d" xmlns="http://www.w3.org/2000/svg" font-family="Noto Sans TC,system-ui,sans-serif">'
            f'<title id="{i}t">{e(title)}</title><desc id="{i}d">{e(desc)}</desc>')


def chart_hbar(rows, title, desc, caption, unit='', w=480, lab=150, href=None):
    """rows: [(label, value, color, link)]"""
    rh, top = 30, 8
    h = top + rh * len(rows) + 8
    mx = max([r[1] for r in rows] + [1])
    s = svg_open(w, h, title, desc)
    for i, (label, v, col, link) in enumerate(rows):
        y = top + i * rh
        bw = (w - lab - 46) * v / mx
        t = f'<text x="{lab - 8}" y="{y + 19}" text-anchor="end" font-size="14" fill="currentColor">{e(label)}</text>'
        if link: t = f'<a href="{e(link)}">{t}</a>'
        s += t + f'<rect x="{lab}" y="{y + 6}" width="{bw:.1f}" height="18" rx="4" fill="{col}"/><text x="{lab + bw + 6:.1f}" y="{y + 20}" font-size="14" font-weight="700" fill="currentColor">{v}{e(unit)}</text>'
    return figure(s + '</svg>', caption)


def chart_stacked_regions(caption):
    rows = [(r, [sum(1 for p in P if region_of(p['county']) == r and stage_of(p['step']) == k) for k in STAGE]) for r in REG]
    w, lab, rh, top = 480, 60, 34, 34
    h = top + rh * len(rows) + 10
    mx = max(sum(v) for _, v in rows) or 1
    desc = '；'.join(f"{r}：開發前 {v[0]} 案、開發中 {v[1]} 案、開發後 {v[2]} 案" for r, v in rows)
    s = svg_open(w, h, '全台各區農地開發案階段分布', desc)
    lx = lab
    for k, t in STAGE.items():
        s += f'<rect x="{lx}" y="6" width="12" height="12" rx="3" fill="{SC[k]}"/><text x="{lx + 17}" y="17" font-size="13" fill="currentColor">{t}</text>'
        lx += 90
    for i, (r, v) in enumerate(rows):
        y = top + i * rh; x = lab
        s += f'<text x="{lab - 8}" y="{y + 19}" text-anchor="end" font-size="14" fill="currentColor">{r}</text>'
        for k, n in zip(STAGE, v):
            bw = (w - lab - 50) * n / mx
            if n: s += f'<rect x="{x:.1f}" y="{y + 5}" width="{bw:.1f}" height="20" fill="{SC[k]}"/><text x="{x + bw / 2:.1f}" y="{y + 19}" text-anchor="middle" font-size="12" fill="#fff" font-weight="700">{n}</text>'
            x += bw
        s += f'<text x="{x + 6:.1f}" y="{y + 20}" font-size="14" font-weight="700" fill="currentColor">{sum(v)} 案</text>'
    return figure(s + '</svg>', caption)


def chart_progress(projects, title, caption):
    """每個開發案一列，七步驟進度格。"""
    w, lab, rh, top = 560, 190, 30, 44
    cw = (w - lab - 10) / 7
    h = top + rh * len(projects) + 8
    desc = '；'.join(f"{p['name']}：{STEPS[p['step']]}" for p in projects)
    s = svg_open(w, h, title, desc)
    for j, t in enumerate(['都計', '公益審議', '徵收公告', '補償配地', '工程', '分配標售', '成熟']):
        s += f'<text x="{lab + j * cw + cw / 2:.1f}" y="{top - 12}" text-anchor="middle" font-size="12" fill="currentColor" opacity=".75">{t}</text>'
    for i, p in enumerate(projects):
        y = top + i * rh
        nm = re.sub(r'（.*?）', '', p['name'])
        nm = nm if len(nm) <= 12 else nm[:11] + '…'
        s += f'<a href="/project/{p["id"]}/"><text x="{lab - 8}" y="{y + 19}" text-anchor="end" font-size="13" fill="currentColor">{e(nm)}</text></a>'
        for j in range(7):
            col = SC[stage_of(p['step'])] if j <= p['step'] else 'rgba(127,127,127,.18)'
            op = '1' if j == p['step'] else '.55' if j < p['step'] else '1'
            s += f'<rect x="{lab + j * cw + 1:.1f}" y="{y + 6}" width="{cw - 2:.1f}" height="18" rx="3" fill="{col}" opacity="{op}"/>'
    return figure(s + '</svg>', caption)


def chart_scatter(projects, title, caption, highlight=None, label_n=8, w=520, h=400, focus=None):
    m = {'l': 44, 'r': 14, 't': 14, 'b': 40}
    iw, ih = w - m['l'] - m['r'], h - m['t'] - m['b']
    X_ = lambda v: m['l'] + v / 100 * iw
    Y_ = lambda v: m['t'] + (1 - v / 100) * ih
    pts = [(p, pot(p)) for p in projects]
    desc = '；'.join(f"{p['name']}：發展性 {t['dev']}、基期 {t['base']}" for p, t in sorted(pts, key=lambda x: -x[1]['pri'])[:15])
    s = svg_open(w, h, title, desc)
    s += f'<rect x="{X_(0)}" y="{Y_(100)}" width="{X_(50) - X_(0)}" height="{Y_(60) - Y_(100)}" fill="{SC["post"]}" opacity=".12"/>'
    s += f'<rect x="{X_(0)}" y="{Y_(100)}" width="{iw}" height="{ih}" fill="none" stroke="currentColor" stroke-opacity=".25"/>'
    s += f'<line x1="{X_(50)}" y1="{Y_(0)}" x2="{X_(50)}" y2="{Y_(100)}" stroke="currentColor" stroke-opacity=".3" stroke-dasharray="4 4"/><line x1="{X_(0)}" y1="{Y_(60)}" x2="{X_(100)}" y2="{Y_(60)}" stroke="currentColor" stroke-opacity=".3" stroke-dasharray="4 4"/>'
    s += f'<text x="{X_(2)}" y="{Y_(95)}" font-size="13" font-weight="700" fill="{SC["post"]}">優先長期佈局</text><text x="{X_(98)}" y="{Y_(95)}" text-anchor="end" font-size="12" fill="currentColor" opacity=".7">動能強・價格已反映</text>'
    s += f'<text x="{X_(2)}" y="{Y_(3)}" font-size="12" fill="currentColor" opacity=".7">低價但動能弱</text><text x="{X_(98)}" y="{Y_(3)}" text-anchor="end" font-size="12" fill="currentColor" opacity=".7">避開</text>'
    s += f'<text x="{X_(50)}" y="{h - 10}" text-anchor="middle" font-size="13" fill="currentColor">價格基期（低 → 高）</text><text transform="translate(16 {Y_(50)}) rotate(-90)" text-anchor="middle" font-size="13" fill="currentColor">發展性（低 → 高）</text>'
    placed = []
    lab = set(p['id'] for p, _ in sorted(pts, key=lambda x: -x[1]['pri'])[:label_n])
    if highlight: lab = {highlight}
    if focus: lab = set(focus)
    for p, t in sorted(pts, key=lambda x: x[0]['id'] == highlight or bool(focus and x[0]['id'] in focus)):
        jx = (ord(p['id'][0]) % 7 - 3) * .6; jy = (ord(p['id'][1]) % 7 - 3) * .6
        cx, cy = X_(t['base'] + jx), Y_(t['dev'] + jy)
        hl = p['id'] == highlight or bool(focus and p['id'] in focus)
        r = 9 if hl else 6
        op = '1' if (not (highlight or focus) or hl) else '.3'
        s += f'<a href="/project/{p["id"]}/"><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="{SC[stage_of(p["step"])]}" opacity="{op}" stroke="#fff" stroke-width="{2 if hl else 1.2}"><title>{e(p["name"])}</title></circle></a>'
        if p['id'] in lab:
            nm = re.sub(r'（.*?）', '', p['name'])[:10]
            anchor = 'end' if cx > w - 140 else 'start'
            dx = -12 if anchor == 'end' else 12
            tw = len(nm) * 13.5
            x0 = cx + dx - (tw if anchor == 'end' else 0)
            ty = cy + 4
            for off in (0, -16, 16, -32, 32, -48, 48, -64, 64):
                ty = cy + 4 + off
                if all(not (x0 < bx + bw and bx < x0 + tw and abs(ty - by) < 16) for bx, by, bw in placed): break
            placed.append((x0, ty, tw))
            if abs(ty - cy - 4) > 1: s += f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{cx + dx * .6:.1f}" y2="{ty - 4:.1f}" stroke="currentColor" stroke-opacity=".4"/>'
            s += f'<text x="{cx + dx:.1f}" y="{ty:.1f}" text-anchor="{anchor}" font-size="13" font-weight="{700 if hl else 400}" fill="currentColor" stroke="var(--bg,#fff)" stroke-width="3" paint-order="stroke">{e(nm)}</text>'
    return figure(s + '</svg>', caption)


LEAF = ('<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css">\n'
        '<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js" defer></script>\n'
        '<script src="/assets/pmap.js?v=' + __import__('hashlib').md5(open(D('src/pmap.js'), 'rb').read()).hexdigest()[:8] + '" defer></script>\n')

# ---------- 開始輸出 ----------
if os.path.exists(OUT): shutil.rmtree(OUT)
os.makedirs(D('dist/assets'))
open(D('dist/assets/site.css'), 'w', encoding='utf-8').write(BASE_CSS + EXTRA_CSS)
shutil.copy(D('src/pmap.js'), D('dist/assets/pmap.js'))
if os.path.isdir(D('src/ranges')): shutil.copytree(D('src/ranges'), D('dist/assets/ranges'))
open(D('dist/assets/favicon.svg'), 'w', encoding='utf-8').write(FAVICON)
os.makedirs(D('dist/data'))
for f in ('news.json', 'listings.json', 'projects.json') + (('amenities.json',) if AMEN else ()):
    shutil.copy(D('data', f), D('dist/data', f))

counts = {k: sum(1 for p in P if stage_of(p['step']) == k) for k in STAGE}
ranked_news = sorted(((p, it) for p in P for it in news_of(p['id'])), key=lambda t: dkey(t[1].get('date')), reverse=True)

# ===== 首頁 =====
GUIDES_HOME = [('/guide/expropriation/', '區段徵收七步驟與三種開發方式', '一塊地最後變成什麼？用 100 格方塊看懂領回比例。'),
               ('/guide/risk/', '開發潛力怎麼評估？', '7 個要點、進場時機，45 案可行性與風險分數一次看。'),
               ('/guide/tax/', '農地稅負一張圖', '持有、徵收、抵價地、建地四階段的稅負與 5 年列管。'),
               ('/guide/family-office/', '家族傳承怎麼配置農地', '給代書、會計師與家辦的三層配置與傳承順序。'),
               ('/guide/prices/', '各開發區農地行情', '實價登錄 1、3、5 年漲跌，哪裡漲多、哪裡仍在低基期。')]
rows = ''
for p in sorted(P, key=lambda p: dkey((news_of(p['id']) or [{}])[0].get('date')), reverse=True):
    n = news_of(p['id'])
    lat = (f'<span class="small muted">{e(n[0].get("date"))}・{e(n[0].get("source"))}</span>{"<span class=newtag>新</span>" if is_recent(n[0]) else ""}<br>{e(n[0]["title"])}') if n else '<span class="small muted">尚無報導</span>'
    rows += (f'<tr data-r="{region_of(p["county"])}" data-s="{stage_of(p["step"])}"><td><a href="/project/{p["id"]}/"><b>{e(p["name"])}</b></a><br>'
             f'<span class="small muted">{region_of(p["county"])}・{e(p["county"])}{e(p["town"])}・{e(p["type"])}</span></td>'
             f'<td>{tag(p)}<br><span class="small muted">{STEPS[p["step"]]}</span></td><td>{lat}</td></tr>')
feed = ''.join(f'<div class="news"><span class="small muted">{e(it.get("date"))}・{e(it.get("source"))}・{e(p["county"])}</span>{"<span class=newtag>新</span>" if is_recent(it) else ""}<br><a href="/project/{p["id"]}/">{e(it["title"])}</a></div>' for p, it in ranked_news[:8])
top = sorted(P, key=lambda p: pot(p)['pri'], reverse=True)[:6]
home = f"""
<section class="band"><div class="wrap hero">
<div>
<p class="small" style="font-weight:700;color:var(--field);margin:0 0 8px">給經營區段徵收前、中、後期的土地開發與仲介從業人員</p>
<h1>全台區段徵收開發動態與從業人員協作平台</h1>
<p class="lead">{BRAND}整理全台 {len(P)} 個規劃中、辦理中與已完成的區段徵收、特定區、新訂擴大都市計畫與產業園區，附政府出處、實價登錄行情與可行性風險評分，每月更新。各縣市夥伴在這裡刊登物件、登錄客需、互相配對，累積積分換取曝光。</p>
<div class="chips" style="margin-top:20px"><a class="btn pri" href="/projects/">看全部開發案 →</a><a class="btn" href="#dash">看最新動態 ↓</a><a class="btn acc" href="/partners/">加入夥伴計畫</a><a class="btn" href="/listings/">物件與客需</a></div>
<div class="stats"><div><b>{counts['pre']}</b><span>開發前案件</span></div><div><b>{counts['mid']}</b><span>開發中案件</span></div><div><b>{counts['post']}</b><span>開發後案件</span></div><div><b>{len(COUNTIES)}</b><span>涵蓋縣市</span></div></div>
</div>
<div class="mapbox">{map_svg(P)}{legend()}</div>
</div></section>
<section class="band" id="dash"><div class="wrap">
<h2>市場動態儀表板</h2>
<p class="muted">依北、中、南、東區與開發階段篩選，最新報導排在最前面。新聞更新於 <b>{e(NEWS_AT)}</b>，每月 1 日自動更新。</p>
<div class="chips" id="fR" style="margin:12px 0"><button class="chip on" data-v="">全台</button>{''.join(f'<button class="chip" data-v="{r}">{r}</button>' for r in REG)}</div>
<div class="chips" id="fS" style="margin-bottom:12px"><button class="chip on" data-v="">全部階段</button>{''.join(f'<button class="chip" data-v="{k}">{v}</button>' for k, v in STAGE.items())}</div>
<div class="cols">
<div class="scroll" style="max-height:640px;overflow:auto;border:1px solid var(--line);border-radius:14px;padding:0 10px"><table class="stack" id="dT"><thead><tr><th>開發案</th><th>階段</th><th>最新消息</th></tr></thead><tbody>{rows}</tbody></table></div>
<div class="card"><h3>最新消息</h3>{feed}</div>
</div>
</div></section>
<section class="band"><div class="wrap">
<h2>三分鐘看懂農地開發</h2>
<p class="muted">相信土地把最常被問的觀念畫成圖解，先看懂再看案子。</p>
<div class="pgrid" style="margin:14px 0 30px">{''.join(f'<a class="pcard gcard" href="{h}"><span class="gi">{IG.icon_svg(GUIDE_IC[h], 26, '#fff')}</span><h3>{e(t)}</h3><p class="small muted" style="margin:0">{e(d)}</p></a>' for h, t, d in GUIDES_HOME)}</div>
<h2>全台開發案分布</h2>
<div class="charts2">{chart_stacked_regions(f'圖：全台各區區段徵收與農地開發案階段分布（{NEWS_AT}）。中部案件最多，開發前階段的案子占多數。')}
{chart_hbar([(c, sum(1 for p in P if p['county'] == c), SC['mid'] if c == '彰化縣' else '#1d4a33', f'/county/{CSLUG[c]}/') for c in sorted(COUNTIES, key=lambda c: -sum(1 for p in P if p['county'] == c))], '各縣市農地開發案數量', '；'.join(f"{c} {sum(1 for p in P if p['county'] == c)} 案" for c in COUNTIES), '圖：各縣市收錄的區段徵收與特定區開發案數量，點縣市名稱可看該縣市進度。', ' 案', lab=80)}</div>
</div></section>
<section class="band" style="background:var(--soft)"><div class="wrap">
<h2>低基期、高發展性：優先長期佈局</h2>
<p class="muted">依發展動能與價格基期評分，左上象限的開發案最值得長期觀察。<a href="/guide/risk/">看評估方法 →</a></p>
<div class="cols" style="margin-top:14px"><div class="pgrid">{''.join(pcard(p) for p in top)}</div>
{chart_scatter(P, '全台開發案價格基期與發展性矩陣', '圖：全台開發案的價格基期與發展性矩陣，左上角綠色區塊為低基期、高發展性的優先佈局區。')}</div>
<h2 style="margin-top:36px">相信土地專欄：最新評估</h2>
<p class="muted">整理政府公告與新聞，寫給投資者與從業人員的開發評估。<a href="/column/">看全部 {len(COL)} 篇 →</a></p>
<div class="pgrid" style="margin-top:12px">{''.join(f'<a class="pcard colcard" href="/column/{q["id"]}/">{tag(q)}<h3>{e(COL[q["id"]]["t"])}</h3><p class="k">{e(q["county"])}{e(q["town"])}</p></a>' for q in sorted([q for q in P if q['id'] in COL], key=lambda q: (q['county'] != '彰化縣', -pot(q)['pri']))[:6])}</div>
</div></section>
<script>{{const st={{r:'',s:''}};const f=()=>document.querySelectorAll('#dT tbody tr').forEach(t=>t.hidden=!((!st.r||t.dataset.r===st.r)&&(!st.s||t.dataset.s===st.s)));
for(const [id,k] of [['fR','r'],['fS','s']])document.getElementById(id).addEventListener('click',ev=>{{const b=ev.target.closest('[data-v]');if(!b)return;st[k]=b.dataset.v;b.parentNode.querySelectorAll('.chip').forEach(c=>c.classList.toggle('on',c===b));f()}})}}</script>
"""
write('/', page('/', f'全台區段徵收開發動態與從業人員協作平台：進度、行情、物件與客需配對｜{BRAND}',
                f'給各縣市經營區段徵收與土地開發的經紀人、營業員與開發業者：全台 {len(P)} 個開發案進度、政府出處、實價登錄行情，以及夥伴物件、客需配對與積分機制。',
                home, [ORG, {'@context': 'https://schema.org', '@type': 'WebSite', 'name': BRAND, 'url': SITE + '/'}], og=og('home', '全台農地開發動態儀表板', f'{len(P)} 個區段徵收・特定區進度，每月更新')), prio='1.0')

# ===== 開發案總覽 =====
blocks = ''
for r, cs in REG.items():
    ps = [p for p in P if p['county'] in cs]
    if not ps: continue
    blocks += f'<h2 style="margin-top:32px">{r}（{len(ps)} 案）</h2>'
    for c in cs:
        cp = [p for p in ps if p['county'] == c]
        if cp:
            blocks += f'<h3 style="margin-top:18px"><a href="/county/{CSLUG[c]}/">{e(c)}</a></h3><div class="pgrid">{"".join(pcard(p) for p in cp)}</div>'
cb, cld = crumbs([('首頁', '/'), ('開發案總覽', None)])
write('/projects/', page('/projects/', f'全台區段徵收與農地開發案總覽（{len(P)} 案）｜{BRAND}',
                         '依北、中、南、東區與縣市整理全台區段徵收、特定區、新訂擴大都市計畫與產業園區開發案，附開發階段與最新報導。',
                         f'<section class="band"><div class="wrap">' + hero(cb, '開發案總覽・每月更新', '全台農地開發案總覽', f'共 {len(P)} 案，依北、中、南、東區與縣市排列。點選開發案可看七步驟進度圖、政府出處、地圖與最新報導。', [(len(P), '開發案'), (counts['pre'], '開發前'), (counts['mid'], '開發中'), (counts['post'], '開發後')])
                         + IG.ig_steps(STEPS, title='每個開發案都用這七步驟標示進度') +
                         f'<div class="charts2">{chart_progress(sorted(P, key=lambda p: -p["step"])[:16], "開發進度最快的 16 個開發案", "圖：進度最快的開發案，從都市計畫到發展成熟共七個步驟。")}</div>'
                         f'<div class="cols" style="margin-top:12px"><div>{blocks}</div><div class="mapbox" style="position:sticky;top:90px">{map_svg(P)}{legend()}</div></div></div></section>',
                         [cld, {'@context': 'https://schema.org', '@type': 'Dataset', 'name': '全台區段徵收與農地開發案資料集',
                                'description': f'整理全台 {len(P)} 個區段徵收、特定區、新訂擴大都市計畫與產業園區開發案的位置、規模、開發階段、重點事實與資料來源，每月更新。',
                                'url': SITE + '/projects/', 'keywords': ['區段徵收', '農地', '特定區', '都市計畫', '土地開發'], 'inLanguage': 'zh-TW',
                                'creator': {'@type': 'Organization', 'name': BRAND, 'url': SITE + '/'}, 'dateModified': NEWS_AT or TODAY,
                                'spatialCoverage': {'@type': 'Place', 'name': '台灣'},
                                'distribution': [{'@type': 'DataDownload', 'encodingFormat': 'application/json', 'contentUrl': SITE + '/data/projects.json'}]},
                          {'@context': 'https://schema.org', '@type': 'ItemList', 'name': '全台農地開發案', 'numberOfItems': len(P),
                           'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'url': f'{SITE}/project/{p["id"]}/', 'name': p['name']} for i, p in enumerate(P)]}],
                         active='/projects/', og=og('projects', '全台農地開發案總覽', f'{len(P)} 案・區段徵收・特定區・產業園區')), prio='0.9')

# ===== 縣市頁 =====
for c in COUNTIES:
    cp = [p for p in P if p['county'] == c]
    xs = [X(p['lng']) for p in cp]; ys = [Y(p['lat']) for p in cp]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    w = max(40, max(xs) - min(xs) + 30)
    view = (cx - w / 2, cy - w * .6, w, w * 1.2)
    cnt = {k: sum(1 for p in cp if stage_of(p['step']) == k) for k in STAGE}
    lat_news = sorted(((p, it) for p in cp for it in news_of(p['id'])), key=lambda t: dkey(t[1].get('date')), reverse=True)[:6]
    cn_html = ''.join(f'<div class="news"><span class="small muted">{e(it.get("date"))}・{e(it.get("source"))}</span><br><a href="/project/{p["id"]}/">{e(it["title"])}</a></div>' for p, it in lat_news) or '<p class="note">尚無報導。</p>'
    cb, cld = crumbs([('首頁', '/'), ('開發案總覽', '/projects/'), (c, None)])
    names = '、'.join(p['name'] for p in cp[:4])
    body = (f'<section class="band"><div class="wrap">' + hero(cb, f'{e(region_of(c))}・縣市開發案', f'{c}農地開發案：區段徵收與特定區進度', f'{c}目前收錄 {len(cp)} 個開發案，包括{names}{"等" if len(cp) > 4 else ""}。以下依開發階段整理進度、圖表與最新報導。', [(len(cp), '開發案'), (cnt['pre'], '開發前'), (cnt['mid'], '開發中'), (cnt['post'], '開發後')]) +
            f'<div class="cols"><div><div class="pgrid">{"".join(pcard(p) for p in cp)}</div>'
            f'<h2 style="margin-top:28px">{e(c)}最新開發消息</h2>{cn_html}</div>'
            f'<div class="mapbox">{map_svg(cp, view)}{legend()}</div></div>'
            f'<h2 style="margin-top:32px">{e(c)}開發案進度與潛力圖表</h2><div class="charts2">'
            + chart_progress(sorted(cp, key=lambda p: -p['step']), f'{c}開發案進度圖', f'圖：{c}{len(cp)}個開發案的七步驟進度，顏色代表開發前、開發中與開發後。')
            + chart_scatter(P, f'{c}開發案價格基期與發展性', f'圖：{c}開發案（深色、標名稱）在全台價格基期與發展性矩陣中的位置。', focus=[p['id'] for p in cp])
            + '</div>'
            + cta(f'您在{c}經營土地開發或仲介？', '登錄成為在地夥伴：刊登物件、登錄客需、與其他縣市同業配對，累積積分換取曝光。', '/partners/#join', '加入夥伴計畫')
            + related([(f'/column/{p["id"]}/', COL[p['id']]['t'], p['name']) for p in cp if p['id'] in COL][:3] + [('/guide/risk/', '開發潛力評估指南', '7 要點・進場時機・可行性風險評分')], f'{c}相關專欄與指南')
            + '</div></section>')
    write(f'/county/{CSLUG[c]}/', page(f'/county/{CSLUG[c]}/', f'{c}區段徵收與農地開發案進度（{len(cp)} 案）｜{BRAND}',
                                      f'{c}{len(cp)}個區段徵收、特定區與產業園區開發案的最新進度、階段與報導：{names}。附七步驟進度圖、基期與發展性圖表。', body, [cld], active='/projects/', og=og('county-' + CSLUG[c], f'{c}農地開發案', f'{len(cp)} 案・開發前 {cnt["pre"]}・開發中 {cnt["mid"]}・開發後 {cnt["post"]}')), prio='0.8')

# ===== 開發案頁 =====
NEARJS = '<script>(()=>{const EP=' + json.dumps(CFG.get('form_endpoint', '')) + r''';const B=document.getElementById('pnear');if(!B||!EP)return;const id=B.dataset.p,c=B.dataset.c;
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
fetch(EP+'?action=listings').then(r=>r.json()).then(d=>{const xs=(d.items||[]).filter(l=>l.project===id).slice(0,4);B.querySelector('.pn-l').innerHTML=xs.map(l=>`<p style="margin:6px 0"><a href="/listings/#${esc(l.id)}">${esc(l.title)}</a><br><span class="small muted">${esc(l.town)}・${l.area?esc(l.area)+' 坪・':''}${esc(l.company||l.role)}</span></p>`).join('')||'<p class="muted small">目前沒有夥伴刊登本案周邊物件。</p>'}).catch(()=>{});
fetch(EP+'?action=partners').then(r=>r.json()).then(d=>{const xs=(d.items||[]).filter(w=>String(w.counties||'').includes(c)).sort((a,b)=>(String(b.projects||'').includes(id)-String(a.projects||'').includes(id))||b.total-a.total).slice(0,3);B.querySelector('.pn-p').innerHTML=xs.map(w=>`<p style="margin:6px 0"><a href="/partners/#${esc(w.pid)}"><b>${esc(w.name)}</b></a> <span class="tag" style="background:var(--field)">${esc(w.level)}</span><br><span class="small muted">${esc(w.company)}・${esc(w.stages)}</span></p>`).join('')||'<p class="muted small">還沒有本縣市的已核對夥伴。</p>'}).catch(()=>{})})()</script>'''

for p in P:
    s = stage_of(p['step'])
    pt = pot(p)
    n = news_of(p['id'])
    pr, pr_ok = plan_radius(p)
    am = AMEN.get(p['id']) or {}
    amen_pts = [[x['c'], x['n'], x['lat'], x['lng'], x['d']] for x in am.get('items', [])]
    if am.get('items'):
        amen_html = f'<p class="small muted" style="margin:0 0 8px">計畫中心周邊 {am["radius"] / 1000:.1f} 公里內的生活機能（OpenStreetMap，{e(am.get("updated", ""))} 更新）</p>'
        for cname, ccol in ACAT:
            xs = [x for x in am['items'] if x['c'] == cname]
            top3 = '、'.join(f'{e(x["n"])} {x["d"] / 1000:.1f} 公里' for x in xs[:3]) or '範圍內未標示'
            amen_html += f'<div class="fn"><span class="dot" style="background:{ccol}"></span><b>{cname}</b> <span class="muted small">{len(xs)}{"+" if len(xs) >= 25 else ""} 處</span><br><span class="small">{top3}</span></div>'
    else:
        amen_html = '<p class="note">周邊機能清單逐步建置中；上方地圖預設為臺灣通用電子地圖，已標示學校、車站、醫院與公所等設施。</p>'
    gl = GOV.get(p['id'], [])
    gov_items = ''.join(f'<li><span style="font-size:11px;padding:1px 6px;border-radius:6px;background:var(--soft);border:1px solid var(--line);white-space:nowrap">{GOVK.get(g["k"], "")}</span> <a href="{e(safe_url(g["u"]))}" target="_blank" rel="noopener">{e(g["t"])}</a> <span class="small muted">— {e(g["o"])}</span></li>' for g in gl)
    gov_html = f'<ul class="facts small">{gov_items}</ul>' if gl else '<p class="note">政府出處整理中。</p>'
    if gl and all(g['k'] == 'agency' for g in gl):
        gov_html += '<p class="note">本案尚未找到可直接引用的計畫書圖網址，先列主管機關網站；計畫書圖公開後會補上。</p>'
    near = sorted(((l, hav(p['lat'], p['lng'], float(l['lat']), float(l['lng']))) for l in LIST if l.get('lat') and l.get('lng')), key=lambda t: t[1])
    near = [t for t in near if t[1] <= 5][:6]
    same = [q for q in P if q['county'] == p['county'] and q['id'] != p['id']]
    track = ''.join(f'<div class="{"done" if i < p["step"] else "now" if i == p["step"] else ""}">{t}</div>' for i, t in enumerate(STEPS))
    note = '' if p['type'] == '區段徵收' else f'<p class="note">本案屬「{e(p["type"])}」，非典型區段徵收，進度軌道為近似對照；地主能否領回抵價地依實際開發方式而定。</p>'
    quad = '優先長期佈局（發展性高、基期低）' if pt['top'] else '動能強、價格已部分反映' if pt['dev'] >= 60 else '價格低但動能較弱' if pt['base'] <= 50 else '觀察'
    near_html = ''.join(f'<p style="margin:6px 0"><a href="/tools/#item-{e(l.get("id"))}">{e(l.get("county"))}{e(l.get("town"))} {e(l.get("area"))} 坪・{e(l.get("price"))} 萬/坪</a> <span class="small muted">距 {d:.1f} km</span></p>' for l, d in near) or '<p class="muted small">目前沒有上架物件。有意出售周邊農地的地主，歡迎委託刊登。</p>'
    intro = f'{p["name"]}位於{p["county"]}{p["town"]}，屬{p["type"]}，規模{p["area"] if p["area"] != "—" else "依計畫書公告"}，目前進度為「{STEPS[p["step"]]}」（{STAGE[s]}）。'
    cb, cld = crumbs([('首頁', '/'), (p['county'], f'/county/{CSLUG[p["county"]]}/'), (p['name'], None)])
    col_link = f'<div class="tldr"><b>相信土地專欄</b>：<a href="/column/{p["id"]}/">{e(COL[p["id"]]["t"])}</a><br><span class="small muted">政府公告怎麼說、新聞透露什麼、我們怎麼看，一篇讀完。</span></div>' if p['id'] in COL else ''
    body = f"""<section class="band"><div class="wrap">
{hero(cb, f'{tag(p)} {e(p["type"])}・{e(p["county"])}{e(p["town"])}', p['name'], intro, [(STAGE[s], '開發階段'), (f'{p["step"] + 1}/7', '目前步驟'), (e(p['type']), '開發方式'), (pt['pri'], '佈局優先分數')])}
{IG.ig_steps(STEPS, p['step'], title=f"{p['name']}開發進度", name=p['name'])}{note}
{range_fig(p)}
<div class="cols"><div>
{col_link}
<h2>重點事實</h2><ul class="facts">{''.join(f'<li>{e(f)}</li>' for f in p['facts'])}</ul>
{f'<div class="risk"><b>風險提示：</b>{e(p["risk"])}</div>' if p.get('risk') else ''}
{score_card(p)}
{price_block(p)}
<h2>政府出處</h2>{gov_html}
<h2>相關新聞</h2>{news_html(n)}
<p class="note">新聞每月 1 日自動更新；新聞來源：<a href="{e(safe_url(p['src']))}" target="_blank" rel="nofollow noopener noreferrer">{e(p['srcN'])}</a></p>
</div><div>
<div class="card"><h3>相信土地評分</h3>{IG.ig_gauges(p['name'], pt['dev'], pt['base'], pt['pri'])}<p style="margin:10px 0 4px"><b>{quad}</b></p><p class="muted small" style="margin:0">{e(pt['why'])}</p><p class="note">分數為平台初步判斷，請以實價登錄校正。<a href="/guide/risk/">評估方法</a></p></div>
<div class="card" style="margin-top:16px" id="pnear" data-p="{p['id']}" data-c="{e(p['county'])}"><h3>本案夥伴物件</h3><div class="pn-l"><p class="muted small">載入中…</p></div><h3 style="margin-top:14px">{e(p['county'])}在地夥伴</h3><div class="pn-p"><p class="muted small">載入中…</p></div><div class="chips" style="margin-top:10px"><a class="btn acc" href="/submit/?project={p['id']}&county={quote(p['county'])}#self">刊登本案物件</a><a class="btn" href="/partners/#join">成為在地夥伴</a></div></div>
{f'<div class="card" style="margin-top:16px"><h3>{e(p["county"])}其他開發案</h3>' + ''.join(f'<p style="margin:6px 0"><a href="/project/{q["id"]}/">{e(q["name"])}</a> <span class="small muted">{STAGE[stage_of(q["step"])]}</span></p>' for q in same) + '</div>' if same else ''}
</div></div></div></section>
<section class="band" style="background:var(--soft)"><div class="wrap">
<h2>{e(p['name'])}位置與政府土地使用分區圖</h2>
<p class="muted">底圖為內政部國土測繪中心的<b>非都市土地使用分區圖</b>與<b>段籍圖</b>{'，並疊加<b>嘉義市政府都市計畫使用分區圖</b>' if p['county'] == '嘉義市' else ''}：有顏色的是非都市土地，<b>空白區塊是既有都市計畫區</b>。新訂、擴大中的計畫尚未公告，正式範圍請以上方「政府出處」的計畫書圖為準；藍色標記只是位置參考點。</p>
<div class="cols" style="margin-top:14px"><div id="pmap" data-lat="{p['lat']}" data-lng="{p['lng']}" data-cyc="{1 if p['county'] == '嘉義市' else 0}" data-name="{e(p['name'])}" data-amen="{e(json.dumps(amen_pts, ensure_ascii=False, separators=(',', ':')))}" role="region" aria-label="{e(p['name'])}位置與政府土地使用分區圖"></div>
<div class="card"><h3>周邊生活機能</h3><div id="pmapList">{amen_html}</div>
<h3 style="margin-top:16px">自行查詢地號分區</h3><ul class="facts small">
<li><a href="https://luz.tcd.gov.tw/web/" target="_blank" rel="noopener">全國土地使用分區資料查詢系統</a>（內政部國土管理署）</li>
<li><a href="https://maps.nlsc.gov.tw/" target="_blank" rel="noopener">國土測繪圖資服務雲</a>（內政部國土測繪中心）</li>
<li><a href="https://nsp.tcd.gov.tw/tcdgis/" target="_blank" rel="noopener">國土規劃地理資訊圖台</a>：國土功能分區與環境敏感地區</li></ul></div></div>
{related(([(f'/column/{p["id"]}/', COL[p['id']]['t'], '相信土地專欄')] if p['id'] in COL else []) + [('/guide/expropriation/', '區段徵收七步驟與三種開發方式', '圖解領回比例'), ('/guide/risk/', '開發潛力評估指南', '7 要點・進場時機・可行性風險評分')])}
</div></section>{NEARJS}"""
    desc = f'{p["name"]}（{p["county"]}{p["town"]}）最新進度：{STEPS[p["step"]]}。{p["facts"][0]}。附每月相關新聞、風險提示與周邊農地投資觀點。'
    ld = {'@context': 'https://schema.org', '@type': 'WebPage', 'name': p['name'], 'description': desc, 'url': f'{SITE}/project/{p["id"]}/',
          'dateModified': (NEWS.get(p['id'], {}).get('updatedAt') or NEWS_AT or TODAY),
          'about': {'@type': 'Place', 'name': p['name'], 'address': {'@type': 'PostalAddress', 'addressRegion': p['county'], 'addressLocality': p['town'], 'addressCountry': 'TW'},
                    'geo': {'@type': 'GeoCoordinates', 'latitude': p['lat'], 'longitude': p['lng']}}}
    write(f'/project/{p["id"]}/', page(f'/project/{p["id"]}/', f'{p["name"]}進度與最新消息｜{p["county"]}{p["town"]}｜{BRAND}', desc[:150], body, [cld, ld],
                                      active='/projects/', og_type='article', head_extra=LEAF, og=og('p-' + p['id'], p['name'], f"{p['county']}{p['town']}・{p['type']}・{STEPS[p['step']]}", SC[s])), lastmod=(NEWS.get(p['id'], {}).get('updatedAt') or NEWS_AT), prio='0.8')


# ===== 相信土地專欄 =====
def column_page(p, c):
    pt = pot(p)
    s_ = stage_of(p['step'])
    path = f'/column/{p["id"]}/'
    upd = NEWS.get(p['id'], {}).get('updatedAt') or NEWS_AT or TODAY
    gl = GOV.get(p['id'], [])
    n = news_of(p['id'])
    tbl = (f'<div class="scroll"><table><tbody>'
           f'<tr><th scope="row">計畫名稱</th><td><a href="/project/{p["id"]}/">{e(p["name"])}</a></td></tr>'
           f'<tr><th scope="row">位置</th><td>{e(p["county"])}{e(p["town"])}</td></tr>'
           f'<tr><th scope="row">開發方式</th><td>{e(p["type"])}</td></tr>'
           f'<tr><th scope="row">規模</th><td>{e(p["area"] if p["area"] != "—" else "依計畫書公告")}</td></tr>'
           f'<tr><th scope="row">目前進度</th><td>{e(STEPS[p["step"]])}（{STAGE[s_]}）</td></tr>'
           f'<tr><th scope="row">相信土地評分</th><td>發展性 {pt["dev"]}・價格基期 {pt["base"]}・佈局優先 {pt["pri"]}（滿分 100，<a href="/guide/risk/">評分方法</a>）</td></tr>'
           f'</tbody></table></div>')
    secs = ''.join(f'<h2>{e(h)}</h2><p>{e(t)}</p>' for h, t in c['s'])
    pro = ''.join(f'<li>{e(x)}</li>' for x in c['pro'])
    faq = ''.join(f'<div class="qa"><h3>{e(q)}</h3><p>{e(a)}</p></div>' for q, a in c['faq'])
    gov = ''.join(f'<li><a href="{e(safe_url(g["u"]))}" target="_blank" rel="noopener">{e(g["t"])}</a> <span class="small muted">— {e(g["o"])}</span></li>' for g in gl)
    nws = ''.join(f'<li>{e(it.get("date", ""))}・{e(it.get("source", ""))}：<a href="{e(safe_url(it.get("url", "")))}" target="_blank" rel="nofollow noopener noreferrer">{e(it.get("title", ""))}</a></li>' for it in n[:6])
    same = [q for q in P if q['county'] == p['county'] and q['id'] != p['id'] and q['id'] in COL]
    cb, cld = crumbs([('首頁', '/'), ('相信土地專欄', '/column/'), (p['county'], f'/county/{CSLUG[p["county"]]}/'), (p['name'], None)])
    xs, ys = X(p['lng']), Y(p['lat'])
    loc = (f'<figure class="ig locator"><div class="ig-h"><span class="ig-b">相信土地圖解</span><b>{e(p["name"])}在哪裡</b></div><div class="mapbox">{map_svg(P, (xs - 30, ys - 30, 60, 60), highlight=p["id"])}</div>'
           f'<figcaption>{e(p["county"])}{e(p["town"])}，目前在七步驟中的第 {p["step"] + 1} 步「{e(STEPS[p["step"]])}」。<a href="/project/{p["id"]}/">看完整進度圖與政府分區地圖 →</a></figcaption></figure>')
    body = f"""<section class="band"><div class="wrap article">
{hero(cb, f'{tag(p)} 相信土地專欄・{e(p["county"])}{e(p["town"])}・資料更新 {e(upd)}', c['t'], c['d'])}
<div class="tldr"><b>重點摘要</b><ul>{''.join(f'<li>{e(x)}</li>' for x in c['k'])}</ul></div>
<div class="cols colhead"><div>{tbl}{score_card(p, False)}{price_block(p, False)}</div>{loc}</div>
{range_fig(p, compact=True)}
{secs}
<h2>給從業人員的評估清單</h2><ol>{pro}</ol>
{f'<div class="risk"><b>風險提示：</b>{e(p["risk"])}</div>' if p.get('risk') else ''}
<h2>常見問題</h2>{faq}
<h2>資料來源</h2>
<h3 style="font-size:17px">政府出處</h3><ul class="small">{gov or '<li>整理中</li>'}</ul>
{f'<h3 style="font-size:17px">新聞報導</h3><ul class="small">{nws}</ul>' if nws else ''}
{cta(f'您經營{p["name"]}周邊的土地？', '刊登物件或登錄客需，讓其他縣市的同業找到您。', f'/submit/?project={p["id"]}&county={quote(p["county"])}#self', '刊登物件')}
{related([(f'/column/{q["id"]}/', COL[q['id']]['t'], q['name']) for q in same[:3]] + [(f'/project/{p["id"]}/', f'{p["name"]}進度與地圖', '七步驟進度圖・政府分區地圖・最新新聞')], f'{p["county"]}其他專欄')}
<p class="byline">本文由{e(BRAND)}依政府公開資料與新聞報導整理撰寫，內容以撰寫時點為準，非投資建議；範圍、分區與時程請以主管機關公告為準。{broker_line()}</p>
</div></section>"""
    cites = [g['u'] for g in gl] + [it.get('url') for it in n[:6] if it.get('url')]
    ld = {'@context': 'https://schema.org', '@type': 'Article', 'headline': c['t'], 'description': c['d'], 'inLanguage': 'zh-TW',
          'datePublished': COL_PUB, 'dateModified': max(upd, COL_PUB), 'author': {'@type': 'Organization', 'name': BRAND, 'url': SITE + '/'},
          'publisher': {'@type': 'Organization', 'name': BRAND, 'logo': {'@type': 'ImageObject', 'url': SITE + '/assets/favicon.svg'}},
          'mainEntityOfPage': SITE + path, 'image': f'{SITE}/assets/og/c-{p["id"]}.png', 'articleSection': '相信土地專欄',
          'keywords': ', '.join([p['name'], p['county'] + p['town'], p['type'], '區段徵收', '農地投資', '開發評估']),
          'about': {'@type': 'Place', 'name': p['name'], 'geo': {'@type': 'GeoCoordinates', 'latitude': p['lat'], 'longitude': p['lng']},
                    'address': {'@type': 'PostalAddress', 'addressRegion': p['county'], 'addressLocality': p['town'], 'addressCountry': 'TW'}},
          'citation': cites, 'abstract': ' '.join(c['k'])}
    fq = {'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in c['faq']]}
    write(path, page(path, f'{c["t"]}｜{BRAND}專欄', c['d'][:150], body, [cld, ld, fq], active='/column/', og_type='article', og=og('c-' + p['id'], c['t'], f"相信土地專欄・{p['county']}{p['town']}", SC[s_])), lastmod=max(upd, COL_PUB), prio='0.8')


for p in P:
    if p['id'] in COL: column_page(p, COL[p['id']])

blocks = ''
for r, cs in REG.items():
    ps = [p for p in P if p['county'] in cs and p['id'] in COL]
    if not ps: continue
    blocks += f'<h2>{r}</h2><div class="pgrid" style="margin-top:12px">' + ''.join(
        f'<a class="pcard colcard" href="/column/{p["id"]}/">{tag(p)}<h3>{e(COL[p["id"]]["t"])}</h3><p class="k">{e(p["county"])}{e(p["town"])}・{e(STEPS[p["step"]])}</p></a>' for p in ps) + '</div>'
cb, cld = crumbs([('首頁', '/'), ('相信土地專欄', None)])
cdesc = f'相信土地專欄：依各縣市政府公告與新聞，逐案評估全台 {len(COL)} 個區段徵收、特定區與產業園區的進度、價格與風險，給農地投資者與不動產從業人員參考。'
write('/column/', page('/column/', f'相信土地專欄：全台區段徵收與農地開發評估｜{BRAND}', cdesc,
      f'<section class="band"><div class="wrap">' + hero(cb, '專欄・逐案評估', '相信土地專欄', cdesc, [(len(COL), '篇評估'), (len(REG), '個區域'), (COL_PUB, '最近撰寫')]) +
      f'<div class="tldr"><b>怎麼讀這些文章</b><ul><li>每篇都先列「重點摘要」，再分「官方怎麼說」「新聞透露什麼」「相信土地怎麼看」。</li><li>文末附政府出處與新聞連結，可以自行查證。</li><li>「給從業人員的評估清單」整理帶看與簽約前要確認的事項。</li></ul></div>{blocks}</div></section>',
      [cld, {'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': '相信土地專欄', 'description': cdesc, 'url': SITE + '/column/',
             'hasPart': [{'@type': 'Article', 'headline': COL[p['id']]['t'], 'url': f'{SITE}/column/{p["id"]}/'} for p in P if p['id'] in COL]}],
      active='/column/', og=og('column', '相信土地專欄', f'{len(COL)} 篇區段徵收與農地開發評估')), prio='0.9')

# ===== 投資指南 =====
GUIDES = [('/guide/expropriation/', '區段徵收、市地重劃、農地重劃差在哪？', '一次看懂三種土地開發方式的法源、領回比例、增值空間與風險，以及區段徵收的七個步驟。'),
          ('/guide/risk/', '農地開發潛力評估：7 個要點、進場時機與 45 案可行性風險評分', '怎麼判斷農地開發潛力？該在哪個階段投入？用公開的 10 項計分規則，替全台開發案評估可行性與風險。'),
          ('/guide/tax/', '農地稅負一張圖：土增稅、遺產贈與稅與 5 年列管', '持有、被徵收、領回抵價地、變更為建地四個階段的稅負，以及遺贈稅級距與 5 年列管圖解。'),
          ('/guide/family-office/', '家族辦公室與資產傳承：高資產客戶的農地長期佈局', '寫給代書、會計師、財務顧問與家族辦公室：農地在傳承配置中的角色、持有結構、稅負時間軸、贈與與繼承順序，以及 2026 年特留分修法後的遺囑安排。'),
          ('/guide/prices/', '各開發區農地行情：實價登錄 1 年、3 年、5 年價格變化', f'依內政部實價登錄開放資料，整理全台 45 個開發案所在鄉鎮的農地成交單價中位數、價格帶與 1、3、5 年漲跌，提供進場時機參考。')]
cb, cld = crumbs([('首頁', '/'), ('投資指南', None)])
write('/guide/', page('/guide/', f'農地投資指南：區段徵收、風險、稅負與傳承圖解｜{BRAND}', '用相信土地圖解看懂區段徵收七步驟、三種開發方式、外溢圈、農地稅負時間軸、5 年列管與家族傳承配置。',
                      f'<section class="band"><div class="wrap">' + hero(cb, '投資指南・圖解', '農地投資指南', '五篇圖解，從開發方式、風險、行情、稅負到家族傳承，先看懂觀念再看案子。') + '<div class="pgrid" style="margin-top:16px">' +
                      ''.join(f'<a class="pcard gcard" href="{h}"><span class="gi">{IG.icon_svg(GUIDE_IC[h], 26, "#fff")}</span><h3>{e(t)}</h3><p class="muted small" style="margin:0">{e(d)}</p></a>' for h, t, d in GUIDES) + '</div></div></section>',
                      [cld], active='/guide/', og=og('guide', '農地投資指南', '區段徵收・風險・稅負・傳承圖解')), prio='0.7')


def article(path, title, desc, inner, extra_ld=None, tldr=None):
    cb, cld = crumbs([('首頁', '/'), ('投資指南', '/guide/'), (title, None)])
    slug = 'g-' + path.strip('/').split('/')[-1]
    ld = {'@context': 'https://schema.org', '@type': 'Article', 'headline': title, 'description': desc, 'inLanguage': 'zh-TW', 'image': f'{SITE}/assets/og/{slug}.png',
          'datePublished': '2026-11-20', 'dateModified': NEWS_AT or TODAY, 'author': {'@type': 'Organization', 'name': BRAND, 'url': SITE + '/'}, 'publisher': {'@type': 'Organization', 'name': BRAND}, 'mainEntityOfPage': SITE + path}
    tl = f'<div class="tldr"><b>重點摘要</b><ul>{"".join(f"<li>{x}</li>" for x in tldr)}</ul></div>' if tldr else ''
    rel = related([(h, t, d) for h, t, d in GUIDES if h != path], '其他圖解指南')
    write(path, page(path, f'{title}｜{BRAND}', desc[:155], f'<section class="band"><div class="wrap article">' + hero(cb, '投資指南・相信土地圖解', title, desc) + tl + inner
                     + cta('想評估手上的農地？', '告訴我們地段地號，相信土地協助查分區、範圍與行情。', '/submit/') + rel + '</div></section>',
                     [cld, ld] + (extra_ld or []), active='/guide/', og_type='article', og=og(slug, title, '相信土地圖解・投資指南')), prio='0.7')


FAQ = [('區段徵收可以領回多少土地？', '抵價地總面積以徵收總面積 50% 為原則，不得少於 40%；曾經農地重劃者不得少於 45%。實際比例以內政部核定為準。'),
       ('區段徵收和市地重劃最大的差別是什麼？', '區段徵收會先把土地全部徵收，再發還抵價地，並可把農地變更為住宅、商業或產業用地；市地重劃不移轉所有權，只重新分配位置，地主扣除負擔後領回建築用地。'),
       ('不想領回土地可以嗎？', '可以選擇領取現金補償，補償按徵收當期市價計算。'),
       ('區段徵收領回抵價地要繳土地增值稅嗎？', '被區段徵收的土地免徵土地增值稅；領回抵價地後第一次移轉，土地增值稅減徵 40%。')]
article('/guide/expropriation/', '區段徵收、市地重劃、農地重劃差在哪？', GUIDES[0][2], f"""
{IG.ig_land_split()}
<h2>三種開發方式比較表</h2>
<div class="scroll"><table><thead><tr><th></th><th>區段徵收</th><th>市地重劃</th><th>農地重劃</th></tr></thead><tbody>
<tr><td><b>法源</b></td><td>土地徵收條例</td><td>平均地權條例</td><td>農地重劃條例</td></tr>
<tr><td><b>土地所有權</b></td><td>先全部徵收，再發還一部分</td><td>不移轉，重新分配位置</td><td>不移轉，重新分配位置</td></tr>
<tr><td><b>地主拿回什麼</b></td><td>現金補償（按市價）或申請領回抵價地</td><td>扣除負擔後的建築用地</td><td>扣除負擔後的農地</td></tr>
<tr><td><b>領回比例</b></td><td>抵價地以 50% 為原則，不得少於 40%（曾經農地重劃者不少於 45%）</td><td>公共設施及費用負擔原則上不超過 45%</td><td>負擔較低，多為農路、水路用地</td></tr>
<tr><td><b>使用分區變化</b></td><td>農地 → 住宅、商業、產業用地</td><td>多已是都市土地</td><td>仍為農地</td></tr>
<tr><td><b>增值空間</b></td><td>最大（地目變更）</td><td>中等（公設完善）</td><td>小</td></tr>
<tr><td><b>主要風險</b></td><td>期程長、爭議訴訟、配地位置</td><td>期程、負擔比例</td><td>變現性受農地限制</td></tr></tbody></table></div>
<h2>區段徵收的七個步驟</h2>{IG.ig_steps(STEPS, caption='本站每個開發案頁都用這張圖標示目前進度。')}
<p>本站每個開發案頁面都用這七個步驟標示目前進度，例如 <a href="/project/chhsr/">高鐵彰化車站特定區</a> 已進入發展成熟階段，<a href="/project/nanke/">南科特定區開發區塊</a> 正在補償與抵價地申請階段。</p>
<h2>常見問題</h2>{''.join(f'<h3>{e(q)}</h3><p>{e(a)}</p>' for q, a in FAQ)}
<p class="note">比例數字為法規原則，實際以內政部核定與各案公告為準。</p>""", tldr=['區段徵收會把農地變更為建地，地主領回 40–50% 抵價地，增值空間最大、期程最長。', '市地重劃不移轉所有權，扣除負擔後領回建築用地；農地重劃仍是農地。', '每個開發案都用同一張七步驟圖標示進度，越後面價格越已反映。'], extra_ld=
        [{'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in FAQ]}])

RISKS = [('開發確定性', '計畫會不會真的做？'), ('期程與資金', '要等多久、撐不撐得住？'), ('範圍與分配', '地在範圍內還是外？'),
         ('產權與法規', '能不能順利交易、變更？'), ('價格與基期', '利多是不是已經漲完了？'), ('流動性與融資', '想賣時賣不賣得掉？')]
rank = sorted(P, key=lambda p: pot(p)['pri'], reverse=True)
EVAL7 = [('shield', '政策層級與法定依據', '誰主辦、誰核定？行政院核定的國家級建設，撤案機率遠低於地方構想。', '查計畫書審核摘要表的「擬定機關」、行政院或內政部核定函'),
         ('clock', '法定程序進度', '走到七步驟的哪一步？都委會、土徵小組、徵收公告，每過一關確定性就提高一級。', '查內政部都委會、區委會會議紀錄與縣市政府公告'),
         ('people', '地主與社會共識', '產業園區常設「回收率 6 成、同意率 7 成」門檻；自救會、訴訟會讓期程拉長數年。', '查地主意願調查結果、陳情與判決'),
         ('drop', '環境與法規限制', '斷層、洪氾、地層下陷、文化景觀、環評卡關，都可能讓範圍縮減或根本無法變更。', '查環評書件、地質敏感區、淹水潛勢圖'),
         ('city', '產業與人口動能', '有科學園區、高鐵、捷運或大型廠商進駐的案子，需求才撐得住開發後的地價。', '查招商進度、廠商投資意願書、人口趨勢'),
         ('tag', '價格基期', '選址消息出來後的急漲，常把十年後的利多提前用完。', '比較實價登錄：周邊農地成交價與已開發區建地標售價的差距'),
         ('map', '範圍內外與分配方式', '範圍內區段徵收只領回 40–50%；範圍外 1–3 公里保有全部面積。', '用計畫範圍圖套段籍圖，逐筆確認地號位置')]
_A = {p['id']: assess(p) for p in P}
_sorted = sorted(P, key=lambda p: (_A[p['id']]['f'] - _A[p['id']]['r']), reverse=True)
EV_FAQ = [('農地開發潛力怎麼判斷？', '看七件事：政策層級、法定程序進度、地主共識、環境限制、產業動能、價格基期、範圍內外。前四項決定「會不會做成」，後三項決定「現在買還划不划算」。'),
          ('什麼階段投入最好？', '步驟 2–5（公益性審議到工程施作）通常是確定性提升、價格仍有空間的主要窗口；步驟 1 以前屬長線卡位，要能承受撤案；步驟 6 以後利多多已反映，適合自用或收租。'),
          ('可行性分數高就一定賺嗎？', '不一定。可行性高代表比較可能實現，但若風險分數同樣高（例如價格已漲、爭議多），報酬可能被時間與價格吃掉。要同時看兩個分數。'),
          ('相信土地的分數怎麼算？', '每案 10 個子項、每項 1–5 分：程序進度、價格基期、範圍分配、時程與爭議由公開資料自動換算；政策層級、環境限制與市場承接由相信土地依公開文件人工判定，並在各案頁面寫出依據。'),
          ('買範圍內還是範圍外？', '範圍內會被區段徵收，只能領回 40–50% 抵價地且位置抽籤，但分區直接變成建地；範圍外 1–3 公里保有全部面積、仍是農地，靠外溢效果增值。資金長、想要確定變建地選範圍內；重視彈性與持有成本選範圍外。')]
article('/guide/risk/', '農地開發潛力評估：7 個要點、進場時機與 45 案可行性風險評分', GUIDES[1][2], f"""
<p>這份指南把相信土地評估開發題材農地的方法完整公開：用同一套 7 個要點、同一套計分規則，替全台 {len(P)} 個開發案打出「可行性」與「風險」兩個分數。目的不是告訴你買哪一塊，而是讓每個判斷都有依據、可以被檢查。</p>
<h2>一、判斷開發潛力的 7 個要點</h2>
<ul class="rq ev7">{''.join(f'<li><span class="rq-i">{IG.icon_svg(ic, 26, "#fff")}</span><b>{i + 1}. {e(t)}</b><span class="small">{e(d)}<br><span class="muted">怎麼查：{e(h)}</span></span></li>' for i, (ic, t, d, h) in enumerate(EVAL7))}</ul>
<p>前 4 項回答「<b>這個計畫會不會做成</b>」，後 3 項回答「<b>現在用這個價格買，還划不划算</b>」。兩組問題要分開看：很多案子會做成，但價格早已反映。</p>
<h2>二、該在哪個階段投入？</h2>
{IG.ig_stage_curve(STEPS)}
<div class="scroll"><table><thead><tr><th>階段</th><th>七步驟</th><th>適合誰</th><th>做法</th><th>主要風險</th></tr></thead><tbody>
<tr><td><span class="tag t-pre">長線卡位</span></td><td>1 都市計畫、2 公益性審議前</td><td>資金可放 10 年以上、能承受撤案的家族或長線資金</td><td>小比例布局範圍外 1–3 公里農地，維持農用壓低持有成本</td><td>撤案、範圍調整、時程無限延後</td></tr>
<tr><td><span class="tag t-mid">主要窗口</span></td><td>2 審議通過～5 工程施作</td><td>有 5–8 年耐心、想兼顧確定性與報酬的投資人</td><td>依里程碑分批進場；範圍內留意抵價地配回位置，範圍外挑臨路方整</td><td>配地位置不理想、工程延宕、價格逐段反映</td></tr>
<tr><td><span class="tag t-post">收成・自用</span></td><td>6 配地標售、7 發展成熟</td><td>自用、收租、穩健型資金</td><td>直接買建地或標售土地，或往外圈找下一輪外溢</td><td>買在高點、去化速度不如預期</td></tr></tbody></table></div>
<h2>三、可行性與風險怎麼計分</h2>
<p>每個開發案 10 個子項，每項 1–5 分。可行性 5 項加總換算 0–100（越高越可能實現）；風險 5 項加總換算 0–100（越高越危險）。</p>
<div class="scroll"><table><thead><tr><th>類別</th><th>子項</th><th>計分規則</th><th>資料來源</th></tr></thead><tbody>
<tr><td rowspan="5">可行性</td><td>法定程序進度</td><td>七步驟第 1 步 1 分，第 2 步 2 分，第 3–4 步 3 分，第 5 步 4 分，第 6–7 步 5 分</td><td>自動・都委會與政府公告</td></tr>
<tr><td>政策層級</td><td>{'；'.join(f'{k} 分：{v}' for k, v in LV_TXT.items())}</td><td>人工・計畫書與核定函</td></tr>
<tr><td>地主與社會共識</td><td>未見公開爭議 4 分；有陳情或意願不足 2–3 分；自救會、訴訟、強烈反對 1 分</td><td>自動・新聞與意願調查</td></tr>
<tr><td>環境與法規限制</td><td>{'；'.join(f'{k} 分：{v}' for k, v in ENV_TXT.items())}</td><td>人工・環評與敏感區圖資</td></tr>
<tr><td>產業與人口動能</td><td>帶動力道 1–5 分（科學園區、高鐵、捷運、大型廠商進駐越強越高）</td><td>人工・招商與交通計畫</td></tr>
<tr><td rowspan="5">風險</td><td>時程不確定</td><td>第 1–2 步 5 分，逐步遞減至第 6–7 步 1 分；爭議高再加 1 分</td><td>自動</td></tr>
<tr><td>價格已反映</td><td>區域價格帶 1–5 分（都會區、已急漲地區越高）</td><td>人工・實價登錄</td></tr>
<tr><td>範圍內分配風險</td><td>市地重劃 2、區段徵收 3、產業園區 4、活化計畫 5；已完成配地 1</td><td>自動・開發方式</td></tr>
<tr><td>爭議與訴訟</td><td>依公開爭議程度 1–5 分</td><td>自動・新聞與判決</td></tr>
<tr><td>市場承接</td><td>區域買方規模與去化速度 1–5 分（流標、去化慢越高）</td><td>人工・標售結果</td></tr></tbody></table></div>
<p>象限判斷：已進入配地標售或發展成熟的案子標為「已開發・利多多已反映」；其餘可行性 65 以上且風險 50 以下為「可行性高・風險可控」；可行性高但風險也高為「價格或時程風險高」；可行性未達 65 而風險低為「待觀察」；兩者皆不利為「高度不確定」。</p>
<h2>四、全台 {len(P)} 案評分總覽</h2>
{IG.ig_quadrant([(_A[p['id']]['f'], _A[p['id']]['r'], re.sub(r'（.*?）', '', p['name'])[:8], SC[stage_of(p['step'])], f"/project/{p['id']}/#assess") for p in P])}
<div class="scroll"><table class="stack"><thead><tr><th>開發案</th><th>階段</th><th>可行性</th><th>風險</th><th>判斷</th><th>主要依據</th></tr></thead><tbody>
{''.join(f'<tr><td><a href="/project/{p["id"]}/#assess">{e(p["name"])}</a><br><span class="small muted">{e(p["county"])}・{e(p["type"])}</span></td><td>{tag(p)}</td><td class="n">{_A[p["id"]]["f"]}</td><td class="n">{_A[p["id"]]["r"]}</td><td><span class="sc-q t-{_A[p["id"]]["q"][1]}" style="font-size:12px">{e(_A[p["id"]]["q"][0])}</span></td><td class="small">{e(_A[p["id"]]["note"])}</td></tr>' for p in _sorted)}
</tbody></table></div>
<p class="small muted">排序依「可行性－風險」由高到低。點開發案名稱可看 10 個子項的分數與依據。</p>
<h2>五、範圍內還是範圍外？</h2>
<p>同一個開發案，範圍內外的投資邏輯完全不同。範圍內確定變建地但只領回 4–5 成；範圍外保有全部面積、仍可享農用稅負優惠，靠道路與人口外溢增值。</p>{IG.ig_ring()}
<h2>六、六個面向的實地查核</h2>{IG.ig_risk6(RISKS)}
<ol>
<li><b>查範圍：</b>用計畫範圍圖與段籍圖確認地號在範圍內、外、還是邊界。各案頁面已附官方範圍圖或計畫書連結。</li>
<li><b>查程序：</b>找出最新一次都委會、區委會或土徵小組紀錄，確認卡在哪一關、要補什麼。</li>
<li><b>查行情：</b>實價登錄比較周邊農地成交價、已開發區建地標售底價與流標紀錄。</li>
<li><b>查產權：</b>謄本看單獨或持分、抵押、限制登記；使用分區看是否為特定農業區。</li>
<li><b>現勘：</b>臨路寬度、排水、鐵皮違建、填土，這些會影響農用證明與未來配地。</li>
<li><b>算資金：</b>持有年數 × 資金成本，再加上可能的延宕年數，確認撐得住。</li></ol>
<h2>七、常見話術與陷阱</h2>
<ul><li>「<b>已經核定了</b>」：核定的是哪一層？區域計畫指認、都市計畫草案、還是土徵小組通過，差距可能是十年。</li>
<li>「<b>一定會變建地</b>」：範圍外的地不會因計畫變更分區；範圍內也只領回 40–50%。</li>
<li>「<b>附近已經漲了一倍</b>」：漲的通常是開價，請用實價登錄成交價比較。</li>
<li>「<b>產業園區旁邊穩賺</b>」：地主同意率未達門檻的園區，可能多年原地踏步。</li></ul>
<h2>常見問題</h2>{''.join(f'<h3>{e(q)}</h3><p>{e(a)}</p>' for q, a in EV_FAQ)}
<p class="note">本評估依公開資料整理，分數會隨審議進度與新聞每月更新；不構成投資建議。實際交易請查謄本、實價登錄並現勘，必要時洽地政士與估價師。</p>""",
        [{'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in EV_FAQ]}],
        tldr=['7 個要點：政策層級、法定程序、地主共識、環境限制、產業動能、價格基期、範圍內外。', '主要佈局窗口在七步驟的第 2–5 步：確定性提升、價格仍有空間；第 1 步以前是長線卡位。', f'每案 10 個子項計分，全台 {len(P)} 案的可行性與風險分數、依據全部公開。'])

# ----- 農地行情指南 -----
def price_tag(S):
    if not S or S['n0'] < 10: return ('樣本不足', 'gray')
    c5, c1 = S['c5'], S['c1']
    if c5 is None: return ('僅近期價位', 'gray')
    if c5 >= 30 and c1 is not None and c1 < 0: return ('漲多回檔', 'mid')
    if c5 >= 30: return ('持續上漲', 'acc')
    if c5 >= 10: return ('溫和上漲', 'post')
    if c5 > -10: return ('持平・低基期', 'pre')
    return ('下跌', 'gray')


cgx = lambda S: '—' if S['cagr'] is None else f"{S['cagr']:+.1f}%"
_PS = [(p, price_stats(p['id'])) for p in P]
_grp = {}
for p, S in _PS:
    if S and S['n0']: _grp.setdefault((p['county'], S['town']), []).append((p, S))
_crow = []
for (c, t), L in _grp.items():
    S = L[0][1]
    lab = f'{c[:2]}{t.replace("・", "")[:7]}' + (f'（{len(L)} 案）' if len(L) > 1 else '')
    _crow.append((lab, S['c5'], S['c3'], S['c1'], f'/project/{L[0][0]["id"]}/#price'))
_crow.sort(key=lambda r: (r[1] is None, -(r[1] or 0)))
_c5s = sorted(r[1] for r in _crow if r[1] is not None)
_up = sum(1 for v in _c5s if v >= 10); _flat = sum(1 for v in _c5s if -10 < v < 10); _dn = sum(1 for v in _c5s if v <= -10)
_med5 = _c5s[len(_c5s) // 2] if _c5s else 0
_c1s = sorted(r[3] for r in _crow if r[3] is not None)
_neg1 = sum(1 for v in _c1s if v < 0)
_ptbl = ''.join(
    f'<tr><td><a href="/project/{p["id"]}/#price">{e(p["name"])}</a><br><span class="small muted">{e(p["county"])}{e(S["town"])}</span></td>'
    f'<td>{STAGE[stage_of(p["step"])]}</td><td class="n">{S["n0"]}</td><td class="n">{S["m0"]:,}</td><td class="n">{pct(S["c1"])}</td><td class="n">{pct(S["c3"])}</td><td class="n">{pct(S["c5"])}</td>'
    f'<td class="n">{cgx(S)}</td><td><span class="sc-q t-{price_tag(S)[1]}" style="font-size:12px;padding:3px 8px;white-space:nowrap">{price_tag(S)[0]}</span></td></tr>'
    if S and S['n0'] else f'<tr><td><a href="/project/{p["id"]}/">{e(p["name"])}</a><br><span class="small muted">{e(p["county"])}{e(S["town"] if S else p["town"])}</span></td><td>{STAGE[stage_of(p["step"])]}</td><td class="n">0</td><td colspan="6" class="muted small">近 12 個月無符合條件的農地成交</td></tr>'
    for p, S in sorted(_PS, key=lambda t: (not (t[1] and t[1]['n0'] >= 10 and t[1]['c5'] is not None), -((t[1] or {}).get('c5') or 0))))
PFAQ = [('實價登錄的農地行情可以直接拿來估價嗎？', '只能當作區域價格帶。本站統計的是整個鄉鎮的農牧用地與都市農業區中位數，計畫範圍內、臨路、方正、面寬好的土地通常比中位數高很多，偏遠、無路、狹長的則較低；個案仍要看地號、謄本、現況與鑑價。'),
        ('為什麼用中位數而不是平均？', '農地成交單價差距很大，少數臨路或即將變更的高價交易會把平均拉高。中位數代表「排在中間那一筆」，比較不受極端值影響；本站另外列出 P25–P75 的中間 50% 價格帶。'),
        ('5 年漲很多的區域還能買嗎？', '要看漲的原因是否已兌現。若開發案已進入工程或配地，價格大多已反映，適合自用或長期持有；若近 1 年轉為下跌且成交量萎縮，代表追價力道減弱，可等回檔再議價。'),
        ('價格持平的開發區代表有機會嗎？', '可能是低基期，也可能是題材不被市場相信。請搭配開發案頁的可行性與風險評分：可行性高、價格仍持平的區域，才是值得研究的低基期；可行性低的，價格不漲本身就是市場的判斷。'),
        ('資料多久更新？', f'實價登錄每月 1、11、21 日更新；本站每月 2 日自動下載開放資料重新統計，資料最新至 {PRICES['_meta'].get('dataTo', '2026-08')}，統計截至 {PTO}（之後月份尚未申報完整）。')]
article('/guide/prices/', GUIDES[-1][1], GUIDES[-1][2], f"""
<h2>先看結論</h2>
<div class="kgrid">
<div class="card"><b style="font-size:30px">{len(_c5s)}</b><p class="small muted" style="margin:0">個鄉鎮有足夠樣本可算 5 年漲跌</p></div>
<div class="card"><b style="font-size:30px;color:var(--post)">{_up}</b><p class="small muted" style="margin:0">個 5 年上漲 10% 以上</p></div>
<div class="card"><b style="font-size:30px;color:var(--pre)">{_flat}</b><p class="small muted" style="margin:0">個 5 年大致持平（±10%）</p></div>
<div class="card"><b style="font-size:30px;color:var(--acc)">{_dn}</b><p class="small muted" style="margin:0">個 5 年下跌 10% 以上</p></div></div>
<p>全台開發區周邊農地 5 年漲幅的中位數約 <b>{_med5:+.0f}%</b>；但近 1 年有 <b>{_neg1}/{len(_c1s)}</b> 個鄉鎮的成交中位數比前一年低，時間點與 2024 年下半年起的央行信用管制相近，多數農地市場已進入<b>量縮、價格整理</b>的階段。對投資人來說，這代表議價空間變大，但也代表出場需要更長時間。</p>
{IG.ig_price_change(_crow, PW)}
<h2>45 案周邊農地行情總表</h2>
<p class="small muted">點案名可看該案的半年走勢圖。中位數單位：元/坪；「近 12 個月」為 {PW['w0']}。</p>
<div class="scroll"><table class="sct ptab"><thead><tr><th>開發案／統計鄉鎮</th><th>階段</th><th>筆數</th><th>中位數</th><th>1 年</th><th>3 年</th><th>5 年</th><th>年化</th><th>型態</th></tr></thead><tbody>{_ptbl}</tbody></table></div>
<h2>怎麼用行情判斷進場時機？</h2>
<div class="scroll"><table><thead><tr><th>價格型態</th><th>開發前（步驟 1–2）</th><th>開發中（步驟 3–5）</th><th>開發後（步驟 6–7）</th></tr></thead><tbody>
<tr><td><b>持平・低基期</b></td><td>市場尚未相信，屬長線卡位；小比例、選外溢圈</td><td><b>最值得研究</b>：確定性提高但價格未動，優先查範圍與配地位置</td><td>開發完成仍不漲，代表需求弱，慎入</td></tr>
<tr><td><b>溫和上漲</b></td><td>題材開始發酵，留意是否有炒作話術</td><td>正常反映進度，可依里程碑分批</td><td>穩健，適合自用與長期持有</td></tr>
<tr><td><b>持續上漲</b></td><td>漲在計畫確定前，風險最高；撤案或延宕會回吐</td><td>追價須設上限，比較範圍內外價差</td><td>利多大多已反映，短線空間有限</td></tr>
<tr><td><b>漲多回檔</b></td><td>先前炒作退燒，等計畫進度再評估</td><td>可等回檔分批議價</td><td>回到合理價時可考慮自用或收租</td></tr></tbody></table></div>
<h2>五個常見誤判</h2><ol>
<li><b>拿鄉鎮中位數當個案價格</b>：同一鄉鎮內臨計畫道路與內側農地，單價可差 2–5 倍。</li>
<li><b>只看漲幅不看筆數</b>：近 12 個月少於 10 筆的區域，一兩筆高價交易就能讓漲幅失真，本站一律標「樣本不足」。</li>
<li><b>忽略成交量</b>：價格沒跌但成交量腰斬，代表買方觀望，實際出場價可能低於帳面行情。</li>
<li><b>把持分交易算進來</b>：持分、共有、親友間交易單價常明顯偏離，本站已排除。</li>
<li><b>用總價比較</b>：農地面積差異大，請一律用元/坪比較，並同時看面積級距（小面積單價通常較高）。</li></ol>
<h2>資料與方法</h2><ul class="facts small">
<li>來源：<a href="https://plvr.land.moi.gov.tw/DownloadOpenData" target="_blank" rel="noopener">內政部不動產成交案件實際資訊資料供應系統</a>，{e(PRICES['_meta'].get('source', ''))} 不動產買賣資料，每月自動更新。</li>
<li>範圍：各開發案所在鄉鎮市區的「土地」交易，非都市土地限農牧用地、都市土地限農業區；嘉義市、臺東市以全市計。同鄉鎮的開發案（如烏日 3 案、大里 2 案、新店 2 案）共用同一組行情。</li>
<li>排除：備註含親友、特殊關係、持分、共有、地上物、法拍、畸零地、道路用地等特殊交易；同一交易編號重複者去重。</li>
<li>計算：以交易年月分組，取每坪單價（元/坪）中位數與 P25、P75；1 年、3 年、5 年漲跌為近 12 個月中位數對比 1、3、5 年前同期 12 個月；任一期少於 10 筆不計算。</li>
<li>限制：統計截至 {PTO}，之後月份尚未申報完整，不納入；臺南中西區近 6 年無符合條件的農地成交；臺北士林、新北板橋、高雄楠梓等都市化鄉鎮樣本少，僅供參考。</li></ul>
<h2>常見問題</h2>{''.join(f'<h3>{e(q)}</h3><p>{e(a)}</p>' for q, a in PFAQ)}
<p class="note">本頁為公開資料統計，不構成投資建議；買賣前請調閱謄本、確認使用分區並實地踏勘。</p>""",
        tldr=[f'整理 {len(P)} 個開發案所在鄉鎮近 6 年實價登錄農地成交，計算 1、3、5 年中位數漲跌。', f'5 年漲幅中位數約 {_med5:+.0f}%，但近 1 年多數鄉鎮量縮、價格整理。', '行情是鄉鎮平均，計畫範圍內與臨路土地通常高於中位數；樣本少於 10 筆不計算漲跌。'],
        extra_ld=[{'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in PFAQ]}])

article('/guide/tax/', '農地稅負一張圖：土增稅、遺產贈與稅與 5 年列管', GUIDES[2][2], f"""
<p>農地的稅負優惠，前提幾乎都是「作農業使用」並取得<b>農業用地作農業使用證明書</b>。同一塊地在持有、被徵收、領回抵價地、變更為建地四個階段，適用的規則完全不同：</p>
{IG.ig_tax_flow()}
<h2>遺產稅與贈與稅</h2>
{IG.ig_brackets()}
<p>作農業使用的農業用地，繼承或贈與民法第 1138 條所定繼承人時，土地與地上農作物價值可全數扣除，但承受人要繼續農用 5 年。</p>
<h2>5 年列管：什麼情況會被追繳</h2>
{IG.ig_lock5()}
<h2>土地增值稅與房地合一稅</h2>
<p>作農業使用的農業用地移轉給<b>自然人</b>，可申請不課徵土地增值稅；即使稅額為 0 元也要提出申請。105 年後取得、符合不課徵土增稅要件的農地，出售時免納房地合一稅。賣給公司法人則兩項都不適用。</p>
<h2>區段徵收時</h2>
<p>被區段徵收的土地免徵土地增值稅；領回抵價地後第一次移轉，土地增值稅減徵 40%。</p>
<h2>農舍與違規使用</h2>
<p>農舍不適用農地的稅負優惠，出售時房屋部分併入綜合所得稅。鐵皮、填土、阻斷灌排或堆放雜物，會讓證明書申請不過，等於失去所有優惠，購買前務必現勘。</p>
<p class="note">以上為法規原則與 2026 年數字，個案請洽地政士或會計師；免稅額以財政部公告為準。高資產家族的傳承順序請見<a href="/guide/family-office/">家族辦公室與資產傳承</a>。</p>""",
        tldr=['四個階段四套規則：農用持有、被徵收、領回抵價地、變更為建地。', '農用優惠的入場券是「農業用地作農業使用證明書」，而且要移轉給自然人。', '免稅繼承或受贈的農地列管 5 年，轉給自己的子女可能被追繳。'])

# ----- 家族辦公室與資產傳承 -----
def _tier(stg, n=4):
    ps = [p for p in rank if stage_of(p['step']) == stg][:n]
    return '、'.join(f'<a href="/project/{p["id"]}/">{e(re.sub(r"（.*?）", "", p["name"]))}</a>' for p in ps)

FO_FAQ = [('高資產客戶可以用公司名義買農地嗎？', '依農業發展條例第 33 條，私法人不得承受「耕地」（非都市土地特定農業區、一般農業區、山坡地保育區、森林區的農牧用地），只有依第 34 條取得許可的農民團體、農業企業機構或農業試驗研究機構例外。都市計畫農業區不屬於耕地定義，不受此限，但仍受使用管制。'),
          ('農地贈與子女真的免贈與稅嗎？', '作農業使用的農業用地，贈與民法第 1138 條所定繼承人時，土地及地上農作物價值不計入贈與總額；但須取得農業用地作農業使用證明書，且受贈人自受贈日起 5 年內須繼續作農業使用，否則追繳。'),
          ('繼承的免稅農地，5 年內可以再轉給自己的小孩嗎？', '要小心。移轉給同一被繼承人的其他繼承人並繼續農用，免追繳遺產稅，但仍續列管；若贈與給自己的子女，子女並非原被繼承人的繼承人，已不符原免稅要件，可能被追繳遺產稅。'),
          ('農地賣給公司會怎樣？', '農地移轉不課徵土地增值稅，必須同時符合「作農業使用」與「移轉給自然人」。賣給公司法人即不符要件，房地合一稅的免稅也一併失去；國稅局曾有個案補稅 400 餘萬元、罰鍰 200 餘萬元。'),
          ('兄弟姊妹特留分刪除後，遺囑要重寫嗎？', '2026 年 7 月 28 日立法院三讀刪除民法第 1223 條兄弟姊妹特留分，自公布後滿 6 個月施行。兄弟姊妹仍是法定繼承人，只是有效遺囑下不能再主張特留分；父母的特留分仍在。單身、無子女的客戶最值得重新檢視遺囑。'),
          ('2027 年遺產稅、贈與稅免稅額會調高嗎？', '物價累計漲幅已超過 10% 法定門檻，媒體依目前漲幅估算明年遺產稅免稅額約 1,492 萬元、贈與稅約 273 萬元，實際以財政部公告為準。贈與時點可視公告結果調整。')]

article('/guide/family-office/', '家族辦公室與資產傳承：高資產客戶的農地長期佈局', GUIDES[3][2], f"""

<p>這篇寫給經營家族辦公室、做資產傳承規劃的從業人員：地政士（代書）、會計師、律師、財務顧問與保險規劃師。我們從農地仲介的現場經驗出發，把散在各法規裡的條件串成一條時間軸，方便您與高資產客戶討論「農地要放多少、放哪裡、用誰的名字、何時移轉」。以下為一般性分析架構，個案請由專業人員依最新法令與事實判斷。</p>

<h2>一、農地在高資產配置中的定位</h2>
<div class="scroll"><table><thead><tr><th>角色</th><th>對家族的價值</th><th>前提條件</th><th>會失效的情況</th></tr></thead><tbody>
<tr><td><b>稅負緩衝</b></td><td>遺產、贈與時農地價值可全數扣除；移轉給自然人可不課土增稅</td><td>作農業使用並取得證明書；承受人為繼承人或自然人</td><td>違規使用、閒置、5 年內未續農用、賣給法人</td></tr>
<tr><td><b>長期增值</b></td><td>開發案範圍內或外溢圈農地，變更為建地後價值重估</td><td>選對開發案與時點，能承受 8–15 年期程</td><td>計畫延宕或撤案；變更後失去農用優惠</td></tr>
<tr><td><b>實物保值</b></td><td>不受股市波動、可分割分配、持有成本低（田賦停徵）</td><td>產權單純、臨路、可分割</td><td>持分過碎、無路地、共有人僵局</td></tr></tbody></table></div>
<p>實務建議：農地不宜是家族唯一的傳承工具，而是與現金、保險、金融資產搭配的「長天期部位」。流動性需求（遺產稅現金、手足找補）要用其他資產準備，不要指望臨時賣地。</p>

<h2>二、依開發階段分三層配置</h2>
<p>本站把 45 個開發案依進度分為開發前、開發中、開發後。對傳承規劃而言，三個階段對應的是不同的稅負狀態與風險：</p>
{IG.ig_tiers({'pre': _tier('pre'), 'mid': _tier('mid'), 'post': _tier('post')})}
<p>第四個位置是<b>範圍外 1–3 公里的外溢圈</b>：不會被徵收、保有全部面積，又仍是農地，是「優惠與增值兼得」最常見的位置，示意圖見<a href="/guide/risk/">投資風險與外溢圈</a>。</p>
<p>每個開發案的發展性、基期與佈局分數，請見 <a href="/guide/risk/">投資風險與長期佈局</a>；個案深度評估請見 <a href="/column/">相信土地專欄</a>。</p>

<h2>三、持有結構：誰的名字最合適？</h2>
<div class="scroll"><table><thead><tr><th>結構</th><th>可否持有耕地</th><th>農用傳承優惠</th><th>適合情境</th><th>注意</th></tr></thead><tbody>
<tr><td><b>個人單獨所有</b></td><td>可</td><td>完整適用</td><td>主要持有方式</td><td>依持有人規劃贈與與遺囑</td></tr>
<tr><td><b>家族成員共有</b></td><td>可</td><td>適用，按持分</td><td>分年贈與持分</td><td>持分太碎影響流動性與貸款；建議同時簽分管契約</td></tr>
<tr><td><b>一般公司</b></td><td>耕地不可（農發條例 §33）；都市計畫農業區不屬耕地</td><td>不適用</td><td>已變更的建地、開發後土地</td><td>移轉給公司不適用不課徵土增稅與房地合一免稅</td></tr>
<tr><td><b>許可之農企業法人</b></td><td>經許可可承受耕地</td><td>依個案</td><td>真正經營農業的家族事業</td><td>須符合技術或資本密集類目並送經營利用計畫，受主管機關查核</td></tr>
<tr><td><b>信託</b></td><td colspan="2">農地信託涉及受託人資格與農用認定，各地實務不一，需事先向地政與稅捐機關確認</td><td>失能照顧、分期給付</td><td>規劃前務必個案詢問</td></tr></tbody></table></div>
<p>共有農地有一個常被忽略的好處：繼承後辦理分別共有登記，若有人在 5 年內賣掉自己的持分，只要能提出面積相當的有效分管契約，僅就移轉的那部分補稅，不會拖累其他手足。</p>

<h2>四、稅負時間軸：同一塊地，不同階段不同規則</h2>
<p>對傳承規劃最重要的分界線，是土地「還是不是作農業使用的農業用地」。仍是農地時，贈與繼承人或繼承可全數扣除、移轉給自然人可不課土增稅；被區段徵收時土增稅免徵；領回抵價地第一次移轉減徵 40%；變更為建地後則全部回到一般規定。四個階段的完整圖解、2026 年遺產稅與贈與稅級距，以及 5 年列管的追繳情形，整理在<a href="/guide/tax/">農地稅負一張圖</a>。</p>
<h2>五、傳承順序：五個常見安排</h2>
<h3>1. 先確認「農用狀態」，再談移轉</h3><p>取得農業用地作農業使用證明書是所有優惠的入場券。鐵皮、填土、阻斷灌排、堆放雜物都會讓申請不過。規劃第一步是現勘與整地，而不是簽贈與契約。</p>
<h3>2. 增值題材的地，趁還是農地時先移轉</h3><p>開發前的農地，價值低、又能適用農用扣除，是贈與下一代的最佳時點。等到變更為建地才移轉，既失去農用優惠，又是以較高的公告現值計稅。</p>
<h3>3. 5 年列管要排進家族行事曆</h3><p>繼承取得的免稅農地，5 年內轉給同一被繼承人的其他繼承人並續農用不會被追繳；但轉給自己的子女，就可能被追繳遺產稅。贈與取得的農地同樣列管 5 年。建議家辦把每筆農地的列管到期日做成清單。</p>
<h3>4. 變更後的地，用「分年＋分人」攤平</h3><p>失去農用優惠後，可搭配每年贈與免稅額、夫妻各自贈與、土增稅與契稅列為扣除額等方式分年移轉；需要現金的繼承人，可分配已開發完成、價值明確的建地或抵價地。</p>
<h3>5. 永遠不要把農地直接賣給公司</h3><p>即使持有證明書，賣給法人就不符不課徵土增稅要件，房地合一的免稅也一起失去。若家族要以公司開發，應先確認土地已變更為非農業用地，或由個人先持有到變更完成。</p>

<h2>六、2026 年特留分修法對遺囑的影響</h2>
<p>立法院於 2026 年 7 月 28 日三讀刪除民法第 1223 條兄弟姊妹特留分，自公布後滿 6 個月施行。重點有三：兄弟姊妹仍是法定繼承人，沒有遺囑時照樣繼承；有效遺囑下，兄弟姊妹不能再主張特留分；父母的特留分仍然保留。對持有大筆農地、單身或無子女的客戶，這是用遺囑把農地指定給實際耕作或照顧者的好時機，也能避免農地因手足主張持分而被切碎。</p>

<h2>七、給從業人員的檢查清單</h2>
<div class="grid2">
<div class="card"><h3>地政士（代書）</h3><ul><li>調閱謄本、地籍圖，確認單獨或持分、他項權利、限制登記</li><li>使用分區證明：耕地或都市計畫農業區，是否在開發案範圍內</li><li>申請農業用地作農業使用證明書，排除違規使用</li><li>移轉現值申報書註明農業用地，申請不課徵土增稅</li><li>共有農地協助簽訂分管契約</li></ul></div>
<div class="card"><h3>會計師</h3><ul><li>試算遺產總額、扣除額與不同年度贈與的稅負</li><li>建立每筆農地的 5 年列管到期表</li><li>確認 105 年前後取得、房地合一適用與申報期限</li><li>抵價地第一次移轉減徵 40% 的時點與申報</li><li>評估公司持有對已變更土地的影響</li></ul></div>
<div class="card"><h3>財務顧問・保險規劃</h3><ul><li>估算遺產稅與手足找補的現金需求，以保險或流動資產準備</li><li>設定農地佔家族資產比重與持有年限</li><li>以開發階段分散佈局，避免集中單一案件</li><li>每年檢視開發進度與實價登錄</li></ul></div>
<div class="card"><h3>律師・家族辦公室</h3><ul><li>依特留分新制檢視既有遺囑</li><li>設計農地分配與耕作／管理責任的家族協議</li><li>評估信託、遺囑執行人與失能安排</li><li>整合各專業的時間表與決策紀錄</li></ul></div>
</div>

<h2>常見問題</h2>{''.join(f'<h3>{e(q)}</h3><p>{e(a)}</p>' for q, a in FO_FAQ)}
<p class="note">本文為一般性資訊整理，依 2026 年 11 月可查得之法令與報導撰寫，不構成法律、稅務或投資建議。法令與免稅額可能變動，實際適用請洽地政士、會計師或律師依個案判斷。</p>""",
        [{'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in FO_FAQ]}],
        tldr=['農地在傳承配置裡同時扮演三個角色：<b>稅負緩衝</b>（農用可扣除遺產、贈與）、<b>長期增值</b>（區段徵收、特定區變更）、<b>實物保值</b>。三者的條件互相衝突，順序排錯就會失去優惠。', '關鍵分界線是「是否仍為農業用地並作農業使用」。變更為建地前，用農用優惠傳承；變更後，改用抵價地減徵、分年贈與與遺囑安排。', '持有主體以<b>自然人</b>為主：私法人原則上不得承受耕地，賣給公司也會同時失去土增稅與房地合一的免稅。', '每一次免稅傳承都帶著 <b>5 年列管</b>。家族要排的不是「給誰」，而是「什麼時候、在什麼狀態下給誰」。'])

# ===== 共用：前端工具 =====
EP = CFG.get('form_endpoint', '')
JSH = r'''const EP=__EP__;const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const api=async(p)=>{const r=await fetch(EP,{method:'POST',body:new URLSearchParams(p)});return r.json()};
const getj=a=>fetch(EP+'?action='+a).then(r=>r.json()).then(d=>d.items||[]).catch(()=>[]);
const auth=()=>{try{return JSON.parse(localStorage.getItem('blAuth')||'{}')}catch(e){return{}}};
const setAuth=(pid,code,keep)=>{try{keep?localStorage.setItem('blAuth',JSON.stringify({pid,code})):localStorage.removeItem('blAuth')}catch(e){}};
const PN=__PN__;'''.replace('__EP__', json.dumps(EP)).replace('__PN__', json.dumps({p['id']: p['name'] for p in P}, ensure_ascii=False))
CTY_ALL = ['臺北市', '新北市', '基隆市', '桃園市', '新竹縣', '新竹市', '苗栗縣', '臺中市', '彰化縣', '南投縣', '雲林縣', '嘉義縣', '嘉義市', '臺南市', '高雄市', '屏東縣', '宜蘭縣', '花蓮縣', '臺東縣', '澎湖縣', '金門縣', '連江縣']
cty = ''.join(f'<option>{c}</option>' for c in CTY_ALL)
opts = ''.join(f'<option value="{p["id"]}">{e(p["county"])}｜{e(p["name"])}</option>' for p in P)
LIST_DAYS_TXT = '90 天'
LEVELS = [('見習夥伴', 0, '登錄即可', '物件同時上架 5 筆；可刊登物件、登錄客需、送出配對'),
          ('在地夥伴', 300, '約核對身分＋刊登 5 筆完整物件＋2 次配對', '物件 15 筆；名錄標示「在地夥伴」；客需配對通知優先寄送'),
          ('區域專家', 1000, '持續刊登、配對並有合作成交', '物件 30 筆；開發案頁「在地夥伴」欄優先顯示；可投稿相信土地專欄並署名'),
          ('開發案達人', 3000, '長期經營特定開發案、提供情報', '物件不限；開發案頁置頂推薦；每季行情數據搶先版；年度在地貢獻獎提名')]
PTS_ROWS = [('登錄並通過身分核對', '+100', '平台核對經紀人證書／營業員登錄字號與所屬經紀業後發放，一次'),
            ('刊登完整物件', '+20', '填齊分區、面積、價格、地段、鄰近開發案；資料不完整 +10'),
            ('確認物件仍在售（續刊）', '+5', '每 25 天以上續刊一次才計分，鼓勵資訊即時'),
            ('成交後主動下架', '+30', '在後台按「已成交下架」。售出未下架屬廣告不實，查證後 −50'),
            ('登錄客需', '+10', '只填條件，不填客戶姓名電話等個資'),
            ('送出配對', '+5', '對物件說「我有客戶」，或對客需說「我有物件」'),
            ('配對雙方確認已聯繫', '各 +30', '收到配對的一方在後台確認；24 小時內確認再 +10'),
            ('同業合作成交', '各 +100', '雙方都在後台回報才計分；報酬由雙方經紀業依合作契約自行處理，平台不經手'),
            ('提供開發案情報被採用', '+50', '公告、會議紀錄、現場照片、資料更正，經平台查證後採用'),
            ('物件經查證不實', '−100', '價格、面積、分區或物件不存在等不實內容；情節重大者停權')]

# ===== 物件與客需 =====
ROLE_C = {'不動產經紀人': 'var(--field)', '不動產營業員': 'var(--pre)', '地主自售': 'var(--post)'}
LDISC = '物件與客需由刊登人及其所屬經紀業提供並負法律責任。相信土地僅提供資訊版位與夥伴配對工具，不經營仲介業務、不參與交易、不收取或分配服務報酬，亦未查證物件內容；交易前請自行查證謄本、地籍圖、使用分區，並確認刊登人證照與所屬經紀業。'
cb, cld = crumbs([('首頁', '/'), ('物件與客需', None)])
lbody = (f'<section class="band"><div class="wrap">' + hero(cb, '物件與客需・夥伴配對', '物件與客需', '各縣市夥伴刊登的土地物件，以及同業登錄的買方需求。看到合適的，直接聯絡刊登人，或以夥伴身分送出配對、累積積分。')
         + f'<nav class="tabs" aria-label="切換"><a href="#items" data-t="items" class="on"><b>物件</b><span class="small muted">經紀人員與地主刊登，直接聯絡刊登人</span></a><a href="#needs" data-t="needs"><b>客需</b><span class="small muted">同業登錄的買方條件，有物件就送配對</span></a></nav>'
         + f'<div class="risk"><b>免責聲明：</b>{e(LDISC)}</div>'
         + '<div class="chips" id="fC" style="margin:14px 0 6px"><button class="chip on" data-v="">全部縣市</button></div>'
         + '<div class="chips" id="fK" style="margin-bottom:14px"><button class="chip on" data-v="">全部類型</button>' + ''.join(f'<button class="chip" data-v="{k}">{k}</button>' for k in ['農地', '建地', '工業地／廠房', '農舍', '其他土地']) + '</div>'
         + '<div id="items" class="pane"><div class="pgrid" id="uL"><p class="muted">載入中…</p></div></div>'
         + '<div id="needs" class="pane" hidden><div class="pgrid" id="dL"><p class="muted">載入中…</p></div></div>'
         + cta('你也在經營區段徵收周邊的土地？', '刊登物件免費；登錄成為夥伴，還能登錄客需、送出配對並累積積分。', '/partners/#join', '加入夥伴計畫')
         + '''<dialog id="dlg" class="card" style="max-width:520px;width:92vw"><form id="mF" class="form" method="dialog" style="grid-template-columns:1fr 1fr">
<h3 class="full" id="mT" style="margin:0">送出配對</h3><p class="full small muted" id="mS" style="margin:0"></p>
<label>夥伴編號<input name="pid" required maxlength="10" placeholder="BL1001" autocapitalize="characters"></label>
<label>管理碼<input name="code" required maxlength="12" type="password" autocomplete="current-password"></label>
<label class="full">我方物件或客需編號（選填）<input name="ref2" maxlength="20" placeholder="例：U2611291200 或 D2611291200"></label>
<label class="full">留言給對方<textarea name="msg" maxlength="300" placeholder="例：我有一組買方預算 3 萬/坪，想約時間看地"></textarea></label>
<label class="full" style="font-weight:400;display:flex;gap:8px;align-items:center"><input type="checkbox" name="keep" style="min-height:auto"> 在這台裝置記住我的夥伴編號</label>
<input type="hidden" name="kind"><input type="hidden" name="ref"><input type="hidden" name="action" value="match">
<div class="full chips"><button class="btn acc" value="go" id="mB">送出</button><button class="btn" value="cancel" formnovalidate>取消</button></div><div class="full formmsg" id="mM" hidden></div></form></dialog>
<dialog id="rdlg" class="card" style="max-width:520px;width:92vw"><form id="rF" class="form" method="dialog" style="grid-template-columns:1fr">
<h3 style="margin:0">回報物件</h3><p class="small muted" style="margin:0">已成交未下架、內容不實或疑似未經委託，平台查證後下架。</p>
<label>物件編號<input name="ref" required readonly></label>
<label>原因<select name="reason"><option>已成交仍未下架</option><option>價格、面積或分區不實</option><option>疑似未經屋主委託</option><option>重複刊登</option><option>其他</option></select></label>
<label>說明<textarea name="msg" maxlength="300"></textarea></label><label>您的聯絡方式（選填）<input name="contact" maxlength="60"></label>
<input type="hidden" name="action" value="report"><div class="chips"><button class="btn acc" value="go">送出回報</button><button class="btn" value="cancel" formnovalidate>取消</button></div><div class="formmsg" id="rM" hidden></div></form></dialog>
</div></section>'''
         + '<script>(()=>{' + JSH + r'''
const RC=''' + json.dumps(ROLE_C, ensure_ascii=False) + r''';let L=[],D=[],cur={c:'',k:''};
const lv=x=>x?`<span class="tag" style="background:var(--rice);color:#1b2a12">${esc(x)}</span>`:'';
const card=l=>{const lid=String(l.line||'').replace(/[^A-Za-z0-9._@-]/g,''),ph=String(l.phone||'').replace(/\D/g,'');const pr=[l.total?`總價 ${esc(l.total)} 萬`:'',l.price?`${esc(l.price)} 萬/坪`:''].filter(Boolean).join('・');
const firm=l.role==='地主自售'?'<span class=small>地主自售，非經紀業刊登</span>':`<span class=small>經紀業：${esc(l.company)}${l.license?'・證號 '+esc(l.license):''}</span>`;
return `<article class="pcard ucard" id="${esc(l.id)}"><div><span class="tag" style="background:${RC[l.role]||'var(--mute)'}">${esc(l.role)}</span> ${lv(l.level)} <span class="small muted">${esc(l.county)}${esc(l.town)}${l.zone?'・'+esc(l.zone):''}</span></div><h3>${esc(l.title)}</h3><p class="small" style="margin:0">${esc(l.kind)}${l.area?'・'+esc(l.area)+' 坪':''}${pr?'・'+pr:''}${l.own?'・'+esc(l.own):''}${l.road?'・'+esc(l.road):''}</p>${l.project&&PN[l.project]?`<p class="small" style="margin:4px 0 0">鄰近：<a href="/project/${esc(l.project)}/">${esc(PN[l.project])}</a></p>`:''}${l.desc?`<p class="small muted" style="margin:6px 0 0">${esc(l.desc)}</p>`:''}<div class="who"><b>刊登人：${esc(l.name)}</b><br>${firm}</div><div class="chips"><a class="btn acc" href="tel:${ph}">撥打 ${esc(l.phone)}</a>${lid?`<a class="btn" style="background:#06c755;color:#fff;border:0" href="https://line.me/R/ti/p/~${encodeURIComponent(lid)}" target="_blank" rel="nofollow noopener">LINE</a>`:''}${l.pid?`<button class="btn" data-m="listing" data-r="${esc(l.id)}" data-t="${esc(l.title)}">我有客戶・配對</button>`:''}</div><p class="note" style="margin:8px 0 0">編號 ${esc(l.id)}・刊登 ${esc(l.ts)}・最後確認在售 ${esc(l.renew||l.ts)}・<a href="#" data-rp="${esc(l.id)}">回報</a></p></article>`};
const fit=(d,l)=>l.county===d.county&&(!d.kind||l.kind===d.kind)&&(!d.areaMin||+l.area>=+d.areaMin)&&(!d.areaMax||!l.area||+l.area<=+d.areaMax)&&(!d.budget||!l.price||+l.price<=+d.budget*1.1);
const dcard=d=>{const n=L.filter(l=>fit(d,l)).length;const ar=(d.areaMin||d.areaMax)?`${esc(d.areaMin||0)}–${esc(d.areaMax||'不限')} 坪`:'';
return `<article class="pcard ucard" id="${esc(d.id)}"><div><span class="tag" style="background:var(--acc)">客需</span> ${lv(d.level)} <span class="small muted">${esc(d.county)}${esc(d.town)}</span></div><h3>找${esc(d.kind)}${ar?'・'+ar:''}</h3><p class="small" style="margin:0">${d.budget?'預算 '+esc(d.budget)+' 萬/坪以內':''}${d.totalMax?'・總價 '+esc(d.totalMax)+' 萬以內':''}${d.purpose?'・用途 '+esc(d.purpose):''}</p>${d.project&&PN[d.project]?`<p class="small" style="margin:4px 0 0">鄰近：<a href="/project/${esc(d.project)}/">${esc(PN[d.project])}</a></p>`:''}${d.desc?`<p class="small muted" style="margin:6px 0 0">${esc(d.desc)}</p>`:''}<div class="who"><b>登錄夥伴：${esc(d.name)}</b><br><span class=small>${esc(d.company)}・${esc(d.role)}</span></div><div class="chips"><button class="btn acc" data-m="demand" data-r="${esc(d.id)}" data-t="${esc(d.county+d.town+' 找'+d.kind)}">我有物件・配對</button></div><p class="note" style="margin:8px 0 0">編號 ${esc(d.id)}・登錄 ${esc(d.ts)}${n?`・本站有 <b>${n}</b> 筆物件可能符合`:''}</p></article>`};
const draw=()=>{const ok=x=>(!cur.c||x.county===cur.c)&&(!cur.k||x.kind===cur.k);
document.getElementById('uL').innerHTML=L.filter(ok).map(card).join('')||'<p class="muted">目前沒有符合的物件。</p>';
document.getElementById('dL').innerHTML=D.filter(ok).map(dcard).join('')||'<p class="muted">目前沒有符合的客需。<a href="/submit/#demand">登錄第一筆客需</a></p>'};
const FC=document.getElementById('fC');
for(const [id,k] of [['fC','c'],['fK','k']])document.getElementById(id).addEventListener('click',ev=>{const b=ev.target.closest('[data-v]');if(!b)return;cur[k]=b.dataset.v;b.parentNode.querySelectorAll('.chip').forEach(c=>c.classList.toggle('on',c===b));draw()});
Promise.all([getj('listings'),getj('demands')]).then(([a,b])=>{L=a;D=b;const cs=[...new Set(L.concat(D).map(x=>x.county).filter(Boolean))];FC.innerHTML='<button class="chip on" data-v="">全部縣市</button>'+cs.map(c=>`<button class="chip" data-v="${esc(c)}">${esc(c)}</button>`).join('');draw();if(location.hash.length>4){const t=document.getElementById(location.hash.slice(1));if(t){if(t.closest('#needs'))go('needs');t.scrollIntoView()}}});
const tabs=document.querySelectorAll('.tabs a');const go=t=>{document.querySelectorAll('.pane').forEach(p=>p.hidden=p.id!==t);tabs.forEach(a=>a.classList.toggle('on',a.dataset.t===t))};
tabs.forEach(a=>a.addEventListener('click',ev=>{ev.preventDefault();go(a.dataset.t);history.replaceState(null,'','#'+a.dataset.t)}));if(location.hash==='#needs')go('needs');
const dlg=document.getElementById('dlg'),mF=document.getElementById('mF'),mM=document.getElementById('mM'),rdlg=document.getElementById('rdlg'),rF=document.getElementById('rF'),rM=document.getElementById('rM');
document.addEventListener('click',ev=>{const b=ev.target.closest('[data-m]');if(b){mF.kind.value=b.dataset.m;mF.ref.value=b.dataset.r;document.getElementById('mT').textContent=b.dataset.m==='demand'?'我有符合的物件':'我有客戶';document.getElementById('mS').textContent=b.dataset.t+'（'+b.dataset.r+'）';const a=auth();if(a.pid){mF.pid.value=a.pid;mF.code.value=a.code;mF.keep.checked=true}mM.hidden=true;dlg.showModal();return}
const r=ev.target.closest('[data-rp]');if(r){ev.preventDefault();rF.ref.value=r.dataset.rp;rM.hidden=true;rdlg.showModal()}});
mF.addEventListener('submit',async ev=>{if(ev.submitter&&ev.submitter.value==='cancel')return;ev.preventDefault();const B=document.getElementById('mB');B.disabled=true;mM.hidden=false;mM.textContent='送出中…';
try{const d=await api(new FormData(mF));if(d.ok){setAuth(mF.pid.value.trim().toUpperCase(),mF.code.value.trim(),mF.keep.checked);mM.innerHTML='已送出，對方會收到 Email 通知；對方確認已聯繫後雙方各得 30 分。<a href="/partners/manage/">到夥伴後台看進度</a>'}else mM.textContent=d.error||'送出失敗'}catch(e){mM.textContent='送出失敗，請稍後再試。'}B.disabled=false});
rF.addEventListener('submit',async ev=>{if(ev.submitter&&ev.submitter.value==='cancel')return;ev.preventDefault();rM.hidden=false;rM.textContent='送出中…';try{const d=await api(new FormData(rF));rM.textContent=d.ok?'已收到回報，平台會盡快查證處理，謝謝。':(d.error||'送出失敗')}catch(e){rM.textContent='送出失敗'}});
})()</script>''')
write('/listings/', page('/listings/', f'區段徵收周邊物件與客需：從業人員刊登與配對｜{BRAND}', '各縣市經紀人員刊登的區段徵收、特定區周邊農地、建地與廠房物件，以及同業登錄的買方需求；註明所屬經紀業，可直接聯絡或送出夥伴配對。',
                         lbody, [cld], active='/listings/', og=og('listings', '物件與客需', '從業人員刊登・同業配對')), prio='0.8')

# ===== 刊登（物件、客需、找夥伴） =====
cb, cld = crumbs([('首頁', '/'), ('刊登', None)])
AGREE_L = (f'我確認：一、經紀人員刊登者，已與委託人簽訂委託契約書（不動產經紀業管理條例第 21 條），廣告內容與事實相符並註明所屬經紀業名稱；地主自售者為所有權人或經其同意。'
           f'二、同意公開標示「將公開」的資料。三、成交或委託終止時會立即下架。四、內容由我及所屬經紀業負法律責任，{BRAND}不查證、不參與交易。')
form = f"""<section class="band"><div class="wrap" style="max-width:940px">{hero(cb, '刊登・登錄・找夥伴', '刊登', '經紀人員與地主刊登物件免費；登錄夥伴可再登錄客需、累積積分。地主或買方想找在地專業夥伴，也可以留下需求。')}
<nav class="tabs" aria-label="刊登方式"><a href="#self" data-t="self" class="on"><b>刊登物件</b><span class="small muted">經紀人員・地主自售，免費上架 {LIST_DAYS_TXT}</span></a><a href="#demand" data-t="demand"><b>登錄客需</b><span class="small muted">限登錄夥伴，只填條件不填客戶個資</span></a><a href="#ask" data-t="ask"><b>地主・買方找夥伴</b><span class="small muted">留下需求，平台轉給在地已核對夥伴</span></a></nav>
<div id="self" class="pane">
<div class="risk" style="margin-bottom:14px"><b>刊登前請閱讀：</b>物件<b>立即公開</b>於<a href="/listings/">物件與客需</a>，並顯示刊登人身分、姓名、<b>所屬經紀業名稱</b>、證照字號、手機與 LINE。依不動產經紀業管理條例第 21 條，經紀業須與委託人簽訂委託契約書後方得刊登廣告，廣告內容應與事實相符並註明經紀業名稱；售出未下架即屬廣告不實。物件 {LIST_DAYS_TXT}後自動下架，登錄夥伴可在<a href="/partners/manage/">後台</a>續刊。詳見<a href="/legal/">平台規範</a>。</div>
<form class="card form" id="P" novalidate>
<p class="fsec">一、夥伴身分（選填：填了才會累積積分）</p>
<label>夥伴編號<input name="pid" maxlength="10" placeholder="BL1001，還沒有可留空" autocapitalize="characters"></label>
<label>管理碼<input name="code" maxlength="12" type="password" autocomplete="current-password"></label>
<p class="fsec">二、刊登人（將公開）</p>
<label>刊登人身分<select name="role" required><option value="">請選擇</option><option>不動產經紀人</option><option>不動產營業員</option><option>地主自售</option></select></label>
<label>姓名<input name="name" required maxlength="20" autocomplete="name"></label>
<label class="cred">所屬經紀業名稱<input name="company" maxlength="40" placeholder="例：○○不動產經紀有限公司"></label>
<label class="cred">證照字號<input name="license" maxlength="40" placeholder="經紀人證書或營業員登錄字號"></label>
<label>手機（將公開）<input name="phone" required maxlength="12" inputmode="tel" placeholder="0912345678" autocomplete="tel"></label>
<label>LINE ID（將公開，選填）<input name="line" maxlength="40"></label>
<label class="full">Email（不公開，選填，用於下架通知）<input name="email" type="email" maxlength="80" autocomplete="email"></label>
<p class="fsec">三、物件資料</p>
<label class="full">物件標題<input name="title" required maxlength="40" placeholder="例：田中高鐵特定區旁 方正農地 臨 8 米路"></label>
<label>物件類型<select name="kind"><option>農地</option><option>建地</option><option>工業地／廠房</option><option>農舍</option><option>其他土地</option></select></label>
<label>使用分區<select name="zone"><option value="">不確定</option><option>都市計畫農業區</option><option>一般農業區</option><option>特定農業區</option><option>山坡地保育區</option><option>鄉村區</option><option>住宅區</option><option>工業區</option><option>區段徵收範圍內</option><option>其他</option></select></label>
<label>縣市<select name="county">{cty}</select></label>
<label>鄉鎮市區<input name="town" maxlength="20" placeholder="例：田中鎮"></label>
<label>地段（不需地號）<input name="section" maxlength="30" placeholder="例：○○段"></label>
<label>產權<select name="own"><option>單獨所有</option><option>持分</option><option>不確定</option></select></label>
<label>面積（坪）<input name="area" type="number" min="0" step="0.01"></label>
<label>總價（萬元）<input name="total" type="number" min="0" step="1"></label>
<label>單價（萬元/坪）<input name="price" type="number" min="0" step="0.01"></label>
<label>臨路<input name="road" maxlength="20" placeholder="例：臨 8 米路"></label>
<label class="full">鄰近的開發案<select name="project"><option value="">— 不指定 —</option>{opts}</select></label>
<label class="full">物件說明（將公開）<textarea name="desc" maxlength="300" placeholder="現況、水電、可否建農舍、開發階段、優缺點…請勿填寫地號與屋主個資"></textarea></label>
<input type="hidden" name="action" value="listing"><input type="hidden" name="type" value="從業人員刊登">
<div class="hp" aria-hidden="true"><label>請勿填寫<input name="website" tabindex="-1" autocomplete="off"></label></div>
<label class="full cred" style="font-weight:400;display:flex;gap:10px;align-items:flex-start"><input type="checkbox" name="contract" style="min-height:auto;margin-top:5px"> 所屬經紀業已與委託人簽訂委託契約書。</label>
<label class="full" style="font-weight:400;display:flex;gap:10px;align-items:flex-start"><input type="checkbox" name="agree" required style="min-height:auto;margin-top:5px"> {e(AGREE_L)}</label>
<div class="full chips"><button class="btn acc" type="submit" id="Pbtn">免費刊登上架</button><a class="btn" href="/listings/">先看已刊登物件</a></div>
<div class="full formmsg" id="Pmsg" hidden></div>
</form></div>
<div id="demand" class="pane" hidden>
<div class="risk" style="margin-bottom:14px"><b>只填條件，不填客戶個資：</b>客需公開在<a href="/listings/#needs">物件與客需</a>，其他夥伴看到後可送出配對，系統用 Email 通知您。請勿填寫買方姓名、電話或身分資料（個人資料保護法）。</div>
<form class="card form" id="DF" novalidate>
<label>夥伴編號<input name="pid" required maxlength="10" placeholder="BL1001" autocapitalize="characters"></label>
<label>管理碼<input name="code" required maxlength="12" type="password" autocomplete="current-password"></label>
<label>需求類型<select name="kind"><option>農地</option><option>建地</option><option>工業地／廠房</option><option>農舍</option><option>其他土地</option></select></label>
<label>用途<select name="purpose"><option value="">不指定</option><option>長期持有・卡位</option><option>領回抵價地</option><option>自用・農舍</option><option>建廠</option><option>建商推案</option><option>其他</option></select></label>
<label>縣市<select name="county">{cty}</select></label>
<label>鄉鎮市區（選填）<input name="town" maxlength="20"></label>
<label class="full">鄰近開發案（選填）<select name="project"><option value="">— 不指定 —</option>{opts}</select></label>
<label>面積下限（坪）<input name="areaMin" type="number" min="0"></label>
<label>面積上限（坪）<input name="areaMax" type="number" min="0"></label>
<label>單價上限（萬元/坪）<input name="budget" type="number" min="0" step="0.1"></label>
<label>總價上限（萬元）<input name="totalMax" type="number" min="0"></label>
<label class="full">條件說明<textarea name="desc" maxlength="300" placeholder="例：須臨路 6 米以上、可接受區段徵收範圍內、希望 3 個月內成交"></textarea></label>
<input type="hidden" name="action" value="demand">
<div class="full chips"><button class="btn acc" type="submit" id="Dbtn">登錄客需</button><a class="btn" href="/partners/#join">還不是夥伴？先登錄</a></div>
<div class="full formmsg" id="Dmsg" hidden></div>
</form></div>
<div id="ask" class="pane" hidden>
<form class="card form" id="F" novalidate>
<div class="full seg" role="radiogroup" aria-label="需求類型"><label><input type="radio" name="type" value="地主找夥伴" checked> 我是地主，想找在地夥伴協助</label><label><input type="radio" name="type" value="買方找夥伴"> 我想買地</label><label><input type="radio" name="type" value="聯絡平台"> 聯絡平台・提供情報</label></div>
<label>您的稱呼<input name="name" required maxlength="30" autocomplete="name"></label>
<label>聯絡電話<input name="phone" required maxlength="20" inputmode="tel" autocomplete="tel"></label>
<label>LINE ID（選填）<input name="line" maxlength="40"></label>
<label>Email（選填）<input name="email" type="email" maxlength="80" autocomplete="email"></label>
<label>縣市<select name="county">{cty}</select></label>
<label>鄉鎮市區<input name="town" maxlength="20" placeholder="例：田中鎮"></label>
<label>地段（選填）<input name="section" maxlength="60"></label>
<label>面積（坪，可估）<input name="area" type="number" min="0" step="1"></label>
<label class="full">鄰近的開發案（選填）<select name="project"><option value="">— 不指定 —</option>{opts}</select></label>
<label class="full">說明<textarea name="message" maxlength="600" placeholder="現況、期望價格或預算、用途；提供情報請附來源"></textarea></label>
<input type="hidden" name="action" value="lead"><input type="hidden" name="page">
<div class="hp" aria-hidden="true"><label>請勿填寫<input name="website" tabindex="-1" autocomplete="off"></label></div>
<label class="full" style="font-weight:400;display:flex;gap:10px;align-items:flex-start"><input type="checkbox" name="agree" required style="min-height:auto;margin-top:5px"> 我已閱讀<a href="/legal/#privacy" target="_blank">隱私權告知</a>，同意{e(CFG.get('operator', BRAND))}蒐集以上資料以處理本次需求。</label>
<label class="full" style="font-weight:400;display:flex;gap:10px;align-items:flex-start"><input type="checkbox" name="consent3" style="min-height:auto;margin-top:5px"> 同意平台將我的稱呼、電話與需求提供給該縣市 1–3 位已核對身分的登錄夥伴（合法經紀業之經紀人員），由其與我聯繫。平台不收費、不參與交易。</label>
<div class="full chips"><button class="btn acc" type="submit" id="Fbtn">送出</button></div>
<div class="full formmsg" id="Fmsg" hidden></div>
</form></div></div></section>
<script>(()=>{{{JSH}
const q=new URLSearchParams(location.search);const PC={json.dumps({p['id']: p['county'] for p in P}, ensure_ascii=False)};
for(const f of document.querySelectorAll('form')){{if(f.project&&q.get('project')){{f.project.value=q.get('project');if(f.county&&PC[q.get('project')])f.county.value=PC[q.get('project')]}}else if(f.county&&q.get('county'))f.county.value=q.get('county');const a=auth();if(f.pid&&a.pid){{f.pid.value=a.pid;f.code.value=a.code}}}}
const tabs=document.querySelectorAll('.tabs a');const go=t=>{{document.querySelectorAll('.pane').forEach(p=>p.hidden=p.id!==t);tabs.forEach(a=>a.classList.toggle('on',a.dataset.t===t))}};
tabs.forEach(a=>a.addEventListener('click',ev=>{{ev.preventDefault();go(a.dataset.t);history.replaceState(null,'','#'+a.dataset.t)}}));
const F=document.getElementById('F');if(q.get('type')){{const r=[...F.type].find(x=>x.value===q.get('type'));if(r)r.checked=true;go('ask')}}if(['#demand','#ask','#self'].includes(location.hash))go(location.hash.slice(1));
F.page.value=document.referrer||'';
const msg=(el,t,ok)=>{{el.hidden=false;el.innerHTML=t;el.style.background=ok?'':'light-dark(#fff1ec,#2a1710)'}};
const send=async(form,btn,box,okText,check)=>{{form.addEventListener('submit',async ev=>{{ev.preventDefault();if(form.website&&form.website.value)return;const err=check();if(err){{msg(box,err);return}}
if(!EP){{msg(box,'功能尚未啟用。');return}}const t=btn.textContent;btn.disabled=true;btn.textContent='送出中…';
try{{const d=await api(new FormData(form));if(d.ok){{msg(box,okText(d),1);const keep=form.pid&&form.pid.value;form.reset();if(keep){{const a=auth();if(a.pid){{form.pid.value=a.pid;form.code.value=a.code}}}}if(form===P)cr()}}else msg(box,esc(d.error||'送出失敗'))}}catch(e){{msg(box,'送出失敗，請稍後再試。')}}btn.disabled=false;btn.textContent=t}})}};
const P=document.getElementById('P');const cr=()=>{{const b=['不動產經紀人','不動產營業員'].includes(P.role.value);P.querySelectorAll('.cred').forEach(x=>x.hidden=!b);P.company.required=b}};P.role.addEventListener('change',cr);cr();
send(P,document.getElementById('Pbtn'),document.getElementById('Pmsg'),d=>'已上架！約 5 分鐘內出現在 <a href="/listings/">物件與客需</a>（編號 '+esc(d.id)+'）。'+(d.points?'積分已入帳。':''),()=>{{
const ph=P.phone.value.replace(/[\s-]/g,'');P.phone.value=ph;if(!P.role.value||!P.name.value.trim()||!P.title.value.trim())return'請填寫刊登人身分、姓名與物件標題。';
if(!/^09\d{{8}}$/.test(ph))return'手機請填 09 開頭的 10 碼號碼。';if(P.company.required&&!P.company.value.trim())return'經紀人員刊登須填寫所屬經紀業名稱。';
if(P.company.required&&!P.contract.checked)return'請確認已簽訂委託契約書；未簽約前依法不得刊登廣告。';
if(P.line.value&&!/^[A-Za-z0-9._@-]{{1,40}}$/.test(P.line.value.trim()))return'LINE ID 只能包含英數字與 . _ - @。';if(!P.agree.checked)return'請勾選刊登聲明。';if(P.pid.value&&!P.code.value)return'填了夥伴編號請一併填管理碼。'}});
const DF=document.getElementById('DF');send(DF,document.getElementById('Dbtn'),document.getElementById('Dmsg'),d=>'已登錄客需（編號 '+esc(d.id)+'），+10 分。<a href="/listings/#needs">查看</a>',()=>{{if(!DF.pid.value||!DF.code.value)return'請填寫夥伴編號與管理碼。';setAuth(DF.pid.value.trim().toUpperCase(),DF.code.value.trim(),true)}});
send(F,document.getElementById('Fbtn'),document.getElementById('Fmsg'),()=>'已收到，平台會盡快處理。',()=>{{if(!F.name.value.trim()||!F.phone.value.trim())return'請填寫稱呼與聯絡電話。';if(!F.agree.checked)return'請勾選同意隱私權告知。'}});
}})()</script>"""
write('/submit/', page('/submit/', f'刊登物件、登錄客需：區段徵收從業人員免費刊登｜{BRAND}', '不動產經紀人、營業員與地主可免費刊登區段徵收周邊農地、建地與廠房；登錄夥伴可登錄客需並與同業配對。地主與買方也可留下需求，由在地已核對夥伴聯繫。', form, [cld], active='/submit/', og=og('submit', '刊登物件・登錄客需', '經紀人員免費刊登・同業配對')), prio='0.6')

# ===== 夥伴計畫 =====
cb, cld = crumbs([('首頁', '/'), ('夥伴計畫', None)])
STEPS4 = [('登錄', '填寫身分、所屬經紀業與證照字號，取得夥伴編號與管理碼', 'people'), ('刊登', '刊登物件、登錄客需，資料越完整分數越高', 'doc'),
          ('配對', '看到符合的物件或客需就送出配對，對方收到 Email', 'map'), ('升級', '確認聯繫、合作成交、提供情報，累積積分換曝光', 'shield')]
steps_html = '<ol style="grid-template-columns:repeat(auto-fit,minmax(200px,1fr));display:grid;gap:12px;list-style:none;padding:0;margin:12px 0">' + ''.join(
    f'<li class="card" style="display:flex;flex-direction:column;gap:4px"><span class="gi" style="background:var(--field);border-radius:12px;width:44px;height:44px;display:grid;place-items:center">{IG.icon_svg(ic, 24, "#fff")}</span><b style="font-size:18px;margin-top:8px">{i + 1}. {t}</b><span class="small muted">{d}</span></li>'
    for i, (t, d, ic) in enumerate(STEPS4)) + '</ol>'
cty_cb = ''.join(f'<label><input type="checkbox" name="cty" value="{c}"> {c}</label>' for c in CTY_ALL)
PFAQ2 = [('積分可以換現金或轉讓嗎？', '不行。積分只用來決定平台內的等級與曝光權益，不可兌換現金、商品或服務報酬，也不可轉讓。這是為了避免平台涉入不動產服務報酬的分配。'),
         ('配對成交後，服務報酬怎麼分？', '由雙方所屬經紀業依同業合作契約自行約定，並依內政部報酬標準向委託人收取。平台不經手、不抽成、不分配任何報酬。'),
         ('地政士、開發業者可以登錄嗎？', '可以登錄成為夥伴、登錄客需、提供開發案情報與累積積分；但刊登出售物件限不動產經紀人員（須註明所屬經紀業）或地主自售。'),
         ('我的資料會公開哪些？', '已核對夥伴會在名錄公開姓名、身分、所屬經紀業、證照字號、服務縣市與經營階段；手機與 LINE 由您選擇是否公開。Email 與管理碼不公開。'),
         ('沒有加入夥伴可以刊登嗎？', '可以，經紀人員與地主都可以免費刊登物件；只是沒有積分，也不能登錄客需與送出配對。')]
pbody = f"""<section class="band"><div class="wrap">{hero(cb, '夥伴計畫・積分機制', '相信土地夥伴計畫', '給各縣市經營區段徵收前、中、後期的土地開發與仲介從業人員。把物件、客需和在地情報放上來，跨縣市找到同業合作；每一次刊登、配對與合作成交都會累積積分，換取更多曝光。', [('免費', '登錄與刊登'), ('4 級', '夥伴等級'), ('0 元', '平台不抽成')])}
<h2>怎麼運作</h2>{steps_html}
<h2 id="board">本月積分榜</h2><div class="chips" id="bC" style="margin:10px 0"><button class="chip on" data-v="">全台</button></div><div class="scroll"><table class="sct" id="bT"><thead><tr><th>名次</th><th>夥伴</th><th>服務縣市</th><th>等級</th><th class="n">本月</th><th class="n">累積</th></tr></thead><tbody><tr><td colspan="6" class="muted">載入中…</td></tr></tbody></table></div>
<h2>積分規則</h2><div class="scroll"><table><thead><tr><th>行為</th><th class="n">積分</th><th>說明</th></tr></thead><tbody>{''.join(f'<tr><td><b>{e(a)}</b></td><td class="n">{e(b)}</td><td class="small">{e(c)}</td></tr>' for a, b, c in PTS_ROWS)}</tbody></table></div>
<p class="note">同一夥伴每天最多刊登物件、客需各 5 筆；重複刊登、灌水配對經查證後收回積分。</p>
<h2>等級與權益</h2><div class="scroll"><table><thead><tr><th>等級</th><th class="n">累積積分</th><th>大約需要</th><th>權益</th></tr></thead><tbody>{''.join(f'<tr><td><b>{e(a)}</b></td><td class="n">{b:,}</td><td class="small">{e(c)}</td><td class="small">{e(d)}</td></tr>' for a, b, c, d in LEVELS)}</tbody></table></div>
<h2>為什麼平台不給現金獎金？</h2>
<div class="tldr"><ul>
<li><b>平台不經營仲介業務</b>：依不動產經紀業管理條例第 32 條，非經紀業而經營仲介業務者，主管機關應禁止營業並處 10–30 萬元罰鍰；內政部函釋認為是否收取報酬不是要件。所以平台只做資訊與配對工具，不居間、不收服務費。</li>
<li><b>報酬只在經紀業之間</b>：合作成交的服務報酬由雙方經紀業依合作契約與報酬標準處理（同條例第 19 條禁止收取差價或其他報酬），平台不分配。</li>
<li><b>積分不可兌現、不可轉讓，也沒有下線獎金</b>：避免成為變相介紹費或多層次傳銷。</li></ul></div>
<h2 id="dir">夥伴名錄</h2><p class="muted small">只列出平台已核對證照與所屬經紀業的夥伴。</p>
<div class="chips" id="dC" style="margin:10px 0"><button class="chip on" data-v="">全部縣市</button></div>
<div class="chips" id="dS" style="margin-bottom:12px"><button class="chip on" data-v="">全部階段</button><button class="chip" data-v="前期">前期</button><button class="chip" data-v="中期">中期</button><button class="chip" data-v="後期">後期</button></div>
<div class="pgrid" id="dG"><p class="muted">載入中…</p></div>
<h2 id="join">登錄成為夥伴</h2>
<form class="card form" id="J" novalidate>
<p class="fsec">一、身分（核對後公開）</p>
<label>姓名<input name="name" required maxlength="20" autocomplete="name"></label>
<label>身分<select name="role" required><option value="">請選擇</option><option>不動產經紀人</option><option>不動產營業員</option><option>土地開發業者</option><option>地政士</option><option>其他相關從業人員</option></select></label>
<label>所屬經紀業／事務所／公司<input name="company" maxlength="40" placeholder="經紀人員須填所屬經紀業名稱"></label>
<label>證照字號<input name="license" maxlength="40" placeholder="經紀人證書字號或營業員登錄字號"></label>
<p class="fsec">二、經營範圍（公開）</p>
<div class="full"><b class="small">服務縣市（可複選）</b><div class="seg" id="Jc" style="margin-top:6px">{cty_cb}</div></div>
<div class="full"><b class="small">經營階段（可複選）</b><div class="seg" style="margin-top:6px"><label><input type="checkbox" name="stg" value="前期"> 前期：計畫擬定・卡位</label><label><input type="checkbox" name="stg" value="中期"> 中期：徵收・抵價地申請</label><label><input type="checkbox" name="stg" value="後期"> 後期：配地・標售・建地買賣</label></div></div>
<div class="full"><b class="small">主力物件（可複選）</b><div class="seg" style="margin-top:6px">{''.join(f'<label><input type="checkbox" name="knd" value="{k}"> {k}</label>' for k in ['農地', '抵價地', '建地', '工業地／廠房', '農舍'])}</div></div>
<label class="full">熟悉的開發案（選填，可多選；按住 Ctrl 或 ⌘）<select name="prj" multiple size="5">{opts}</select></label>
<label class="full">自我介紹（公開，選填）<textarea name="intro" maxlength="200" placeholder="例：經營田中高鐵特定區 8 年，熟悉抵價地分配與標售"></textarea></label>
<p class="fsec">三、聯絡（Email 不公開）</p>
<label>手機<input name="phone" required maxlength="12" inputmode="tel" placeholder="0912345678" autocomplete="tel"></label>
<label>LINE ID（選填）<input name="line" maxlength="40"></label>
<label class="full">Email（寄送夥伴編號、管理碼與配對通知）<input name="email" required type="email" maxlength="80" autocomplete="email"></label>
<label class="full" style="font-weight:400;display:flex;gap:10px;align-items:flex-start"><input type="checkbox" name="show" style="min-height:auto;margin-top:5px"> 在夥伴名錄公開我的手機與 LINE（不勾選則只能透過配對聯絡）</label>
<label class="full" style="font-weight:400;display:flex;gap:10px;align-items:flex-start"><input type="checkbox" name="agree" required style="min-height:auto;margin-top:5px"> 我已閱讀<a href="/legal/" target="_blank">平台規範與隱私權告知</a>，同意平台蒐集以上資料用於身分核對、夥伴名錄、配對通知與積分管理；並了解積分不可兌換現金或轉讓。</label>
<input type="hidden" name="counties"><input type="hidden" name="stages"><input type="hidden" name="kinds"><input type="hidden" name="projects"><input type="hidden" name="action" value="register">
<div class="hp" aria-hidden="true"><label>請勿填寫<input name="website" tabindex="-1" autocomplete="off"></label></div>
<div class="full chips"><button class="btn acc" type="submit" id="Jb">登錄</button><a class="btn" href="/partners/manage/">已登錄？進入夥伴後台</a></div>
<div class="full formmsg" id="Jm" hidden></div></form>
<h2>常見問題</h2>{''.join(f'<h3>{e(a)}</h3><p>{e(b)}</p>' for a, b in PFAQ2)}
</div></section>
<script>(()=>{{{JSH}
const J=document.getElementById('J'),Jm=document.getElementById('Jm'),Jb=document.getElementById('Jb');
const vals=n=>[...J.querySelectorAll(`[name=${{n}}]:checked`)].map(x=>x.value).join('、');
J.addEventListener('submit',async ev=>{{ev.preventDefault();if(J.website.value)return;J.counties.value=vals('cty');J.stages.value=vals('stg');J.kinds.value=vals('knd');J.projects.value=[...J.prj.selectedOptions].map(o=>o.value).join(',');
const ph=J.phone.value.replace(/[\s-]/g,'');J.phone.value=ph;const m=(t,ok)=>{{Jm.hidden=false;Jm.innerHTML=t;Jm.style.background=ok?'':'light-dark(#fff1ec,#2a1710)'}};
const br=['不動產經紀人','不動產營業員'].includes(J.role.value);
if(!J.name.value.trim()||!J.role.value)return m('請填寫姓名與身分。');if(br&&(!J.company.value.trim()||!J.license.value.trim()))return m('經紀人員請填寫所屬經紀業名稱與證照字號。');
if(!J.counties.value)return m('請至少選一個服務縣市。');if(!/^09\d{{8}}$/.test(ph))return m('手機請填 09 開頭的 10 碼號碼。');if(!J.email.value.includes('@'))return m('請填寫 Email。');if(!J.agree.checked)return m('請勾選同意。');
const fd=new FormData(J);['cty','stg','knd','prj'].forEach(k=>fd.delete(k));Jb.disabled=true;Jb.textContent='登錄中…';
try{{const d=await api(fd);if(d.ok){{setAuth(d.pid,d.code,true);m(`登錄成功！您的夥伴編號 <b>${{esc(d.pid)}}</b>，管理碼 <b>${{esc(d.code)}}</b>（已寄到您的 Email，也記在這台裝置）。平台核對證照後會公開您的名錄並給 100 分。<br><a class="btn acc" style="margin-top:8px" href="/partners/manage/">進入夥伴後台</a>`,1);J.reset()}}else m(esc(d.error||'登錄失敗'))}}catch(e){{m('登錄失敗，請稍後再試。')}}Jb.disabled=false;Jb.textContent='登錄'}});
let W=[];const st={{c:'',s:'',b:''}};
const drawB=()=>{{const xs=W.filter(w=>!st.b||String(w.counties).includes(st.b)).sort((a,b)=>b.month-a.month||b.total-a.total).slice(0,10);
document.querySelector('#bT tbody').innerHTML=xs.map((w,i)=>`<tr><td>${{i+1}}</td><td><a href="#${{esc(w.pid)}}"><b>${{esc(w.name)}}</b></a><br><span class="small muted">${{esc(w.company)}}</span></td><td class="small">${{esc(w.counties)}}</td><td>${{esc(w.level)}}</td><td class="n">${{w.month}}</td><td class="n">${{w.total}}</td></tr>`).join('')||'<tr><td colspan="6" class="muted">夥伴計畫剛開始，第一位上榜的就是你。</td></tr>'}};
const drawD=()=>{{const xs=W.filter(w=>(!st.c||String(w.counties).includes(st.c))&&(!st.s||String(w.stages).includes(st.s))).sort((a,b)=>b.total-a.total);
document.getElementById('dG').innerHTML=xs.map(w=>{{const lid=String(w.line||'').replace(/[^A-Za-z0-9._@-]/g,'');const pj=String(w.projects||'').split(',').filter(k=>PN[k]).map(k=>`<a href="/project/${{k}}/">${{esc(PN[k])}}</a>`).join('、');
return `<article class="pcard ucard" id="${{esc(w.pid)}}"><div><span class="tag" style="background:var(--field)">${{esc(w.level)}}</span> <span class="small muted">${{esc(w.role)}}・${{esc(w.pid)}}</span></div><h3>${{esc(w.name)}}</h3><p class="small" style="margin:0">${{esc(w.company)}}${{w.license?'・證號 '+esc(w.license):''}}</p><p class="small" style="margin:4px 0 0">服務：${{esc(w.counties)}}<br>階段：${{esc(w.stages)||'—'}}・物件：${{esc(w.kinds)||'—'}}</p>${{pj?`<p class="small" style="margin:4px 0 0">熟悉：${{pj}}</p>`:''}}${{w.intro?`<p class="small muted" style="margin:6px 0 0">${{esc(w.intro)}}</p>`:''}}<div class="chips">${{w.phone?`<a class="btn acc" href="tel:${{esc(w.phone)}}">撥打 ${{esc(w.phone)}}</a>`:''}}${{lid?`<a class="btn" style="background:#06c755;color:#fff;border:0" href="https://line.me/R/ti/p/~${{encodeURIComponent(lid)}}" target="_blank" rel="nofollow noopener">LINE</a>`:''}}</div><p class="note" style="margin:6px 0 0">累積 ${{w.total}} 分・登錄 ${{esc(w.ts)}}</p></article>`}}).join('')||'<p class="muted" style="grid-column:1/-1">目前還沒有已核對的夥伴。<a href="#join">成為第一位</a>。</p>'}};
getj('partners').then(a=>{{W=a;const cs=[...new Set(W.flatMap(w=>String(w.counties||'').split('、')).filter(Boolean))];
for(const id of ['bC','dC'])document.getElementById(id).innerHTML+=cs.map(c=>`<button class="chip" data-v="${{esc(c)}}">${{esc(c)}}</button>`).join('');drawB();drawD();if(location.hash.startsWith('#BL')){{const t=document.getElementById(location.hash.slice(1));if(t)t.scrollIntoView()}}}});
for(const [id,k,f] of [['bC','b',drawB],['dC','c',drawD],['dS','s',drawD]])document.getElementById(id).addEventListener('click',ev=>{{const b=ev.target.closest('[data-v]');if(!b)return;st[k]=b.dataset.v;b.parentNode.querySelectorAll('.chip').forEach(c=>c.classList.toggle('on',c===b));f()}});
}})()</script>"""
write('/partners/', page('/partners/', f'區段徵收從業人員夥伴計畫：登錄、配對與積分規則｜{BRAND}', '給各縣市經營區段徵收前、中、後期的經紀人、營業員與土地開發業者：免費登錄、刊登物件與客需、跨縣市配對，依公開積分規則升級換曝光；平台不抽成、不經手服務報酬。',
                          pbody, [cld, {'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [{'@type': 'Question', 'name': a, 'acceptedAnswer': {'@type': 'Answer', 'text': b}} for a, b in PFAQ2]}],
                          active='/partners/', og=og('partners', '相信土地夥伴計畫', '登錄・刊登・配對・積分升級')), prio='0.8')

# ===== 夥伴後台 =====
cb, cld = crumbs([('首頁', '/'), ('夥伴計畫', '/partners/'), ('夥伴後台', None)])
mbody = f"""<section class="band"><div class="wrap" style="max-width:980px">{hero(cb, '夥伴後台', '夥伴後台', '查看積分、續刊或下架物件、結案客需，並確認收到的配對。')}
<form class="card form" id="A"><label>夥伴編號<input name="pid" required maxlength="10" autocapitalize="characters"></label><label>管理碼<input name="code" required type="password" maxlength="12" autocomplete="current-password"></label>
<label class="full" style="font-weight:400;display:flex;gap:8px;align-items:center"><input type="checkbox" name="keep" checked style="min-height:auto"> 在這台裝置記住我</label>
<div class="full chips"><button class="btn acc" id="Ab">登入</button><a class="btn" href="/partners/#join">還沒登錄</a></div><div class="full formmsg" id="Am" hidden></div></form>
<div id="V" hidden></div></div></section>
<script>(()=>{{{JSH}
const A=document.getElementById('A'),V=document.getElementById('V'),Am=document.getElementById('Am');let cred={{}};
const tbl=(h,rows)=>`<div class="scroll"><table class="sct"><thead><tr>${{h.map(x=>`<th>${{x}}</th>`).join('')}}</tr></thead><tbody>${{rows.join('')||`<tr><td colspan="${{h.length}}" class="muted">尚無資料</td></tr>`}}</tbody></table></div>`;
const btn=(op,id,t,c='')=>`<button class="btn ${{c}}" style="min-height:32px;padding:4px 10px;font-size:13px" data-op="${{op}}" data-id="${{esc(id)}}">${{t}}</button>`;
const render=d=>{{const m=d.me;const lv=d.total>=3000?'開發案達人':d.total>=1000?'區域專家':d.total>=300?'在地夥伴':'見習夥伴';const nx=[[300,'在地夥伴'],[1000,'區域專家'],[3000,'開發案達人']].find(x=>d.total<x[0]);
V.innerHTML=`<div class="scard"><div class="sc-top"><div><span class="small muted">${{esc(m.pid)}}・${{esc(m.role)}}</span><b>${{esc(m.name)}}</b></div><div><span class="small muted">累積積分</span><b style="color:var(--post)">${{d.total}}</b></div><div class="sc-q t-post">${{lv}}</div></div><p class="small" style="margin:8px 0 0">${{esc(m.company)}}・服務 ${{esc(m.counties)}}・狀態 <b>${{esc(m.status)}}</b>${{m.status==='待核對'?'（平台核對證照後公開名錄並給 100 分）':''}}${{nx?`・再 ${{nx[0]-d.total}} 分升級「${{nx[1]}}」`:''}}</p><div class="chips" style="margin-top:10px"><a class="btn acc" href="/submit/#self">刊登物件</a><a class="btn" href="/submit/#demand">登錄客需</a><a class="btn" href="/listings/#needs">找客需配對</a><button class="btn" id="Lo">登出</button></div></div>
<h2>收到與送出的配對</h2>`+tbl(['時間','對象','標的','訊息','狀態',''],d.matches.map(x=>`<tr><td class="small">${{esc(x.ts)}}<br>${{x.mine?'我送出':'收到'}}</td><td class="small"><b>${{esc(x.other.name||'')}}</b><br>${{esc(x.other.company||'')}}<br>${{x.other.phone?`<a href="tel:${{esc(x.other.phone)}}">${{esc(x.other.phone)}}</a>`:''}}</td><td class="small"><a href="/listings/#${{esc(x.ref)}}">${{esc(x.ref)}}</a>${{x.ref2?'<br>對應 '+esc(x.ref2):''}}</td><td class="small">${{esc(x.msg)}}</td><td class="small">${{esc(x.status)}}</td><td>${{!x.mine&&x.status==='待回覆'?btn('confirm',x.id,'確認已聯繫','acc'):''}}${{x.status!=='待回覆'&&x.status!=='合作成交'&&!x.dealMine?btn('deal',x.id,'回報合作成交'):''}}</td></tr>`))+
`<h2>我的物件</h2>`+tbl(['編號','標題','狀態','最後確認在售',''],d.listings.map(x=>`<tr><td class="small"><a href="/listings/#${{esc(x.id)}}">${{esc(x.id)}}</a></td><td>${{esc(x.title)}}</td><td class="small">${{x.expired&&x.status==='上架'?'已到期':esc(x.status)}}</td><td class="small">${{esc(x.renew)}}</td><td>${{x.status==='上架'||x.expired?btn('renew',x.id,'仍在售・續刊'):''}}${{x.status==='上架'?btn('sold',x.id,'已成交下架','acc')+btn('off',x.id,'下架'):''}}</td></tr>`))+
`<h2>我的客需</h2>`+tbl(['編號','條件','狀態',''],d.demands.map(x=>`<tr><td class="small"><a href="/listings/#${{esc(x.id)}}">${{esc(x.id)}}</a></td><td>${{esc(x.county+x.town)}} 找${{esc(x.kind)}}</td><td class="small">${{esc(x.status)}}</td><td>${{x.status==='開放'?btn('close',x.id,'結案'):''}}</td></tr>`))+
`<h2>積分紀錄</h2>`+tbl(['日期','積分','原因','關聯'],d.log.map(x=>`<tr><td class="small">${{esc(x.ts)}}</td><td class="n"><b>${{+x.pts>0?'+':''}}${{esc(x.pts)}}</b></td><td>${{esc(x.reason)}}</td><td class="small">${{esc(x.ref)}}</td></tr>`))+
'<p class="note">成交或委託終止請立即按「已成交下架」，售出未下架屬廣告不實（不動產經紀業管理條例第 21 條）。規則見<a href="/partners/">夥伴計畫</a>。</p>';V.hidden=false;A.hidden=true;
document.getElementById('Lo').onclick=()=>{{setAuth('','',false);location.reload()}}}};
const load=async()=>{{Am.hidden=false;Am.textContent='登入中…';try{{const d=await api(Object.assign({{action:'me'}},cred));if(d.ok){{Am.hidden=true;render(d)}}else{{Am.textContent=d.error||'登入失敗';A.hidden=false;V.hidden=true}}}}catch(e){{Am.textContent='連線失敗，請稍後再試。'}}}};
A.addEventListener('submit',ev=>{{ev.preventDefault();cred={{pid:A.pid.value.trim().toUpperCase(),code:A.code.value.trim()}};setAuth(cred.pid,cred.code,A.keep.checked);load()}});
V.addEventListener('click',async ev=>{{const b=ev.target.closest('[data-op]');if(!b)return;if(b.dataset.op==='deal'&&!confirm('確認此配對已由雙方經紀業合作成交？雙方都回報後各得 100 分。'))return;b.disabled=true;
try{{const d=await api(Object.assign({{action:'update',op:b.dataset.op,id:b.dataset.id}},cred));if(!d.ok)alert(d.error||'操作失敗');}}catch(e){{}}load()}});
const a=auth();if(a.pid){{cred=a;A.pid.value=a.pid;A.code.value=a.code;load()}}
}})()</script>"""
write('/partners/manage/', page('/partners/manage/', f'夥伴後台｜{BRAND}', '相信土地夥伴後台：積分、物件續刊與下架、客需與配對確認。', mbody, [cld], active='/partners/', robots='noindex,follow'), sitemap=False)

# ===== 平台規範與隱私權告知 =====
cb, cld = crumbs([('首頁', '/'), ('平台規範與隱私權告知', None)])
OPN = e(CFG.get('operator', BRAND)) + (f'（營運人：{e(CFG["operator_person"])}）' if CFG.get('operator_person') else '')
LAWS = [('不動產經紀業管理條例', 'https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0060066'), ('個人資料保護法', 'https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=I0050021'),
        ('公平交易法', 'https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=J0150002')]
legal = f"""<section class="band"><div class="wrap article" style="max-width:880px">{hero(cb, '平台規範', '平台規範與隱私權告知', f'{BRAND}是全台區段徵收與土地開發的資訊整理與從業人員協作平台。以下說明平台定位、刊登規範、積分條款與個人資料的蒐集利用。')}
<h2>一、平台定位</h2><ul>
<li>{e(BRAND)}<b>不經營不動產仲介或代銷業務</b>：不與委託人簽訂委託契約、不居間或代理買賣、不收取或分配任何服務報酬。依不動產經紀業管理條例第 4、5、32 條，經營仲介業務須為經許可之經紀業；平台只提供資訊整理、刊登版位與夥伴配對工具。</li>
<li>物件、客需與夥伴資料由刊登人及其所屬經紀業提供並負法律責任；平台未查證其內容，不擔保正確性、完整性或交易結果。</li>
<li>開發案進度、行情與評分為公開資料整理與一般性分析，不構成投資建議；請以主管機關公告、謄本與實地查證為準。</li></ul>
<h2>二、刊登規範</h2><ul>
<li><b>經紀人員刊登物件</b>：須所屬經紀業已與委託人簽訂委託契約書後方得刊登，內容應與事實相符，並註明經紀業名稱（第 21 條第 1、2 項）；經紀業刊登之廣告稿依第 22 條應由經紀人簽章，請依所屬經紀業內部流程辦理。</li>
<li><b>地主自售</b>：限所有權人或經其同意者刊登，並標示為地主自售。</li>
<li>成交、委託終止或價格變動時，刊登人應立即下架或更正；售出未下架屬廣告不實。物件上架 {LIST_DAYS_TXT}後自動下架，可於夥伴後台續刊。</li>
<li>不得刊登：未經委託之物件、虛偽或引人錯誤之價格、面積、分區或開發資訊（公平交易法第 21 條）、他人個人資料（地號以外之屋主姓名電話等）、與土地無關之商品。</li>
<li>客需僅可填寫條件，不得填寫買方姓名、電話或身分資料。</li>
<li>經回報或查證違反規範者，平台得逕行下架、扣除積分或停權。<a href="/listings/">物件頁</a>每筆皆有「回報」功能。</li></ul>
<h2>三、夥伴與積分條款</h2><ul>
<li>夥伴登錄免費。經紀人員須填寫所屬經紀業名稱與證照字號，平台核對後公開於夥伴名錄。</li>
<li>積分僅用於平台內等級與曝光權益，<b>不得兌換現金、商品或服務報酬，不得轉讓</b>；平台不設推薦下線獎金。</li>
<li>夥伴間合作成交之服務報酬，由雙方所屬經紀業依合作契約及內政部報酬標準自行處理，平台不經手、不分配（第 19 條）。</li>
<li>以不實刊登、重複或虛假配對取得之積分，平台得收回；積分規則調整時公告於<a href="/partners/">夥伴計畫</a>頁。</li></ul>
<h2 id="privacy">四、隱私權告知（個人資料保護法第 8 條）</h2>
<div class="scroll"><table><tbody>
<tr><td><b>蒐集者</b></td><td>{OPN}</td></tr>
<tr><td><b>蒐集目的</b></td><td>夥伴身分核對與名錄、物件與客需刊登、配對通知、積分管理、地主與買方需求轉介、平台聯繫與資訊安全。</td></tr>
<tr><td><b>個人資料類別</b></td><td>姓名、手機、LINE ID、Email、所屬經紀業或事務所、證照字號、服務縣市、表單內您提供的物件或需求說明。</td></tr>
<tr><td><b>利用期間、地區、對象與方式</b></td><td>期間：至您請求刪除或平台終止服務為止，物件下架後保存 1 年以備查證。地區：臺灣，資料存放於 Google 雲端服務（可能位於境外伺服器）。對象：平台；標示「將公開」之欄位公開於網站；需求轉介經您勾選同意後提供給 1–3 位已核對夥伴。方式：電子檔案處理、網站公開、Email 通知。</td></tr>
<tr><td><b>您的權利</b></td><td>依個資法第 3 條，您可請求查詢、閱覽、製給複本、補充或更正、停止蒐集處理利用、刪除。請透過<a href="{e(CFG.get('operator_contact', '/submit/'))}">聯絡平台</a>表單提出。</td></tr>
<tr><td><b>不提供的影響</b></td><td>您可自由選擇是否提供；未提供必填欄位將無法完成登錄、刊登或需求轉介。</td></tr></tbody></table></div>
<h2>五、法源</h2><ul>{''.join(f'<li><a href="{u}" target="_blank" rel="noopener">{t}</a>（全國法規資料庫）</li>' for t, u in LAWS)}</ul>
<p class="note">本規範依撰寫時之法規整理，非法律意見；法規如有修正以最新條文為準。最後更新：{TODAY}。</p></div></section>"""
write('/legal/', page('/legal/', f'平台規範與隱私權告知｜{BRAND}', f'{BRAND}平台定位、物件刊登規範（不動產經紀業管理條例第 21 條）、夥伴積分條款與個人資料保護法第 8 條告知事項。', legal, [cld]), prio='0.3')

# ===== 關於 =====
cb, cld = crumbs([('首頁', '/'), ('關於與免責聲明', None)])
write('/about/', page('/about/', f'關於{BRAND}與免責聲明', f'{BRAND}是給各縣市區段徵收與土地開發從業人員的資訊與協作平台。',
                      f'<section class="band"><div class="wrap article" style="max-width:860px">{cb}<h1>關於{e(BRAND)}</h1>'
                      f'<p>{e(BRAND)}是給各縣市經營區段徵收前、中、後期的土地開發與仲介從業人員使用的資訊與協作平台。我們整理全台 {len(P)} 個區段徵收、特定區、新訂擴大都市計畫與產業園區的政府出處、進度、實價登錄行情與可行性風險評分，每月更新；夥伴可以刊登物件、登錄客需、跨縣市配對，並依公開的<a href="/partners/">積分規則</a>累積等級與曝光。</p>'
                      f'<p>{broker_line()}</p>'
                      f'<h2>聯絡平台</h2><ul>{contact_html()}</ul>'
                      '<h2>免責聲明</h2><p>本網站內容為資訊整理與一般性分析，不構成投資建議。開發案範圍、期程、分區與價格請以主管機關公告、都市計畫書圖、土地登記謄本與實價登錄為準。評分為平台初步判斷，可能與實際情況不同。物件與客需由刊登人負責，平台未查證內容、不參與交易。</p>'
                      '<p>新聞連結指向原始媒體，著作權屬原媒體所有，本站僅摘要重點並附原文連結。</p></div></section>', [cld], active=None), prio='0.3')


# ===== 互動工具（原單頁應用） =====
app = open(D('src/app.html'), encoding='utf-8').read()


def rep(a, b, cnt=1):
    global app
    assert app.count(a) >= 1, a[:60]
    app = app.replace(a, b, cnt)


rep('<meta name="viewport" content="width=device-width,initial-scale=1">', f'<meta name="viewport" content="width=device-width,initial-scale=1">\n<meta name="robots" content="noindex,follow">\n<link rel="canonical" href="{SITE}/tools/">\n<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">')
app = re.sub(r'<title>.*?</title>', f'<title>互動工具：開發地圖、潛力報告、價差試算｜{BRAND}</title>', app, count=1)
rep('<a class="logo" href="#home">', '<a class="logo" href="/">')
app = re.sub(r'<a class="logo" href="/"><svg.*?</svg>', lambda m: '<a class="logo" href="/">' + LOGO, app, count=1, flags=re.S)
app = app.replace('<b>地未來</b>', '<b>' + BRAND + '</b>')
rep('<a href="#home">首頁</a>', '<a href="/">← 網站首頁</a><a href="#home">工具首頁</a>')
rep('<a href="#post">我要刊登</a>', '<a href="/submit/">刊登物件</a>')
h0 = app.index('<header>'); h1 = app.index('</header>', h0) + len('</header>')
TOOLNAV = '<div class="band" style="padding-top:18px;padding-bottom:0"><div class="wrap"><div class="chips" role="tablist" aria-label="工具"><a class="chip" style="display:inline-flex;align-items:center;text-decoration:none" href="#map">開發地圖</a><a class="chip" style="display:inline-flex;align-items:center;text-decoration:none" href="#report">潛力報告</a><a class="chip" style="display:inline-flex;align-items:center;text-decoration:none" href="#calc">價差試算</a><a class="chip" style="display:inline-flex;align-items:center;text-decoration:none" href="#listings">物件列表</a></div></div></div>'
app = app[:h0] + site_header(None) + TOOLNAV + app[h1:]
app = app.replace("const h=(location.hash||'#home').slice(1);let v=VIEWS.includes(h)?h:'home';", "const h=(location.hash||'#map').slice(1);let v=VIEWS.includes(h)?h:'map';")
app = app.replace("document.querySelectorAll('#nav a')", "document.querySelectorAll('.chips[role=tablist] a')")
a0 = app.index('<!-- 刊登 -->'); a1 = app.index('<!-- 徵收與重劃 -->')
app = app[:a0] + '<section class="view band" id="v-post"><div class="wrap"><h2>刊登物件</h2><p class="muted">刊登物件與登錄客需請使用網站刊登頁。</p><a class="btn acc" href="/submit/">前往刊登頁</a><div id="myListings"></div></div></section>\n' + app[a1:]
d0 = app.index('const DEMO=['); d1 = app.index('];', d0)
app = app[:d0] + 'const DEMO=[' + app[d1:]
b0 = app.index('/* 資料庫：會員刊登與詢問 */'); b1 = app.index('function renderMine(')
b2 = app.index('\n', b1)
app = app[:b0] + """/* 物件資料：讀取 /data/listings.json */
function renderMine(){}
async function initDb(){try{const r=await fetch('/data/listings.json',{cache:'no-store'});const a=await r.json();MEMBER=(Array.isArray(a)?a:[]).filter(it=>it&&isFinite(+it.lat)&&isFinite(+it.lng)&&+it.area>0).map(it=>({...it,id:String(it.id||'')}));$('#dbNote').textContent=MEMBER.length?`目前上架 ${MEMBER.length} 筆。`:'物件請到「物件與客需」頁查看。';refresh()}catch(e){$('#dbNote').textContent='物件資料暫時無法載入。'}}""" + app[b2:]
rep("$('#pCounty').innerHTML=counties.map(c=>`<option>${c}</option>`).join('');", '')
app = app.replace('<a href="${esc(u)}">', '<a href="${esc(u)}" target="_blank" rel="nofollow noopener noreferrer">').replace('<a href="${esc(p.src)}">', '<a href="${esc(p.src)}" target="_blank" rel="nofollow noopener noreferrer">')
rep("fetch('news.json'", "fetch('/data/news.json'")
rep("'<span class=\"tag\" style=\"background:var(--rice);color:#1b2a12\">會員刊登</span>'", "'<span class=\"tag\" style=\"background:var(--rice);color:#1b2a12\">委託物件</span>'")
rep('${l.demo?\'<p class="note">示範物件，數字僅供展示功能，並非真實委託。</p>\':`<p class="note">由會員刊登，平台未審核。聯絡：${esc(l.contact)}</p>`}',
    '<p class="note">物件由刊登人負責，資訊以現況與謄本為準。</p>')
i0 = app.index('<div class="card" style="margin-top:16px"><h3>對這塊地有興趣？</h3>'); i1 = app.index('</div></div></div>`;', i0)
app = app[:i0] + '<div class="card" style="margin-top:16px"><h3>對這塊地有興趣？</h3><a class="btn acc" href="/submit/?listing=${encodeURIComponent(l.id)}">填寫詢問表單</a>' + app[i1:]
rep('每筆物件會自動算出離最近開發案的距離。標「示範」的物件只用來展示功能；標「會員刊登」的物件由刊登者提供，平台尚未審核，交易前請自行查證謄本與地籍圖。',
    '每筆物件會自動算出離最近開發案的距離與潛力分數。物件資訊以現況與謄本為準。')
os.makedirs(D('dist/tools'), exist_ok=True)
open(D('dist/tools/index.html'), 'w', encoding='utf-8').write(app)

# ===== 404 / robots / sitemap / CNAME =====
open(D('dist/404.html'), 'w', encoding='utf-8').write(page('/404.html', f'找不到頁面｜{BRAND}', '找不到這個頁面。', '<section class="band"><div class="wrap"><h1>找不到這個頁面</h1><p class="muted">頁面可能已移動。</p><a class="btn pri" href="/">回首頁</a> <a class="btn" href="/projects/">看全部開發案</a></div></section>', robots='noindex', active=None))
open(D('dist/robots.txt'), 'w').write(f'User-agent: *\nAllow: /\nDisallow: /tools/\n\nSitemap: {SITE}/sitemap.xml\n')
sm = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
for path, lm, pr in PAGES:
    sm += f'<url><loc>{SITE}{quote(path)}</loc><lastmod>{(lm or TODAY)[:10]}</lastmod><priority>{pr}</priority></url>\n'
open(D('dist/sitemap.xml'), 'w', encoding='utf-8').write(sm + '</urlset>\n')
open(D('dist/CNAME'), 'w').write(SITE.split('://')[1] + '\n')
for _vf in os.listdir(D('src/verify')) if os.path.isdir(D('src/verify')) else []:
    shutil.copy(D('src/verify', _vf), D('dist', _vf))

# ===== 社群分享圖 =====
if os.path.exists(D('src/og.png')):
    shutil.copy(D('src/og.png'), D('dist/assets/og.png'))
else:
  try:
      from PIL import Image, ImageDraw, ImageFont
      font = '/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc'
      if not os.path.exists(font):
          import glob
          font = (glob.glob('/usr/share/fonts/**/NotoSansCJK*Bold*.tt*', recursive=True) + glob.glob('/usr/share/fonts/**/NotoSansCJK*.tt*', recursive=True))[0]
      im = Image.new('RGB', (1200, 630), '#1d4a33'); dr = ImageDraw.Draw(im)
      dr.rectangle([0, 560, 1200, 630], fill='#e8d36a')
      for i in range(6): dr.line([(760 + i * 70, 60), (760 + i * 70, 520)], fill='#2b5c42', width=3)
      for j in range(7): dr.line([(760, 60 + j * 76), (1110, 60 + j * 76)], fill='#2b5c42', width=3)
      dr.ellipse([900, 230, 980, 310], fill='#d4502a')
      F1 = ImageFont.truetype(font, 92); F2 = ImageFont.truetype(font, 40); F3 = ImageFont.truetype(font, 30)
      dr.text((70, 120), BRAND, font=F1, fill='#f2f7f3')
      dr.text((70, 250), '全台農地開發潛力平台', font=F2, fill='#e8d36a')
      dr.text((70, 320), f'{len(P)} 個區段徵收・特定區進度', font=F3, fill='#f2f7f3')
      dr.text((70, 365), '每月更新最新消息', font=F3, fill='#f2f7f3')
      dr.text((70, 578), SITE.split('://')[1], font=F3, fill='#1d4a33')
      im.save(D('dist/assets/og.png'), optimize=True); shutil.copy(D('dist/assets/og.png'), D('src/og.png'))
  except Exception as ex:
      print('og.png 產生失敗：', ex)

# ===== 每頁專屬分享圖（SEO／社群預覽） =====
try:
    from PIL import Image, ImageDraw, ImageFont
    import glob, textwrap
    _f = '/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc'
    if not os.path.exists(_f):
        _f = (glob.glob('/usr/share/fonts/**/NotoSansCJK*Bold*.tt*', recursive=True) + glob.glob('/usr/share/fonts/**/NotoSansCJK*.tt*', recursive=True) + glob.glob('/usr/share/fonts/**/*CJK*.tt*', recursive=True))[0]
    FB, FS, FT = ImageFont.truetype(_f, 64), ImageFont.truetype(_f, 34), ImageFont.truetype(_f, 28)
    os.makedirs(D('dist/assets/og'), exist_ok=True)
    def _wrap(dr, s, font, width):
        lines, cur = [], ''
        for ch in s:
            if dr.textlength(cur + ch, font=font) > width: lines.append(cur); cur = ch
            else: cur += ch
        return lines + [cur]
    for slug, (title, sub, col) in OGQ.items():
        im = Image.new('RGB', (1200, 630), '#1d4a33'); dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, 1200, 14], fill=col)
        for i in range(5): dr.line([(880 + i * 70, 120), (880 + i * 70, 470)], fill='#2b5c42', width=3)
        for j in range(6): dr.line([(880, 120 + j * 70), (1160, 120 + j * 70)], fill='#2b5c42', width=3)
        dr.ellipse([990, 250, 1060, 320], fill=col if col != '#1d4a33' else '#d4502a')
        dr.rounded_rectangle([70, 70, 300, 120], 10, fill='#e8d36a'); dr.text((88, 74), '相信土地', font=FT, fill='#1d4a33')
        y = 160
        for ln in _wrap(dr, title, FB, 760)[:3]:
            dr.text((70, y), ln, font=FB, fill='#f2f7f3'); y += 84
        dr.text((70, y + 16), sub[:30], font=FS, fill='#e8d36a')
        dr.rectangle([0, 560, 1200, 630], fill='#e8d36a')
        dr.text((70, 576), f'{SITE.split("://")[1]}｜全台農地開發潛力平台', font=FT, fill='#1d4a33')
        im.save(D(f'dist/assets/og/{slug}.png'), optimize=True)
    print(f'分享圖：{len(OGQ)} 張')
except Exception as ex:
    print('分享圖產生失敗：', ex)

print(f'完成：{len(PAGES)} 個頁面寫入 sitemap，輸出在 dist/')
