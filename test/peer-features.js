/*
 * 測試四項借鏡自桃園他校工具的新功能（純本機、零 AI）：
 *   1. PDF 附件第 1～2 頁標題擷取（單行、折行合併、雜訊排除）
 *   2. 轉寄 Email 干擾檔過濾、速別標記、主旨／內文／連結組裝
 *   3. 本機關鍵字推薦簽辦範本（GW_RECOMMEND_TEMPLATE）
 *   4. 面板按鈕顯示開關（GW_UI_BUTTONS）預設與更新
 */
'use strict';
const assert = require('assert');
const P = require('../extension/parser.js');

// 模擬 pdf.js 輸出結構
function mkPdf(rows) {
  return {
    numPages: 1,
    pages: [{
      page: 1,
      width: 595,
      height: 842,
      links: [],
      items: rows.map((r) => ({ str: r.str, x: r.x || 72, y: r.y, w: r.w || 200, h: r.h || 12 })),
    }],
  };
}

let pass = 0;
function test(name, fn) {
  fn();
  console.log('✓', name);
  pass++;
}

test('擷取附件第 1 頁明確大標題（實施計畫）', () => {
  const pdf = mkPdf([
    { str: '附件1', y: 780, h: 11 },
    { str: '桃園市115學年度雙語課程亮點學校公開觀議課實施計畫', y: 740, h: 18 },
    { str: '一、依據：桃園市政府教育局函辦理', y: 690, h: 12 },
    { str: '二、目的：提升雙語教學品質', y: 660, h: 12 },
    { str: '三、對象：全市國民小學教師', y: 630, h: 12 },
    { str: '第 1 頁', y: 40, h: 10 },
  ]);
  assert.strictEqual(P.extractAttachmentTitle(pdf), '桃園市115學年度雙語課程亮點學校公開觀議課實施計畫');
});

test('擷取折行成兩列的附件標題（主標題＋實施計畫）', () => {
  const pdf = mkPdf([
    { str: '桃園市115年度數位學習深耕學校', y: 760, h: 17 },
    { str: '實施計畫', y: 736, h: 17 },
    { str: '一、依據：教育局年度計畫', y: 680, h: 12 },
    { str: '二、期程：115年1月至12月', y: 650, h: 12 },
    { str: '三、方式：線上與實體並行', y: 620, h: 12 },
    { str: '四、經費：相關經費由專案支應', y: 590, h: 12 },
  ]);
  assert.strictEqual(P.extractAttachmentTitle(pdf), '桃園市115年度數位學習深耕學校實施計畫');
});

test('排除只有雜訊或地址電話的附件第 1 頁', () => {
  const pdf = mkPdf([
    { str: '地址：330桃園市縣府路1號', y: 780, h: 12 },
    { str: '電話：03-3322101', y: 755, h: 12 },
    { str: '附件 2', y: 730, h: 12 },
    { str: '第 1 頁', y: 40, h: 12 },
  ]);
  assert.strictEqual(P.extractAttachmentTitle(pdf), '');
});

test('轉寄 Email：過濾操作手冊干擾檔與標示速別', () => {
  assert.strictEqual(P.isNoiseAttachment('文書編輯處理操作手冊.pdf'), true);
  assert.strictEqual(P.isNoiseAttachment('公文整合資訊系統操作手冊_v2.pdf'), true);
  assert.strictEqual(P.isNoiseAttachment('實施計畫.pdf'), false);
  assert.strictEqual(P.speedPrefix('最速件'), '【最速件】');
  assert.strictEqual(P.speedPrefix('速 件'), '【速件】');
  assert.strictEqual(P.speedPrefix('普通件'), '');

  const draft = P.buildEmailDraft({
    agency: '桃園市政府教育局',
    date: '中華民國115年12月18日',
    docNo: '桃教字第1150001234號',
    speed: '最速件',
    subject: '檢送「115年度資訊安全研習」簡章乙份，請查照。',
    sectionOrder: ['主旨', '說明'],
    paragraphs: { 說明: [{ level: 1, text: '一、研習訂於115年12月25日辦理。' }] },
    links: [{ url: 'https://example.edu.tw/apply', label: '報名表單' }],
  }, {}, ['115年度資訊安全研習_簡章.pdf'], ['文書編輯處理操作手冊.pdf']);
  assert.ok(draft.subject.startsWith('【最速件】'), draft.subject);
  assert.ok(draft.plainBody.includes('115年度資訊安全研習_簡章.pdf'));
  assert.ok(draft.htmlBody.includes('https://example.edu.tw/apply'));
  assert.ok(draft.gmailUrl.startsWith('https://mail.google.com/mail/?view=cm&fs=1&su='));
  assert.deepStrictEqual(draft.skipped, ['文書編輯處理操作手冊.pdf']);
});

