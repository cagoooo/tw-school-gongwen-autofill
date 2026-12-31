// 自己處室的公文顯示「✍ 核稿」；批次核稿一次只開一件，沒確認送出就停，不會接著送
// 用法：node test/review-batch.js extension
const { JSDOM } = require(process.cwd() + '/node_modules/jsdom');
const fs = require('fs');
const ed = process.argv[2] || 'extension';
const read = (f) => fs.readFileSync(`${ed}/${f}`, 'utf8');
const results = [];
const check = (name, ok, extra) => results.push(`${ok ? '通過' : '失敗'}：${name}${ok || extra === undefined ? '' : '（' + JSON.stringify(extra) + '）'}`);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(fn, ms = 6000) { const t = Date.now(); while (Date.now() - t < ms) { if (await fn()) return true; await sleep(30); } return false; }
// 縮短等待時間，流程不變
const FAST = [['REVIEW_NEXT_MS = 3500', 'REVIEW_NEXT_MS = 200'], ['REVIEW_NO_RESULT_MS = 150 * 1000', 'REVIEW_NO_RESULT_MS = 2500'], ['REVIEW_OPEN_MS = 25 * 1000', 'REVIEW_OPEN_MS = 600'], ['reviewMissingSince < 10000', 'reviewMissingSince < 300'], ['tickReview(document), 1000)', 'tickReview(document), 60)']];
const A = '1150000001', B = '1150000002', C = '1150000003', D = '1150000004';
const cfg = (o = {}) => ({ office: '教務處', title: '教務主任', batchReview: true, classes: [{ cls: '019', name: '綜合', caseNo: '01' }], templates: [{ label: '承辦用', text: '擬辦', level: '第二層決行' }],
  reviewTemplates: { on: true, co: [{ label: '知悉', text: '知悉', level: '第二層決行' }], check: [{ label: '如擬', text: '如擬', level: '第二層決行' }, { label: '要會辦', text: '請會辦', level: '第二層決行', coUnits: [{ unit: '人事室', parent: '' }] }] }, ...o });

