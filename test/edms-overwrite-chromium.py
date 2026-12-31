"""便簽已經寫了不同內容時，選範本要先問要不要換掉；按「取消」不改內容、不動檔號、也不送出。

用真的 Chromium 開一個模擬的公文製作頁（檔號視窗、決行層級、便簽編輯器），從清單交接一路跑到填完。
空白便簽的樣子（只有一個 &nbsp;）、換行後會多出同名段落，都照 2026-11 實機看到的寫。

用法：python test/edms-overwrite-chromium.py
"""
import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

ROOT = Path(__file__).resolve().parent.parent
MAIN_JS = (ROOT / 'extension' / 'edms-main.js').read_text(encoding='utf-8')
EDMS_JS = (ROOT / 'extension' / 'edms.js').read_text(encoding='utf-8')
results = []


def check(name, ok, extra=''):
    results.append((ok, f"{'通過' if ok else '失敗'}：{name}{('（' + str(extra) + '）') if extra and not ok else ''}"))


def para(html, first=True):
    # 真實便簽第一段才有 id，按 Enter 多出來的段落只有 prngroup
    return f'<div class="Content_F16pt_T0" contenteditable="true" {"id=不分段有項次 " if first else ""}prngroup="不分段有項次">{html}</div>'


PAGE = """<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><title>公文製作模擬頁</title></head><body>
<span>文號1150007509</span>
<div class="RadMenu" id="menu"></div>
<div id="side" %(side)s><div class="contentFormat" id="b-file">檔號</div><div class="contentFormat" id="b-level">決行層級</div></div>
<button type="button" id="b-sign">簽</button>
<ol id="檔號"><li data-bullet="保存年限：">%(keep)s</li></ol>
<div><select id="decisionSelector"><option>第二層決行</option><option>第一層決行</option><option>第三層決行</option></select><span class="ui-selectmenu-button">第二層決行</span>
<ul class="ui-selectmenu-menu"><li><div>第一層決行</div></li><li><div>第二層決行</div></li><li><div>第三層決行</div></li></ul></div>
<div id="paper">%(paper)s</div>
%(flow)s
<script>
  window.log = { file: 0, save: 0, send: 0 };
  window.levelClicks = 0;
  document.getElementById('b-level').addEventListener('click', () => { window.levelClicks += 1; });
  for (const li of document.querySelectorAll('.ui-selectmenu-menu li')) li.addEventListener('click', () => { document.getElementById('decisionSelector').value = li.textContent; });
  const paper = document.getElementById('paper');
  const wrap = (el) => el && ({ $: el, setHtml(h) { el.innerHTML = h; }, setText(t) { el.textContent = t; }, getText: () => el.textContent });
  const editor = {
    editable: () => ({ $: paper, findOne: (s) => wrap(paper.querySelector(s)) }),
    focus() {}, fire() {}, focusManager: { blur() {} },
    createRange: () => ({ moveToElementEditEnd() {}, select() {} }),
  };
  window.CKEDITOR = { instances: { editor1: editor } };
  window.$find = (id) => id === 'menu' && { findItemByText: (t) => ((t !== '儲存' && t !== '傳送') || (t === '傳送' && window.okPressed) ? null : {
    get_visible: () => true, get_enabled: () => true,
    click() { if (t === '儲存') log.save += 1; if (t === '傳送') { log.send += 1; if (window.sendTo) openSendWin(); } } }) };
  // 模擬「線上簽核傳送」視窗：方式和對象由公文系統帶入，記下「確定」有沒有被按
  window.okPressed = 0;
  const openSendWin = () => {
    const f = document.createElement('iframe');
    f.srcdoc = `<input id="rcbcEVN_NAME_Input" value="${window.sendTo[0]}"><input id="rcbcUSER_NAME_Input" value="${window.sendTo[1]}">`
      + `<input id="rtbcPIN_CODE" value="${window.sendTo[2] === undefined ? '******' : window.sendTo[2]}"><button id="RadButtonOK" onclick="parent.pressOk()">確定</button><script>window.$find = () => ({});<\\/script>`;
    f.id = 'send-win';
    document.body.appendChild(f);
  };
  // 按下「確定」後視窗關掉、公文離開，上方選單的「傳送」也跟著不見
  window.pressOk = () => { window.okPressed += 1; setTimeout(() => document.getElementById('send-win').remove(), 50); };
  document.getElementById('b-sign').addEventListener('click', () => { document.getElementById('side').hidden = false; });
  // 模擬承辦人的檔號比較晚才載入：開始填便簽之後才出現
  window.addEventListener('message', (ev) => {
    if (window.lateKeep && ev.data && ev.data.type === 'GW_SIGN_FILL') setTimeout(() => { document.querySelector('ol li').textContent = window.lateKeep; }, 700);
  });
  window.closeFile = () => {
    document.getElementById('file-win').remove();
    document.querySelector('ol li').textContent = '10';
    if (window.lateText) paper.firstElementChild.textContent = window.lateText; // 模擬草稿比較晚才載入
  };
  document.getElementById('b-file').addEventListener('click', () => {
    log.file += 1;
    const f = document.createElement('iframe');
    f.id = 'file-win';
    f.srcdoc = '<table><tr class="rgRow"><td>019</td><td>綜合業務</td></tr></table><input id="rtbcFILE_FK"><input id="rtbcCASE_NO"><button id="RadButtonOK" onclick="parent.closeFile()">確定</button>';
    document.body.appendChild(f);
  });
</script></body></html>"""

