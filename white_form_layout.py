"""Shared presentation and adapters for white-base filters."""
from PySide6.QtWidgets import QComboBox,QHBoxLayout,QLabel,QCheckBox,QLineEdit,QVBoxLayout
from PySide6.QtGui import QIntValidator
from PySide6.QtCore import Qt
import item_capabilities as caps
import white_base_attributes as attributes

SOCKETS={'body':(0,3,4),'character_body':(0,3,4),'monarch':(0,3,4),'paladin_shield':(0,3,4),'polearm':tuple(range(7)),'selected':tuple(range(7)),'wand':(0,2),'scepter':(0,4,5),'small_scepter':tuple(range(4)),'dagger':(0,3),'claw':(0,3)}
PAGES={'body':'body_armor','character_body':'character_body','monarch':'monarch_shield','paladin_shield':'paladin_shield','selected':'selected_weapon','warlock':'warlock_book','necro':'necro_head','barbarian':'barbarian_helmet','druid':'druid_helmet'}
EXTRA_FIELDS={'bow':('enhanced_durability',),'polearm':('enhanced_durability',),'selected':('enhanced_durability',),'wand':('enhanced_damage','attack_rating','enhanced_durability'),'scepter':('enhanced_damage','attack_rating','enhanced_durability'),'dagger':('enhanced_damage','attack_rating','enhanced_durability'),'claw':('enhanced_damage','attack_rating','enhanced_durability')}
ARMOR_EXTRAS={'helmet':('enhanced_durability',),'barbarian':('defense','enhanced_durability'),'druid':('defense','enhanced_durability'),'body':('enhanced_durability',),'monarch':('enhanced_durability',),'paladin_shield':('defense','enhanced_durability'),'warlock':('defense','enhanced_defense','enhanced_durability'),'necro':('defense','enhanced_defense','enhanced_durability')}
EXTRA_FIELDS.update(ARMOR_EXTRAS)
ATTRS={'defense':('防御值 DEF',2500,20),'enhanced_defense':('增强防御 ED',15,30),'enhanced_damage':('增强伤害 ED',15,20),'attack_rating':('增加命中率 AR',3,30),'enhanced_durability':('增强耐久 DUR',15,40)}
PREFIXES=('helmet','barbarian','druid','body','character_body','monarch','paladin_shield','warlock','necro','bow','polearm','selected','wand','scepter','small_scepter','dagger','claw')

def page_for(w,p):return getattr(w,PAGES.get(p,p)+'_page')
def form_for(w,p):return w.editor_scrolls[page_for(w,p)].widget().layout().itemAt(0).widget().layout()
def rows(layout):
    for n in range(layout.count()):
        it=layout.itemAt(n)
        if it.layout():yield from rows(it.layout())
        elif it.widget() and it.widget().layout():yield from rows(it.widget().layout())
    yield layout
def controls(layout):
    for n in range(layout.count()):
        x=layout.itemAt(n)
        if x.widget():yield x.widget()
        if x.layout():yield from controls(x.layout())
def append_combo(form,label,combo):
    row=QHBoxLayout();row.addWidget(QLabel(label));row.addWidget(combo,1);form.addLayout(row)
