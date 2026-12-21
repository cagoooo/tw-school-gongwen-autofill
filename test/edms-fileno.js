// 存檔時系統跳「『檔號』不可為空白」要認得出來、關得掉（2026-11-20 實例）
// 用法：node test/edms-fileno.js extension/edms-main.js
const { JSDOM } = require(process.cwd() + '/node_modules/jsdom');
const fs = require('fs');
const target = process.argv[2] || 'extension/edms-main.js';
const html = `<body><div id="page"><div class="contentFormat">檔號</div><button>確定</button>
  <div class="rwDialog"><div class="rwTitle">系統訊息</div>
    <div class="rwContent"><span class="ico"></span><div class="msg">『檔號』不可為空白<br>狀態碼：406</div></div>
    <div class="rwFoot"><span class="rwBtn" id="ok">確定</span></div></div></div></body>`;
const dom = new JSDOM(html, { runScripts: 'outside-only' });
// jsdom 不排版，假裝每個元素都畫在畫面上
dom.window.Element.prototype.getClientRects = function () { return [{ width: 1, height: 1 }]; };
dom.window.eval(fs.readFileSync(target, 'utf8'));
let closed = '';
dom.window.document.getElementById('ok').addEventListener('click', () => { closed = 'ok'; });
const err = dom.window.__gwFileNoError();
const results = [];
results.push(err && /檔號』不可為空白/.test(err.text) ? '通過：認得「『檔號』不可為空白」' : '失敗：沒認出訊息 ' + JSON.stringify(err));
if (err) err.close();
results.push(closed === 'ok' ? '通過：按的是訊息視窗裡的「確定」' : '失敗：沒按到訊息視窗的確定');

const dom2 = new JSDOM('<body><div>保存年限：1年</div><span>確定</span></body>', { runScripts: 'outside-only' });
dom2.window.Element.prototype.getClientRects = function () { return [{ width: 1, height: 1 }]; };
dom2.window.eval(fs.readFileSync(target, 'utf8'));
results.push(dom2.window.__gwFileNoError() === null ? '通過：沒有錯誤訊息時不誤判' : '失敗：沒有訊息卻誤判');

const html306 = `<body><div class="rwDialog"><div class="rwTitle">系統訊息</div>
  <div class="rwContent"><div class="msg">儲存失敗!<br>分類號未立案，請洽詢機關檔案管理人員立案!<br>狀態碼：306</div></div>
  <div class="rwFoot"><span class="rwBtn" id="ok306">確定</span></div></div></body>`;
const dom3 = new JSDOM(html306, { runScripts: 'outside-only' });
dom3.window.Element.prototype.getClientRects = function () { return [{ width: 1, height: 1 }]; };
dom3.window.eval(fs.readFileSync(target, 'utf8'));
const err306 = dom3.window.__gwFileNoError();
results.push(err306 && err306.fatal === true && err306.fixField === 'cls' && /分類號未立案/.test(err306.text)
  ? '通過：認得「分類號未立案（狀態碼：306）」並標記為不可重試且指向檔號設定'
  : '失敗：沒認出 306 未立案 ' + JSON.stringify(err306));
results.push(dom3.window.__gwAltCaseNo('01') === '1' && dom3.window.__gwAltCaseNo('1') === '01'
  ? '通過：案次號 01 與 1 可自動互換備援嘗試'
  : '失敗：案次號互換不正確');

console.log(target + '\n  ' + results.join('\n  '));
process.exit(results.every((r) => r.startsWith('通過')) ? 0 : 1);