STUB = """
  window.__store = { signAutoSend: false, edmsGuideDismissed: true };
  window.__stat = 0;
  const listeners = [];
  window.chrome = {
    storage: {
      local: {
        get: () => Promise.resolve({ ...window.__store }),
        set: (o) => { Object.assign(window.__store, o); if (o.lastSign) (window.__signs = window.__signs || []).push(o.lastSign); return Promise.resolve(); },
        remove: (k) => { for (const x of [].concat(k)) delete window.__store[x]; return Promise.resolve(); },
      },
      onChanged: { addListener: (f) => listeners.push(f) },
    },
    // 背景程式代按「確定」：照座標點下去，跟真的滑鼠一樣要點得到按鈕
    runtime: { sendMessage: (m) => {
      if (!m || m.type !== 'GW_TRUSTED_CLICK') return Promise.resolve({});
      const f = document.elementFromPoint(m.x, m.y);
      const r = f.getBoundingClientRect();
      f.contentDocument.elementFromPoint(m.x - r.left - f.clientLeft, m.y - r.top - f.clientTop).click();
      return Promise.resolve({ ok: true });
    } },
  };
  const attach = Element.prototype.attachShadow;
  Element.prototype.attachShadow = function (o) { const r = attach.call(this, { ...o, mode: 'open' }); window.__root = r; return r; };
  globalThis.GW_CONFIGURED = true;
  globalThis.GW_FILE_CLASSES = [{ cls: '019', name: '綜合業務', caseNo: '01' }];
  globalThis.GW_SIGN_TEMPLATES = [{ label: '擬存參', text: '擬存參', level: '第二層決行' }];
  globalThis.GW_CONFIG_READY = Promise.resolve();
"""

HAND_IN = """(job) => {
  window.__signs = [];
  window.__store.pendingSign = { docNo: '1150007509', ts: Date.now(), level: '第二層決行', fileClass: '019', caseNo: '01', autoSend: false, ...job };
}"""
STATE = """() => ({
  paper: document.getElementById('paper').innerText.replace(/\\s+/g, ' ').trim(),
  ok: window.okPressed,
  sent: Object.keys(window.__store.gwSentDocs || {}),
  log: window.log,
  level: window.levelClicks,
  dec: document.getElementById('decisionSelector').value,
  sign: (window.__signs || [])[0] || null,
  toast: (window.__root.querySelector('.toast.show') || {}).innerText || '',
  guard: Number(window.__store.gwSignSuccessCount) > 0 || !!(window.__store.gwStats && window.__store.gwStats.sign > 0),
  err: !!window.__root.querySelector('.toast.show.err'),
  stat: JSON.stringify(window.__store.statSign || window.__store.gwStats || window.__store.stats || null),
})"""

HAND = '本案已於校務會議討論，擬請各處室配合辦理'
OTHERS = ('<div prngroup="不分段有項次" contenteditable="false">教務處意見甲</div>'
          '<section><div prngroup="不分段有項次" contenteditable="true">學務處意見乙</div></section>')
SIMPLE = {'label': '擬存參', 'text': '擬存參'}
REVIEW = {'label': '敬悉', 'text': '敬悉。', 'review': True, 'fileClass': ''}
REVIEW2 = {'label': '配合辦理', 'text': '配合辦理。', 'review': True, 'fileClass': '019'}
MULTI = {'label': '出差研習', 'text': '擬：\n1.職將報名參加研習\n2.敬會人事主任'}


RESEND = {'label': '直接往下送', 'resend': True, 'fileClass': '', 'level': ''}
ONWARD = {**RESEND, 'autoSend': True}  # 勾著「填好後自動傳送」
BOSS = ['陳核', '教務主任王小明']


