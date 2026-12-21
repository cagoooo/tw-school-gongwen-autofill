// jsdom 模擬公文清單：按鈕出現、表頭開關切換、設定記住
const { JSDOM } = require(process.cwd() + '/node_modules/jsdom');
const fs = require('fs');
const html = `<input type="text"><input type="submit" value="查  詢"><table><tr><td>速別</td><td><a href="#">公文文號</a></td><td>主旨</td></tr>
<tr><td>普</td><td onclick="OpenPopMenuUser(event,'1','1150007454')"><a onclick="js_clsGDOC.EDOCWinOpen('376439751Y','376439638X')">1150007454</a></td><td onclick="OpenPopMenuUser(event,'1','1150007454')">主旨</td></tr></table>`;
const dom = new JSDOM(html, { runScripts: 'outside-only', url: 'https://odis.tycg.gov.tw/USER/USER_LIST_WORK.aspx' });
const store = {}; const ls = [];
dom.window.chrome = { storage: { local: { get: (k, cb) => cb({ [k]: store[k] }), set: (o) => { Object.assign(store, o); for (const f of ls) f({ odisHidden: { newValue: o.odisHidden } }, 'local'); } }, onChanged: { addListener: (f) => ls.push(f) } }, runtime: {} };
dom.window.eval(fs.readFileSync('extension/odis.js', 'utf8'));
const d = dom.window.document;
const t = d.querySelector('.gw-toggle');
console.log('按鈕數', d.querySelectorAll('.gw-btns').length, '開關位置', t.parentElement.textContent.trim(), '/', t.className);
t.click();
console.log('按一下後：', t.textContent, 'html.gw-hidden=', d.documentElement.classList.contains('gw-hidden'), '記住=', store.odisHidden, 'aria-pressed=', t.getAttribute('aria-pressed'));
t.click();
console.log('再按一下：', t.textContent, d.documentElement.classList.contains('gw-hidden'), store.odisHidden);
