"""Optional bilingual charge picker for the game's existing charge field."""
import json


def javascript(catalog, target):
    payload = json.dumps(catalog, ensure_ascii=True).replace('<', '\\u003c')
    locale = json.dumps(target, ensure_ascii=True)
    return r'''
const chargeCatalog = __CATALOG__;
const chargeLocale = __LOCALE__;
const chargeAliases = new Map();
const chargeEnglish = new Map();
const chargeById = new Map(chargeCatalog.map(x => [x.id, x]));
for (const row of chargeCatalog) {
  const canonical = chargeById.get(row.aliasOf) || row;
  for (const term of [row.id, row.name]) {
    if (term) { const key=String(term).toLowerCase(); if (!chargeEnglish.has(key)) chargeEnglish.set(key,new Set()); chargeEnglish.get(key).add(canonical.name); }
  }
  for (const term of [row.name, row.translation, ...(row.aliases || [])]) {
    if (!term || typeof term !== 'string') continue;
    const key = term.trim().toLowerCase();
    if (!chargeAliases.has(key)) chargeAliases.set(key, new Set());
    chargeAliases.get(key).add(canonical.name);
  }
}
for (const [term, canonical] of [['酒驾','Driving Under the Influence'], ['醉驾','Driving Under the Influence']]) {
  const matches = chargeCatalog.filter(x => x.name.toLowerCase() === canonical.toLowerCase());
  if (matches.length === 1) { if (!chargeAliases.has(term)) chargeAliases.set(term,new Set()); chargeAliases.get(term).add(matches[0].name); }
}
function chargeParts(raw) {
  let text=String(raw || ''); const saved=[];
  const terms=[...chargeAliases.keys()].filter(x=>/[,，、;；]/.test(x)).sort((a,b)=>b.length-a.length);
  for (const term of terms) {
    const escaped=term.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
    text=text.replace(new RegExp(escaped,'gi'),value=>{const id=saved.push(value)-1;return '\uE000'+id+'\uE001';});
  }
  return text.split(/[,，、;；\n]+/).map(x=>x.replace(/\uE000(\d+)\uE001/g,(_,i)=>saved[Number(i)]).trim()).filter(Boolean);
}
function chargeResolve(part) {
  let text = part.trim(), attempt = false;
  if (/^attempted\s+/i.test(text)) { attempt = true; text = text.replace(/^attempted\s+/i,''); }
  else if (/^未遂\s*/.test(text)) { attempt = true; text = text.replace(/^未遂\s*/, ''); }
  else if (/\s*未遂$/.test(text)) { attempt = true; text = text.replace(/\s*未遂$/, ''); }
  const english = chargeEnglish.get(text.toLowerCase());
  const direct = english?.size === 1 ? [...english][0] : null;
  const matches = chargeAliases.get(text.toLowerCase());
  if (!direct && (!matches || matches.size !== 1)) return null;
  const name = direct || [...matches][0];
  return attempt ? 'Attempted ' + name : name;
}
export function normalizeCharges(raw) {
  return chargeParts(raw).map(part => chargeResolve(part) || part).join(', ');
}
function chargeDistance(a,b) {
  if (a.length > 80 || b.length > 80 || Math.abs(a.length-b.length)>3) return 99;
  let prev = Array.from({length:b.length+1},(_,i)=>i);
  for(let i=1;i<=a.length;i++) { const next=[i]; for(let j=1;j<=b.length;j++) next[j]=Math.min(next[j-1]+1,prev[j]+1,prev[j-1]+(a[i-1]===b[j-1]?0:1)); prev=next; }
  return prev[b.length];
}
export function chargeField(runtime, inputProps, policeArrayOrNull) {
  const h=originalRuntime.jsx, hs=originalRuntime.jsxs;
  const raw=String(inputProps.value ?? '');
  const parts=chargeParts(raw);
  const selected=new Set(parts.map(x=>chargeResolve(x)).filter(Boolean));
  const suggestions=Array.isArray(policeArrayOrNull) ? policeArrayOrNull : [];
  const update=value=>inputProps.onChange?.({target:{value},currentTarget:{value}});
  const toggle=name=>{
    const next=parts.filter(part=>chargeResolve(part)!==name);
    if (!selected.has(name)) next.push(name);
    update(next.join(', '));
  };
  const label=row=>row.translation && row.translation !== row.name ? row.translation+' / '+row.name : row.name;
  const candidates=chargeCatalog.filter(row=>!row.aliasOf);
  const sameAsPolice = suggestions.length === parts.length && suggestions.length > 0 &&
    suggestions.every((value,index)=>String(value).trim().toLowerCase() === parts[index].toLowerCase());
  const close=parts.filter(p=>!chargeResolve(p));
  const clean=p=>p.replace(/^attempted\s+|^未遂\s*|\s*未遂$/gi,'').trim();
  const near=close.flatMap(p=>candidates.filter(row=>{
    const q=clean(p).toLowerCase();
    return q.length >= 2 && ([row.name,row.translation,...(row.aliases||[]),...(row.name.toLowerCase()==='driving under the influence'?['酒驾','醉驾']:[])].filter(Boolean).some(term=>term.toLowerCase().includes(q)) || chargeDistance(q,row.name.toLowerCase())<=2);
  }).map(row=>({input:p,row}))).slice(0,4);
  const preserveAttempt=(input,name)=>/^attempted\s+/i.test(input)?'Attempted '+name:/^未遂/.test(input)?'未遂'+name:/未遂$/.test(input)?name+'未遂':name;
  const chargeLocaleKey=String(chargeLocale || '').toLowerCase().replace(/_/g,'-');
  const chargeScript=/^zh(?:-|$)/.test(chargeLocaleKey)
    ? (chargeLocaleKey.split('-').some(part=>part==='hant'||part==='tw'||part==='hk'||part==='mo') ? 'hant' : 'hans')
    : '';
  const chargeText=chargeScript==='hant' ? {
    suggestions:'警方建議：', restore:'恢復建議', recognized:'已識別：',
    ambiguous:'存在歧義，請選擇：', unrecognized:'未識別罪名，提交後可能被判為證據不支持：',
    use:'確認替換為 ', choose:'選擇罪名', search:'搜尋中文、英文或別名'
  } : chargeScript==='hans' ? {
    suggestions:'警方建议：', restore:'恢复建议', recognized:'已识别：',
    ambiguous:'存在歧义，请选择：', unrecognized:'未识别罪名，提交后可能被判为证据不支持：',
    use:'确认替换为 ', choose:'选择罪名', search:'搜索中文、英文或别名'
  } : {
    suggestions:'Police suggestions: ', restore:'Restore suggestions', recognized:'Recognized: ',
    ambiguous:'Ambiguous, choose: ', unrecognized:'Unrecognized charge; evidence may not support it: ',
    use:'Use ', choose:'Choose charges', search:'Search charges'
  };
  const panelStyle={width:'100%',flex:'1 1 0',minWidth:0,color:'#e2e8f0',overflowWrap:'anywhere'};
  const filter=(root,q)=>{for(const item of root.querySelectorAll('[data-charge-search]')){const show=item.dataset.chargeSearch.includes(q.trim().toLowerCase());item.hidden=!show;item.style.display=show?'flex':'none';}};
  return hs('div',{className:'space-y-2',style:panelStyle,children:[
    h('input',{...inputProps,style:{...inputProps.style,width:'100%',boxSizing:'border-box'},placeholder:typeof inputProps.placeholder === 'string' && typeof searchLocalize === 'function' ? searchLocalize(inputProps.placeholder) : inputProps.placeholder}),
    suggestions.length ? hs('div',{className:'text-sm text-slate-300',children:[chargeText.suggestions,suggestions.map(x=>{const found=chargeAliases.get(String(x).toLowerCase());const name=found?.size===1?[...found][0]:String(x);const row=candidates.find(r=>r.name===name);return row?label(row):String(x)}).join(chargeScript?'、':', '),h('button',{type:'button',className:'ml-2 underline',onClick:()=>update(suggestions.join(', ')),children:chargeText.restore})]}) : null,
    ...parts.map((p,index)=>{const value=chargeResolve(p);if (sameAsPolice && value) return null;const row=candidates.find(x=>x.name === (value||'').replace(/^Attempted /,''));const matches=chargeAliases.get(clean(p).toLowerCase());return h('div',{style:{fontSize:'0.8rem',color:'#cbd5e1',overflowWrap:'anywhere'},children:value ? chargeText.recognized+(value.startsWith('Attempted ')?(chargeScript?'未遂 / Attempted ':'Attempted '):'')+(row?label(row):value) : matches && matches.size>1 ? chargeText.ambiguous+[...matches].join(' / ') : chargeText.unrecognized+p}, index)}),
    ...near.map(({input,row})=>h('button',{type:'button',className:'mr-2 underline text-sm',onClick:()=>update(parts.map(p=>p===input?preserveAttempt(input,row.name):p).join(', ')),children:chargeText.use+label(row)}, input+row.id)),
    hs('details',{className:'rounded border border-slate-600 p-2',children:[
      h('summary',{children:chargeText.choose}),
      h('input',{type:'search',style:{width:'100%',boxSizing:'border-box',marginTop:'0.5rem',color:'#f8fafc',background:'#1e293b'},placeholder:chargeText.search,
        onInput:event=>filter(event.currentTarget.parentElement,event.currentTarget.value)}),
      h('div',{style:{marginTop:'0.5rem',maxHeight:'14rem',overflowY:'auto'},ref:node=>{if(node){const input=node.parentElement.querySelector('input[type=search]');if(input)filter(node.parentElement,input.value);}},children:candidates.map(row=>hs('label',{style:{display:'flex',gap:'0.5rem',padding:'0.25rem',overflowWrap:'anywhere'},'data-charge-search':[row.name,row.translation,...(row.aliases||[]),...(row.name.toLowerCase()==='driving under the influence'?['酒驾','醉驾']:[])].filter(Boolean).join(' ').toLowerCase(),children:[h('input',{type:'checkbox','aria-label':label(row),checked:selected.has(row.name),onChange:()=>toggle(row.name)}),label(row)+(row.aliases?.length?' ('+row.aliases.join(', ')+')':'')]},row.id))})
    ]}, 'charge-picker-details')
  ]});
}
'''.replace('__CATALOG__', payload).replace('__LOCALE__', locale)
