// 便簽多行內容：「1.」「2.」才是項次；日期、小數開頭的行，前面的數字要留著
// （2026-12-31：「115.12.31 前完成」曾被當成第 115 項，填成「12.31 前完成」）
// 用法：node test/edms-items.js extension/edms-main.js
const { JSDOM } = require(process.cwd() + '/node_modules/jsdom');
const fs = require('fs');
const target = process.argv[2] || 'extension/edms-main.js';
const dom = new JSDOM('<body></body>', { runScripts: 'outside-only' });
dom.window.eval(fs.readFileSync(target, 'utf8'));

// 轉成好讀的樣子：項次前面加「一、」，續行用「／」接
function looks(text) {
  const box = dom.window.document.createElement('div');
  box.innerHTML = dom.window.__gwContentHtml(text);
  for (const br of box.querySelectorAll('br')) br.replaceWith('／');
  const items = [...box.querySelectorAll('ol.rootlist > li')].map((li) => li.getAttribute('data-bullet') + li.textContent);
  const ol = box.querySelector('ol');
  if (ol) ol.remove();
  return [box.textContent, ...items].join('｜');
}

const cases = [
  // 原本就對的，不能改壞
  ['一般項次', '擬：\n1.公告周知\n2.文存查', '擬：｜一、公告周知｜二、文存查'],
  ['項次接民國年月日', '擬：\n1.115年1月5日前填報\n2.文存查', '擬：｜一、115年1月5日前填報｜二、文存查'],
  ['只有一項也接民國年', '擬：\n1.115年1月5日前填報', '擬：｜一、115年1月5日前填報'],
  ['只有一項接學年度', '擬：\n1.115學年度計畫存查', '擬：｜一、115學年度計畫存查'],
  ['只有一項接月日', '擬：\n1.3月5日前填報', '擬：｜一、3月5日前填報'],
  ['只有一項接民國日期', '擬：\n1.115.12.31 前填報', '擬：｜一、115.12.31 前填報'],
  ['項次接人數', '擬：\n1.公告周知\n2.3位老師參加', '擬：｜一、公告周知｜二、3位老師參加'],
  ['第一項接數字、後面還有第二項', '擬：\n1.5位老師參加\n2.文存查', '擬：｜一、5位老師參加｜二、文存查'],
  ['點後面有空格', '擬：\n1. 115.12.31 前填報\n2. 文存查', '擬：｜一、115.12.31 前填報｜二、文存查'],
  ['頓號與全形點', '1、公告周知\n2．文存查', '｜一、公告周知｜二、文存查'],
  ['每行都寫 1.', '1.公告周知\n1.文存查', '｜一、公告周知｜二、文存查'],
  ['從 2 開始', '2.公告周知\n3.文存查', '｜一、公告周知｜二、文存查'],
  ['項次後面的續行', '1.公告周知\n請各班配合\n2.文存查', '｜一、公告周知／請各班配合｜二、文存查'],
  ['沒有項次', '敬會教務處\n文存查', '敬會教務處／文存查'],
  // 會少掉前面數字的
  ['民國日期開頭', '擬：公告周知\n115.12.31 前完成填報', '擬：公告周知／115.12.31 前完成填報'],
  ['月日開頭', '擬：公告周知\n12.31 前完成填報', '擬：公告周知／12.31 前完成填報'],
  ['一月的日期', '擬：公告周知\n1.5 前完成填報', '擬：公告周知／1.5 前完成填報'],
  ['日期接星期', '1.5（一）報名\n2.10（二）研習', '1.5（一）報名／2.10（二）研習'],
  ['小數', '擬：如說明\n1.5 小時研習時數核實登錄', '擬：如說明／1.5 小時研習時數核實登錄'],
  ['頓號列舉年級', '擬：公告周知\n1、2 年級學生參加', '擬：公告周知／1、2 年級學生參加'],
  ['項次裡的日期續行', '1.公告周知\n115.12.31 前完成填報\n2.文存查', '｜一、公告周知／115.12.31 前完成填報｜二、文存查'],
  ['項次本身就是民國日期', '1.115.12.31 前填報\n2.文存查', '｜一、115.12.31 前填報｜二、文存查'],
];
let bad = 0;
console.log(target);
for (const [name, text, want] of cases) {
  const got = looks(text);
  if (got !== want) bad++;
  console.log(got === want ? `  通過：${name}` : `  失敗：${name}\n    應該是 ${want}\n    實際是 ${got}`);
}
process.exit(bad ? 1 : 0);
