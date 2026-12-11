"""Tema visual 'Ruta PDV' (claro / oscuro) inyectado como CSS sobre Streamlit."""
from __future__ import annotations

import streamlit as st

CLARO = {
    "bg": "#edf1ef", "surface": "#ffffff", "surface-2": "#f4f7f5", "ink": "#0f1f1a", "ink-2": "#465850",
    "ink-3": "#6c7d75", "line": "#dbe3df", "line-2": "#e8eeeb", "s1": "#2a78d6", "s2": "#eb6834",
    "prev": "#7d8c85", "prev2": "#a4b0aa", "good": "#0f7a3d", "good-bg": "#daf2e3", "warn": "#8f5b00",
    "warn-bg": "#fbebc4", "bad": "#b92d2a", "bad-bg": "#fbdedd", "le1": "#2a78d6", "le2": "#eb6834",
    "le3": "#1baf7a", "le4": "#4a3aa7", "ser": "#a2440a", "ser-bg": "#fcdcc3", "ser-f": "#e5701d",
    "info-bg": "#e1ecf8", "good-f": "#1f9d55", "warn-f": "#e3a20b", "bad-f": "#d94441",
    "on-ink": "#ffffff", "shadow": "0 1px 2px rgba(15,31,26,.06)",
}
OSCURO = {
    "bg": "#0d1512", "surface": "#16211d", "surface-2": "#1b2823", "ink": "#eef4f1", "ink-2": "#b2c1b9",
    "ink-3": "#86978e", "line": "#2a3832", "line-2": "#22302a", "s1": "#3987e5", "s2": "#d95926",
    "prev": "#8fa198", "prev2": "#66766d", "good": "#4cc98a", "good-bg": "#153a27", "warn": "#e9b44c",
    "warn-bg": "#40320f", "bad": "#f08683", "bad-bg": "#45201f", "le1": "#3987e5", "le2": "#d95926",
    "le3": "#199e70", "le4": "#9085e9", "ser": "#f4a56b", "ser-bg": "#4a2913", "ser-f": "#dd7a2c",
    "info-bg": "#16293f", "good-f": "#2fb36c", "warn-f": "#d99a1c", "bad-f": "#e5615e",
    "on-ink": "#0d1512", "shadow": "none",
}

