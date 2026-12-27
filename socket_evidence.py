"""Current sockets, future task capacity, listing-label evidence and uncertainty.

Unknown evidence is distinct from the market display convention of presumed 0.
A route may reject incompatible sockets without pretending they are universally illegal.
"""
import re,unicodedata
NUM=r'(?:[0-9]+|[一二三四五六七八九两])'
TASK=re.compile(rf'(?:任务(?:打孔|开孔|堵孔)?(?:必出|必|直接|可|能|出)?|(?:可|能)(?:任务)?(?:打孔|开孔|堵孔|赌孔|打|开|堵|赌)(?:必出|必|直接|可|能|出)?|(?:铁匠|拉苏克)(?:打孔|开孔|堵孔)?(?:必出|必|直接|可|能|出)?|(?:打孔|开孔|堵孔|赌孔)(?:必出|必|直接|可|能|出))\s*({NUM})\s*(?:孔|空|[sS](?![A-Za-z]))',re.I)
ACTUAL=re.compile(rf'(?<![0-9])({NUM})\s*(?:个孔|镶孔|孔|空|[sS](?![A-Za-z]))',re.I)
EMPTY=re.compile(r'无孔|未打孔|没有孔|未开孔|未堵孔|光板')
DRILLED=re.compile(r'已打孔|打了孔|已开孔|已堵孔|带孔|有孔|已镶嵌')
def num(v):return int(v) if v.isdigit() else ('一二三四五六七八九'.index(v)+1 if v!='两' else 2)
def parse(title,labels=()):
    t=unicodedata.normalize('NFKC',title or '')
    tasks={num(m.group(1)) for m in TASK.finditer(t)};clean=TASK.sub(' ',t)
    actual={num(m.group(1)) for m in ACTUAL.finditer(clean)}
    if EMPTY.search(clean):actual.add(0)
    drilled=bool(DRILLED.search(EMPTY.sub(' ',clean)))
    labels=tuple(unicodedata.normalize('NFKC',str(x)).strip() for x in labels or ())
    label={int(x[:-1]) for x in labels if re.fullmatch(r'[0-9]+孔',x)}
    both=actual|label
    conflict=len(tasks)>1 or len(both)>1 or bool(tasks and any(v>0 for v in both)) or (drilled and (0 in both or bool(tasks)))
    a=next(iter(both)) if len(both)==1 else None;task=next(iter(tasks)) if len(tasks)==1 else None
    current=a if a is not None else 0 if task is not None else None
    source='conflict' if conflict else 'written+label' if actual and label else 'written' if actual else 'label' if label else 'task' if tasks else 'drilled_unknown' if drilled else 'unknown'
    state='ambiguous' if conflict else f'task{task}' if task is not None and current==0 else 'empty' if current==0 else f'natural{current}' if current is not None else source
    return {'actual':a,'current':None if conflict else current,'task':task,'state':state,'source':source,'conflict':conflict}
