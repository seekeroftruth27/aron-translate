// The operator page's controls that more than one module uses (index.html), and $ to find
// the rest by id. It imports nothing, so a module may use these as it loads.

export const $ = id => document.getElementById(id);
export const listenBtn=$('listen'), statusEl=$('status'), transcript=$('transcript');
export const ttsBox=$('tts'), deviceSel=$('device'), driftEl=$('drift'), ttsOutSel=$('ttsOut');
export const modelSel=$('model');
export const speedEl=$('speed'), speedV=$('speedV'), delayEl=$('voiceDelay');
export const elWrap=$('elWrap');
export const webWrap=$('webWrap'), webStream=$('webStream');
export const ppWrap=$('ppWrap'), ppStream=$('ppStream');
export const elVoice=$('elVoice');
export const ttsProv=$('ttsProv'), sxVoice=$('sxVoice'), exprTags=$('exprTags'), steadyBox=$('voiceSteady');
export const voiceFit=$('voiceFit'), voiceprintMatch=$('voiceprintMatch');
export const sxModelSel=$('sxModel');
export const earsBox=$('earsBox');
export const cloneCapture=$('cloneCapture'), cloneTest=$('cloneTest'), cloneDel=$('cloneDel'),
             cloneMsgBox=$('cloneMsgBox'), cloneAccent=$('cloneAccent'), cloneStrength=$('cloneStrength');
export const gainEl=$('gain'), paceEl=$('pace'), routerBox=$('routerBox');

export const gainV=$('gainV'), paceV=$('paceV');

export const langBtn=$('langBtn'), langMenu=$('langMenu'), swapBtn=$('swapBtn'), autoBtn=$('autoBtn');
export const modeInd=$('modeInd'), micAutoBtn=$('micAuto'), autoModeBox=$('autoMode'), autoPrayerBox=$('autoPrayer'), hearChip=$('hearChip');
export const musicGateSel=$('musicGate');
// Keyboard shortcuts (main.js), off unless Settings › Listen has them on. A tip names its key only
// while the key works.
export const keysBox=$('keys');
export const keyHint=k=>keysBox.checked?' ('+k+')':'';
export const levelEl=$('level');
export const streamDot=$('streamDot'), mtDot=$('mtDot'), ttsDot=$('ttsDot');
export const cacheDot=$('cacheDot');
export const clearBtn=$('clear'), debugBtn=$('debug'), themeToggleBtn=$('themeToggle');
export const diagEl=$('diag'), diagStatus=$('diagStatus'), diagUsage=$('diagUsage'), diagLog=$('diagLog');
export const diagMusic=$('diagMusic'), diagPrayer=$('diagPrayer'), diagLat=$('diagLat'), diagChart=$('diagChart');
export const inkLat=$('inkLat');
export const diagRefresh=$('diagRefresh'), diagCopy=$('diagCopy'), diagClearLog=$('diagClearLog');
export const diagNet=$('diagNet'), diagNetOut=$('diagNetOut');
