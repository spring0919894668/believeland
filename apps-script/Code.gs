/**
 * 相信土地｜區段徵收從業人員協作平台 後端 v4
 * 貼到「Google 試算表 → 擴充功能 → Apps Script」，部署為網頁應用程式（執行身分：我；存取：所有人）。
 *
 * 試算表分頁（第一次使用時自動建立）：
 *   夥伴       從業人員登錄資料。「狀態」改成「已核對」才會公開在夥伴名錄並取得登錄積分；改「停權」即停用。
 *   自行刊登   物件。狀態：上架／成交下架／自行下架／下架（管理者）。
 *   客需       買方需求（不含客戶個資）。狀態：開放／已結案／下架。
 *   配對       夥伴之間的配對紀錄：物件↔客需、或主動聯繫。
 *   積分紀錄   每一筆加減分。總分 = 該夥伴所有紀錄加總。
 *   需求轉介   地主、買方留下的需求，由管理者轉給該縣市已核對夥伴。
 *
 * 法規設計重點：平台不經營仲介業務、不收取或分配服務報酬；積分只換平台權益，不可兌現或轉讓。
 */
const NOTIFY_EMAIL = 'spring0919894668@gmail.com';  // 管理通知信箱，留空不寄
const SITE = 'https://believeland-tw.pages.dev';
const LIST_DAYS = 90;      // 物件上架天數；夥伴可在後台續刊
const DEMAND_DAYS = 90;    // 客需開放天數

// 積分規則（與網站 /partners/ 公開的規則一致）
const PTS = {
  verify: [100, '身分核對完成'],
  listing_full: [20, '刊登完整物件'],
  listing: [10, '刊登物件'],
  renew: [5, '確認物件仍在售（續刊）'],
  sold: [30, '成交後主動下架'],
  demand: [10, '登錄客需'],
  match_send: [5, '送出配對'],
  match_ok: [30, '配對雙方確認已聯繫'],
  deal: [100, '同業合作成交（雙方回報）'],
  quick: [10, '24 小時內回覆配對'],
  intel: [50, '提供開發案情報被採用'],
  bad: [-100, '物件經查證不實'],
  stale: [-50, '已成交未下架'],
};
const CAP_DAY = 5;  // 同一夥伴每天最多刊登物件、客需各 5 筆

