#!/usr/bin/env python3
"""從內政部實價登錄開放資料重算各開發案周邊農地行情，寫入 data/prices.json。

用法：python3 fetch_prices.py
由 GitHub Actions 每月執行（.github/workflows/prices.yml）。下載失敗時不覆寫既有檔案。
統計規則與 /guide/prices/ 公開的方法一致。"""
import csv, io, json, os, re, sys, datetime, statistics, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
OUTF = os.path.join(ROOT, 'data', 'prices.json')
URL = 'https://plvr.land.moi.gov.tw/DownloadSeason?season={s}&fileName={c}_lvr_land_A.csv'
# 開發案 → (縣市代碼, [鄉鎮市區])
PT = {'tyaero': ('H', ['大園區', '蘆竹區']), 'tamsui': ('F', ['淡水區']), 'fengjiang': ('F', ['五股區', '泰山區', '新莊區']),
      'puqian': ('F', ['板橋區', '中和區']), 'bitan': ('F', ['新店區']), 'ankeng': ('F', ['新店區']), 'shulin': ('F', ['樹林區']),
      'shezi': ('A', ['士林區']), 'beishike': ('A', ['北投區', '士林區']), 'taizhi': ('J', ['竹北市', '芎林鄉']), 'hsp3': ('J', ['竹東鎮', '芎林鄉']),
      'mlhsr': ('K', ['後龍鎮']), 'ylhsr': ('G', ['宜蘭市']), 'jiude': ('B', ['烏日區']), 'qianzhu': ('B', ['烏日區']), 'xinan': ('B', ['烏日區']),
      'xiatian': ('B', ['大里區']), 'tucheng': ('B', ['大里區']), 'shengang': ('B', ['神岡區']), 'tanzi': ('B', ['潭子區']),
      'chhsr': ('N', ['田中鎮']), 'ylic': ('N', ['溪湖鎮', '埔心鄉']), 'chic': ('N', ['彰化市', '和美鎮', '花壇鄉', '秀水鄉']),
      'shuiwujin': ('N', ['鹿港鎮', '秀水鄉']), 'chcity': ('N', ['彰化市']), 'erlin': ('N', ['二林鎮', '芳苑鄉']), 'zhongxing': ('M', ['南投市']),
      'mailiao': ('P', ['麥寮鄉']), 'huwei': ('P', ['虎尾鎮']), 'huwei2': ('P', ['虎尾鎮']), 'cyseat': ('Q', ['太保市', '朴子市']),
      'machouhou': ('Q', ['鹿草鄉']), 'jiabei': ('I', ['嘉義市']), 'cyind': ('I', ['嘉義市']), 'nanke': ('D', ['善化區', '新市區', '安定區']),
      'tntech': ('D', ['中西區']), 'shalun': ('D', ['歸仁區']), 'qiaotou': ('E', ['橋頭區', '燕巢區']), 'ns3': ('E', ['橋頭區', '楠梓區']),
      'dashe': ('E', ['大社區']), 'nuk': ('E', ['楠梓區']), 'k205': ('E', ['鳳山區']), 'pthsr': ('T', ['屏東市']),
      'hualien': ('U', ['花蓮市', '吉安鄉']), 'taitung': ('V', ['臺東市', '台東市'])}
BAD = re.compile('親友|特殊關係|持分|共有|地上物|法拍|畸零|道路用地|瑕疵|急買急賣|員工|政府機關|債權債務|含增建|公共設施保留地|墳墓|夾雜')


def get(season, c):
    req = urllib.request.Request(URL.format(s=season, c=c), headers={'User-Agent': 'Mozilla/5.0 believeland-prices'})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode('utf-8-sig', 'replace')