function makeStore(init) {
  const data = JSON.parse(JSON.stringify(init));
  const subs = [];
  const fire = (ch) => setTimeout(() => subs.forEach((f) => f(ch, 'local')), 0); // 瀏覽器的變更通知是晚一步才到
  const api = {
    get: (k, cb) => {
      const keys = typeof k === 'string' ? [k] : Array.isArray(k) ? k : Object.keys(data);
      const out = {};
      for (const x of keys) if (x in data) out[x] = JSON.parse(JSON.stringify(data[x]));
      if (cb) cb(out);
      return Promise.resolve(out);
    },
    set: (v) => { const ch = {}; for (const k of Object.keys(v)) { data[k] = JSON.parse(JSON.stringify(v[k])); ch[k] = { newValue: data[k] }; } fire(ch); return Promise.resolve(); },
    remove: (k) => { const ch = {}; for (const x of [].concat(k)) if (x in data) { delete data[x]; ch[x] = {}; } fire(ch); return Promise.resolve(); },
  };
  return { data, api, subs };
}
// 兩個視窗共用同一個鎖（跟瀏覽器的 Web Locks 一樣）
function makeLocks() {
  let held = Promise.resolve(); let busy = 0;
  return { request: async (n, o, fn) => {
    if (o.ifAvailable && busy) return fn(null);
    busy++;
    const prev = held; let free;
    held = new Promise((r) => { free = r; });
    await prev;
    try { return await fn({}); } finally { busy--; free(); }
  } };
}
async function open({ conf = cfg(), store, locks, tab = '受會', opened = [], popup = { blocked: () => false }, units = { [A]: '教務處', [B]: '教務處', [C]: '學務處', [D]: '教務處' } } = {}) {
  store = store || makeStore({ gwConfig: conf, gwBatchReviewOk: true });
  const cls = (t) => (t === tab ? 'UltraWebTab1_2' : 'UltraWebTab1_0');
  const dom = new JSDOM(`<table><tr>${['主辦', '受會', '決行', '會核'].map((t) => `<td class="${cls(t)}">${t}公文(1)</td>`).join('')}</tr></table><input type="submit" value="查  詢">
<table id="list"><tr><td>製作</td><td>公文文號</td><td>主旨</td><td>主辦單位</td></tr>${Object.keys(units).map((no) => `<tr id="r${no}"><td><input type="image" onclick="EDMS_Open_File('${no}')"></td><td onclick="OpenPopMenuUser(event,'1','${no}')"><a onclick="js_clsGDOC.EDOCWinOpen('1Y','2X')">${no}</a></td><td onclick="OpenPopMenuUser(event,'1','${no}')">測試用公文主旨${no}</td><td>${units[no]}</td></tr>`).join('')}</table>`,
  { runScripts: 'outside-only', pretendToBeVisual: true, url: 'https://odis.tycg.gov.tw/USER/USER_LIST_WORK_Support.aspx' });
  const W = dom.window; const d = W.document;
  Object.defineProperty(W.HTMLElement.prototype, 'innerText', { get() { return this.textContent; }, configurable: true });
  W.HTMLElement.prototype.getClientRects = () => [1];
  Object.defineProperty(W.navigator, 'locks', { value: locks || makeLocks(), configurable: true });
  W.chrome = { storage: { local: store.api, onChanged: { addListener: (f) => store.subs.push(f) } }, runtime: { id: 'x', sendMessage() {}, getManifest: () => ({ version: '0' }) } };
  for (const i of d.querySelectorAll('input[type=image]')) {
    i.removeAttribute('onclick'); const no = i.closest('tr').id.slice(1);
    i.setAttribute('onclick', `EDMS_Open_File('${no}')`); i.onclick = (e) => { e.preventDefault(); if (popup.blocked()) return; setTimeout(() => store.api.remove('pendingSign'), 30); /* 公文製作視窗接手 */ opened.push({ no, job: store.data.pendingSign && JSON.parse(JSON.stringify(store.data.pendingSign)) }); };
  }
  W.eval(read('edition.js')); W.eval(read('sign-templates.js'));
  let src = read('odis.js');
  for (const [a, b] of FAST) { if (!src.includes(a)) throw new Error('測試要改的常數不見了：' + a); src = src.replace(a, b); }
  W.eval(src);
  await sleep(200);
  const $ = (s) => d.querySelector(s);
  const bar = () => ($('#gw-review-bar') ? $('#gw-review-bar').textContent : '');
  const press = (t) => [...d.querySelectorAll('#gw-review-bar button')].find((b) => b.textContent.includes(t)).click();
  const start = async (nos) => {
    $('.batch-review').click(); await sleep(50);
    for (const r of d.querySelectorAll('#gw-rm-list label')) if (nos.some((n) => r.textContent.includes(n))) r.querySelector('input').click();
    $('#gw-rm-read').click(); $('#gw-rm-go').click();
  };
  const result = (docNo, sent, msg = '✓') => store.api.set({ lastSign: { docNo, ok: sent, sent, msg, ts: Date.now() } });
  return { W, d, $, store, opened, bar, press, start, result, label: (no) => { const b = $(`#r${no} .gw-btn.sign`); return b && b.textContent; }, close: () => W.close() };
}
const nos = (p) => p.opened.map((x) => x.no).join();