const SH = {
  partner: ['夥伴', [
    ['pid', '夥伴編號', 1], ['ts', '登錄時間', 1], ['role', '身分', 1], ['name', '姓名', 1], ['company', '所屬經紀業／事務所／公司', 1],
    ['license', '證照字號', 1], ['counties', '服務縣市', 1], ['stages', '經營階段', 1], ['kinds', '主力物件', 1], ['projects', '熟悉開發案', 1],
    ['intro', '自我介紹', 1], ['phone', '手機', 2], ['line', 'LINE ID', 2], ['show', '公開聯絡方式', 0], ['email', 'Email', 0],
    ['hash', '管理碼雜湊', 0], ['status', '狀態', 0], ['note', '管理備註', 0]]],
  listing: ['自行刊登', [
    ['id', '編號', 1], ['ts', '刊登時間', 1], ['role', '刊登人身分', 1], ['name', '刊登人姓名', 1],
    ['company', '所屬經紀業／事務所', 1], ['license', '證照字號', 1], ['phone', '手機', 1], ['line', 'LINE ID', 1],
    ['title', '物件標題', 1], ['kind', '物件類型', 1], ['county', '縣市', 1], ['town', '鄉鎮市區', 1], ['section', '地段', 1],
    ['zone', '使用分區', 1], ['area', '面積(坪)', 1], ['total', '總價(萬)', 1], ['price', '單價(萬/坪)', 1], ['own', '產權', 1],
    ['road', '臨路', 1], ['project', '鄰近開發案', 1], ['desc', '物件說明', 1], ['pid', '夥伴編號', 1], ['renew', '最後確認在售', 1],
    ['email', 'Email(不公開)', 0], ['status', '狀態', 0], ['note', '管理備註', 0]]],
  demand: ['客需', [
    ['id', '編號', 1], ['ts', '登錄時間', 1], ['pid', '夥伴編號', 1], ['kind', '需求類型', 1], ['county', '縣市', 1], ['town', '鄉鎮', 1],
    ['project', '鄰近開發案', 1], ['areaMin', '面積下限(坪)', 1], ['areaMax', '面積上限(坪)', 1], ['budget', '預算上限(萬/坪)', 1],
    ['totalMax', '總價上限(萬)', 1], ['purpose', '用途', 1], ['desc', '條件說明', 1], ['status', '狀態', 0], ['note', '管理備註', 0]]],
  match: ['配對', [
    ['id', '編號', 1], ['ts', '時間', 1], ['from', '發起夥伴', 1], ['to', '對方夥伴', 1], ['kind', '類型', 1], ['ref', '標的編號', 1],
    ['ref2', '我方編號', 1], ['msg', '訊息', 1], ['status', '狀態', 1], ['okAt', '確認時間', 1], ['dealFrom', '發起方回報成交', 1], ['dealTo', '對方回報成交', 1]]],
  points: ['積分紀錄', [['ts', '時間', 1], ['pid', '夥伴編號', 1], ['pts', '積分', 1], ['reason', '原因', 1], ['ref', '關聯編號', 1]]],
  lead: ['需求轉介', [
    ['ts', '送出時間', 1], ['type', '類型', 1], ['name', '稱呼', 1], ['phone', '電話', 1], ['line', 'LINE', 1], ['email', 'Email', 1],
    ['county', '縣市', 1], ['town', '鄉鎮', 1], ['section', '地段', 1], ['zone', '使用分區', 1], ['area', '面積(坪)', 1], ['price', '價格(萬/坪)', 1],
    ['project', '鄰近開發案', 1], ['message', '說明', 1], ['consent3', '同意提供給登錄夥伴', 1], ['assign', '轉介夥伴編號', 1], ['status', '處理狀態', 1]]],
};

// ---------- 入口 ----------
function doPost(e) {
  const p = (e && e.parameter) || {};
  if (p.website) return json_({ ok: true });
  const a = p.action || (p.type === '從業人員刊登' ? 'listing' : 'lead');
  try {
    switch (a) {
      case 'register': return json_(register_(p));
      case 'listing': return json_(postListing_(p));
      case 'demand': return json_(postDemand_(p));
      case 'match': return json_(postMatch_(p));
      case 'me': return json_(me_(p));
      case 'update': return json_(update_(p));
      case 'lead': return json_(postLead_(p));
      case 'report': return json_(report_(p));
      default: return json_({ ok: false, error: 'action' });
    }
  } catch (err) {
    return json_({ ok: false, error: String(err && err.message || err) });
  }
}

function doGet(e) {
  const a = (e && e.parameter && e.parameter.action) || '';
  const cache = CacheService.getScriptCache();
  if (['listings', 'demands', 'partners'].indexOf(a) < 0) return json_({ ok: true });
  const hit = cache.get(a);
  if (hit) return ContentService.createTextOutput(hit).setMimeType(ContentService.MimeType.JSON);
  let body;
  if (a === 'listings') body = { ok: true, items: publicListings_() };
  if (a === 'demands') body = { ok: true, items: publicDemands_() };
  if (a === 'partners') { syncVerify_(); body = { ok: true, items: publicPartners_() }; }
  const s = JSON.stringify(body);
  cache.put(a, s, 300);
  return ContentService.createTextOutput(s).setMimeType(ContentService.MimeType.JSON);
}

