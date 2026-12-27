"""Shared quality-specific presentation preserving existing filter widgets/signals."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox,QHBoxLayout,QLabel,QSizePolicy,QFrame
import white_form_layout as white

ARMOR=('helmet','barbarian','druid','body','character_body','monarch','paladin_shield','warlock','necro')
AFFIX=('blue_accessory','blue_armor','blue_helmet','blue_weapon','yellow_accessory','grand_charm','small_charm','blue_jewel','rare_jewel')
RUNE=('shield_runeword_page','helmet_runeword_page','body_runeword_page','weapon_runeword_page')
TEMPLATES={'white_armor':('base','defense','ed','durability','sockets','form','skill'), 'white_weapon':('base','ed','ar','durability','sockets','form','skill','class_skill'), 'magic_rare_crafted':('identity_state','numeric','category','skill_group','affix','conditions'), 'unique_set':('fixed','variable','exclusive_groups','state'), 'runeword':('base_type_identity','form','base_numeric','base_skill','variable','fixed')}

def _armor_order(w,p):
    form=white.form_for(w,p);roles={}
    for number,names in ((10,('base_combo',)),(72,('strength_combo',)),(20,('defense_min_edit',)),(30,('ed_min_edit',)),(40,('durability_min_edit','edur_min_edit')),(73,('res_min_edit','resistance_min_edit')),(60,('socket_combo',)),(70,('form_combo',)),(75,('bo_check',)),(80,('skill_combo','skill_editor','skill_label','bc_check'))):
        for name in names:
            q=getattr(w,f'{p}_{name}',None)
            if q is not None: roles[q]=number
    if p=='paladin_shield':
        roles[w.paladin_ed_min_edit]=30;roles[w.paladin_resistance_min_edit]=73
    if p in w.white_socket_combos:roles[w.white_socket_combos[p][0]]=60
    for k,pair in w.white_extra_inputs.get(p,{}).items():
        roles[pair[0]]={'defense':20,'enhanced_defense':30,'enhanced_durability':40}.get(k,80)
    def key(item):
        if item.layout():
            widgets=list(white.controls(item.layout()));known=[roles[q] for q in widgets if q in roles]
            if known:return min(known)
            labels=' '.join(q.text() for q in widgets if isinstance(q,QLabel))
            if '底材 ED' in labels or '增强防御' in labels:return 30
            if '防御' in labels:return 20
            if '耐久' in labels:return 40
            if '全抗' in labels:return 73
            return 80
        q=item.widget()
        if q in roles:return roles[q]
        if isinstance(q,QLabel):return 0
        return 80
    items=[form.takeAt(0) for _ in range(form.count())]
    for item in sorted(items,key=key):
        if item.layout() and 10<=key(item)<=70:
            ws=list(white.controls(item.layout()))
            if ws and isinstance(ws[0],QLabel):
                label=ws[0];role=key(item)
                if role in (20,30,40):label.setText({20:'防御值 DEF',30:'增强防御 ED',40:'增强耐久 DUR'}[role])
                label.setFixedWidth(max(112,label.sizeHint().width()))
        form.addItem(item)

def _combo(q,width):
    if q.property('quality_width_applied'):return
    q.setProperty('quality_width_applied',True)
    q.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    q.setMinimumContentsLength(6)
    q.setMinimumWidth(80);q.setMaximumWidth(width)
    q.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
    def popup_width(*_):
        fm=q.fontMetrics()
        wanted=max((fm.horizontalAdvance(q.itemText(i)) for i in range(q.count())),default=0)+48
        q.view().setMinimumWidth(min(720,max(width,wanted)))
    popup_width();q.currentIndexChanged.connect(popup_width)
    q.model().rowsInserted.connect(popup_width)
    if not q.toolTip():
        q.setToolTip(q.currentText());q.currentTextChanged.connect(q.setToolTip)

def _section(text,layout,index):
    label=QLabel(text);label.setObjectName('panelSubTitle');layout.insertWidget(index,label)

def install(w):
    for p in ARMOR:_armor_order(w,p)
    whitepages={white.page_for(w,p) for p in white.PREFIXES}
    names={id(q):n for n,q in vars(w).items() if isinstance(q,QComboBox)}
    for p in w.editor_scrolls:
        if p in whitepages: template='white_armor' if any(p is white.page_for(w,k) for k in ARMOR) else 'white_weapon'
        elif p in [getattr(w,n+'_page',None) for n in AFFIX]:template='magic_rare_crafted'
        elif p in [getattr(w,n,None) for n in RUNE]:template='runeword'
        elif p in (w.detail_page,w.set_item_page):template='unique_set'
        else:continue
        p.setProperty('quality_template',template)
        for q in p.findChildren(QComboBox):
            n=names.get(id(q),q.objectName())
            width=220 if p in whitepages else 112 if ('socket' in n or 'form_combo' in n) else 220 if 'base_combo' in n else 240
            _combo(q,width)
            if p in whitepages:q.setFixedWidth(220)
        # Compact selectors remain left-aligned, including nested skill selectors.
        for row in p.findChildren(QHBoxLayout):
            if row is w.yellow_accessory_base_area.layout():continue
            if any(isinstance(row.itemAt(i).widget(),QComboBox) for i in range(row.count())) and not any(row.itemAt(i).spacerItem() for i in range(row.count())):
                row.addStretch(1)
        for editor in p.findChildren(QFrame):
            if editor.objectName() in ('fixedBlock','variableBlock','mutexBlock','stateBlock'):editor.setProperty('neutral_section',True)
    # The white forms are reparented layout items, not necessarily QObject
    # children of the scroll page. Normalize the actual layouts, not geometry
    # after the fact. A single trailing stretch absorbs remaining width.
    for prefix in white.PREFIXES:
        for row in white.rows(white.form_for(w,prefix)):
            if not isinstance(row,QHBoxLayout):continue
            visible=[row.itemAt(i).widget() for i in range(row.count()) if row.itemAt(i).widget() is not None and not row.itemAt(i).widget().isHidden()]
            if not any(isinstance(q,QComboBox) for q in visible):continue
            labels=[q for q in visible if isinstance(q,QLabel)]
            if labels:labels[0].setFixedWidth(max(112,labels[0].sizeHint().width()))
            for i in range(row.count()-1,-1,-1):
                if row.itemAt(i).spacerItem() is not None:row.takeAt(i)
            for i in range(row.count()):row.setStretch(i,0)
            row.setAlignment(Qt.AlignmentFlag.AlignLeft)
            row.addStretch(1)
    for prefix in AFFIX:
        category=getattr(w,prefix+'_category_combo',None)
        if category is None:continue
        form=category.parentWidget().layout()
        if form is None:continue
        idx=next((i for i in range(form.count()) if form.itemAt(i).layout() and form.itemAt(i).layout().indexOf(category)>=0),None)
        if idx is not None:_section('词条筛选',form,idx)
    w.setStyleSheet(w.styleSheet()+'''
QFrame#fixedBlock,QFrame#variableBlock,QFrame#mutexBlock,QFrame#stateBlock,QFrame#setBonusBlock,QFrame#runewordBaseBlock,QFrame#runewordGroup,QFrame#runewordVariableBlock,QFrame#runewordFixedBlock {background:#faf9f6;border:1px solid #ddd8cf;border-radius:7px;}
''')