async function main() {
  await Promise.all([
    (async () => {
      const p = await open();
      check('主辦單位是自己處室 → 「✍ 核稿」，別的處室 → 「✍ 會辦」', p.label(A) === '✍ 核稿' && p.label(C) === '✍ 會辦', [p.label(A), p.label(C)]);
      p.$(`#r${A} .gw-btn.sign`).click(); await sleep(30);
      const g = () => [...p.d.querySelectorAll('.gw-signmenu .gw-sm-g')].map((x) => x.textContent).join();
      check('核稿選單：核稿意見排最前面、自動傳送預設不勾', g() === '核稿意見,會辦意見' && !p.$('.gw-signmenu input[name=gw-auto]').checked, g());
      p.$(`#r${C} .gw-btn.sign`).click(); await sleep(30);
      check('會辦選單：順序不變', g() === '會辦意見,核稿意見', g());
      check('批次核稿只算自己處室的公文', p.$('.batch-review') && p.$('.batch-review').textContent === '✍ 批次核稿 (3)', p.$('.batch-review') && p.$('.batch-review').textContent);
      p.close();
    })(),
    (async () => {
      const off = await open({ conf: cfg({ batchReview: false }) });
      check('沒打開設定 → 沒有批次核稿，單筆核稿照樣有', !off.$('.batch-review') && off.label(A) === '✍ 核稿'); off.close();
      const no = await open({ conf: cfg({ office: '' }) });
      check('沒選處室 → 維持「✍ 會辦」，也沒有批次', no.label(A) === '✍ 會辦' && !no.$('.batch-review')); no.close();
      const main1 = await open({ tab: '主辦' });
      check('主辦分頁 → 維持「✍ 簽辦」，沒有批次核稿', main1.label(A) === '✍ 簽辦' && !main1.$('.batch-review'), main1.label(A)); main1.close();
      const nocls = await open({ conf: cfg({ classes: [] }) });
      check('主任沒填檔號 → 也認得自己處室', nocls.label(A) === '✍ 核稿'); nocls.close();
    })(),
    (async () => {
      const p = await open();
      p.$('.batch-review').click(); await sleep(50);
      const boxes = [...p.d.querySelectorAll('#gw-rm-list input')];
      const go = p.$('#gw-rm-go');
      check('核對視窗：預設全部不勾、不能開始', boxes.length === 3 && boxes.every((b) => !b.checked) && go.disabled);
      check('核對視窗：會設定會辦單位的意見不能批次用', p.$('#gw-rm-tpl').options.length === 1);
      boxes[0].click();
      const before = go.disabled; p.$('#gw-rm-read').click();
      check('沒勾「都看過內容了」不能開始，勾了才可以', before && !go.disabled);
      p.$('#gw-rm-cancel').click(); await sleep(150);
      check('按取消 → 什麼都不開', !p.opened.length && !p.store.data.reviewBatch); p.close();
    })(),
    (async () => {
      const p = await open({ store: makeStore({ gwConfig: cfg() }) });
      p.$('.batch-review').click(); await sleep(50);
      const boxes = [...p.d.querySelectorAll('#gw-rm-list input')];
      p.$('#gw-rm-read').click(); boxes[0].click(); boxes[1].click();
      const two = p.$('#gw-rm-go').disabled; boxes[1].click();
      check('第一次使用只能選 1 件', two && !p.$('#gw-rm-go').disabled && p.$('#gw-rm-all').hidden);
      p.$('#gw-rm-go').click(); await until(() => p.opened.length === 1);
      await p.result(A, true); await until(() => !p.store.data.reviewBatch);
      check('試跑成功 → 之後可以選多件', p.store.data.gwBatchReviewOk === true); p.close();
    })(),
    (async () => {
      const p = await open();
      await p.start([A, B]); await until(() => p.opened.length === 1); await sleep(400);
      const j = p.opened[0].job;
      check('一次只開一件，沒回報前不開下一件', nos(p) === A, nos(p));
      check('工作內容和單筆核稿一樣（核稿組、不放寬決行）', j.docNo === A && j.text === '如擬' && j.review === true && j.reviewKind === 'check' && j.autoSend === true && j.allowDecisionSend === false, j);
      await p.result(B, true); await sleep(200);
      check('別份公文的結果不算數', nos(p) === A, nos(p));
      await p.result(A, true); await until(() => p.opened.length === 2);
      check('確認送出 → 接著開下一件', nos(p) === `${A},${B}` && p.opened[1].job.docNo === B, nos(p));
      await p.result(B, true); await until(() => !p.store.data.reviewBatch);
      check('全部送完 → 顯示結果，送過的不再列入', /已送出 2 件/.test(p.d.body.textContent) && p.$('.batch-review').textContent === '✍ 批次核稿 (1)'); p.close();
    })(),
    (async () => {
      const p = await open();
      await p.start([A, B, D]); await until(() => p.opened.length === 1);
      await p.result(A, false, '✗ 自動傳送停在「傳送」：傳送方式是「決行」'); await until(() => /停下來了/.test(p.bar())); await sleep(500);
      check('遇到決行等疑慮 → 停下來說明，不開下一件', nos(p) === A && /決行/.test(p.bar()), p.bar());
      p.press('繼續下一件'); await until(() => p.opened.length === 2);
      check('按繼續 → 換下一件，停下來的那件不重送', nos(p) === `${A},${B}`, nos(p));
      await until(() => /等不到結果/.test(p.bar())); await sleep(300);
      check('等不到結果 → 停下來，晚開的視窗也不會再動手', nos(p) === `${A},${B}` && !p.store.data.pendingSign, p.bar());
      await p.result(B, true); await until(() => p.opened.length === 3);
      check('停下後才收到「已送出」→ 自動接著下一件', nos(p) === `${A},${B},${D}`, nos(p));
      await p.result(D, true); await until(() => !p.store.data.reviewBatch);
      check('結束時列出要自己確認的文號', new RegExp(`已送出 2 件，請自己確認 1 件（${A}）`).test(p.d.body.textContent)); p.close();
    })(),
    (async () => {
      const p = await open();
      await p.start([A, B]); await until(() => p.opened.length === 1);
      await p.store.api.set({ lastSign: { docNo: A, ok: true, sent: false, msg: '✓ 已填好便簽', ts: Date.now() } });
      await until(() => /停下來了/.test(p.bar())); await sleep(300);
      check('只填好、沒送出 → 也停下來', nos(p) === A && /還沒送出/.test(p.bar()), p.bar());
      p.press('停止批次'); await until(() => !p.store.data.reviewBatch); await sleep(300);
      check('按停止 → 不再開任何公文', nos(p) === A && !p.bar(), nos(p)); p.close();
    })(),
    (async () => {
      let block = true;
      const p = await open({ popup: { blocked: () => block } });
      await p.start([A, B, D]); await until(() => /沒有開出來/.test(p.bar()));
      check('視窗被瀏覽器擋下 → 說明原因，這一件不算處理過', !p.opened.length && /一律允許/.test(p.bar()) && !p.store.data.pendingSign && p.store.data.reviewBatch.queue.join() === `${A},${B},${D}`, p.bar());
      block = false; p.press('開啟這一件'); await until(() => p.opened.length === 1);
      check('按「開啟這一件」→ 重開同一件', nos(p) === A, nos(p));
      await p.result(A, true); await until(() => /下一件是文號/.test(p.bar())); await sleep(300);
      check('被擋過的這一批 → 之後按一下才開，不空等', nos(p) === A && p.bar().includes(B), p.bar());
      p.press('開啟這一件'); await until(() => p.opened.length === 2);
      await p.result(B, false, '✗ 停在決行'); await until(() => /停在決行/.test(p.bar()));
      p.press('看過了'); await until(() => p.opened.length === 3);
      check('被擋過的這一批遇到疑慮 → 一樣不重送', nos(p) === `${A},${B},${D}`, nos(p));
      await p.result(D, true); await until(() => !p.store.data.reviewBatch);
      check('被擋過的這一批也能做完，結果正確', new RegExp(`已送出 2 件，請自己確認 1 件（${B}）`).test(p.d.body.textContent)); p.close();
    })(),
    (async () => {
      const p = await open();
      p.store.data.reviewBatch = null;
      await p.start([A, B]); await until(() => p.opened.length === 1);
      p.d.getElementById('r' + B).remove();
      await p.result(A, true); await until(() => /找不到文號/.test(p.bar()));
      check('下一件已不在清單上 → 停下來問', nos(p) === A && /找不到文號/.test(p.bar()), p.bar());
      p.press('繼續下一件'); await until(() => !p.store.data.reviewBatch);
      check('沒開過的列為「沒有處理」', new RegExp(`沒有處理 1 件（${B}）`).test(p.d.body.textContent)); p.close();
    })(),
    (async () => {
      const store = makeStore({ gwConfig: cfg(), gwBatchReviewOk: true }); const locks = makeLocks(); const opened = [];
      const p = await open({ store, locks, opened }); const q = await open({ store, locks, opened });
      await p.start([A, B]); await until(() => opened.length === 1); await sleep(400);
      const one = nos(p);
      await p.result(A, true); await until(() => opened.length === 2); await sleep(400);
      check('同時開兩個清單視窗 → 每件還是只開一次', one === A && nos(p) === `${A},${B}`, nos(p)); p.close(); q.close();
      Object.assign(store.data.reviewBatch, { sentAt: Date.now(), ts: Date.now() }); // 電腦忙的時候別先等到逾時
      const re = await open({ store, opened: [] }); await sleep(400);
      check('處理中重新整理清單 → 同一件不會再開一次', !re.opened.length && /正在處理/.test(re.bar()), re.bar()); re.close();
      const job = { label: '如擬', text: '如擬' };
      const old = await open({ store: makeStore({ gwConfig: cfg(), reviewBatch: { active: true, paused: false, queue: [A], done: [], unsure: [], skipped: [], current: '', sentAt: 0, nextAt: 0, job, ts: Date.now() - 6 * 60 * 1000 } }) });
      await sleep(300);
      check('離開很久才回來 → 先停下來，不自動接著送', !old.opened.length && /停了一陣子/.test(old.bar()), old.bar()); old.close();
    })(),
  ]);
  console.log(`${ed}\n  ` + results.join('\n  '));
  process.exit(results.every((r) => r.startsWith('通過')) ? 0 : 1);
}
main().catch((e) => { console.log(results.join('\n')); console.error(e); process.exit(1); });