// ---------- 夥伴登錄 ----------
function register_(p) {
  const phone = String(p.phone || '').replace(/[\s-]/g, '');
  const roles = ['不動產經紀人', '不動產營業員', '土地開發業者', '地政士', '其他相關從業人員'];
  if (!p.name || roles.indexOf(p.role) < 0 || !/^09\d{8}$/.test(phone) || !/^[^@\s]+@[^@\s]+$/.test(p.email || '') || p.agree !== 'on') return { ok: false, error: '請完整填寫姓名、身分、手機、Email 並勾選同意。' };
  if ((p.role === '不動產經紀人' || p.role === '不動產營業員') && (!p.company || !p.license)) return { ok: false, error: '經紀人員請填寫所屬經紀業名稱與證照字號。' };
  if (!p.counties) return { ok: false, error: '請至少選一個服務縣市。' };
  return withLock_(() => {
    const sh = sheet_('partner');
    const rows = rows_('partner');
    if (rows.some(r => r.phone === phone && r.status !== '停權')) return { ok: false, error: '這支手機已經登錄過。忘記管理碼請用表單聯絡平台。' };
    const pid = 'BL' + String(1001 + rows.length);
    const code = Utilities.getUuid().replace(/-/g, '').slice(0, 8).toUpperCase();
    append_('partner', Object.assign({}, p, { pid: pid, ts: new Date(), phone: phone, line: lineId_(p.line), show: p.show === 'on' ? '是' : '否',
      hash: hash_(code), status: '待核對', note: '' }));
    clearCache_();
    MailApp.sendEmail(p.email, '【相信土地】夥伴登錄成功：' + pid,
      clean_(p.name) + ' 您好：\n\n您的夥伴編號：' + pid + '\n管理碼：' + code + '\n\n請妥善保存管理碼，登入夥伴後台、刊登物件與客需、送出配對都會用到。\n' +
      '平台核對證照與所屬經紀業後，會把您公開在夥伴名錄並給予登錄積分 ' + PTS.verify[0] + ' 分。\n\n夥伴後台：' + SITE + '/partners/manage/\n積分規則：' + SITE + '/partners/');
    notify_('新夥伴登錄：' + pid + ' ' + p.name + '（' + p.role + '）', '請到「夥伴」分頁核對證照後，把狀態改成「已核對」。\n所屬：' + p.company + '\n證照：' + p.license + '\n縣市：' + p.counties);
    return { ok: true, pid: pid, code: code };
  });
}

function auth_(p) {
  const pid = String(p.pid || '').trim().toUpperCase();
  const code = String(p.code || '').trim().toUpperCase();
  const r = rows_('partner').find(x => x.pid === pid);
  if (!r || !code || r.hash !== hash_(code)) throw new Error('夥伴編號或管理碼錯誤。');
  if (r.status === '停權') throw new Error('此夥伴帳號已停用。');
  return r;
}

// ---------- 物件 ----------
function postListing_(p) {
  const phone = String(p.phone || '').replace(/[\s-]/g, '');
  const roles = ['不動產經紀人', '不動產營業員', '地主自售'];
  if (!p.name || !p.title || roles.indexOf(p.role) < 0 || !/^09\d{8}$/.test(phone) || p.agree !== 'on') return { ok: false, error: '請完整填寫刊登人、手機、物件標題並勾選聲明。' };
  const broker = p.role !== '地主自售';
  if (broker && (!p.company || p.contract !== 'on')) return { ok: false, error: '經紀人員刊登須填寫所屬經紀業名稱，並確認已簽訂委託契約書。' };
  let who = null;
  if (p.pid) who = auth_(p);
  return withLock_(() => {
    const all = rows_('listing');
    const day = Date.now() - 86400000;
    if (all.filter(r => r.phone === phone && new Date(r.ts).getTime() > day).length >= CAP_DAY) return { ok: false, error: '同一支手機 24 小時內最多刊登 ' + CAP_DAY + ' 筆。' };
    const id = 'U' + stamp_();
    append_('listing', Object.assign({}, p, { id: id, ts: new Date(), phone: phone, line: lineId_(p.line), pid: who ? who.pid : '', renew: new Date(), status: '上架', note: '' }));
    if (who) {
      const full = p.zone && p.area && (p.price || p.total) && p.section && p.project;
      addPts_(who.pid, full ? 'listing_full' : 'listing', id);
    }
    clearCache_();
    notify_('新物件：' + p.title, (p.role + ' ' + p.name + '／' + (p.company || '') + '\n' + p.county + p.town + '\n' + SITE + '/listings/#' + id));
    return { ok: true, id: id, points: !!who };
  });
}