def flow(*times):
    # 右下角的簽核意見：每個人一個名字、一筆時間、一則意見（照 2026-12-31 畫面，姓名虛構）
    return '<ul class="RadTreeView">' + ''.join(
        f'<li><div><span class="rtIn">處室{i}王小明</span></div><ul><li><div><img alt=""><span class="rtIn">{t}</span></div></li><li><div><span class="rtIn">知悉</span></div></li></ul></li>'
        for i, t in enumerate(times, 1)) + '</ul>'


BACK = flow('115/12/29 13:34', '115/12/29 13:39', '115/12/29 15:14')

# 老師自己打好便簽，再按面板上的「✍ 我自己打好了，接著幫我送」（2026-12-31 公開倉 Issue 9）
TYPED = """([auto, level, allow]) => {
  const r = window.__root;
  globalThis.GW_ALLOW_DECISION_SEND = allow;
  window.__signs = [];
  r.querySelector('.fab-sign').click();
  const cb = r.querySelector('.auto');
  if (cb.checked !== auto) cb.click();
  const sel = r.querySelector('.typed-level');
  window.__prefill = sel && sel.value;
  if (sel && level) { sel.value = level; sel.dispatchEvent(new Event('change', { bubbles: true })); }
  const go = r.querySelector('.typed-go');
  if (go) go.click();
}"""


async def typed(browser, paper, auto=True, level='', allow=False, accept=True, keep='', tree='', send_to=None, late=''):
    page = await browser.new_page()
    asked = []

    async def on_dialog(d):
        asked.append(d.message)
        await (d.accept() if accept else d.dismiss())

    page.on('dialog', on_dialog)
    await page.set_content(PAGE % {'side': '', 'paper': paper, 'keep': keep, 'flow': tree})
    await page.evaluate(STUB)
    await page.evaluate('([a, b]) => { window.sendTo = a; window.lateText = b; }', [send_to or BOSS, late])
    await page.add_script_tag(content=MAIN_JS)
    await page.add_script_tag(content=EDMS_JS)
    await page.wait_for_timeout(300)
    before = await page.evaluate("() => document.getElementById('paper').innerHTML")
    await page.evaluate(TYPED, [auto, level, allow])
    try:
        await page.wait_for_function('() => (window.__signs || []).length > 0', timeout=30000)
    except Exception:
        pass  # 等不到就往下，讓檢查印出實際狀態
    s = await page.evaluate(STATE)
    s['same'] = before == await page.evaluate("() => document.getElementById('paper').innerHTML")
    s['prefill'] = await page.evaluate('() => window.__prefill')
    await page.close()
    return asked, s


async def case(browser, paper, jobs, accept=True, side='', late='', keep='', late_keep='', between='', tree='', send_to=None):
    """依序交接 jobs；回傳每一件的（詢問內容, 結束狀態）"""
    page = await browser.new_page()
    asked = []

    async def on_dialog(d):
        asked.append(d.message)
        await (d.accept() if accept else d.dismiss())

    page.on('dialog', on_dialog)
    await page.set_content(PAGE % {'side': side, 'paper': paper, 'keep': keep, 'flow': tree})
    await page.evaluate(STUB)
    if send_to:
        await page.evaluate('(t) => { window.sendTo = t; }', send_to)
    if late:
        await page.evaluate('(t) => { window.lateText = t; }', late)
    if late_keep:
        await page.evaluate('(t) => { window.lateKeep = t; }', late_keep)
    await page.add_script_tag(content=MAIN_JS)
    await page.add_script_tag(content=EDMS_JS)
    out = []
    for job in jobs:
        n = len(asked)
        await page.evaluate(HAND_IN, job)
        try:
            await page.wait_for_function('() => (window.__signs || []).length > 0', timeout=30000)
        except Exception:
            pass  # 等不到就往下，讓檢查印出實際狀態
        out.append((asked[n:], await page.evaluate(STATE)))
        if between:
            await page.evaluate(between)
            out[-1][1]['sentAfter'] = await page.evaluate('() => window.__sentAfter || null')
    await page.close()
    return out