def install(w):
    w.white_socket_combos={};w.white_extra_inputs={};w.white_extra_labels={}
    for prefix,values_ in SOCKETS.items():
        raw_prefix='paladin' if prefix=='paladin_shield' else prefix
        boxes=getattr(w,raw_prefix+'_socket_checks',None)
        pairs=list(enumerate(boxes)) if boxes is not None else [(v,getattr(w,f'{raw_prefix}_socket_{v}_check')) for v in values_]
        first=pairs[0][1]
        row=next(r for r in rows(form_for(w,prefix)) if r.indexOf(first)>=0)
        combo=QComboBox();combo.setObjectName(prefix+'_white_socket_combo')
        row.insertWidget(row.indexOf(first),combo,1)
        w.white_socket_combos[prefix]=(combo,pairs)
        for value,box in pairs:
            row.removeWidget(box);box.hide()
            box.toggled.connect(lambda checked,p=prefix,v=value:legacy_checked(w,p,v,checked))
        refresh(w,prefix)
    # All weapon routes now expose real form controls; fixed armour forms are read-only.
    for prefix in ('bow','wand','body','character_body'):
        combo=QComboBox()
        for value in ('不限','有形','无形'):combo.addItem(value,value)
        if prefix in ('body','character_body'):
            wanted='无形' if prefix=='body' else '有形'
            combo.setCurrentIndex(combo.findData(wanted));combo.setEnabled(False)
            combo.setToolTip('此路线固定形态')
        setattr(w,prefix+'_form_combo',combo);append_combo(form_for(w,prefix),'形态',combo)
    w.helmet_socket_combo=QComboBox()
    append_combo(form_for(w,'helmet'),'孔数',w.helmet_socket_combo)
    w.helmet_base_combo.currentIndexChanged.connect(lambda *_:refresh_helmet_socket(w))
    refresh_helmet_socket(w)
    import barbarian_helm_query,druid_helm_query,class_offhand_query
    base_options={'barbarian':barbarian_helm_query.BASES,'druid':druid_helm_query.BASES,'warlock':class_offhand_query.FAMILIES['warlock_book']['bases'],'necro':class_offhand_query.FAMILIES['necro_head']['bases']}
    for prefix,bases in base_options.items():
        combo=QComboBox();combo.addItem('不限','')
        for base in bases:combo.addItem(base['name'],base['code'])
        setattr(w,prefix+'_base_combo',combo)
        append_combo(form_for(w,prefix),'底材',combo)
    for prefix,keys in EXTRA_FIELDS.items():
        form=form_for(w,prefix);pairs={};w.white_extra_inputs[prefix]=pairs
        for key in keys:
            text,maximum,_=ATTRS[key];row=QHBoxLayout();label=QLabel(text);row.addWidget(label)
            lo,hi=QLineEdit(),QLineEdit()
            for e in (lo,hi):e.setValidator(QIntValidator(0,maximum,e))
            w._set_defense_placeholders(lo,hi,0,maximum)
            lo.setProperty("range_value",True);hi.setProperty("range_value",True)
            lo.setFixedWidth(88);hi.setFixedWidth(88)
            separator=QLabel('–');separator.setObjectName("rangeSeparator");separator.setFixedWidth(16);separator.setAlignment(Qt.AlignmentFlag.AlignCenter)
            row.addWidget(lo);row.addWidget(separator);row.addWidget(hi);row.addStretch(1);form.addLayout(row);pairs[key]=(lo,hi)
            w.white_extra_labels[(prefix,key)]=label
    for prefix in PREFIXES:
        form=form_for(w,prefix)
        shape=getattr(w,prefix+'_form_combo',None)
        if shape is not None:
            oldrow=next((r for r in rows(form) if r.indexOf(shape)>=0),None)
            if oldrow is not None and any((isinstance(x,QComboBox) and x is not shape) or isinstance(x,QCheckBox) for x in controls(oldrow)):
                label=next((x for x in controls(oldrow) if isinstance(x,QLabel) and x.text()=='形态'),None)
                if label:oldrow.removeWidget(label)
                oldrow.removeWidget(shape);new=QHBoxLayout();new.addWidget(label or QLabel('形态'));new.addWidget(shape,1);form.addLayout(new)
        items=[form.takeAt(0) for _ in range(form.count())];known={}
        for priority,attrs in ((10,('base_combo',)),(15,('strength_combo',)),(20,('ed_min_edit',)),(30,('ar_min_edit',)),(40,('durability_min_edit','edur_min_edit')),(50,('defense_min_edit','res_min_edit','resistance_min_edit')),(60,('socket_combo',)),(70,('form_combo',)),(80,('skill_combo','route_combo','abyss_edit','bc_check','skill_1_edit','skill_editor','skill_label')),(90,('amazon_skill_check',))):
            for a in attrs:
                obj=getattr(w,prefix+'_'+a,None)
                if obj is not None:known[obj]=priority
        if prefix=='paladin_shield':
            known[w.paladin_ed_min_edit]=20;known[w.paladin_resistance_min_edit]=50
        if prefix=='bow':known[w.staff_panel]=80
        if prefix=='barbarian':known[w.barbarian_bo_check]=75
        if prefix in w.white_socket_combos:known[w.white_socket_combos[prefix][0]]=60
        for key,(lo,hi) in w.white_extra_inputs.get(prefix,{}).items():known[lo]=ATTRS[key][2]
        def key(item):
            if item.layout():
                found=[known[x] for x in controls(item.layout()) if x in known]
                if found:return min(found)
                labels=' '.join(x.text() for x in controls(item.layout()) if isinstance(x,QLabel))
                if '底材' in labels:return 10
                if '耐久' in labels:return 40
                if '防御' in labels or '全抗' in labels:return 50
                return 80
            if item.widget() in known:return known[item.widget()]
            if isinstance(item.widget(),QLabel):return 0
            return 80
        for item in sorted(items,key=key):
            if item.layout() and 10 <= key(item) <= 70:
                widgets=list(controls(item.layout()))
                if widgets and isinstance(widgets[0],QLabel):
                    widgets[0].setFixedWidth(max(112,widgets[0].sizeHint().width()))
            form.addItem(item)
        w._normalize_line_edits(page_for(w,prefix))
    refresh(w,'bow');refresh(w,'selected')