// ---------- 客需 ----------
function postDemand_(p) {
  const who = auth_(p);
  if (!p.county || !p.kind) return { ok: false, error: '請填寫縣市與需求類型。' };
  return withLock_(() => {
    const day = Date.now() - 86400000;
    if (rows_('demand').filter(r => r.pid === who.pid && new Date(r.ts).getTime() > day).length >= CAP_DAY) return { ok: false, error: '每天最多登錄 ' + CAP_DAY + ' 筆客需。' };
    const id = 'D' + stamp_();
    append_('demand', Object.assign({}, p, { id: id, ts: new Date(), pid: who.pid, status: '開放', note: '' }));
    addPts_(who.pid, 'demand', id);
    clearCache_();
    return { ok: true, id: id };
  });
}

// ---------- 配對 ----------
// kind = 'listing'：我對某物件有客戶（ref=物件編號，ref2=我的客需編號，可空）
// kind = 'demand' ：我有符合某客需的物件（ref=客需編號，ref2=我的物件編號，可空）
function postMatch_(p) {
  const who = auth_(p);
  const kind = p.kind === 'demand' ? 'demand' : 'listing';
  const target = rows_(kind).find(r => r.id === p.ref);
  if (!target) return { ok: false, error: '找不到這筆' + (kind === 'demand' ? '客需' : '物件') + '。' };
  const to = target.pid;
  if (!to) return { ok: false, error: '這筆物件不是由登錄夥伴刊登，請直接撥打刊登人電話。' };
  if (to === who.pid) return { ok: false, error: '不能和自己配對。' };
  return withLock_(() => {
    const ms = rows_('match');
    if (ms.some(m => m.from === who.pid && m.ref === p.ref)) return { ok: false, error: '您已經對這筆送出過配對。' };
    const id = 'M' + stamp_();
    append_('match', { id: id, ts: new Date(), from: who.pid, to: to, kind: kind, ref: p.ref, ref2: p.ref2 || '', msg: String(p.msg || '').slice(0, 300), status: '待回覆', okAt: '', dealFrom: '', dealTo: '' });
    addPts_(who.pid, 'match_send', id);
    const other = rows_('partner').find(r => r.pid === to);
    if (other && other.email) {
      MailApp.sendEmail(other.email, '【相信土地】有夥伴想和您配對：' + (target.title || (target.county + target.town + ' ' + target.kind)),
        '來自：' + who.name + '（' + who.company + '，' + who.pid + '）\n手機：' + who.phone + (who.line ? '\nLINE：' + who.line : '') +
        '\n訊息：' + (p.msg || '（無）') + '\n\n聯繫後請到夥伴後台按「確認已聯繫」，雙方各得 ' + PTS.match_ok[0] + ' 分；24 小時內回覆再加 ' + PTS.quick[0] + ' 分。\n' + SITE + '/partners/manage/');
    }
    return { ok: true, id: id };
  });
}

