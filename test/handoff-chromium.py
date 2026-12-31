"""真的 Chromium 載入外掛，按公文清單上真的按鈕：
1. 接連按兩份「📤 送校網」：每個分頁只拿自己那一份，只拿一次，超過 30 分鐘清掉，重新整理不會填到別份
2. 存檔資料夾沒有文號時，同一天、同主旨的兩份公文不會互相蓋掉；有文號時同一份重存照樣覆蓋
3. 紙本掃描的公文讀不到文字，檔名改用公文清單上的主旨（存檔、轉寄都是）

2026-12-30 對照彰化版 v1.0.0 時發現桃園版也有同樣問題。網址全部攔下來，不會真的連出去；公文、學校皆為虛構。
用法：python test/handoff-chromium.py
"""
import base64
import json
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
EXT = Path(__file__).resolve().parent.parent / 'extension'
LIST = 'https://odis.tycg.gov.tw/USER/USER_LIST_WORK.aspx'
HOST = 'https://www.demo.tyc.edu.tw'
NEW = HOST + '/modules/school/index.php?op=school_content_create&department_id=5&page_id=35&type=news'
NSS = HOST + '/nss/s/main/p/staff1'
HTML = 'text/html; charset=utf-8'
DOCS = {
    '甲': ('1150001111', '檢送「甲案森林闖關活動」實施計畫1份，請查照。'),
    '乙': ('1150002222', '檢送「乙案海洋繪畫比賽」實施計畫1份，請查照。'),
    '丙': ('1150003333', '函轉「丙案閱讀推廣研習」實施計畫1份，請查照。'),
    '丁': ('1150004444', '函轉「丙案閱讀推廣研習」實施計畫1份，請查照。'),  # 跟丙同一天、同主旨，只有文號不同
    '戊': ('1150005555', '為貴校「戊案校舍興建工程」應設置公共藝術一案，請查照。'),  # 紙本掃描：讀不到文字，檔名也沒有 _print
}
SCAN = {'戊'}
FILES = {'戊': ['1150005555.pdf', '1150005555_ATTACH1.pdf']}  # 沒寫的就是一份「文號_print.pdf」
FORM = '''<!doctype html><title>新增公告</title><form id="myForm"><input id="content_title" name="title">
<select name="uid"><option value="1">教務處</option></select><textarea id="content"></textarea>
<input type="file" id="content_files" multiple><input id="floatingDisableTime"></form>'''
NSS_FORM = '''<form><div><label>標題</label><input type="text" placeholder="請輸入標題"></div>
<div class="ql-editor" contenteditable="true" style="height:200px"><p><br></p></div><button type="button">發布</button></form>'''
results = []


def check(name, ok, info=''):
    results.append(bool(ok))
    print(f'{"通過" if ok else "失敗"}：{name}' + ('' if ok else f'（{str(info)[:400]}）'))


def gongwen_pdf(no, subject, scan=False):
    """讀得到文字的最小公文 PDF（不靠電腦有沒有中文字型）；scan=True 是紙本掃描，整頁只有圖形、沒有文字"""
    lines = ['虛構機關 函', '發文日期：中華民國115年12月28日', f'發文字號：虛字第{no}號', f'主旨：{subject}', '說明：', f'一、這是虛構公文{no}。']
    hexs = [''.join(f'{ord(c):04X}' for c in s) for s in lines]
    text = ''.join(f'BT /F1 14 Tf 90 {740 - 30 * i} Td <{h}> Tj ET\n' for i, h in enumerate(hexs))
    if scan:
        text = f'0.9 g 60 60 475 {int(no) % 700} re f\n'
    chars = sorted(set(''.join(lines)))
    cmap = ('/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /X def /CMapType 2 def\n'
            '1 begincodespacerange <0000> <FFFF> endcodespacerange\n'
            f'{len(chars)} beginbfchar\n' + ''.join(f'<{ord(c):04X}> <{ord(c):04X}>\n' for c in chars) + 'endbfchar\nendcmap end end')
    stream = lambda s: f'<< /Length {len(s)} >>\nstream\n{s}\nendstream'
    objs = [
        '<< /Type /Catalog /Pages 2 0 R >>', '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
        '<< /Type /Font /Subtype /Type0 /BaseFont /Fake /Encoding /Identity-H /DescendantFonts [6 0 R] /ToUnicode 7 0 R >>',
        stream(text),
        '<< /Type /Font /Subtype /CIDFontType2 /BaseFont /Fake /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> /DW 1000 /FontDescriptor 8 0 R >>',
        stream(cmap),
        '<< /Type /FontDescriptor /FontName /Fake /Flags 4 /FontBBox [0 -200 1000 900] /ItalicAngle 0 /Ascent 900 /Descent -200 /CapHeight 700 /StemV 80 >>',
    ]
    out, off = '%PDF-1.4\n', []
    for i, o in enumerate(objs, 1):
        off.append(len(out))
        out += f'{i} 0 obj\n{o}\nendobj\n'
    xref = len(out)
    out += f'xref\n0 {len(objs) + 1}\n0000000000 65535 f \n' + ''.join(f'{x:010d} 00000 n \n' for x in off)
    return (out + f'trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n').encode('ascii')