def enrich(row,raw=None,category_key='category',maximum=None):
    p=parse(row.get('title',''),(raw or {}).get('dd373_labels',row.get('dd373_labels',())))
    legacy=row.get('socket_state');old=row.get('sockets');old_task=row.get('task_sockets')
    # A known blue prefix may establish a socket count without numeric title text.
    if p['source']=='unknown' and isinstance(old,int) and legacy not in {'implicit_empty','unknown'}:
        if legacy and legacy.startswith('task') and legacy[4:].isdigit():
            p.update(current=0,task=int(legacy[4:]),state=legacy,source='task')
        elif legacy=='socketable3':
            # Legacy class-head uses this bucket for explicitly non-socketed and task descriptions.
            p.update(current=0,state='empty',source='legacy_evidence')
        else:p.update(current=old,state='empty' if old==0 else f'natural{old}',source='legacy_evidence')
    if p['task'] is None and isinstance(old_task,int) and p['source'] not in {'conflict','drilled_unknown'}:p['task']=old_task
    impossible=maximum is not None and any(isinstance(v,int) and not 0<=v<=maximum for v in (p['current'],p['task']))
    if legacy=='ambiguous' and p['source']!='drilled_unknown':p['conflict']=True;p['source']='conflict';p['state']='ambiguous';p['current']=None
    row.update(socket_actual=p['actual'],actual_sockets=p['actual'],socket_current=p['current'],socket_task=p['task'],task_sockets=p['task'],
               socket_evidence=p['source'],socket_conflict=p['conflict'],socket_assumed=p['source']=='unknown',
               assumed_sockets=0 if p['source']=='unknown' else None)
    if p['conflict']:row['socket_display']='孔数证据冲突（待核）'
    elif p['source']=='unknown':row['socket_display']='0孔（未注明，待核）'
    elif p['source']=='drilled_unknown':row['socket_display']='已打孔（孔数未知）'
    elif p['task'] is not None:row['socket_display']=f'当前0孔 / 任务{p["task"]}孔'+('（由任务描述推定）' if p['actual'] is None else '')
    else:row['socket_display']=f'当前{p["current"]}孔'+('（平台标签）' if p['source']=='label' else '')
    if p['source'] not in {'unknown','conflict','drilled_unknown'}:
        row['sockets']=p['current']
        if legacy is not None and legacy!='invalid':
            row['socket_state']='socketable3' if legacy=='socketable3' and p['current']==0 else p['state']
    elif p['source']=='unknown' and legacy is None:row['sockets']=None
    elif p['source']=='drilled_unknown':
        row['sockets']=None
        if legacy is not None:row['socket_state']='unknown'
    if row.get(category_key)=='candidate' and (p['conflict'] or impossible):
        row[category_key]='unknown' if p['conflict'] else 'outside';row['reason']='孔数证据冲突' if p['conflict'] else '孔数/任务孔超过该路线已知上限'
    enrich_form(row,raw,category_key)
    return row

def enrich_form(row,raw=None,category_key='category'):
    from d2rprice import template_parse
    labels=(raw or {}).get('dd373_labels',row.get('dd373_labels',())) or ()
    forms={('有形' if x=='有型' else x) for x in labels if x in {'有型','有形','无形'}}
    found=template_parse.detect_ethereal(row.get('title',''))
    title_form='有形' if found=='有型' else found
    if len(forms)>1 or (title_form and forms and title_form not in forms):
        if row.get(category_key)=='candidate':
            row[category_key]='unknown';row['reason']='形态标题与平台标签矛盾'
        row['form_evidence']='conflict'
    elif forms:
        row['form']=next(iter(forms));row['form_evidence']='title+label' if title_form else 'platform_label'
        if 'ethereal' in row:row['ethereal']=row['form']=='无形'
    elif title_form:
        row['form']=title_form;row['form_evidence']='title'
    return row

def check_weapon_category(row,raw,expected):
    from class_offhand_query import DD373_WEAPON_LABELS
    tags=set(raw.get('dd373_labels') or ()) & (DD373_WEAPON_LABELS-{'武器'})
    expected={expected} if isinstance(expected,str) else set(expected)
    if tags and not tags.issubset(expected) and row.get('category')=='candidate':
        row['category']='unknown';row['reason']='标题底材与平台武器类别标签矛盾'
    return row

def non_socketable(row):
    if row.get('socket_evidence')=='unknown':
        row['socket_evidence']='not_applicable'
        row['socket_assumed']=False
        row['assumed_sockets']=None
        row.pop('socket_display',None)
    return row

def group_count(row,settings,legacy_value):
    if getattr(settings,'socket_unrestricted',None) is None:return legacy_value
    return row.get('socket_current')

def passes_unknown(row,settings):
    return bool(getattr(settings,'socket_unrestricted',False)) and row.get('socket_evidence') in {'unknown','drilled_unknown'}