// ---------- 夥伴後台 ----------
function me_(p) {
  const who = auth_(p);
  syncVerify_();
  const pts = rows_('points').filter(r => r.pid === who.pid);
  const pid = who.pid;
  const ms = rows_('match').filter(m => m.from === pid || m.to === pid);
  const people = {};
  rows_('partner').forEach(r => { people[r.pid] = { name: r.name, company: r.company, phone: r.phone, line: r.line }; });
  return {
    ok: true,
    me: { pid: pid, name: who.name, role: who.role, company: who.company, status: who.status, counties: who.counties },
    total: pts.reduce((s, r) => s + Number(r.pts || 0), 0),
    log: pts.slice(-50).reverse().map(r => ({ ts: fmt_(r.ts), pts: r.pts, reason: r.reason, ref: r.ref })),
    listings: rows_('listing').filter(r => r.pid === pid).reverse().map(r => ({ id: r.id, title: r.title, status: r.status, ts: fmt_(r.ts), renew: fmt_(r.renew), expired: expired_(r) })),
    demands: rows_('demand').filter(r => r.pid === pid).reverse().map(r => ({ id: r.id, kind: r.kind, county: r.county, town: r.town, status: r.status, ts: fmt_(r.ts) })),
    matches: ms.reverse().map(m => Object.assign({ id: m.id, ts: fmt_(m.ts), kind: m.kind, ref: m.ref, ref2: m.ref2, msg: m.msg, status: m.status, mine: m.from === pid,
      dealMine: m.from === pid ? !!m.dealFrom : !!m.dealTo }, { other: people[m.from === pid ? m.to : m.from] || {} })),
  };
}

function update_(p) {
  const who = auth_(p);
  const op = p.op;
  return withLock_(() => {
    if (op === 'renew' || op === 'sold' || op === 'off') {
      const r = findRow_('listing', p.id);
      if (!r || r.obj.pid !== who.pid) return { ok: false, error: '找不到您的這筆物件。' };
      if (op === 'renew') {
        if (r.obj.status !== '上架' && !expired_(r.obj)) return { ok: false, error: '只有上架中的物件可以續刊。' };
        const last = new Date(r.obj.renew || r.obj.ts).getTime();
        setCell_('listing', r.row, 'renew', new Date());
        setCell_('listing', r.row, 'status', '上架');
        if (Date.now() - last > 25 * 86400000) addPts_(who.pid, 'renew', p.id);
      } else {
        if (r.obj.status !== '上架') return { ok: false, error: '這筆物件已經下架。' };
        setCell_('listing', r.row, 'status', op === 'sold' ? '成交下架' : '自行下架');
        if (op === 'sold') addPts_(who.pid, 'sold', p.id);
      }
    } else if (op === 'close') {
      const r = findRow_('demand', p.id);
      if (!r || r.obj.pid !== who.pid) return { ok: false, error: '找不到您的這筆客需。' };
      setCell_('demand', r.row, 'status', '已結案');
    } else if (op === 'confirm' || op === 'deal') {
      const r = findRow_('match', p.id);
      if (!r || (r.obj.from !== who.pid && r.obj.to !== who.pid)) return { ok: false, error: '找不到這筆配對。' };
      const m = r.obj;
      if (op === 'confirm') {
        if (m.to !== who.pid) return { ok: false, error: '由收到配對的一方確認。' };
        if (m.status !== '待回覆') return { ok: false, error: '這筆配對已經確認過。' };
        setCell_('match', r.row, 'status', '已聯繫');
        setCell_('match', r.row, 'okAt', new Date());
        addPts_(m.from, 'match_ok', m.id);
        addPts_(m.to, 'match_ok', m.id);
        if (Date.now() - new Date(m.ts).getTime() <= 86400000) addPts_(m.to, 'quick', m.id);
      } else {
        if (m.status === '待回覆') return { ok: false, error: '請先確認已聯繫。' };
        const col = m.from === who.pid ? 'dealFrom' : 'dealTo';
        if (m[col]) return { ok: false, error: '您已經回報過。' };
        setCell_('match', r.row, col, new Date());
        const other = m.from === who.pid ? m.dealTo : m.dealFrom;
        if (other) {  // 雙方都回報才算成交
          setCell_('match', r.row, 'status', '合作成交');
          addPts_(m.from, 'deal', m.id);
          addPts_(m.to, 'deal', m.id);
        }
      }
    } else return { ok: false, error: 'op' };
    clearCache_();
    return { ok: true };
  });
}

