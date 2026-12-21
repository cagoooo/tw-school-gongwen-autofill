// jsdom 重現 2026-11-12：簽辦選單按右上角 ✕ 關不掉、再按簽辦會疊出第二個選單
// 用法：node test/odis-signmenu-close.js extension/odis.js   （各處室版：extension-office/odis.js）
const { JSDOM } = require(process.cwd() + '/node_modules/jsdom');
const fs = require('fs');
const target = process.argv[2] || 'extension/odis.js';
const html = `<table><tr><td class="UltraWebTab1_2">主辦公文(1)</td><td class="UltraWebTab1_0">受會公文(0)</td><td class="UltraWebTab1_0">決行公文(0)</td><td class="UltraWebTab1_0">會核公文(4)</td></tr></table>
<input type="text"><input type="submit" value="查  詢">
<table><tr><td>速別</td><td>公文文號</td><td>主旨</td></tr>
<tr><td><input type="image" onclick="javascript:EDMS_Open_File('x')"></td><td onclick="OpenPopMenuUser(event,'1','1150007634')"><a onclick="js_clsGDOC.EDOCWinOpen('376439751Y','376439638X')">1150007634</a></td><td onclick="OpenPopMenuUser(event,'1','1150007634')">主旨</td></tr></table><p id="outside">外面</p>`;
const dom = new JSDOM(html, { runScripts: 'outside-only', pretendToBeVisual: true, url: 'https://odis.tycg.gov.tw/USER/USER_LIST_WORK.aspx' });
// jsdom 沒有 innerText（程式讀公文文號用到），用 textContent 代替
Object.defineProperty(dom.window.HTMLElement.prototype, 'innerText', { get() { return this.textContent; }, configurable: true });
dom.window.chrome = { storage: { local: { get: (k, cb) => { const r = {}; if (cb) cb(r); return Promise.resolve(r); }, set: () => Promise.resolve() }, onChanged: { addListener() {} } }, runtime: { sendMessage() {} } };
const ed = target.includes('extension-office') ? 'extension-office' : 'extension';
dom.window.eval(fs.readFileSync(`${ed}/edition.js`, 'utf8'));
dom.window.eval(fs.readFileSync(`${ed}/sign-templates.js`, 'utf8'));
if (!dom.window.GW_CONFIGURED) {
  const p = dom.window.GW_EDITION && dom.window.GW_EDITION.chiefPreset;
  dom.window.GW_APPLY_CONFIG(p || { title: '教學組長', classes: [{ cls: '012', name: '教學業務', caseNo: '01' }], templates: [{ label: '擬存參', text: '擬存參', level: '第二層決行' }] });
}
dom.window.eval(fs.readFileSync(target, 'utf8'));
const d = dom.window.document;
const W = dom.window;
const menus = () => d.querySelectorAll('.gw-signmenu').length;
const open = () => d.querySelector('.gw-btn.sign').click();
const results = [];
const check = (name, ok) => results.push(`${ok ? '通過' : '失敗'}：${name}`);
setTimeout(() => {
  open(); check('按簽辦會打開 1 個選單', menus() === 1);
  if (ed === 'extension') { const txt = d.querySelector('.gw-signmenu').textContent; check('選單不直接顯示會辦對象姓名（只顯示單位）', !txt.includes('人事主任（請改姓名）') && txt.includes('＋會辦人事室')); }
  d.querySelector('.gw-signmenu .gw-sm-x').click(); check('按 ✕ 會關閉', menus() === 0);
  open(); open(); check('連按兩次簽辦只會有 1 個選單', menus() === 1);
  d.dispatchEvent(new W.KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); check('按 Esc 會關閉', menus() === 0);
  open(); d.getElementById('outside').dispatchEvent(new W.MouseEvent('mousedown', { bubbles: true })); check('點選單外面會關閉', menus() === 0);
  open(); d.querySelector('.gw-signmenu .gw-sm-h').dispatchEvent(new W.MouseEvent('mousedown', { bubbles: true })); check('點選單裡面不會關閉', menus() === 1);
  console.log(`${target}\n  ` + results.join('\n  '));
  process.exit(results.every((r) => r.startsWith('通過')) ? 0 : 1);
}, 200);
