/*
 * 版本設定（桃園各校通用版）——商店正式上架正本，預設完全乾淨、不含特定學校網址與真實人名。
 * 新安裝會自動打開「我的設定」與導覽教學；已存過設定的電腦會原封不動沿用自己的 chrome.storage.local 設定。
 * 內建去識別化的 chiefPreset，可在設定頁一鍵套用「資訊組長範例」快速切換。
 */
(function (root) {
  'use strict';
  const TEMPLATES = [
    { label: '網路公告周知', text: '網路公告周知', level: '第二層決行' },
    { label: '陳 鈞長 參酌', text: '陳 鈞長 參酌', level: '第一層決行' },
    { label: '擬存參', text: '擬存參', level: '第二層決行' },
    { label: '依說明辦理', text: '依說明辦理', level: '第二層決行' },
    { label: '網路公告周知，鼓勵學生報名比賽', text: '網路公告周知，鼓勵有興趣的學生踴躍報名參加比賽', level: '第二層決行' },
    { label: '已完成線上表單填報', text: '職已完成線上表單填報', level: '第二層決行' },
    {
      label: '出差研習（公差假出席）',
      text: '擬：\n1.職將報名參加「{活動}」，會議時間為{時間}，已完成線上報名登記，將於差勤系統以公(差)假出席會議\n2.敬會人事主任相關公(差)假登記事宜',
      level: '第一層決行',
      coUnit: '人事主任（請改姓名）', // 去識別化範例，實際使用前請改成貴校會辦對象姓名
      coUnitParent: '人事室',
    },
  ];
  root.GW_EDITION = {
    id: 'general',
    label: '桃園各校通用版',
    convertHost: 'tw.edu.smes.gw_convert', // Word／Excel 轉 PDF 本機元件名稱（未安裝時自動降級提示）
    defaultCreateUrl: '', // 通用公版不預設特定學校，由各校貼上自家首頁網址或自動記憶
    openOptionsOnInstall: true, // 第一次安裝自動打開「我的設定」與導覽教學
    suggested: TEMPLATES, // 設定頁「加入建議範本」用
    // 去識別化「資訊組長公版範例」，可在設定頁一鍵套用切換
    chiefPreset: {
      office: '教務處',
      title: '資訊組長',
      classes: [
        { cls: '019', name: '綜合業務', caseNo: '01' },
        { cls: '141', name: '資訊業務（重要公文）', caseNo: '01' },
      ],
      templates: TEMPLATES,
    },
    defaults: {
      configured: false, // 第一次安裝需先填自己的職稱與檔號
      office: '',
      title: '',
      createUrl: '',
      classes: [],
      templates: TEMPLATES,
    },
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