// ---------- 地主、買方需求轉介 ----------
function postLead_(p) {
  const phone = String(p.phone || '').replace(/[\s-]/g, '');
  if (!p.name || !phone || p.agree !== 'on') return { ok: false, error: '請填寫稱呼、電話並勾選同意。' };
  return withLock_(() => {
    append_('lead', Object.assign({}, p, { ts: new Date(), phone: phone, consent3: p.consent3 === 'on' ? '同意' : '不同意', assign: '', status: '未處理' }));
    notify_('新需求轉介：' + p.type + ' ' + p.name + ' ' + (p.county || '') + (p.town || ''),
      '請到「需求轉介」分頁，挑選該縣市已核對的夥伴轉介，並填入「轉介夥伴編號」。\n說明：' + (p.message || ''));
    return { ok: true };
  });
}

function report_(p) {
  if (!p.ref || !p.reason) return { ok: false, error: '請填寫物件編號與回報原因。' };
  notify_('物件回報：' + p.ref, '原因：' + p.reason + '\n說明：' + (p.msg || '') + '\n回報人聯絡：' + (p.contact || '未留') +
    '\n\n查證屬實請把該物件狀態改成「下架」，並在「積分紀錄」新增該夥伴 ' + PTS.bad[0] + '（不實）或 ' + PTS.stale[0] + '（已成交未下架）。');
  return { ok: true };
}

// ---------- 公開資料 ----------
function publicListings_() {
  const lv = levels_();
  return rows_('listing').filter(r => r.status === '上架' && !expired_(r)).reverse().map(r => {
    const o = pick_('listing', r);
    o.ts = fmt_(r.ts); o.renew = fmt_(r.renew || r.ts);
    if (r.pid && lv[r.pid]) o.level = lv[r.pid].level;
    return o;
  }).slice(0, 300);
}

function publicDemands_() {
  const cut = Date.now() - DEMAND_DAYS * 86400000;
  const ps = {};
  rows_('partner').forEach(r => { ps[r.pid] = r; });
  const lv = levels_();
  return rows_('demand').filter(r => r.status === '開放' && new Date(r.ts).getTime() > cut && ps[r.pid] && ps[r.pid].status !== '停權').reverse().map(r => {
    const o = pick_('demand', r);
    const w = ps[r.pid];
    o.ts = fmt_(r.ts); o.name = w.name; o.company = w.company; o.role = w.role; o.level = (lv[r.pid] || {}).level || '見習夥伴';
    return o;
  }).slice(0, 300);
}

function publicPartners_() {
  const lv = levels_();
  const month = Utilities.formatDate(new Date(), 'Asia/Taipei', 'yyyy-MM');
  const mpts = {};
  rows_('points').forEach(r => { if (fmt_(r.ts).slice(0, 7) === month) mpts[r.pid] = (mpts[r.pid] || 0) + Number(r.pts || 0); });
  return rows_('partner').filter(r => r.status === '已核對').map(r => {
    const o = pick_('partner', r);
    if (r.show !== '是') { delete o.phone; delete o.line; }
    o.ts = fmt_(r.ts);
    Object.assign(o, lv[r.pid] || { total: 0, level: '見習夥伴' });
    o.month = mpts[r.pid] || 0;
    return o;
  });
}

function levels_() {
  const t = {};
  rows_('points').forEach(r => { t[r.pid] = (t[r.pid] || 0) + Number(r.pts || 0); });
  const out = {};
  Object.keys(t).forEach(k => {
    const v = t[k];
    out[k] = { total: v, level: v >= 3000 ? '開發案達人' : v >= 1000 ? '區域專家' : v >= 300 ? '在地夥伴' : '見習夥伴' };
  });
  return out;
}

// 管理者把夥伴改成「已核對」後，自動補發登錄積分（只發一次）
function syncVerify_() {
  withLock_(() => syncVerify0_());
}
function syncVerify0_() {
  const got = {};
  rows_('points').forEach(r => { if (r.reason === PTS.verify[1]) got[r.pid] = 1; });
  rows_('partner').filter(r => r.status === '已核對' && !got[r.pid]).forEach(r => addPts_(r.pid, 'verify', r.pid));
}

