"""Optional, bounded runtime observations for the translated renderer."""
import json
import re


def patches(main: bytes, preload: bytes, fingerprint: str, target: str) -> tuple[bytes, bytes]:
    if not re.fullmatch(r'[0-9a-f]{64}', fingerprint) or not re.fullmatch(r'[A-Za-z0-9-]+', target):
        raise ValueError('运行时记录参数无效。')
    filename = json.dumps(f'{fingerprint}-{target}.jsonl')
    bridge = r'''
try {
  contextBridge.exposeInMainWorld('attorneyTranslationCapture', Object.freeze({
    record: item => ipcRenderer.send('attorney-translation-observation-v1', item)
  }));
} catch (_) {}
'''
    script = r'''
try {
(() => {
 const crypto = require('crypto');
 const { pathToFileURL } = require('url');
 const expected = pathToFileURL(path.join(__dirname, 'release', 'build', 'index.html')).href;
 const directory = path.join(app.getPath('userData'), 'AttorneyAdventureTranslator');
 const filename = path.join(directory, __FILENAME__);
 const pending = new Map(), keys = new Set(), variableSamples = new Map();
 let stopped = false, requests = 0, accepted = 0, epoch = Date.now(), timer = null;
 const sensitive = /(?:https?:\/\/|www\.|[\w.+-]+@[\w.-]+\.[a-z]{2,}|\b(?:bearer|password|passwd|api[_ -]?key|secret|token)\b|(?:^|\s)[a-z]:[\\/]|\\\\|(?:^|\s)\/(?:[^\s/]+\/)+)/i;
 function valid(s) { return typeof s === 'string' && s.length >= 3 && s.length <= 8192 && /[A-Za-z]{2}/.test(s) && !sensitive.test(s) && !/[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(s); }
 function stopCapture() { stopped = true; pending.clear(); if (timer !== null) { clearInterval(timer); timer = null; } }
 function flush() {
   if (!pending.size || stopped) return;
   try { const lines = [...pending.values()].map(x => JSON.stringify({...x,id:crypto.randomUUID()})).join('\n') + '\n';
     fs.mkdirSync(directory, {recursive:true});
     let size = 0;
     try { const st = fs.lstatSync(filename); if (st.isSymbolicLink()) { stopCapture(); return; } size = st.size; } catch (_) {}
     if (size + Buffer.byteLength(lines) > 8 * 1024 * 1024) { stopCapture(); return; }
     fs.appendFileSync(filename, lines, {encoding:'utf8',mode:0o600}); pending.clear(); }
   catch (_) { stopCapture(); }
 }
 ipcMain.on('attorney-translation-observation-v1', (event, input) => {
   if (stopped) return;
   try {
     if (!win || win.isDestroyed() || event.sender !== win.webContents || event.senderFrame !== win.webContents.mainFrame || event.senderFrame.url !== expected) return;
     const now = Date.now(); if (now - epoch >= 1000) { epoch = now; requests = 0; }
     if (++requests > 6000 || accepted >= 100000 || !input || typeof input !== 'object') return;
     const {text,kind,template,context,count} = input;
     if (!valid(text) || !['text','variable','failed','slot'].includes(kind) || (template != null && !valid(template)) || (context != null && (typeof context !== 'string' || !/^[a-z][a-z0-9-]{0,31}$/i.test(context))) || !Number.isSafeInteger(count) || count < 1 || count > 1000000) return;
     if (kind === 'slot') {
       const tags = ['p','span','li','h1','h2','h3','h4','h5','h6'];
       const slots = text.match(/\{\d+\}/g) || [];
       const fixed = text.replace(/\{\d+\}/g,'');
       if (text !== template || !tags.includes(context) || text.length > 240 || slots.length < 1 || slots.length > 4 || slots.some((v,i)=>v!==`{${i}}`) || /[\d\r\n{}<>]/.test(fixed) || (fixed.match(/[A-Za-z]+/g) || []).length < 3 || /\b(?:judge|officer|attorney|defendant|client|victim|witness)\s+[A-Z][a-z]+\b|\b[A-Z][a-z]+\s+[A-Z][a-z]+\b/.test(fixed)) return;
     }
     accepted++;
     const key = JSON.stringify([text,kind,template || '',context || '']);
     if (kind === 'variable' && template) {
       const sampleKey = JSON.stringify([template,context || '']);
       let samples = variableSamples.get(sampleKey);
       if (!samples) { samples = new Set(); variableSamples.set(sampleKey, samples); }
       if (!samples.has(text)) { if (samples.size >= 5) return; samples.add(text); }
     }
     if (!keys.has(key)) { if (keys.size >= 5000) return; keys.add(key); }
     const old = pending.get(key);
     if (old) old.count = Math.min(old.count + count, 1000000);
     else pending.set(key, {text,kind,count,...(template ? {template} : {}),...(context ? {context} : {})});
     if (pending.size >= 50) flush();
   } catch (_) { /* collection must never interrupt the game */ }
 });
 timer = setInterval(flush, 5000); timer.unref();
 app.on('before-quit', flush);
 app.on('will-quit', flush);
})();
} catch (_) {}
'''.replace('__FILENAME__', filename)
    return main + script.encode(), preload + bridge.encode()