test('本機關鍵字推薦範本與按鈕顯示開關', () => {
  globalThis.GW_EDITION = { defaults: { configured: true, templates: [], classes: [] } };
  delete require.cache[require.resolve('../extension/sign-templates.js')];
  require('../extension/sign-templates.js');
  const tpls = [
    { label: '網路公告周知', text: '網路公告周知', level: '第二層決行' },
    { label: '出差研習', text: '擬派員出席{活動}', level: '第一層決行' },
    { label: '經費核銷', text: '辦理補助經費核銷', level: '第一層決行' },
  ];
  const r1 = globalThis.GW_RECOMMEND_TEMPLATE(tpls, '召開115學年度雙語課程說明會開會通知');
  assert.ok(r1 && r1.label === '出差研習', JSON.stringify(r1));
  const r2 = globalThis.GW_RECOMMEND_TEMPLATE(tpls, '轉知本市115年環境教育繪本徵選活動簡章');
  assert.ok(r2 && r2.label === '網路公告周知', JSON.stringify(r2));
  const r3 = globalThis.GW_RECOMMEND_TEMPLATE(tpls, '檢送本案補助經費撥款核銷事宜');
  assert.ok(r3 && r3.label === '經費核銷', JSON.stringify(r3));
  assert.strictEqual(globalThis.GW_RECOMMEND_TEMPLATE(tpls, '毫無關聯的測試文字'), null);

  assert.strictEqual(globalThis.GW_UI_BUTTONS.post, true);
  globalThis.GW_APPLY_CONFIG({ uiButtons: { post: false, email: true } });
  assert.strictEqual(globalThis.GW_UI_BUTTONS.post, false);
  assert.strictEqual(globalThis.GW_UI_BUTTONS.save, true);
  assert.strictEqual(globalThis.GW_UI_BUTTONS.email, true);

  globalThis.GW_APPLY_CONFIG({ emailGroups: [{ name: '教務處', to: 'a@school.tyc.edu.tw, b@school.tyc.edu.tw' }, { name: '', to: 'x@y.z' }] });
  assert.strictEqual(globalThis.GW_EMAIL_GROUPS.length, 1);
  assert.strictEqual(globalThis.GW_EMAIL_GROUPS[0].name, '教務處');
});

test('轉寄草稿同步產出 AA/AAA 無障礙 HTML', () => {
  const draft = P.buildEmailDraft({
    agency: '桃園市政府教育局',
    date: '中華民國115年12月18日',
    docNo: '桃教字第1150001234號',
    subject: '檢送「數位學習工作坊」實施計畫，請查照。',
    sectionOrder: ['主旨', '說明'],
    paragraphs: { 說明: [{ level: 1, text: '一、詳情請見 https://example.edu.tw/ws' }] },
    links: [{ url: 'https://example.edu.tw/ws', label: '工作坊資訊' }],
  }, {}, [], []);
  assert.ok(draft.a11yHtml && /<(?:ol|ul|p)/i.test(draft.a11yHtml), draft.a11yHtml);
  assert.ok(draft.a11yHtml.includes('另開新視窗'), draft.a11yHtml);
});

test('Google 日曆新增連結解析與群組全形逗號自動修正', () => {
  const cal1 = P.buildCalendarUrl({
    agency: '龍科國小籌備處',
    date: '中華民國115年12月11日',
    docNo: '龍小籌字第1150000510號',
    subject: '召開「雙語課程亮點學校公開觀議課實施說明會」，請派員出席。',
    paragraphs: {
      會議資訊: [
        { level: 0, text: '開會時間：中華民國115年12月16日(星期三)上午10時至11時30分' },
        { level: 0, text: '開會地點：Google Meet 線上會議' },
      ],
    },
  });
  assert.ok(cal1 && cal1.hasTime === true, JSON.stringify(cal1));
  assert.ok(cal1.url.includes('20261216T100000%2F20261216T113000'), cal1.url);
  assert.ok(cal1.url.includes('location=Google%20Meet'), cal1.url);

  const cal2 = P.buildCalendarUrl({
    date: '中華民國115年12月11日',
    subject: '本市115年12月28日辦理資訊教育成果展',
    paragraphs: {},
  });
  assert.ok(cal2 && cal2.hasTime === false, JSON.stringify(cal2));
  assert.ok(cal2.url.includes('20261228%2F20261229'), cal2.url);

  assert.strictEqual(P.buildCalendarUrl({ subject: '沒有任何日期的公文', paragraphs: {} }), null);

  assert.strictEqual(
    globalThis.GW_NORM_EMAIL_LIST('a@smes.tyc.edu.tw，b@smes.tyc.edu.tw；c@smes.tyc.edu.tw\n'),
    'a@smes.tyc.edu.tw, b@smes.tyc.edu.tw, c@smes.tyc.edu.tw'
  );
});

test('處室主任關鍵字推薦與 allowDecisionSend 開關', () => {
  const dirTpls = [
    { label: '如擬', text: '如擬', level: '第二層決行' },
    { label: '本處無意見，敬悉', text: '本處無意見，敬悉。', level: '第二層決行' },
    { label: '同意動支，請依規定核銷', text: '同意依規定動支，請依會計規定辦理核銷。', level: '第一層決行' },
    { label: '擬同意公（差）假登記', text: '擬同意以公（差）假登記。', level: '第一層決行' },
  ];
  assert.strictEqual(globalThis.GW_RECOMMEND_TEMPLATE(dirTpls, '受會：有關本校校慶園遊會協助事項').label, '本處無意見，敬悉');
  assert.strictEqual(globalThis.GW_RECOMMEND_TEMPLATE(dirTpls, '簽請核示教師參加研習公假登記案').label, '擬同意公（差）假登記');
  assert.strictEqual(globalThis.GW_RECOMMEND_TEMPLATE(dirTpls, '本案經費動支核銷請核准').label, '同意動支，請依規定核銷');
  globalThis.GW_APPLY_CONFIG({ allowDecisionSend: true });
  assert.strictEqual(globalThis.GW_ALLOW_DECISION_SEND, true);
  globalThis.GW_APPLY_CONFIG({ allowDecisionSend: false });
  assert.strictEqual(globalThis.GW_ALLOW_DECISION_SEND, false);
});

console.log(`全部 ${pass} 項新功能單元測試通過！`);