# 模擬「已經自動送出」的回報，再讀一次記錄
SENT_MSG = """async () => {
  window.postMessage({ type: 'GW_SIGN_DONE', ok: true, msg: '陳核 → 校長', steps: ['便簽', '檔號', '決行層級', '內容', '傳送'] }, '*');
  await new Promise((r) => setTimeout(r, 300));
  window.__sentAfter = Object.keys(window.__store.gwSentDocs || {});
}"""


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        jobs = {
            'cancel': case(browser, para(HAND), [{**SIMPLE, 'autoSend': True}], accept=False),
            'accept': case(browser, para(HAND), [SIMPLE]),
            'blank': case(browser, para('&nbsp;'), [SIMPLE]),
            'fresh': case(browser, para('&nbsp;'), [SIMPLE], side='hidden'),
            'same': case(browser, para('擬存參'), [SIMPLE]),
            'bullets': case(browser, para('擬：<ol><li>一、職將報名參加研習</li><li>二、敬會人事主任</li></ol>'), [MULTI]),
            'split': case(browser, para('&nbsp;') + para(HAND, first=False), [SIMPLE], accept=False),
            'splitok': case(browser, para('&nbsp;') + para(HAND, first=False), [SIMPLE]),
            'others': case(browser, para('&nbsp;') + OTHERS, [SIMPLE]),
            'ours': case(browser, para('&nbsp;'), [SIMPLE, MULTI]),
            'rv': case(browser, para('&nbsp;'), [REVIEW]),
            'rvsend': case(browser, para('&nbsp;'), [{**REVIEW, 'autoSend': True}]),
            'rvkeep': case(browser, para('&nbsp;'), [REVIEW], keep='10'),
            'rvcls': case(browser, para('&nbsp;'), [{**REVIEW, 'fileClass': '019'}]),
            'rvkeepcls': case(browser, para('&nbsp;'), [{**REVIEW, 'fileClass': '019'}], keep='10'),
            'rvlate': case(browser, para('&nbsp;'), [{**REVIEW, 'fileClass': '019'}], late_keep='5'),
            'rvswap': case(browser, para('&nbsp;'), [{**REVIEW, 'fileClass': '019'}, REVIEW2]),
            'rvhand': case(browser, para('&nbsp;'), [{**REVIEW, 'fileClass': '019'}, REVIEW2], between="() => { document.querySelector('ol li').textContent = '永久'; }"),
            'mainkeep': case(browser, para('&nbsp;'), [SIMPLE], keep='10'),
            'nocls': case(browser, para('&nbsp;'), [{**SIMPLE, 'fileClass': ''}]),
            'late': case(browser, para('&nbsp;'), [SIMPLE], accept=False, late=HAND),
            'backno': case(browser, para('擬存參'), [{**SIMPLE, 'autoSend': True}], accept=False, tree=BACK),
            'backyes': case(browser, para(HAND), [SIMPLE], tree=BACK),
            'again': case(browser, para('擬存參'), [{**SIMPLE, 'again': True}], accept=False),
            'one': case(browser, para('擬存參'), [SIMPLE], tree=flow('115/12/29 13:34')),
            'rvback': case(browser, para('擬存參'), [{'label': '擬存參', 'text': '擬存參', 'review': True, 'fileClass': ''}], tree=BACK, keep='10'),
            'next': case(browser, para(HAND), [RESEND], tree=BACK, send_to=['陳核', '校長王小明']),
            'nextco': case(browser, para(HAND), [RESEND], send_to=['會辦', '總務處王小明']),
            'nextblank': case(browser, para('&nbsp;'), [RESEND], send_to=['陳核', '校長王小明']),
            'nextfail': case(browser, para(HAND), [RESEND]),
            'go': case(browser, para(HAND), [ONWARD], tree=BACK, send_to=BOSS),
            'goagain': case(browser, para(HAND), [{**ONWARD, 'again': True}], send_to=BOSS),
            'goco': case(browser, para(HAND), [ONWARD], tree=BACK, send_to=['會辦', '總務處王小明']),
            'goback': case(browser, para(HAND), [ONWARD], tree=BACK, send_to=['退回', '教務主任王小明']),
            'godec': case(browser, para(HAND), [{**ONWARD, 'allowDecisionSend': True}], tree=BACK, send_to=['決行', '教務主任王小明']),
            'golevel': case(browser, para(HAND), [ONWARD], tree=BACK + '<span id="決行層級">第二層決行</span>', send_to=['陳核', '校長王小明']),
            'gotop': case(browser, para(HAND), [ONWARD], tree=BACK + '<span id="決行層級">第一層決行</span>', send_to=['陳核', '校長王小明']),
            'gopin': case(browser, para(HAND), [ONWARD], tree=BACK, send_to=[*BOSS, '']),
            'gonone': case(browser, para(HAND), [ONWARD], tree=BACK, send_to=['陳核', '']),
            'gofirst': case(browser, para(HAND), [ONWARD], send_to=BOSS),
            'gofirstno': case(browser, para(HAND), [ONWARD], accept=False, send_to=BOSS),
            'goblank': case(browser, para('&nbsp;'), [ONWARD], send_to=BOSS),
            't_go': typed(browser, para(HAND)),
            't_hold': typed(browser, para(HAND), auto=False),
            't_list': typed(browser, para('擬：<ol class="rootlist"><li>職將報名參加研習</li><li>敬會人事主任</li></ol>')),
            't_split': typed(browser, para('&nbsp;') + para(HAND, first=False)),
            't_keep': typed(browser, para(HAND), keep='10'),
            't_blank': typed(browser, para('&nbsp;')),
            't_level': typed(browser, para(HAND), level='第一層決行', send_to=['陳核', '校長王小明']),
            't_prefill': typed(browser, para(HAND), auto=False, tree='<span id="決行層級">第三層決行</span>'),
            't_change': typed(browser, para(HAND), late='換成別的內容'),
            't_back': typed(browser, para(HAND), tree=BACK),
            't_backno': typed(browser, para(HAND), tree=BACK, accept=False),
            't_boss': typed(browser, para(HAND), level='第二層決行', send_to=['陳核', '校長王小明']),
            't_return': typed(browser, para(HAND), send_to=['退回', '教務主任王小明']),
            't_nobody': typed(browser, para(HAND), send_to=['陳核', '']),
            't_dec': typed(browser, para(HAND), send_to=['決行', '教務主任王小明']),
            't_decok': typed(browser, para(HAND), allow=True, keep='10', level='第二層決行', send_to=['決行', '教務主任王小明']),
            't_dectop': typed(browser, para(HAND), allow=True, level='第一層決行', send_to=['決行', '教務主任王小明']),
            'sent': case(browser, para('&nbsp;'), [SIMPLE], between=SENT_MSG),
            'rvsent': case(browser, para('&nbsp;'), [REVIEW], between=SENT_MSG),
        }
        done = dict(zip(jobs, await asyncio.gather(*jobs.values())))
        await browser.close()

    asked, s = done['cancel'][0]
    check('已有不同內容 → 先問一次，並寫出原本內容和範本名稱', len(asked) == 1 and HAND[:10] in asked[0] and '擬存參' in asked[0], asked)
    check('勾了自動傳送 → 詢問時提醒換掉後會自動傳送', len(asked) == 1 and '自動傳送' in asked[0], asked)
    check('按「取消」→ 原本內容、檔號都沒動，也沒有存檔或傳送', s['paper'] == HAND and s['log'] == {'file': 0, 'save': 0, 'send': 0}, s)
    check('按「取消」→ 提示已取消，不當成出錯，清單也不會顯示已送出',
          '已取消' in s['toast'] and not s['err'] and '✗' not in s['toast'] and s['sign'] and s['sign']['ok'] is False and s['sign']['sent'] is False, s)

    asked, s = done['accept'][0]
    check('按「確定」→ 換成範本內容並填完檔號', len(asked) == 1 and s['paper'] == '擬存參' and s['log']['file'] == 1 and s['sign'] and s['sign']['ok'] is True, [asked, s])
    check('沒勾自動傳送 → 詢問時不會說要自動傳送', len(asked) == 1 and '自動傳送' not in asked[0], asked)

    for key, name in (('blank', '空白便簽'), ('fresh', '剛按「簽」開出來的便簽'), ('same', '內容和範本相同')):
        asked, s = done[key][0]
        check(f'{name} → 不多問，直接填好', not asked and s['paper'] == '擬存參' and s['sign'] and s['sign']['ok'] is True, [asked, s])
    asked, s = done['bullets'][0]
    check('同一份多行範本（項次已存成文字）→ 不多問', not asked and s['sign'] and s['sign']['ok'] is True, [asked, s])
    asked, s = done['split'][0]
    check('字寫在換行後的第二段 → 也算有內容，會先問', len(asked) == 1 and HAND in s['paper'] and s['log']['file'] == 0, [asked, s])
    asked, s = done['splitok'][0]
    check('字寫在第二段，按「確定」→ 整份換成範本，不會混在一起', len(asked) == 1 and s['paper'] == '擬存參', [asked, s])
    asked, s = done['others'][0]
    check('畫面上別人寫的意見 → 不會問，也不會被清掉', not asked and s['paper'] == '擬存參 教務處意見甲 學務處意見乙', [asked, s])
    (a1, s1), (a2, s2) = done['ours']
    check('剛用範本填的內容，再換另一個範本 → 不多問', not a1 and not a2 and '敬會人事主任' in s2['paper'], [a1, a2, s2])
    asked, s = done['late'][0]
    check('草稿比較晚才載入 → 填內容前再確認一次，取消就保留原文', len(asked) == 1 and s['paper'] == HAND and '檔號' in s['toast'], [asked, s])

    asked, s = done['rv'][0]
    check('會辦沒設定檔號 → 照樣填好意見，不去動檔號', s['paper'] == '敬悉。' and s['log'] == {'file': 0, 'save': 0, 'send': 0} and s['sign'] and s['sign']['ok'] is True, s)
    check('會辦沒設定檔號 → 提醒檔號還沒填，不會說檔號已填好', '檔號還沒填' in s['toast'] and '便簽：檔號' not in s['toast'] and not s['err'], s['toast'])
    check('會辦沒設定檔號 → 不算進「第一份簽辦成功」，新手保護還在', not s['guard'], s)
    asked, s = done['rvsend'][0]
    check('會辦沒檔號卻勾了自動傳送 → 停在填好，不存檔也不傳送', s['paper'] == '敬悉。' and s['log'] == {'file': 0, 'save': 0, 'send': 0} and '沒有自動傳送' in s['toast'] and s['sign']['sent'] is False, s)
    asked, s = done['rvkeep'][0]
    check('便簽本來就有檔號 → 不去動它，也不提醒要補', s['paper'] == '敬悉。' and s['log']['file'] == 0 and s['level'] == 0 and '檔號還沒填' not in s['toast'] and s['sign']['ok'] is True, s)
    asked, s = done['rvkeepcls'][0]
    check('有設定檔號、但便簽已有檔號 → 會辦只填意見，檔號和決行層級都不更動', s['paper'] == '敬悉。' and s['log']['file'] == 0 and s['level'] == 0 and '檔號和決行層級沒有更動' in s['toast'] and '未更動' not in s['toast'] and s['sign']['ok'] is True, s)
    check('沿用承辦人的檔號 → 不算進「第一份簽辦成功」', not s['guard'], s)
    asked, s = done['rvlate'][0]
    check('承辦人的檔號比較晚才載入 → 會等一下，不會搶先蓋掉', s['paper'] == '敬悉。' and s['log']['file'] == 0 and s['level'] == 0, s)
    (_, a), (_, b) = done['rvswap']
    check('同一頁換選另一個意見 → 外掛自己填的檔號照樣更新', a['log']['file'] == 1 and b['log']['file'] == 2 and b['level'] == 2 and b['paper'] == '配合辦理。', [a, b])
    (_, a), (_, b) = done['rvhand']
    check('填好後老師自己改過檔號 → 再換意見就不更動', b['log']['file'] == 1 and b['level'] == 1 and b['paper'] == '配合辦理。', [a, b])
    asked, s = done['mainkeep'][0]
    check('主辦簽辦 → 便簽已有檔號也照設定填，跟以前一樣', s['log']['file'] == 1 and s['level'] == 1 and s['paper'] == '擬存參', s)
    asked, s = done['rvcls'][0]
    check('有設定檔號的會辦 → 跟以前一樣填檔號', s['log']['file'] == 1 and s['paper'] == '敬悉。' and s['guard'], s)
    asked, s = done['nocls'][0]
    check('主辦簽辦沒有檔號 → 還是擋下來', s['paper'] == '' and s['log']['file'] == 0 and s['err'] and s['sign']['ok'] is False, s)

    # 會辦回來的公文（2026-12-31）
    zero = {'file': 0, 'save': 0, 'send': 0}
    asked, s = done['backno'][0]
    check('已有兩人以上簽過 → 就算範本跟原本一樣也要先問，並說明會辦完成按「取消」', len(asked) == 1 and '會辦完成' in asked[0] and '取消' in asked[0] and '擬存參' in asked[0], asked)
    check('會辦回來按「取消」→ 內容、檔號、決行層級都沒動，也沒有送出', s['paper'] == '擬存參' and s['log'] == zero and s['level'] == 0 and '已取消' in s['toast'] and not s['err'], s)
    asked, s = done['backyes'][0]
    check('被退回要改，按「確定」→ 只問一次就換成範本', len(asked) == 1 and s['paper'] == '擬存參' and s['sign'] and s['sign']['ok'] is True, [asked, s])
    asked, s = done['again'][0]
    check('清單標記送出過，頁面讀不到簽核意見 → 還是會先問', len(asked) == 1 and s['log'] == zero, [asked, s])
    asked, s = done['one'][0]
    check('只有自己一筆時間 → 不多問', not asked and s['sign'] and s['sign']['ok'] is True, [asked, s])
    asked, s = done['rvback'][0]
    check('受會／會核本來就有別人簽過 → 不多問', not asked and s['sign'] and s['sign']['ok'] is True, [asked, s])
    asked, s = done['next'][0]
    check('沒勾自動傳送，直接往下送 → 只打開傳送視窗，便簽、檔號都沒動', not asked and s['paper'] == HAND and s['log'] == {'file': 0, 'save': 0, 'send': 1} and s['level'] == 0, [asked, s])
    check('沒勾自動傳送，直接往下送 → 不會代按「確定」，並寫出目前的傳送方式和對象', s['ok'] == 0 and '還沒送出' in s['toast'] and '陳核 → 校長王小明' in s['toast'] and not s['err'], s)
    check('直接往下送 → 清單不會顯示已送出，也不寫出對象姓名', s['sign'] and s['sign']['sent'] is False and '王小明' not in s['sign']['msg'] and not s['sent'], s['sign'])
    asked, s = done['nextco'][0]
    check('公文系統預設又是會辦 → 提醒改選「陳核」', s['ok'] == 0 and '改選「陳核」' in s['toast'], s)
    asked, s = done['nextblank'][0]
    check('便簽還是空的 → 不打開傳送，請老師先簽辦', s['log'] == zero and s['err'] and '還沒簽辦過' in s['toast'], s)
    asked, s = done['nextfail'][0]
    check('傳送視窗沒開出來 → 顯示原因，不當成完成', s['err'] and '沒有開出來' in s['toast'] and s['sign']['ok'] is False, s)

    # 勾著自動傳送：核對無誤就一路送出去，有疑慮才停（2026-12-31 使用者實機回報：都帶對了還要自己按確定）
    asked, s = done['go'][0]
    check('勾了自動傳送，直接往下送 → 核對是陳核就自動按一次「確定」，不多問', not asked and s['ok'] == 1 and s['log']['send'] == 1 and not s['err'], [asked, s])
    check('自動往下送 → 便簽、檔號、決行層級都沒動，也不重新存檔', s['paper'] == HAND and s['log'] == {'file': 0, 'save': 0, 'send': 1} and s['level'] == 0, s)
    check('自動往下送 → 清單顯示已送出、不寫對象姓名，並記下文號', s['sign'] and s['sign']['ok'] is True and s['sign']['sent'] is True and '已往下送' in s['sign']['msg'] and '王小明' not in s['sign']['msg'] and s['sent'] == ['1150007509'], s)
    asked, s = done['goagain'][0]
    check('清單已經標記送出過 → 頁面讀不到簽核意見也不多問，照樣送出', not asked and s['ok'] == 1 and s['sign']['sent'] is True, [asked, s])
    asked, s = done['gotop'][0]
    check('第一層決行、對象是校長 → 照樣送出', not asked and s['ok'] == 1, [asked, s])
    for key, name, hint in (('goco', '系統預設又是會辦', '改選「陳核」'), ('goback', '傳送方式是退回', '退回'), ('godec', '傳送方式是決行（就算允許自動決行）', '決行'),
                            ('golevel', '便簽是第二層決行，對象卻是校長', '校長'), ('gonone', '傳送對象空白', '傳送對象是空的')):
        asked, s = done[key][0]
        check(f'{name} → 停下來不代按，說明還沒送出和原因', s['ok'] == 0 and '還沒送出' in s['toast'] and hint in s['toast'] and s['sign'] and s['sign']['sent'] is False and not s['sent'], s)
    asked, s = done['gopin'][0]
    check('PIN 沒記住 → 不代按，請老師自己輸入，也不會說沒打開傳送', s['ok'] == 0 and 'PIN' in s['toast'] and '沒有打開傳送' not in s['toast'] and s['sign']['sent'] is False, s)
    asked, s = done['gofirst'][0]
    check('看不出送出過 → 先問一次，按「確定」才送', len(asked) == 1 and '會辦' in asked[0] and s['ok'] == 1, [asked, s])
    asked, s = done['gofirstno'][0]
    check('看不出送出過，按「取消」→ 連傳送視窗都不開，不當成出錯', len(asked) == 1 and s['log'] == zero and s['ok'] == 0 and '沒有送出' in s['toast'] and not s['err'] and s['sign']['sent'] is False, [asked, s])
    asked, s = done['goblank'][0]
    check('勾了自動傳送但便簽是空的 → 不問也不送', not asked and s['log'] == zero and s['ok'] == 0 and '還沒簽辦過' in s['toast'], [asked, s])
    check('主辦公文送出後 → 記下文號，回來時清單才認得', done['sent'][0][1]['sentAfter'] == ['1150007509'], done['sent'][0][1])
    check('會辦意見送出 → 不記（受會公文不會回到主辦清單）', done['rvsent'][0][1]['sentAfter'] == [], done['rvsent'][0][1])

    # 自己手打的便簽，外掛只接手後面的步驟（公開倉 Issue 9）
    asked, s = done['t_go']
    check('自己打好，勾著自動傳送 → 填檔號、選決行層級、存檔、傳送各一次，不多問', not asked and s['log'] == {'file': 1, 'save': 1, 'send': 1} and s['level'] == 1 and s['ok'] == 1 and not s['err'], [asked, s])
    check('自己打好 → 便簽一個字都沒動', s['paper'] == HAND and s['same'], s)
    check('自己打好送出 → 清單顯示已送出，並記下文號', s['sign'] and s['sign']['ok'] is True and s['sign']['sent'] is True and s['sent'] == ['1150007509'], s)
    check('自己打好送出 → 清單那一列不寫對象姓名', s['sign'] and '王小明' not in s['sign']['msg'], s['sign'])
    asked, s = done['t_hold']
    check('自己打好，沒勾自動傳送 → 只填檔號和決行層級，不存檔也不傳送', s['log'] == {'file': 1, 'save': 0, 'send': 0} and s['level'] == 1 and s['same'] and s['sign'] and s['sign']['sent'] is False, s)
    check('自己打好，沒勾自動傳送 → 說明內容沒動、還沒送出', '內容沒有更動' in s['toast'] and '「傳送」' in s['toast'] and not s['err'], s['toast'])
    asked, s = done['t_list']
    check('自己打的是「一、二、」項次 → 項次結構也不變', s['ok'] == 1 and s['same'], s)
    asked, s = done['t_split']
    check('字打在換行後的第二段 → 不會當成空白', s['ok'] == 1 and s['same'], s)
    asked, s = done['t_keep']
    check('便簽已經選過檔號 → 沿用不更動，其他照做，並說明檔號沿用', s['log'] == {'file': 0, 'save': 1, 'send': 1} and s['level'] == 1 and s['ok'] == 1 and '檔號沿用' in s['toast'], s)
    asked, s = done['t_blank']
    check('便簽是空的 → 停下來，檔號、決行層級、存檔、傳送都不做', s['log'] == zero and s['level'] == 0 and s['ok'] == 0 and s['err'] and '便簽還是空的' in s['toast'], s)
    asked, s = done['t_level']
    check('決行層級照老師選的填', s['dec'] == '第一層決行' and s['ok'] == 1, s)
    asked, s = done['t_prefill']
    check('便簽上已經有決行層級 → 面板先帶出同一層，不會改成別的', s['prefill'] == '第三層決行' and s['dec'] == '第三層決行', s)
    asked, s = done['t_change']
    check('填檔號時便簽內容變了 → 停下來，不存檔也不傳送', s['log'] == {'file': 1, 'save': 0, 'send': 0} and s['err'] and '不一樣' in s['toast'] and s['sign'] and s['sign']['sent'] is False, s)
    asked, s = done['t_back']
    check('已經送出去簽核過的公文 → 先問一次，按「確定」才接著送', len(asked) == 1 and '會辦' in asked[0] and '退回' in asked[0] and s['ok'] == 1 and s['same'], [asked, s])
    asked, s = done['t_backno']
    check('已經送出去簽核過，按「取消」→ 什麼都不做，不當成出錯', len(asked) == 1 and s['log'] == zero and s['level'] == 0 and s['ok'] == 0 and not s['err'] and '沒有送出' in s['toast'], [asked, s])
    for key, name, hint in (('t_boss', '第二層決行，對象卻是校長', '校長'), ('t_return', '傳送方式是退回', '退回'), ('t_nobody', '傳送對象空白', '傳送對象是空的'),
                            ('t_dec', '傳送方式是決行，沒開自動決行', '決行'), ('t_dectop', '開了自動決行，但選的是第一層', '第二層決行')):
        asked, s = done[key]
        check(f'自己打好：{name} → 停下來不代按', s['log']['send'] == 1 and s['ok'] == 0 and s['err'] and hint in s['toast'] and s['sign'] and s['sign']['sent'] is False and not s['sent'], s)
    asked, s = done['t_decok']
    check('自己打好：開了自動決行、選第二層，檔號沿用也照樣送出', s['ok'] == 1 and s['log']['file'] == 0, s)

    print('\n'.join(t for _, t in results))
    sys.exit(0 if all(ok for ok, _ in results) else 1)


asyncio.run(main())