_BASE = """
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,600;12..96,700&family=IBM+Plex+Mono:wght@500&family=IBM+Plex+Sans:wght@400;500;600&display=swap');
:root{--f-body:'IBM Plex Sans',system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;
 --f-disp:'Bricolage Grotesque','IBM Plex Sans',system-ui,sans-serif;
 --f-mono:'IBM Plex Mono',ui-monospace,SFMono-Regular,Menlo,monospace}

/* ---------- Streamlit: lienzo (sistema web, ancho completo) ---------- */
.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"]{background:var(--bg)!important;color:var(--ink)}
[data-testid="stHeader"]{background:transparent!important;height:2.6rem}
[data-testid="stDecoration"],footer,#MainMenu,[data-testid="stStatusWidget"],[data-testid="stToolbarActions"],[data-testid="stMainMenu"],[data-testid="stAppDeployButton"]{display:none!important}
[data-testid="stToolbar"]{background:transparent!important}
.block-container,[data-testid="stMainBlockContainer"]{max-width:1480px!important;padding:3.4rem 2.2rem 3rem!important}
@media (max-width:760px){.block-container,[data-testid="stMainBlockContainer"]{padding:3.2rem 1rem 3rem!important}}
.stApp,.stApp p,.stApp label,.stApp input,.stApp button{font-family:var(--f-body)}
.stApp p{color:var(--ink)}
[data-testid="stVerticalBlock"]{gap:.85rem}
[data-testid="stHorizontalBlock"]{gap:1rem!important}
[data-testid="stMarkdownContainer"] p{margin:0}
[data-testid="stPlotlyChart"]{margin:-4px 0 -6px}

/* menú lateral */
[data-testid="stSidebar"]{background:var(--surface)!important;border-right:1px solid var(--line)}
[data-testid="stSidebar"] [data-testid="stSidebarContent"]{padding-top:.4rem}
[data-testid="stSidebar"] *{color:var(--ink)}
[data-testid="stSidebarCollapseButton"] svg,[data-testid="stExpandSidebarButton"] svg{fill:var(--ink-3);color:var(--ink-3)}
[data-testid="stExpandSidebarButton"]{background:var(--surface)!important;border:1px solid var(--line)!important;border-radius:10px!important;
 box-shadow:var(--shadow);min-width:40px;min-height:40px;display:flex!important;align-items:center;justify-content:center}
.st-key-menu [role="radiogroup"]{gap:2px;width:100%}
.st-key-menu [data-testid="stRadio"],.st-key-menu [data-testid="stRadio"]>div,.st-key-menu [role="radiogroup"]>*{width:100%!important;max-width:100%}
.st-key-menu [role="radiogroup"] label{display:flex;align-items:center;width:100%;min-height:42px;padding:0 12px;border-radius:10px;margin:0;cursor:pointer}
.st-key-menu [role="radiogroup"] label>div>div:first-child:not([data-testid]){display:none!important}
.st-key-menu [role="radiogroup"] label p{font-size:14.5px!important;font-weight:500;color:var(--ink-2)!important;display:flex;align-items:center;gap:10px}
.st-key-menu [role="radiogroup"] label:hover{background:var(--surface-2)}
.st-key-menu [role="radiogroup"] label[data-selected="true"]{background:var(--ink)}
.st-key-menu [role="radiogroup"] label[data-selected="true"] p{color:var(--on-ink)!important;font-weight:600}
.st-key-menu [role="radiogroup"] label[data-selected="true"] span{color:var(--on-ink)!important}
.sbfoot{font-size:12px;color:var(--ink-3);line-height:1.5;margin-top:4px}
.sbfoot b{color:var(--ink-2);font-weight:600}

/* chat flotante (esquina inferior derecha) */
.st-key-chatfab{position:fixed!important;right:24px;bottom:22px;z-index:1000;width:auto!important}
.st-key-chatfab [data-testid="stPopover"] button{background:var(--ink)!important;color:var(--on-ink)!important;border:0!important;
 border-radius:999px!important;min-height:50px;padding:0 20px!important;box-shadow:0 6px 20px rgba(0,0,0,.25)!important;font-weight:600}
.st-key-chatfab [data-testid="stPopover"] button p,.st-key-chatfab [data-testid="stPopover"] button span{color:var(--on-ink)!important}
[data-testid="stPopoverBody"]{width:min(440px,92vw)!important;max-width:min(440px,92vw)!important;background:var(--surface)!important;
 border:1px solid var(--line)!important;border-radius:16px!important;padding:14px!important}
[data-testid="stPopoverBody"] .stButton button{justify-content:flex-start;text-align:left;font-size:13px;min-height:36px;box-shadow:none}
[data-testid="stChatMessage"]{background:transparent!important;padding:6px 0!important}
[data-testid="stChatMessage"] p,[data-testid="stChatMessage"] li,[data-testid="stChatMessage"] td{color:var(--ink)!important;font-size:14px}
[data-testid="stChatInput"]{background:var(--surface)!important;border-color:var(--line)!important;border-radius:14px!important}
[data-testid="stChatInput"] textarea{color:var(--ink)!important}
[data-testid="stExpander"] details{background:var(--surface-2)!important;border-color:var(--line)!important}

/* barra superior de filtros */
.st-key-top [data-testid="stHorizontalBlock"]{align-items:flex-end}
.st-key-top .stButton{display:flex;justify-content:flex-end}

/* paneles: contenedores con key pnl_* */
[class*="st-key-pnl_"]{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:16px 18px!important;box-shadow:var(--shadow);gap:.55rem!important}

/* widgets */
[data-testid="stWidgetLabel"] p{font-size:11.5px!important;color:var(--ink-3)!important;text-transform:uppercase;letter-spacing:.06em;font-weight:600}
[data-testid="stTextInput"] input{background:var(--surface)!important;color:var(--ink)!important;min-height:44px;font-size:15px}
[data-testid="stTextInput"] div[data-baseweb="input"],[data-testid="stTextInput"] div[data-baseweb="base-input"]{background:var(--surface)!important;border-color:var(--line)!important;border-radius:12px!important}
[data-testid="stTextInput"] input::placeholder{color:var(--ink-3)!important}
[data-testid="stSelectbox"] [role="group"]{background:var(--surface)!important;border-color:var(--line)!important;border-radius:10px!important}
[data-testid="stSelectbox"] input{color:var(--ink)!important;background:transparent!important;font-weight:500}
[data-testid="stSelectbox"] button svg{fill:var(--ink-3)}
[data-testid="stSelectboxVirtualDropdown"],[data-testid="stSelectboxVirtualDropdown"] [role="listbox"]{background:var(--surface)!important;color:var(--ink)!important;border-color:var(--line)!important}
[data-testid="stSelectboxVirtualDropdown"] [role="option"]{color:var(--ink)!important}
[data-testid="stSelectboxVirtualDropdown"] [role="option"][data-focused],[data-testid="stSelectboxVirtualDropdown"] [role="option"][data-selected]{background:var(--surface-2)!important}
[data-testid="stButtonGroup"] button{background:var(--surface)!important;border:1px solid var(--line)!important;color:var(--ink-2)!important;
 border-radius:18px!important;min-height:34px;font-weight:500;font-size:13px;box-shadow:none}
[data-testid="stButtonGroup"] button[data-selected="true"]{background:var(--ink)!important;color:var(--on-ink)!important;border-color:var(--ink)!important}
[data-testid="stButtonGroup"] button p{color:inherit!important;font-size:13px}
[data-testid="stMain"] [data-testid="stButtonGroup"]>div:last-child{flex-wrap:wrap}
.st-key-top [data-testid="stButtonGroup"]>div:last-child{background:var(--surface-2);border:1px solid var(--line);border-radius:12px;padding:3px;gap:2px;width:max-content;flex-wrap:nowrap}
.st-key-top [data-testid="stButtonGroup"] button{border:0!important;border-radius:9px!important;background:transparent!important;color:var(--ink-2)!important}
.st-key-top [data-testid="stButtonGroup"] button[data-selected="true"]{background:var(--ink)!important;color:var(--on-ink)!important}
.stButton button{background:var(--surface)!important;border:1px solid var(--line)!important;color:var(--ink)!important;border-radius:12px!important;min-height:40px;font-weight:500;box-shadow:var(--shadow)}
.stButton button p{color:var(--ink)!important}
.stButton button:hover{border-color:var(--ink-3)!important}
[data-testid="stSidebar"] .stButton button{width:100%;justify-content:flex-start}
[data-testid="stAlert"]{background:var(--info-bg)!important;border-radius:10px;color:var(--ink)}
/* enlaces dentro del HTML propio */
a.item .nm b{color:var(--ink)!important}
a.item,td a,a.back{text-decoration:none!important;color:inherit!important}
.note a{text-decoration:underline!important;color:inherit!important}
a.item .nm small,a.item .cd2,td a .cd2{color:var(--ink-3)!important}

/* ---------- Diseño Ruta PDV ---------- */
.num,.d,.pill,td,.code{font-variant-numeric:tabular-nums}
a{color:inherit;text-decoration:none}
.brand{display:flex;flex-direction:column;line-height:1.1}
.brand b{font-family:var(--f-disp);font-weight:700;font-size:21px;letter-spacing:-.01em;color:var(--ink)}
.brand small{color:var(--ink-3);font-size:12px;margin-top:3px}
.note{font-size:12.5px;color:var(--ink);background:var(--info-bg);border-radius:10px;padding:8px 11px;line-height:1.35}
.note.warn{background:var(--warn-bg);color:var(--warn)}
.panel{margin-bottom:0;background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:16px;box-shadow:var(--shadow);color:var(--ink)}
.ptitle{display:flex;justify-content:space-between;align-items:baseline;gap:10px;margin:0 0 12px;font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.07em;color:var(--ink-3)}
.ptitle span{text-transform:none;letter-spacing:0;font-weight:400}
.h1{margin:0;font-family:var(--f-disp);font-weight:700;font-size:28px;line-height:1.08;letter-spacing:-.015em;color:var(--ink)}
.code{font-family:var(--f-mono);font-weight:500;font-size:.72em;letter-spacing:.02em;background:var(--ink);color:var(--on-ink);padding:2px 7px;border-radius:6px;margin-right:6px;vertical-align:.14em}
.sub{margin:8px 0 0;color:var(--ink-2);font-size:13.5px}
.back{display:inline-flex;align-items:center;gap:6px;min-height:36px;color:var(--ink-2)!important;font-weight:500}
.pill{display:inline-flex;align-items:center;gap:4px;padding:2px 8px;border-radius:999px;font-weight:600;font-size:12.5px;white-space:nowrap}
.pill i{font-style:normal;font-size:11px}
.pill.good{background:var(--good-bg);color:var(--good)!important} .pill.warn{background:var(--warn-bg);color:var(--warn)!important}
.pill.ser{background:var(--ser-bg);color:var(--ser)!important} .pill.bad{background:var(--bad-bg);color:var(--bad)!important}
.pill.na{background:var(--surface-2);color:var(--ink-3)!important;font-weight:500}
.pill.sm{font-size:11.5px;padding:2px 6px}
.chip{display:inline-flex;align-items:center;padding:1px 8px;border-radius:999px;background:var(--surface-2);border:1px solid var(--line);font-size:12px;color:var(--ink-2)}
.d{font-weight:600;font-size:12.5px;white-space:nowrap}
.d.up{color:var(--good)!important} .d.dn{color:var(--bad)!important} .d.na{color:var(--ink-3)!important;font-weight:400}
.bul{margin-bottom:14px}.bul:last-child{margin-bottom:0}
.bul .row1{display:flex;justify-content:space-between;align-items:baseline;gap:10px}
.bul .lab{font-size:12px;text-transform:uppercase;letter-spacing:.07em;font-weight:600;color:var(--ink-3)}
.bul .big{font-family:var(--f-disp);font-weight:700;font-size:30px;letter-spacing:-.02em;line-height:1.1;color:var(--ink)}
.bul .meta{display:flex;justify-content:space-between;gap:10px;color:var(--ink-2);font-size:12.5px;margin-top:6px}
.track{position:relative;height:10px;border-radius:5px;background:var(--surface-2);border:1px solid var(--line-2);margin-top:8px}
.track.thin{height:8px;margin:8px 0 10px}
.fill{position:absolute;left:0;top:-1px;bottom:-1px;border-radius:0 5px 5px 0;min-width:2px}
.fill.good{background:var(--good-f)} .fill.warn{background:var(--warn-f)} .fill.ser{background:var(--ser-f)} .fill.bad{background:var(--bad-f)} .fill.na{background:var(--prev2)}
.tk{position:absolute;top:-4px;bottom:-4px;width:2px;background:var(--ink);opacity:.75}
.tk.t90{opacity:.28;width:1px;top:-2px;bottom:-2px}
.kt{display:grid;grid-template-columns:48px repeat(5,minmax(0,1fr));column-gap:4px;font-size:12.5px;margin-top:6px;color:var(--ink)}
.kt>div{padding:9px 0;border-top:1px solid var(--line-2);text-align:right;white-space:nowrap}
.kt>.h{border-top:0;padding:0 0 6px;font-size:10.5px;text-transform:uppercase;letter-spacing:.06em;color:var(--ink-3);font-weight:600}
.kt>.l{text-align:left;font-weight:600;color:var(--ink-2)} .kt>.v{font-weight:500} .kt>.dim{color:var(--ink-3)}
.foot{margin:10px 0 0;font-size:12.5px;color:var(--ink-2)} .foot b{font-weight:600;color:var(--ink)}
.dist{display:flex;gap:2px;height:14px;margin:4px 0 10px}
.dist span{display:block;min-width:4px}
.dist .good{background:var(--good-f)}.dist .warn{background:var(--warn-f)}.dist .ser{background:var(--ser-f)}.dist .bad{background:var(--bad-f)}
.dist span:first-child{border-radius:5px 0 0 5px}.dist span:last-child{border-radius:0 5px 5px 0}.dist span:only-child{border-radius:5px}
.legend4{display:grid;grid-template-columns:1fr 1fr;gap:6px 10px}
.lgband{display:flex;align-items:center;justify-content:space-between;gap:8px;min-height:34px;font-size:13px;color:var(--ink-2)}
.lgband b{font-weight:600;font-size:15px;color:var(--ink)}
.lgline{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12.5px;color:var(--ink-2);margin-bottom:8px}
.lgline span{display:inline-flex;align-items:center;gap:6px}
.lgline i{display:inline-block;width:18px;height:3px;border-radius:2px}
.chart svg{display:block;width:100%;height:auto;overflow:visible}
.chart text{font-family:var(--f-body);fill:var(--ink-3);font-size:11px}
.chart .gl{stroke:var(--line-2);stroke-width:1}
.chart .lbl{fill:var(--ink);font-weight:600;font-size:11px}
.hint{margin:8px 0 0;font-size:12px;color:var(--ink-3)}
.tw{overflow-x:auto;-webkit-overflow-scrolling:touch}
.panel table,[class*="st-key-pnl_"] table,[class*="st-key-pnl_"] table{border-collapse:collapse;width:100%;font-size:13px;color:var(--ink);margin:0}
.panel th,.panel td,[class*="st-key-pnl_"] th,[class*="st-key-pnl_"] td{padding:8px 10px;text-align:right;white-space:nowrap;border-top:1px solid var(--line-2);border-left:0;border-right:0;border-bottom:0;background:transparent}
.panel thead th,[class*="st-key-pnl_"] thead th{border-top:0;font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--ink-3);font-weight:600;padding-block:0 8px}
.panel th:first-child,.panel td:first-child,[class*="st-key-pnl_"] th:first-child,[class*="st-key-pnl_"] td:first-child{text-align:left;position:sticky;left:0;background:var(--surface);padding-left:0;font-weight:600;z-index:1}
.panel tr.tot td,[class*="st-key-pnl_"] tr.tot td{border-top:2px solid var(--ink);font-weight:600}
.tw:has(table.vend){max-height:620px;overflow-y:auto} table.vend thead th{position:sticky;top:0;background:var(--surface);z-index:2} table.vend tr.tot td{background:var(--surface-2);font-weight:700} table.vend td small{font-weight:400;font-size:11px}
.panel tr.sel td,[class*="st-key-pnl_"] tr.sel td{background:var(--surface-2)}
.panel td.fut,[class*="st-key-pnl_"] td.fut{color:var(--ink-3)}
.panel td small,[class*="st-key-pnl_"] td small{display:block;font-weight:400;font-size:11px;color:var(--ink-3)}
.panel tr.click:hover td,[class*="st-key-pnl_"] tr.click:hover td{background:var(--surface-2)}
.cnt{font-size:12px;color:var(--ink-3);margin:2px 2px 0}
.list{background:var(--surface);border:1px solid var(--line);border-radius:14px;overflow:hidden;box-shadow:var(--shadow);display:grid;grid-template-columns:repeat(auto-fill,minmax(360px,1fr))}
.list .empty{grid-column:1/-1}
.item{display:grid;grid-template-columns:auto 1fr auto;align-items:center;gap:12px;padding:11px 14px;min-height:62px;border-bottom:1px solid var(--line-2);border-right:1px solid var(--line-2);color:var(--ink)}
.item:hover{background:var(--surface-2)}
.item .cd{font-family:var(--f-mono);font-weight:500;font-size:13px;background:var(--surface-2);border:1px solid var(--line);border-radius:6px;padding:3px 7px;color:var(--ink)}
.item .nm{min-width:0}
.item .nm b{display:block;font-weight:600;font-size:14.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.item .nm small{display:block;color:var(--ink-3);font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.item .rt{display:flex;flex-direction:column;align-items:flex-end;gap:3px}
.item .rt .lv{font-size:11px;color:var(--ink-3);white-space:nowrap}.item .rt .lv b{font-size:14px;font-weight:600;color:var(--ink)}
.empty{padding:26px 16px;text-align:center;color:var(--ink-3)}
.stats{display:grid;grid-template-columns:1fr 1fr;gap:0 16px;margin-top:4px}
.stats>div{padding:10px 0;border-top:1px solid var(--line-2);display:flex;flex-direction:column;gap:2px}
.stats span{font-size:11.5px;color:var(--ink-3);line-height:1.25}
.stats b{font-family:var(--f-disp);font-size:20px;font-weight:700;letter-spacing:-.01em;color:var(--ink)}
.spk{display:block;width:100%;max-width:150px;height:26px;margin-top:5px;overflow:visible}
.dot{display:inline-block;width:10px;height:10px;border-radius:3px;flex:none}
.mixbar{display:flex;gap:2px;height:14px;margin-bottom:8px}
.mixbar span{display:block;min-width:3px}
.mixbar span:first-child{border-radius:5px 0 0 5px}.mixbar span:last-child{border-radius:0 5px 5px 0}
.mixleg{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12.5px;color:var(--ink-2)}
.mixleg span{display:inline-flex;align-items:center;gap:6px}
.mixleg b{color:var(--ink);font-weight:600}
.le{padding:14px 0;border-top:1px solid var(--line-2)}
.le:first-child{border-top:0;padding-top:0}
.lehd{display:flex;align-items:center;gap:8px}
.lehd b{flex:1;font-family:var(--f-disp);font-size:17px;font-weight:700;color:var(--ink)}
.lebig{display:flex;justify-content:space-between;align-items:baseline;gap:10px;margin-top:6px}
.lebig>.num{font-family:var(--f-disp);font-size:26px;font-weight:700;letter-spacing:-.02em;color:var(--ink)}
.lebig small{font-size:12.5px;color:var(--ink-2)} .lebig small b{font-weight:600}
.lest{display:grid;grid-template-columns:.8fr 1.2fr 1.2fr;gap:8px}
.lest>div{display:flex;flex-direction:column;gap:2px;min-width:0}
.lest span{font-size:10.5px;text-transform:uppercase;letter-spacing:.05em;color:var(--ink-3);font-weight:600}
.lest b{font-size:14px;font-weight:600;color:var(--ink)}
.lest small{font-size:11.5px;color:var(--ink-2);display:flex;flex-wrap:wrap;gap:0 6px}
.panel table.lemat td,.panel table.lemat th,[class*="st-key-pnl_"] table.lemat td,[class*="st-key-pnl_"] table.lemat th{padding:8px 4px;text-align:center}
.panel table.lemat td:first-child,.panel table.lemat th:first-child,[class*="st-key-pnl_"] table.lemat td:first-child,[class*="st-key-pnl_"] table.lemat th:first-child{text-align:left;max-width:130px;white-space:normal;line-height:1.2;font-size:12.5px}
.cd2{font-family:var(--f-mono);font-size:11px;font-weight:500;color:var(--ink-3);display:block}
[data-testid="stMarkdownContainer"] p.foot{font-size:12.5px!important;color:var(--ink-2)!important;margin-top:10px!important}
[data-testid="stMarkdownContainer"] p.hint{font-size:12px!important;color:var(--ink-3)!important;margin-top:8px!important}
[data-testid="stMarkdownContainer"] p.lect{font-size:13px!important;margin-top:12px!important}
[data-testid="stMarkdownContainer"] p.sub{font-size:13.5px!important;color:var(--ink-2)!important;margin-top:6px!important}
[data-testid="stSelectbox"] [role="group"]{background:var(--surface)!important;border-color:var(--line)!important;border-radius:10px!important}
[data-testid="stSelectbox"] input{color:var(--ink)!important;background:transparent!important;font-weight:500}
[data-testid="stSelectbox"] button svg{fill:var(--ink-3)}
[data-testid="stSelectboxVirtualDropdown"],[data-testid="stSelectboxVirtualDropdown"] [role="listbox"]{background:var(--surface)!important;color:var(--ink)!important;border-color:var(--line)!important}
[data-testid="stSelectboxVirtualDropdown"] [role="option"]{color:var(--ink)!important}
[data-testid="stSelectboxVirtualDropdown"] [role="option"][data-focused],[data-testid="stSelectboxVirtualDropdown"] [role="option"][data-selected]{background:var(--surface-2)!important}
.st-key-nav [role="radiogroup"]{display:grid!important;grid-auto-flow:column;grid-auto-columns:1fr;width:100%;gap:4px}
.st-key-nav [data-testid="stButtonGroup"],.st-key-nav [data-testid="stElementContainer"],.st-key-nav [data-testid="stLayoutWrapper"]{width:100%!important;max-width:640px;margin:0 auto}
.hdblock{margin:2px 0 0}
.hdblock .h1{font-size:30px}
.ttl{font-family:var(--f-disp);font-weight:700;font-size:26px;letter-spacing:-.015em;color:var(--ink);line-height:1.1}
.ttl small{display:block;font-family:var(--f-body);font-weight:400;font-size:13px;color:var(--ink-3);letter-spacing:0;margin-top:4px}
.lab-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:0 22px}
.lab-grid .le{border-top:1px solid var(--line-2);padding-top:14px}
.ct{display:grid;grid-template-columns:minmax(0,1.4fr) repeat(3,minmax(0,1fr));column-gap:6px;font-size:13px;color:var(--ink)}
.ct>div{padding:9px 0;border-top:1px solid var(--line-2);text-align:right;white-space:nowrap}
.ct>.h{border-top:0;padding:0 0 6px;font-size:10.5px;text-transform:uppercase;letter-spacing:.06em;color:var(--ink-3);font-weight:600}
.ct>.l{text-align:left;font-weight:600;color:var(--ink-2)}
.pts{font-weight:600;font-size:12.5px}.pts.up{color:var(--good)!important}.pts.dn{color:var(--bad)!important}.pts.na{color:var(--ink-3)!important;font-weight:400}
.lect{margin:12px 0 0;padding:10px 12px;border-radius:10px;background:var(--info-bg);font-size:13px;line-height:1.5;color:var(--ink)}
.pgrow{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-top:6px;font-size:12.5px;color:var(--ink-2)}
.pgrow b{color:var(--ink);font-weight:600}
.lehd small{color:var(--ink-3);font-size:12px;font-weight:500;font-family:var(--f-body)}
@media (max-width:520px){.kt{grid-template-columns:40px repeat(5,minmax(0,1fr));font-size:11.5px}}
"""


def aplicar_tema(tema: str) -> None:
    paleta = OSCURO if tema == "oscuro" else CLARO
    variables = ";".join(f"--{k}:{v}" for k, v in paleta.items())
    esquema = "dark" if tema == "oscuro" else "light"
    st.html(f"<style>:root{{{variables};color-scheme:{esquema}}}{_BASE}</style>")

