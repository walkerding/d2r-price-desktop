"""Two-stage single-selection control, retaining existing query values."""
from PySide6.QtWidgets import QComboBox
from skill_ui_groups import grouped_choices

class GroupedSkillCombo(QComboBox):
    def __init__(self, group_combo, parent=None):
        super().__init__(parent)
        self.group_combo=group_combo
        self._choices={}
        self._unlimited=('不限','不限')
        self.group_combo.currentIndexChanged.connect(self._populate)

    def set_choices(self, choices, unlimited=('不限','不限')):
        self._choices=grouped_choices(choices)
        self._unlimited=unlimited
        self.group_combo.blockSignals(True)
        self.group_combo.clear()
        self.group_combo.addItem("不限（所有技能系）","")
        for group in self._choices:
            self.group_combo.addItem(group,group)
        self.group_combo.setCurrentIndex(0)
        self.group_combo.blockSignals(False)
        self.group_combo.setEnabled(bool(self._choices))
        self._populate()

    def _populate(self,*_):
        self.clear()
        self.addItem(*self._unlimited)
        group=self.group_combo.currentData() or ""
        for label,value in self._choices.get(group,()):
            self.addItem(label,value)
        self.setCurrentIndex(0)
        self.setEnabled(bool(group and self.count()>1))

    def select_data(self,value):
        if value == self._unlimited[1]:
            self.group_combo.setCurrentIndex(0);self.setCurrentIndex(0);return True
        for group,options in self._choices.items():
            if any(v==value for _,v in options):
                self.group_combo.setCurrentIndex(self.group_combo.findData(group))
                self.setCurrentIndex(self.findData(value))
                return True
        return False

    def select_name(self,name):
        for group,options in self._choices.items():
            for label,value in options:
                if isinstance(value,dict) and value.get('name')==name:
                    return self.select_data(value)
        return False

    def all_data(self):
        return tuple(value for options in self._choices.values() for _,value in options)