// ---------- 工具 ----------
function sheet_(k) {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const [name, cols] = SH[k];
  let sh = ss.getSheetByName(name);
  if (!sh) { sh = ss.insertSheet(name); }
  if (sh.getLastRow() === 0) { sh.appendRow(cols.map(c => c[1])); sh.setFrozenRows(1); }
  else {
    // 舊版分頁補上新欄位
    const head = sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0];
    cols.forEach(c => { if (head.indexOf(c[1]) < 0) { sh.getRange(1, sh.getLastColumn() + 1).setValue(c[1]); } });
  }
  return sh;
}

function head_(k) {
  const sh = sheet_(k);
  const head = sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0];
  const idx = {};
  SH[k][1].forEach(c => { idx[c[0]] = head.indexOf(c[1]); });
  return { sh: sh, idx: idx, width: head.length };
}

function rows_(k) {
  const h = head_(k);
  if (h.sh.getLastRow() < 2) return [];
  return h.sh.getRange(2, 1, h.sh.getLastRow() - 1, h.width).getValues().map(r => {
    const o = {};
    SH[k][1].forEach(c => { const i = h.idx[c[0]]; o[c[0]] = i < 0 ? '' : (r[i] instanceof Date ? r[i] : String(r[i]).replace(/^'/, '')); });
    return o;
  });
}

function findRow_(k, id) {
  const rs = rows_(k);
  const i = rs.findIndex(r => r.id === id);
  return i < 0 ? null : { row: i + 2, obj: rs[i] };
}

function setCell_(k, row, key, v) {
  const h = head_(k);
  h.sh.getRange(row, h.idx[key] + 1).setValue(v);
}

function append_(k, v) {
  const h = head_(k);
  const row = new Array(h.width).fill('');
  SH[k][1].forEach(c => {
    const i = h.idx[c[0]];
    if (i < 0) return;
    const x = v[c[0]];
    row[i] = x instanceof Date ? x : keepText_(c[0], clean_(x));
  });
  h.sh.appendRow(row);
}

function pick_(k, r) {
  const o = {};
  SH[k][1].forEach(c => { if (c[2]) o[c[0]] = r[c[0]] instanceof Date ? fmt_(r[c[0]]) : r[c[0]]; });
  return o;
}

function addPts_(pid, key, ref) {
  append_('points', { ts: new Date(), pid: pid, pts: PTS[key][0], reason: PTS[key][1], ref: ref || '' });
}

function expired_(r) {
  return new Date(r.renew || r.ts).getTime() < Date.now() - LIST_DAYS * 86400000;
}

function withLock_(fn) {
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try { return fn(); } finally { lock.releaseLock(); }
}

function clearCache_() { CacheService.getScriptCache().removeAll(['listings', 'demands', 'partners']); }
function stamp_() { return Utilities.formatDate(new Date(), 'Asia/Taipei', 'yyMMddHHmmss') + Math.floor(Math.random() * 90 + 10); }
function fmt_(d) { return d ? Utilities.formatDate(new Date(d), 'Asia/Taipei', 'yyyy-MM-dd') : ''; }
function lineId_(v) { v = String(v || '').trim(); return /^[A-Za-z0-9._@-]{1,40}$/.test(v) ? v : ''; }
function hash_(s) { return Utilities.base64Encode(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, 'believeland|' + s)); }
function notify_(subj, body) { if (NOTIFY_EMAIL) MailApp.sendEmail(NOTIFY_EMAIL, '【相信土地】' + subj, body + '\n\n試算表：' + SpreadsheetApp.getActiveSpreadsheet().getUrl()); }

// 電話、LINE、證號開頭的 0 不被試算表吃掉
function keepText_(f, v) { return (f === 'phone' || f === 'line' || f === 'license') && /^\d/.test(v) ? "'" + v : v; }
// 截斷長度，並避免以 = + - @ 開頭的內容被試算表當成公式
function clean_(v) { return String(v == null ? '' : v).slice(0, 600).replace(/^[=+\-@]/, "'$&"); }
function json_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
