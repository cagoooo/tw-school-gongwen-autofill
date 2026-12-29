"""用真實 Chromium 驗證「我的設定」的會辦對象：填職稱會提醒、沒填對象不能存檔、正確填法照常存檔。

用法：python test/co-target-options.py [extension 資料夾]
"""
import sys
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / (sys.argv[1] if len(sys.argv) > 1 else 'extension')
OUT = ROOT / 'test' / 'out'
results = []


def check(name, ok, extra=''):
    results.append(f"{'通過' if ok else '失敗'}：{name}{'' if ok or not extra else f'（{extra}）'}")


CFG = """() => chrome.storage.local.set({ gwConfig: {
  version: 1, office: '教務處', title: '資訊組長', createUrl: '',
  classes: [{ cls: '019', name: '綜合業務', caseNo: '01' }],
  templates: [
    { label: '擬存參', text: '擬存參', level: '第二層決行' },
    { label: '計畫申請', text: '擬：提出申請', level: '第二層決行', coUnits: [] },
  ] } })"""
SAVED = "async () => (await chrome.storage.local.get('gwConfig')).gwConfig.templates.find((t) => t.label === '計畫申請')"
OVERFLOW = '() => document.documentElement.scrollWidth - document.documentElement.clientWidth'

with sync_playwright() as pw, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    ctx = pw.chromium.launch_persistent_context(
        tmp, channel='chromium', headless=True, viewport={'width': 1280, 'height': 900},
        args=[f'--disable-extensions-except={EXT}', f'--load-extension={EXT}'],
    )
    sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker', timeout=15000)
    sw.evaluate(CFG)
    sw.evaluate("() => chrome.storage.local.set({ seenOptionsTour: true })")
    errors = []
    page = ctx.new_page()
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(f"chrome-extension://{sw.url.split('/')[2]}/options.html")
    card = page.locator('#tpl-list .tpl').nth(1)
    card.wait_for(state='attached', timeout=10000)
    page.wait_for_timeout(1200)
    page.evaluate("() => { const o = document.querySelector('#tut-overlay'); if (o) o.classList.remove('show'); }")

    def msg():
        return page.locator('#msg').text_content() or ''

    def save(expect):
        page.evaluate("() => document.querySelector('#save').click()")
        try:
            page.wait_for_function("t => (document.querySelector('#msg').textContent || '').includes(t)", arg=expect, timeout=5000)
        except Exception:
            pass
        return msg()

    def tip(row=0):
        t = card.locator('.co-row').nth(row).locator('.co-tip')
        return t.text_content() if t.is_visible() else ''

    def fill(row, unit, parent):
        box = card.locator('.co-row').nth(row).locator('input')
        box.nth(0).fill(unit)
        box.nth(1).fill(parent)
        box.nth(1).press('Tab')

    check('沒勾「要會辦」時不顯示會辦說明', not card.locator('.co-how').is_visible())
    card.locator('.co-head input[type=checkbox]').check()
    row_text = card.locator('.co').inner_text()
    check('欄位旁寫出可填單位名稱或姓名全名、不能填職稱', '單位名稱，或個人的姓名全名' in row_text and '不能填「王主任」' in row_text, row_text)
    check('剛勾起來還沒填時不先跳提醒', tip() == '')

    m = save('還沒填會辦對象')
    bad = page.evaluate("() => [...document.querySelectorAll('.bad')].map((e) => e.getAttribute('aria-label'))")
    check('勾了要會辦、兩格都空白 → 不能存檔，框紅那一格', '勾了「要會辦」' in m and bad == ['範本 2 第 1 個會辦對象'], f'{m} {bad}')

    fill(0, '', '會計室')
    check('只填所屬單位 → 當場提醒', '「會辦對象」還沒填' in tip() and '會計室' in tip(), tip())
    m = save('還沒填')
    check('只填所屬單位 → 不能存檔', '請把「會計室」改填到「會辦對象」' in m, m)
    check('擋下來時沒有寫進設定', not page.evaluate(SAVED).get('coUnits'))

    for unit, parent in (('王主任', '會計室'), ('出納組長', '總務處'), ('會計主任', '')):
        fill(0, unit, parent)
        check(f'填「{unit}」→ 提醒是職稱', '看起來是職稱' in tip() and '姓名全名' in tip(), tip())
    side = page.locator('#co-warn-text').text_content()
    check('右側也提醒哪個範本填了職稱', page.locator('#co-warn-box').is_visible() and '計畫申請' in side and '會計主任' in side, side)
    OUT.mkdir(exist_ok=True)
    fill(0, '王主任', '會計室')
    card.locator('.co').screenshot(path=str(OUT / 'co-title.png'))

    box = card.locator('.co-row').nth(0).locator('input').nth(0)
    box.fill('王')
    check('重新打字的途中先收起提醒', tip() == '')
    fill(0, '', '')
    box.fill('王小明')
    box.press('Tab')
    check('填完姓名、剛跳到所屬單位時先不催', tip() == '', tip())
    fill(0, '王小明', '')
    check('個人沒填所屬單位 → 提醒要填', '「所屬單位」也要填' in tip(), tip())
    fill(0, '王小明', '總務處')
    check('姓名全名＋所屬單位 → 沒有提醒', tip() == '' and not page.locator('#co-warn-box').is_visible(), tip())
    card.locator('.co-act button').click()
    fill(1, '會計室', '')
    check('只填單位名稱 → 沒有提醒', tip(1) == '', tip(1))
    card.locator('.co-act button').click()  # 多按一列但沒填，照樣可以存
    m = save('已儲存並套用')
    t = page.evaluate(SAVED)
    check('正確填法照常存檔，多出來的空白列會略過', '已儲存並套用' in m
          and t['coUnits'] == [{'unit': '王小明', 'parent': '總務處'}, {'unit': '會計室', 'parent': ''}] and t['level'] == '第一層決行', f'{m} {t}')

    card.locator('.co').screenshot(path=str(OUT / 'co-ok.png'))
    tops = page.evaluate("() => [...document.querySelectorAll('#tpl-list .tpl')[1].querySelector('.co-row').querySelectorAll('input')].map((e) => Math.round(e.getBoundingClientRect().top))")
    check('電腦版兩格對齊在同一條線', len(set(tops)) == 1, str(tops))
    for w in (1920, 1024, 768, 375):
        page.set_viewport_size({'width': w, 'height': 900})
        page.wait_for_timeout(150)
        check(f'寬 {w} 沒有左右捲動', page.evaluate(OVERFLOW) <= 0, str(page.evaluate(OVERFLOW)))
    fill(0, '王主任', '會計室')
    card.locator('.co').screenshot(path=str(OUT / 'co-mobile.png'))

    card.locator('.co-head input[type=checkbox]').uncheck()
    m = save('已儲存並套用')
    check('取消勾選要會辦 → 可以存檔', '已儲存並套用' in m and not page.evaluate(SAVED)['coUnits'], m)
    check('沒有程式錯誤', not errors, str(errors))
    ctx.close()

print(f'{EXT.name}\n  ' + '\n  '.join(results))
sys.exit(0 if all(r.startswith('通過') for r in results) else 1)