def legacy_checked(w,prefix,value,checked):
    combo,_=w.white_socket_combos[prefix]
    if checked:
        idx=combo.findData(value)
        if idx>=0:combo.setCurrentIndex(idx)
    elif combo.currentData()==value:combo.setCurrentIndex(0)
def refresh_helmet_socket(w):
    if not hasattr(w,'helmet_socket_combo'):return
    combo=w.helmet_socket_combo;old=combo.currentData()
    upper=caps.union_socket_cap(w._cap_codes('helmet'),'white') or 3
    combo.clear();combo.addItem('不限',None)
    for n in range(upper+1):combo.addItem('0孔/任务孔' if n==0 else f'{n}孔',n)
    combo.setCurrentIndex(max(0,combo.findData(old)))
def refresh(w,prefix):
    if prefix in getattr(w,'white_socket_combos',{}):
        combo,pairs=w.white_socket_combos[prefix]
        old=combo.currentData()
        codes=('uit',) if prefix=='monarch' else w._cap_codes(prefix)
        upper=caps.union_socket_cap(codes,'white')
        route=w.scepter_route_combo.currentData() if prefix=='scepter' else ''
        combo.blockSignals(True);combo.clear();combo.addItem('不限',None)
        for value,box in pairs:
            if (upper is not None and value>upper) or (prefix=='scepter' and value==5 and route=='祝福之锤'):continue
            label=box.text() if value==0 else f'{value}孔'
            if value==0 and upper is not None:
                import re
                m=re.search(r'任务(\d+)孔',label)
                if m and int(m.group(1))>upper:label=f'0孔（底材最多{upper}孔）'
            combo.addItem(label,value)
        idx=combo.findData(old);combo.setCurrentIndex(max(0,idx));combo.blockSignals(False)
        for _,box in pairs:box.hide()
    if prefix in ('bow','selected') and hasattr(w,'white_extra_inputs'):
        pair=w.white_extra_inputs.get(prefix,{}).get('enhanced_durability')
        allowed=w.staff_mode if prefix=='bow' else not attributes.no_durability(w.selected_base_combo.currentData() or '')
        if pair:
            label=w.white_extra_labels[(prefix,'enhanced_durability')]
            for e in (*pair,label):
                e.setEnabled(allowed);e.setToolTip('' if allowed else '该底材没有增强耐久属性')
            if not allowed:
                for e in pair:e.clear()
        if prefix=='bow' and hasattr(w,'bow_form_combo'):
            combo=w.bow_form_combo
            combo.model().item(combo.findData('无形')).setEnabled(w.staff_mode)
            if not w.staff_mode and combo.currentData()=='无形':combo.setCurrentIndex(0)
def values(w,prefix):
    combo,_=w.white_socket_combos[prefix]
    value=combo.currentData()
    return (value,) if value is not None else tuple(combo.itemData(i) for i in range(1,combo.count()))
def reset(w,prefix):
    if prefix in getattr(w,'white_socket_combos',{}):
        combo,pairs=w.white_socket_combos[prefix]
        for _,b in pairs:b.setChecked(False)
        combo.setCurrentIndex(0)
def extra_settings(w,prefix):
    return {key:w._parse_optional_defense(lo,hi,ATTRS[key][0]) if lo.isEnabled() else None
            for key,(lo,hi) in w.white_extra_inputs.get(prefix,{}).items()}
def reset_extras(w,prefix):
    for lo,hi in getattr(w,'white_extra_inputs',{}).get(prefix,{}).values():lo.clear();hi.clear()
def apply_extras(w,mode,ed,ar,edur,defense='',base_code=''):
    prefix={'bow_elite':'bow','polearm_elite':'polearm','selected_weapon':'selected','wand_skill':'wand','scepter_skill':'scepter','dagger_skill':'dagger','claw_skill':'claw','helmet_base':'helmet','barbarian_helmet':'barbarian','druid_helmet':'druid','mercenary_body_armor':'body','monarch_shield':'monarch','paladin_shield':'paladin_shield','warlock_book':'warlock','necro_head':'necro'}.get(mode,'')
    if prefix in ('barbarian','druid','warlock','necro') and base_code:w._select_combo_data(getattr(w,prefix+'_base_combo'),base_code)
    for key,(lo,hi) in w.white_extra_inputs.get(prefix,{}).items():
        value={'enhanced_damage':ed,'attack_rating':ar,'enhanced_durability':edur,'enhanced_defense':ed,'defense':defense}[key]
        if value and lo.isEnabled():lo.setText(value);hi.setText(value)
