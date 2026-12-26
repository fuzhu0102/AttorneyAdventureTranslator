"""Collect warning strings only through the verified burnout display path."""
import re

KEY='renderer/PracticeDashboard/burnout warning'
STAGE_KEY='renderer/PracticeDashboard/burnout stage'
_ID=rb'[A-Za-z_$][\w$]*'


def collect(screen, root, data, walk, name, literal, state):
    if screen == 'PracticeDashboard':
        visible = re.search(rb'(' + _ID + rb')\.warnings\.map\((' + _ID + rb')=>[^;]{0,250}?children:\2',data)
        stage = re.search(rb'dataTutorialId:"burnout-meter"[^;]{0,200}?children:(' + _ID + rb')\.stage',data)
        if visible and stage and visible.group(1)==stage.group(1) and re.search(rb'warnings:' + _ID + rb'\.warnings',data):
            state['visible']=True
    if screen != 'Main game': return
    for node in walk(root):
        if node.type != 'function_declaration': continue
        body=node.child_by_field_name('body'); ident=node.child_by_field_name('name')
        if body is None or ident is None: continue
        raw=data[body.start_byte:body.end_byte]
        if not all(x in raw for x in (b'acuteStress',b'secondaryTrauma',b'substanceRisk',b'wellnessCapacityHours',b'temptations',b'.slice(0,4)')): continue
        output = re.search(rb'const (' + _ID + rb')=\[\];return[\s\S]*?\1\.slice\(0,4\)',raw)
        if not output: continue
        output_name=output.group(1).decode()
        fn=name(ident,data).encode()
        if not re.search(rb'(' + _ID + rb')=' + re.escape(fn) + rb'\([^;]{1,120}\)[\s\S]{0,500}?warnings:\1\.slice\(\)',data): continue
        for call in walk(body):
            if call.type!='call_expression': continue
            function=call.child_by_field_name('function'); args=call.child_by_field_name('arguments')
            if function is None or function.type!='member_expression' or name(function.child_by_field_name('property'),data)!='push' or name(function.child_by_field_name('object'),data)!=output_name or args is None or len(args.named_children)!=1: continue
            value=literal(args.named_children[0],data)
            if value and value[0].strip(): state.setdefault('warnings',set()).add((value[0],tuple(value[1])))

        stage = re.search(rb'function (' + _ID + rb')\((' + _ID + rb')\)\{return \2>=80\?"COLLAPSE":\2>=60\?"CRITICAL":\2>=35\?"ELEVATED":"STABLE"\}',data)
        if stage and re.search(rb'(' + _ID + rb')=' + re.escape(stage.group(1)) + rb'\([^)]*\)[\s\S]{0,220}?stage:\1',data):
            state['stages']={'STABLE','ELEVATED','CRITICAL','COLLAPSE'}


def finish(state,record,dest):
    if not state.get('visible'): return
    for value,slots in sorted(state.get('warnings',set())):
        record(dest,value,'PracticeDashboard • burnout warning',KEY,slots,2,preserve_existing=True)



def rules(translated):
    values={}
    for item,value in translated:
        if item.key==STAGE_KEY and not item.expanded:
            values.setdefault(item.source,set()).add(value)
    return {key:next(iter(value)) for key,value in values.items() if len(value)==1}


def patch(data,path):
    if not re.search(r'(?:^|/)PracticeDashboard-[\w-]+\.js$',path): return data
    pattern=rb'(dataTutorialId:"burnout-meter"[^;]{0,200}?children:)(' + _ID + rb')\.stage'
    matches=list(re.finditer(pattern,data))
    if len(matches)!=2: return data
    for m in reversed(matches):
        data=data[:m.start()]+m.group(1)+b'__aatBurnoutStage('+m.group(2)+b'.stage)'+data[m.end():]
    return b'import {careerBurnoutStage as __aatBurnoutStage} from "./attorney-adventure-localization.js";\n'+data

RENDERER = """
function careerBurnoutStage(value) {
  return typeof value === 'string' ? (localization.burnoutStages?.[value] ?? value) : value;
}
"""
