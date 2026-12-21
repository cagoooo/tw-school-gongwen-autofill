// 檢查：桃園各校通用版（extension/）預設乾淨無真實人名、需先設定，且內建資訊組長範例可一鍵切換；若存在各處室版也維持先設定再簽辦
// 用法：node test/edition-defaults.js
const vm = require('vm');
const fs = require('fs');
const load = (files) => { const ctx = { console }; ctx.globalThis = ctx; vm.createContext(ctx); for (const f of files) vm.runInContext(f, ctx); return ctx; };
const res = [];
const check = (name, ok) => res.push(`${ok ? '通過' : '失敗'}：${name}`);

const generalEdSrc = fs.readFileSync('extension/edition.js', 'utf8');
const general = load([generalEdSrc, fs.readFileSync('extension/sign-templates.js', 'utf8')]);
const hasOffice = fs.existsSync('extension-office/edition.js');
const office = hasOffice ? load([fs.readFileSync('extension-office/edition.js', 'utf8'), fs.readFileSync('extension-office/sign-templates.js', 'utf8')]) : null;

const coUnits = (general.GW_EDITION.suggested || []).map((t) => t.coUnit).filter(Boolean);
check('商店正本（桃園各校通用版）會辦範例皆為去識別化佔位字、不含真實人名', coUnits.length > 0 && coUnits.every((u) => /請改姓名|範例/.test(u)));
check('商店正本不預設特定學校網址（defaultCreateUrl 為空）', general.GW_EDITION.defaultCreateUrl === '');
check('商店正本初次安裝自動開設定頁且沒有寫死個人檔號', general.GW_EDITION.openOptionsOnInstall === true && general.GW_CONFIGURED === false && general.GW_FILE_CLASSES.length === 0);
check('商店正本提供 7 個建議範本與資訊組長一鍵範例（chiefPreset）', general.GW_EDITION.suggested.length === 7 && general.GW_EDITION.chiefPreset && general.GW_EDITION.chiefPreset.title === '資訊組長' && general.GW_EDITION.chiefPreset.classes.length === 2);
if (office) {
  check('各處室版沒有預設檔號、要先設定', office.GW_CONFIGURED === false && office.GW_FILE_CLASSES.length === 0);
  office.GW_APPLY_CONFIG({ title: '教學組長', classes: [{ cls: '012', name: '教學業務' }], templates: [{ label: '擬存參', text: '擬存參' }] });
  check('各處室版存了設定後可以簽辦', office.GW_CONFIGURED === true && office.GW_FILE_CLASSES[0].cls === '012');
}

general.GW_APPLY_CONFIG({ title: '資訊組長', classes: [{ cls: '019', name: '綜合業務' }], templates: [{ label: '我的範本', text: '我的內容' }] });
check('商店正本存了設定後可以簽辦（既有用戶已存設定無縫沿用）', general.GW_CONFIGURED === true && general.GW_SIGN_TEMPLATES.length === 1 && general.GW_SIGN_TEMPLATES[0].label === '我的範本');

general.GW_APPLY_CONFIG(null);
check('設定不完整時不會把既有範本清空', general.GW_SIGN_TEMPLATES.length === 1);

console.log(res.join('\n'));
process.exit(res.every((r) => r.startsWith('通過')) ? 0 : 1);