def main():
    today = datetime.date.today()
    roc = today.year - 1911
    seasons = [f'{y}S{q}' for y in range(roc - 7, roc + 1) for q in range(1, 5)]
    seasons = [s for s in seasons if (int(s[:-2]), int(s[-1])) <= (roc, (today.month - 1) // 3 + 1)]
    counties = sorted({c for c, _ in PT.values()})
    nowym = today.year * 100 + today.month
    R, ok, fail = {}, 0, 0
    try:  # 先試一檔：連不到就立刻結束，不浪費執行時間
        get(seasons[-2], 'N')
    except Exception as ex:
        print('無法連線實價登錄網站：', ex); sys.exit(1)
    from concurrent.futures import ThreadPoolExecutor
    jobs = [(c, s) for c in counties for s in seasons]
    def dl(cs):
        try: return cs, get(cs[1], cs[0])
        except Exception: return cs, None
    with ThreadPoolExecutor(6) as ex:
        got = list(ex.map(dl, jobs))
    for (c, s), txt in got:
            if txt is None:
                fail += 1
                continue
            rows = list(csv.reader(io.StringIO(txt)))
            if len(rows) < 3 or '鄉鎮市區' not in rows[0]:
                continue
            ok += 1
            H = {k: i for i, k in enumerate(rows[0])}
            g = lambda r, k: r[H[k]] if k in H and H[k] < len(r) else ''
            for r in rows[2:]:
                if g(r, '交易標的') != '土地': continue
                nonurb, urb = g(r, '非都市土地使用編定'), g(r, '都市土地使用分區')
                if not ('農牧' in nonurb or (not nonurb and '農' in urb)): continue
                if BAD.search(g(r, '備註')): continue
                try:
                    area = float(g(r, '土地移轉總面積平方公尺')); tot = float(g(r, '總價元')); d = g(r, '交易年月日')
                    ym = (int(d[:-4]) + 1911) * 100 + int(d[-4:-2])
                except Exception:
                    continue
                if area < 30 or tot <= 0 or not (201001 <= ym <= nowym) or not 1 <= ym % 100 <= 12: continue
                R.setdefault((c, g(r, '鄉鎮市區')), {})[g(r, '編號') or f'{d}{tot}{area}'] = (ym, tot / area * 3.30579, area, 1 if urb else 0)
    print(f'下載成功 {ok} 檔、失敗 {fail} 檔，有效筆數 {sum(len(v) for v in R.values())}')
    if ok < len(counties) * 8:
        print('下載不足，保留既有 data/prices.json'); sys.exit(1)
    maxym = max(v[0] for d in R.values() for v in d.values())
    # 統計截止：資料最新月份往前推 2 個月內的最後一個半年底（6 月或 12 月）
    y, m = divmod(maxym, 100)
    m -= 2
    if m <= 0: y, m = y - 1, m + 12
    end = (y, 6) if m < 12 and m >= 6 else (y, 12) if m == 12 else (y - 1, 12)
    ey, em = end
    def win(back):
        a = (ey - back - 1) * 100 + em + 1 if em == 6 else (ey - back) * 100 + 1
        b = (ey - back) * 100 + em
        return a, b
    W = {'w0': win(0), 'w1': win(1), 'w3': win(3), 'w5': win(5)}
    halves = []
    hy, hh = ey, 1 if em == 6 else 2
    for _ in range(12):
        halves.insert(0, (hy, hh)); hy, hh = (hy, 1) if hh == 2 else (hy - 1, 2)
    hr = lambda y_, h_: (y_ * 100 + (1 if h_ == 1 else 7), y_ * 100 + (6 if h_ == 1 else 12))
    med = lambda xs: round(statistics.median(xs)) if xs else 0
    def q(xs, p):
        if not xs: return 0
        xs = sorted(xs); k = (len(xs) - 1) * p; f = int(k)
        return round(xs[f] + (xs[min(f + 1, len(xs) - 1)] - xs[f]) * (k - f))
    out = {}
    for pid, (c, towns) in PT.items():
        recs = [v for t in towns for v in R.get((c, t), {}).values()]
        w = {}
        for k, (a, b) in W.items():
            xs = [v[1] for v in recs if a <= v[0] <= b]
            w[k] = [len(xs), med(xs), q(xs, .25), q(xs, .75)]
        h = []
        for y_, h_ in halves:
            a, b = hr(y_, h_); xs = [v[1] for v in recs if a <= v[0] <= b]
            h.append([len(xs), med(xs)])
        out[pid] = {'w': w, 'h': h, 'area': med([v[2] for v in recs if W['w0'][0] <= v[0] <= W['w0'][1]])}
    fmt = lambda a, b: f'{a // 100}/{a % 100:02d}–{b // 100}/{b % 100:02d}'
    meta = {'source': f'內政部不動產成交案件實際資訊資料供應系統 開放資料 {seasons[0]}–{seasons[-1]}', 'updated': today.isoformat(),
            'dataTo': f'{maxym // 100}-{maxym % 100:02d}', 'halves': [f'{y_}H{h_}' for y_, h_ in halves],
            'windows': {k: fmt(*v) for k, v in W.items()}, 'unit': '元/坪 中位數; w=[筆數,中位,P25,P75]; h=[筆數,中位]; area=面積中位數 m²'}
    json.dump({'_meta': meta, 'p': out}, open(OUTF, 'w', encoding='utf-8'), ensure_ascii=False)
    print('已寫入', OUTF, meta['windows'])


if __name__ == '__main__':
    main()