RENDERER = r'''
const observations = localization.observations;
let captureAllowed = true, captureContext;
const translatedSources = new Set(localization.translatedSources);
const translatedTemplateSources = new Set(observations.filter(rule => rule[2]).map(rule => rule[0]));
const staticInlineTexts = new Set(localization.staticInlineTexts || []);
const staticInlineTemplates = new Set(localization.staticInlineTemplates || []);
const staticCombinedTexts = new Set(localization.staticCombinedTexts || []);
const combinedFolded = new Map();
for (const source of staticCombinedTexts) {
  const key = source.toLowerCase();
  if (!combinedFolded.has(key)) combinedFolded.set(key, source);
  else if (combinedFolded.get(key) !== source) combinedFolded.set(key, null);
}
const observationHead = new Map(), observationTail = new Map();
for (const rule of observations) {
  const pieces = rule[1], first = pieces[0], last = pieces.at(-1);
  const index = first.length >= 2 ? observationHead : observationTail;
  const key = index === observationHead ? first.slice(0,2) : last.slice(-2);
  if (key.length < 2 || pieces.join('').trim().length < 8) continue;
  if (!index.has(key)) index.set(key, []); index.get(key).push(rule);
}
const capturePending = new Map(), captureSeen = new Map();
const captureSensitive = /(?:https?:\/\/|www\.|[\w.+-]+@[\w.-]+\.[a-z]{2,}|\b(?:bearer|password|passwd|api[_ -]?key|secret|token)\b|(?:^|\s)[a-z]:[\\/]|\\\\|(?:^|\s)\/(?:[^\s/]+\/)+)/i;
function flushCaptures() {
  try { for (const item of capturePending.values()) globalThis.attorneyTranslationCapture?.record(item); }
  catch (_) {} finally { capturePending.clear(); }
}
const captureTimer = setInterval(flushCaptures, 5000);
captureTimer?.unref?.();
globalThis.addEventListener?.('pagehide', flushCaptures);
function queueObservation(text, kind, template, context) {
  const key = JSON.stringify([text,kind,template || '',kind === 'slot' ? '' : (context || '')]);
  const now = Date.now(), previous = captureSeen.get(key);
  if (previous !== undefined && now - previous < 30000) return;
  if (previous === undefined && captureSeen.size >= 5000) return;
  captureSeen.set(key, now);
  const old = capturePending.get(key);
  if (old) old.count = Math.min(old.count + 1, 1000000);
  else capturePending.set(key,{text,kind,count:1,...(template ? {template} : {}),...(context ? {context} : {})});
  if (capturePending.size >= 50) flushCaptures();
}
function observeInline(template, context) {
  try {
    if (!captureAllowed || !globalThis.attorneyTranslationCapture || typeof template !== 'string' || template.length > 240 || !['p','span','li','h1','h2','h3','h4','h5','h6'].includes(context)) return;
    const slots = template.match(/\{\d+\}/g) || [], fixed = template.replace(/\{\d+\}/g,'');
    if (!slots.length || slots.length > 4 || slots.some((v,i)=>v!==`{${i}}`) || /[\d\r\n{}<>]/.test(fixed) || (fixed.match(/[A-Za-z]+/g) || []).length < 3 || captureSensitive.test(template) || /\b(?:judge|officer|attorney|defendant|client|victim|witness)\s+[A-Z][a-z]+\b|\b[A-Z][a-z]+\s+[A-Z][a-z]+\b/.test(fixed)) return;
    if (translatedSources.has(template) || translatedTemplateSources.has(template)) return;
    queueObservation(template,'slot',template,context);
  } catch (_) {}
}
function staticCombinedSource(value) {
  if (typeof value !== 'string' || value.length < 3 || value.length > 240 || captureSensitive.test(value)
      || /\b(?:judge|officer|attorney|defendant|client|victim|witness)\s+[A-Z][a-z]+\b|\b[A-Z][a-z]+\s+[A-Z][a-z]+\b/.test(value)) return;
  const source = staticCombinedTexts.has(value) ? value : combinedFolded.get(value.toLowerCase());
  if (!source || captureSensitive.test(source)
      || /\b(?:judge|officer|attorney|defendant|client|victim|witness)\s+[A-Z][a-z]+\b|\b[A-Z][a-z]+\s+[A-Z][a-z]+\b/.test(source)) return;
  return source;
}
function observeCombined(value, translated, context, separators) {
  try {
    if (!captureAllowed || !globalThis.attorneyTranslationCapture || typeof value !== 'string'
        || typeof translated !== 'string' || translated === value || !['p','span','div','li'].includes(context)) return;
    for (const separator of separators) {
      if (!value.includes(separator)) continue;
      const parts = value.split(separator);
      if (parts.length < 2 || parts.length > 10) continue;
      for (const part of parts) {
        if (!translated.includes(part)) continue;
        const source = staticCombinedSource(part);
        if (source && !translatedSources.has(source)) queueObservation(source, 'text', undefined, context);
      }
      return;
    }
  } catch (_) {}
}
function observe(value, translated, context) {
  try {
    if (!globalThis.attorneyTranslationCapture || typeof value !== 'string' || value.length > 8192 || !/[A-Za-z]{2}/.test(value)) return;
    observeCombined(value, translated, context, [' · ', ' + ']);
    if (['strong','em','b','i','span'].includes(context) && !staticInlineTexts.has(value)) {
      // Child elements render before their parent. Only recognize values that
      // match a source template proven to come from the original game and
      // whose captured parts contain no free-form text or personal names.
      const possible = [...(observationHead.get(value.slice(0,2)) || []), ...(observationTail.get(value.slice(-2)) || [])];
      const scalar = /^(?:\d+(?:[,.:-]\d+)*(?:%|\s*(?:days?|hours?|minutes?|secs?|seconds?|d|h|m))?|\d{4}-\d{2}-\d{2}|(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},?\s+\d{4}|[\s.,:;!?()\-–—]*)$/i;
      for (const rule of possible) {
        const [source,pieces,hasTranslation] = rule;
        if (!staticInlineTemplates.has(source) || pieces.length < 2 || !value.startsWith(pieces[0]) || !value.endsWith(pieces.at(-1))) continue;
        const end = value.length - pieces.at(-1).length; let at=pieces[0].length, ok=end>=at; const captures=[];
        for (const piece of pieces.slice(1,-1)) { const next=value.indexOf(piece,at); if (next<at || next+piece.length>end) {ok=false;break;} captures.push(value.slice(at,next)); at=next+piece.length; }
        if (!ok) continue;
        captures.push(value.slice(at,end));
        if (!captures.every(part => part.length <= 40 && scalar.test(part))) continue;
        if (translated === value && !captureSensitive.test(source)) queueObservation(source,hasTranslation?'failed':'text',hasTranslation?source:undefined,context);
        return;
      }
      return;
    }
    if (translatedSources.has(value) && translated !== value) return;
    const report = (text, kind, template) => {
      if (typeof text !== 'string' || text.length < 3 || text.length > 8192 || captureSensitive.test(text) || (template && captureSensitive.test(template))) return;
      queueObservation(text,kind,template,context);
    };
    const rules = [...(observationHead.get(value.slice(0,2)) || []), ...(observationTail.get(value.slice(-2)) || [])];
    for (const rule of rules) {
      const [source,pieces,hasTranslation,types] = rule;
      if (pieces.length < 2 || value === source || !value.startsWith(pieces[0]) || !value.endsWith(pieces.at(-1))) continue;
      let at = pieces[0].length, end = value.length - pieces.at(-1).length, captures = [], ok = end >= at;
      for (const piece of pieces.slice(1,-1)) { const next = value.indexOf(piece,at); if (next < at || next + piece.length > end) { ok = false; break; } captures.push(value.slice(at,next)); at = next + piece.length; }
      if (!ok) continue;
      captures.push(value.slice(at,end));
      const validators = {number:/^\d+(?:[,.]\d+)*%?$/,money:/^\$\s*\d+(?:,\d{3})*(?:\.\d+)?$/,
        date:/^(?:\d{4}-\d{2}-\d{2}|(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},?\s+\d{4})$/i,
        name:/^[A-Z][a-z]+(?: [A-Z][a-z]+)+$/};
      if (types.length && (types.length !== captures.length || types.some((type,i) => !validators[type] || !validators[type].test(captures[i])))) continue;
      if (!hasTranslation && translated !== value) continue;
      if (hasTranslation && translated !== value) {
        for (const [index,part] of captures.entries()) if (!types[index] && /[A-Za-z]{2}/.test(part) && translated.includes(part)) {
          const known = staticCombinedSource(part);
          if (known && !translatedSources.has(known)) report(known,'variable',source);
        }
      } else if (hasTranslation) report(source, 'failed', source);
      else report(source, 'text');
      return;
    }
    if (translated === value && !/\{\d+\}/.test(value)) report(value, translatedSources.has(value) ? 'failed' : 'text');
  } catch (_) {}
}
'''