PDF = {k: gongwen_pdf(*v, scan=k in SCAN) for k, v in DOCS.items()}
BY_NO = {v[0]: k for k, v in DOCS.items()}


def row(k):
    no, subject = DOCS[k]
    pop = f"onclick=\"OpenPopMenuUser(event,'x','{no}')\""
    return (f'<tr id="r{no}"><td {pop}>{no}<a onclick="EDOCWinOpen(\'{no}\',\'g\')">檢視</a></td><td {pop}>虛構機關甲</td>'
            f'<td {pop}>{subject}</td><td>115/12/28</td><td>116/01/20</td><td></td></tr>')


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile, \
            tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as dl, sync_playwright() as p:
        (Path(profile) / 'Default').mkdir()
        (Path(profile) / 'Default' / 'Preferences').write_text(json.dumps({'download': {'default_directory': dl, 'prompt_for_download': False}}))
        ctx = p.chromium.launch_persistent_context(profile, channel='chromium', headless=True, args=[
            f'--disable-extensions-except={EXT}', f'--load-extension={EXT}', '--host-resolver-rules=MAP * ~NOTFOUND'])
        try:
            sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker')
            # 記下要開的校網網址，由測試自己決定哪一頁先開好
            sw.evaluate('() => { self.__opened = []; chrome.tabs.create = async (o) => { self.__opened.push(o.url); return { id: 0 }; }; }')
            errors = []
            login = [True]

            def odis(r):
                u = urlsplit(r.request.url)
                q = parse_qs(u.query)
                if 'EATTFILE' in u.path:
                    no = q['GDOC_PK'][0]
                    opts = ''.join(f'<option value="{no}">{n}</option>' for n in FILES.get(BY_NO[no], [f'{no}_print.pdf']))
                    return r.fulfill(content_type=HTML, body=f'<select id="DL_EattList">{opts}</select><input type="button" onclick="fEatt_Download(\'g\')">')
                if 'DownLoad.ashx' in u.path:
                    return r.fulfill(content_type='application/pdf', body=PDF[BY_NO[q['cGDOC_PK'][0]]])
                head = ''.join(f'<th>{t}</th>' for t in ['公文文號', '來文機關', '主旨', '收創日期', '限辦日期', '功能'])
                return r.fulfill(content_type=HTML, body=f'<!doctype html><table><tr>{head}</tr>{"".join(map(row, DOCS))}</table>')

            def school(r):
                if '/nss/' in r.request.url:
                    return r.fulfill(content_type=HTML, body='<!doctype html><title>公告</title><div id="app"><button>新增公告</button></div>')
                if 'school_content_create' not in r.request.url:
                    return r.fulfill(content_type=HTML, body='<!doctype html><title>請登入</title><p>請先登入校網</p>')
                if not login[0]:
                    # 校網把沒登入的人轉走時，瀏覽器會把 # 後面的編號一起帶過去
                    return r.fulfill(content_type=HTML, body=f'<script>location.replace("{HOST}/modules/school/index.php?op=all_news" + location.hash)</script>')
                return r.fulfill(content_type=HTML, body=FORM)
            ctx.route('https://odis.tycg.gov.tw/**', odis)
            ctx.route(HOST + '/**', school)

            lst = ctx.new_page()
            lst.on('pageerror', lambda e: errors.append(str(e)))
            lst.goto(LIST)
            lst.wait_for_selector('.gw-btn.post')
            base = list(ctx.pages)

            def until(fn, sec=8):
                t = time.time()
                while time.time() - t < sec:
                    if fn():
                        return True
                    lst.wait_for_timeout(50)
                return False

            def reset(url=NEW, **conf):
                for pg in list(ctx.pages):
                    if pg not in base:
                        pg.close()
                login[0] = True
                sw.evaluate("""async (o) => { self.__opened = []; await dbDo('readwrite', (s) => s.clear());
                  await chrome.storage.local.clear(); await chrome.storage.local.set(o); }""",
                            {'createUrl': url, 'saveCopy': False, 'gwConfig': {'title': '資訊組長', 'createUrl': url, **conf}})

            def press(*ks, act='post'):
                """在清單上接連按下去，照 ks 的順序回傳每一份的校網網址

                兩份同時處理，哪一份先開好不一定（2026-12-31 GitHub 上乙先開好），所以用網址編號對暫存區裡的文號，不看先後"""
                urls = lambda: sw.evaluate('() => self.__opened')
                n = len(urls())
                lst.evaluate("([nos, act]) => nos.forEach((no) => document.querySelector(`#r${no} .gw-btn.${act}`).click())", [[DOCS[k][0] for k in ks], act])
                until(lambda: len(urls()) >= n + len(ks))
                who = sw.evaluate("async () => Object.fromEntries((await dbDo('readonly', (s) => s.getAll())).map((r) => [r.id, r.meta.docNo]))")
                own = {BY_NO.get(who.get(u.rsplit('-', 1)[-1])): u for u in urls()[n:]}
                return [own.get(k, '') for k in ks]

            def jobs():
                return sw.evaluate("() => dbDo('readonly', (s) => s.getAllKeys())")

            def panel(pg):
                """面板帶入了哪一份；沒有帶入就回傳說明文字"""
                pg.wait_for_function("""() => { const h = document.getElementById('gongwen-autofill-host'); if (!h) return false;
                  const r = h.shadowRoot; return r.getElementById('title').value || /等待中|30 分鐘|帶入過|失敗/.test(r.getElementById('status').textContent); }""", timeout=8000)
                title, status = pg.evaluate("() => { const r = document.getElementById('gongwen-autofill-host').shadowRoot; return [r.getElementById('title').value, r.getElementById('status').textContent.trim()]; }")
                return next((k for k in DOCS if f'{k}案' in title), title or status)

            def visit(url):
                pg = ctx.new_page()
                pg.on('pageerror', lambda e: errors.append(str(e)))
                pg.goto(url)
                return pg

            # ---------- 1. 送校網 ----------
            reset()
            a, b = press('甲', '乙')
            check('接連按兩份：各分頁拿到自己那一份', [panel(visit(a)), panel(visit(b))] == ['甲', '乙'], [a, b])
            check('兩份都取走後，暫存區不留檔案', jobs() == [] and not sw.evaluate("() => chrome.storage.local.get('pendingHandoff')"), jobs())

            reset()
            a, b = press('甲', '乙')
            got = [panel(visit(b)), panel(visit(a))]
            check('後面那一頁先開好時，也不會拿錯', got == ['乙', '甲'], got)

            reset()
            a, b = press('甲', '乙')
            pg = visit(a)
            first = panel(pg)
            pg.reload()
            pg.wait_for_function("() => document.getElementById('gongwen-autofill-host')")
            pg.wait_for_timeout(500)
            again = pg.evaluate("() => document.getElementById('gongwen-autofill-host').shadowRoot.getElementById('title').value")
            check('重新整理不會填到別份', [first, again] == ['甲', ''], [first, again])
            back = panel(visit(a))
            check('同一個網址再開一次：說明已帶入過，不會拿別份', '帶入過' in back, back)
            got = panel(visit(b))
            check('另一份還在，留給它自己的分頁', got == '乙', got)

            reset()
            newest = [k for _, k in sorted(zip(press('甲', '乙'), '甲乙'), reverse=True)]  # 編號就是送到的時間
            got = [panel(visit(NEW + '#gongwen-handoff')) for _ in range(3)]
            check('網址上的編號不見時，先拿最近送到的，每份只拿一次', got[:2] == newest and '沒有等待中' in got[2], got)

            reset()
            urls = press('甲', '乙')
            login[0] = False
            pages = [visit(u) for u in urls]
            for pg in pages:
                pg.wait_for_function("() => document.getElementById('gongwen-pending-banner')")
            login[0] = True
            got = []
            for pg in pages:
                pg.evaluate("() => document.getElementById('gongwen-pending-banner').shadowRoot.querySelector('.go').click()")
                pg.wait_for_url('**op=school_content_create**')
                got.append(panel(pg))
            check('還沒登入時送了兩份：登入後各自按「帶入剛剛的公文」都對', got == ['甲', '乙'], got)

            reset(url=NSS)
            pages = [visit(u) for u in press('甲', '乙')]
            got = []
            for pg in pages:
                pg.evaluate("(h) => { document.getElementById('app').innerHTML = h; }", NSS_FORM)
                got.append(panel(pg))
            check('NSS 校網：兩份都先停在公告列表，再各自按「新增公告」也不會拿錯', got == ['甲', '乙'], got)

            age = """async (min) => { const old = Date.now() - min * 60000;
              const [rec] = await dbDo('readonly', (s) => s.getAll());
              await dbDo('readwrite', (s) => { s.clear(); return s.put({ ...rec, id: old, ts: old }); });
              await chrome.storage.local.set({ pendingHandoff: old }); return old; }"""
            reset()
            a, = press('甲')
            old = sw.evaluate(age, 31)
            got = panel(visit(f'{NEW}#gongwen-handoff-{old}'))
            check('超過 30 分鐘：請老師再按一次，檔案也清掉', '超過 30 分鐘' in got and jobs() == [], [got, jobs()])
            reset()
            press('甲')
            old = sw.evaluate(age, 31)
            press('甲', '乙')
            check('再送新的公文時，順便清掉過期的，還沒過期的留著', len(jobs()) == 2 and old not in jobs(), jobs())

            # ---------- 2. 存檔 ----------
            def saved(*ks, no_docno=False, **conf):
                """依序存檔，回傳硬碟上每個檔案是哪一份"""
                reset(**conf)
                for f in Path(dl).rglob('*.pdf'):
                    f.unlink()
                sw.evaluate('() => chrome.downloads.erase({})')
                for i, k in enumerate(ks, 1):
                    if no_docno:  # 「電子檔」視窗讀不到文號時，外掛收到的資料
                        sw.evaluate("([name, b64]) => saveCopies({ docNo: '', subject: '', date: '' }, [{ name, type: 'application/pdf', b64 }])",
                                    [f'{DOCS[k][0]}_print.pdf', base64.b64encode(PDF[k]).decode()])
                    else:
                        lst.evaluate("(no) => document.querySelector(`#r${no} .gw-btn.save`).click()", DOCS[k][0])
                    until(lambda: sw.evaluate("async () => (await chrome.downloads.search({ state: 'complete' })).length") >= i)
                who = {v: k for k, v in PDF.items()}
                return sorted(who.get(f.read_bytes(), '?') for f in Path(dl).rglob('*.pdf'))

            ctx.new_cdp_session(lst).send('Browser.setDownloadBehavior', {'behavior': 'default'})  # 檔名交給外掛決定，存到暫存資料夾
            for fmt in ['date_title', 'date_subject']:
                got = saved('丙', '丁', saveFolderFormat=fmt)
                check(f'資料夾沒有文號（{fmt}）：同日同主旨的兩份都留著', len(got) == 2 and set(got) == {'丙', '丁'}, got)
            got = saved('丙', '丁', no_docno=True)
            check('預設格式但讀不到文號：同日同主旨的兩份也都留著', len(got) == 2 and set(got) == {'丙', '丁'}, got)
            for fmt in ['docno_title', 'date_docno_title']:
                got = saved('丙', '丁', '丙', saveFolderFormat=fmt)
                check(f'資料夾有文號（{fmt}）：兩份分開放，同一份重存不會變兩份', len(got) == 2 and set(got) == {'丙', '丁'}, got)

            # ---------- 3. 紙本掃描 ----------
            def saved_names(k, n, **conf):
                saved(k, **conf)
                until(lambda: len(list(Path(dl).rglob('*.pdf'))) >= n)
                return sorted(f.relative_to(dl).as_posix() for f in Path(dl).rglob('*.pdf'))

            base_name = '貴校「戊案校舍興建工程」應設置公共藝術'
            got = saved_names('戊', 2)
            check('掃描公文存檔：本文檔名用清單上的主旨，附件不亂猜名字',
                  got == [f'公文/115年12月/1150005555_{base_name}/{n}' for n in ['1150005555_ATTACH1.pdf', f'{base_name}（公文）.pdf']], got)
            got = saved_names('戊', 2, saveFolderFormat='date_subject')
            check('資料夾選「日期＋完整主旨」：資料夾照舊，檔名也有主旨',
                  got == [f'公文/115年12月/1151228_為貴校「戊案校舍興建工程」應設置公共藝術一案，請查照/{n}' for n in ['1150005555_ATTACH1.pdf', f'{base_name}（公文）.pdf']], got)
            got = saved_names('丙', 1)
            check('電子公文（_print.pdf）檔名照舊', got == ['公文/115年12月/1150003333_「丙案閱讀推廣研習」/「丙案閱讀推廣研習」（公文）.pdf'], got)
            def email(k):
                reset()
                lst.evaluate("() => { const m = document.getElementById('gw-email-modal'); if (m) m.remove(); }")
                lst.evaluate("(no) => document.querySelector(`#r${no} .gw-btn.email`).click()", DOCS[k][0])
                lst.wait_for_selector('#gw-email-modal')
                return lst.evaluate("() => document.getElementById('gw-email-modal').textContent")
            got = email('丙')
            check('電子公文轉寄：用公文上的發文日期', '發文日期：中華民國115年12月28日' in got and '收文日期' not in got, got)
            got = email('戊')
            check('掃描公文轉寄：清單上的日期標成收文日期', '收文日期：115/12/28' in got and '發文日期' not in got, got)
            check('掃描公文轉寄：附件清單的本文檔名也有主旨', f'{base_name}（公文）.pdf' in got, got)
            check('沒有程式錯誤', not errors, errors)
        finally:
            ctx.close()
    sys.exit(0 if results and all(results) else 1)


main()
