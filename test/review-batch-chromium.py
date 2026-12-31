"""真的 Chromium 載入外掛：設定頁打開「批次核稿」存得住，清單出現「✍ 核稿」與批次按鈕，選兩件會一件接一件開。
網址全部攔下來，不會真的連出去；公文皆為虛構。公文製作頁的填寫與傳送核對由 edms-overwrite-chromium.py、edms-send.js 測。
用法：python test/review-batch-chromium.py [截圖資料夾]
"""
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
EXT = Path(__file__).resolve().parent.parent / 'extension'
SHOT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
LIST = 'https://odis.tycg.gov.tw/USER/USER_LIST_WORK_Support.aspx'
ROWS = [('1150000001', '測試用：檢送甲案研習計畫一案，請查照', '教務處'), ('1150000002', '測試用：函轉乙案競賽簡章一案，請查照', '教務處'), ('1150000003', '測試用：丙案場地借用一案，請查照', '學務處')]
PAGE = '''<!doctype html><meta charset="utf-8"><body><table><tr><td class="a">主辦公文(0)</td><td class="b">受會公文(3)</td><td class="a">決行公文(0)</td><td class="a">會核公文(0)</td></tr></table>
<input type="button" value="查 詢"><script>window.opened=[];function EDMS_Open_File(n){if(window.open('https://edms.tycg.gov.tw/x?'+n,'_blank','width=500,height=400'))opened.push(n)}</script>
<table border="1"><tr><th>製作</th><th>公文文號</th><th>主旨</th><th>主辦單位</th></tr>''' + ''.join(
    f'''<tr><td><input type="button" value="✏" onclick="EDMS_Open_File('{n}')"></td><td onclick="void OpenPopMenuUser(event,'1','{n}')"><a href="#" onclick="js_clsGDOC.EDOCWinOpen('1Y','2X')">{n}</a></td><td onclick="void OpenPopMenuUser(event,'1','{n}')">{s}</td><td>{u}</td></tr>''' for n, s, u in ROWS) + '</table>'
results = []


def check(name, ok, info=''):
    results.append(bool(ok))
    print(f'{"通過" if ok else "失敗"}：{name}' + ('' if ok else f'（{str(info)[:300]}）'))


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(tmp, channel='chromium', headless=True, ignore_default_args=['--disable-popup-blocking'], viewport={'width': 1200, 'height': 760},
                                               args=[f'--disable-extensions-except={EXT}', f'--load-extension={EXT}'])
    ctx.route('https://**/*', lambda r: r.fulfill(content_type='text/html; charset=utf-8', body=PAGE if r.request.url == LIST else ''))
    sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker')
    ctx.set_default_timeout(8000)
    opt = ctx.new_page()
    opt.goto(sw.url.rsplit('/', 1)[0] + '/options.html')
    opt.wait_for_selector('#cls-list .cls-row')
    check('設定頁：批次核稿預設關閉', not opt.is_checked('#batch-review'))
    opt.evaluate('''() => chrome.storage.local.set({ gwBatchReviewOk: true, gwConfig: { version: 1, office: '教務處', title: '教務主任', createUrl: '',
      classes: [{ cls: '019', name: '綜合', caseNo: '01' }], templates: [{ label: '擬存查', text: '擬存查', level: '第二層決行' }] } })''')
    opt.evaluate("localStorage.setItem('gwTourDone', '1')")  # 不跳新手教學
    opt.reload()
    opt.wait_for_function("document.querySelector('#office').value === '教務處'")
    opt.check('#batch-review')
    if SHOT:
        opt.locator('#batch-review').locator('xpath=ancestor::label').screenshot(path=str(SHOT / 'option.png'))
    opt.click('#save')
    opt.wait_for_timeout(500)
    opt.reload()
    opt.wait_for_function("document.querySelector('#office').value === '教務處'")
    check('設定頁：打開後存檔、重新開啟還在', opt.is_checked('#batch-review'))

    pg = ctx.new_page()
    errors = []
    pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.goto(LIST)
    pg.wait_for_selector('.batch-review')
    names = pg.eval_on_selector_all('.gw-btn.sign', 'a => a.map(b => b.textContent)')
    check('清單：自己處室「✍ 核稿」、別的處室「✍ 會辦」', names == ['✍ 核稿', '✍ 核稿', '✍ 會辦'], names)
    pg.click('.batch-review')
    pg.click('#gw-rm-all')
    pg.check('#gw-rm-read')
    if SHOT:
        pg.screenshot(path=str(SHOT / 'modal.png'))
    pg.click('#gw-rm-go')
    # 按開始之後到驗證完「被擋下」之前，都不能用 pg 讀頁面：測試工具讀一次，瀏覽器就當成老師剛按過，會放行彈出視窗
    def windows():
        return [x.url.split('?')[1] for x in ctx.pages if x.url.startswith('https://edms.tycg.gov.tw/x?')]

    def wait_until(fn, ms=9000):
        for _ in range(ms // 100):
            if fn():
                return True
            opt.wait_for_timeout(100)
        return False

    def state():
        return opt.evaluate("chrome.storage.local.get('reviewBatch')").get('reviewBatch') or {}

    take = "() => chrome.storage.local.remove('pendingSign')"  # 公文製作視窗接手工作
    done = "n => chrome.storage.local.set({ lastSign: { docNo: n, ok: true, sent: true, msg: '✓', ts: Date.now() } })"
    A, B = ROWS[0][0], ROWS[1][0]
    wait_until(lambda: windows() == [A])
    opt.evaluate(take)
    opt.wait_for_timeout(6500)  # 等「剛按過」的有效時間過去
    check('開第一件，沒回報前不開第二件', windows() == [A] and state().get('current') == A, (windows(), state()))
    opt.evaluate(done, A)
    wait_until(lambda: state().get('current') == B)
    opt.wait_for_timeout(500)
    check('（確認測試有效）瀏覽器真的擋下第二件的視窗', windows() == [A], windows())
    # 不用真的等 25 秒：把開始時間往前調
    opt.evaluate("""async () => { const r = await chrome.storage.local.get(['reviewBatch', 'pendingSign']);
      r.reviewBatch.sentAt -= 30000; r.pendingSign.ts = r.reviewBatch.sentAt; await chrome.storage.local.set(r); }""")
    wait_until(lambda: state().get('paused'))
    check('停下來說明被擋，第二件還在排隊', '沒有開出來' in state().get('reason', '') and state().get('queue') == [B], state())
    if SHOT:
        pg.screenshot(path=str(SHOT / 'bar.png'))
    pg.click('#gw-review-bar button.pri')
    wait_until(lambda: windows() == [A, B])
    check('按「開啟這一件」→ 第二件開出來', windows() == [A, B], windows())
    opt.evaluate(take)
    opt.evaluate(done, B)
    pg.wait_for_selector('#gw-review-bar', state='detached', timeout=9000)
    check('兩件依序做完並顯示結果', pg.evaluate('opened') == [A, B] and '已送出 2 件' in pg.inner_text('#gw-odis-done'), pg.evaluate('opened'))
    check('頁面沒有錯誤', not errors, errors)
    ctx.close()
sys.exit(0 if all(results) else 1)
