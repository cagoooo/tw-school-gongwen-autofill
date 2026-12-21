// 自動傳送時跳「『檔號』不可為空白」要認得出來，去重填檔號，不能乾等「線上簽核傳送」視窗（2026-12-01 實例）
// 當時上方本來就有「傳送」，舊版跳過存檔直接按傳送，傳送自動存檔跳出訊息，程式停在「視窗沒有開出來」
// 用法：node test/edms-send.js extension/edms-main.js
const { JSDOM } = require(process.cwd() + '/node_modules/jsdom');
const fs = require('fs');
const target = process.argv[2] || 'extension/edms-main.js';

// when：'save' 存檔時跳訊息；'send' 按傳送（自動存檔）才跳
async function run(when) {
  const dom = new JSDOM('<body><div class="RadMenu" id="menu"></div></body>', { runScripts: 'outside-only' });
  const w = dom.window;
  w.Element.prototype.getClientRects = function () { return [{ width: 1, height: 1 }]; };
  const log = { closed: 0, sendClicks: 0 };
  const showError = () => {
    const box = w.document.createElement('div');
    box.innerHTML = '<div class="rwTitle">系統訊息</div><div class="msg">『檔號』不可為空白<br>狀態碼：406</div><span class="ok">確定</span>';
    box.querySelector('.ok').addEventListener('click', () => { log.closed++; box.remove(); });
    w.document.body.appendChild(box);
  };
  const item = (text) => ({ get_visible: () => true, get_enabled: () => true,
    click: () => { if (text === '儲存' && when === 'save') showError(); if (text === '傳送') { log.sendClicks++; if (when === 'send') showError(); } } });
  w.$find = () => ({ findItemByText: (t) => (t === '傳送' || t === '儲存' ? item(t) : null) });
  w.eval(fs.readFileSync(target, 'utf8'));
  let err = null;
  try { await w.__gwSendSign({ fileClass: '019/01', caseNo: '01' }); } catch (e) { err = e.message; }
  return { err, ...log };
}

(async () => {
  const results = [];
  for (const when of ['save', 'send']) {
    const r = await run(when);
    // 測試頁沒有「檔號」按鈕，所以走到重填檔號那一步就會停在「找不到「檔號」按鈕」＝有認出訊息、有去重填
    const ok = r.closed === 1 && /找不到「檔號」按鈕/.test(r.err || '');
    results.push(`${ok ? '通過' : '失敗'}：${when === 'save' ? '存檔' : '按傳送'}時跳檔號訊息 → 關掉訊息並重填檔號${ok ? '' : '\n      ' + JSON.stringify(r)}`);
  }
  console.log(target + '\n  ' + results.join('\n  '));
  process.exit(results.every((x) => x.startsWith('通過')) ? 0 : 1);
})();
