"""Responsive shell for editor pages; their widgets, values and signals stay intact."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)


class EditorScroll(QScrollArea):
    def __init__(self, parent=None):
        super().__init__(parent)
        QApplication.instance().focusChanged.connect(self._focus_changed)

    def _focus_changed(self, _previous, current):
        body = self.widget()
        if current is not None and body is not None and self.isVisible() and body.isAncestorOf(current):
            self.ensureWidgetVisible(current)


def install_editor_scroll(page, query_buttons):
    """Keep page identity in the stack; detach only the existing bottom action row."""
    old = page.layout()
    if not isinstance(old, QVBoxLayout) or not old.count():
        raise ValueError("Editor must have a vertical layout")
    last = old.itemAt(old.count()-1).layout()
    if not isinstance(last, QHBoxLayout) or not any(
        last.itemAt(i).widget() in query_buttons for i in range(last.count())
    ):
        raise ValueError("Editor has no final query action row")

    # Qt transfers the old layout and its widgets to this body. The same
    # actions are reused, not cloned, and no connections/state are changed.
    item = old.takeAt(old.count()-1)
    actions = item.layout()
    actions.setParent(None)
    body = QWidget()
    body.setObjectName("editorBody")
    body.setLayout(old)
    old.setContentsMargins(0, 0, 8, 0)
    scroll = EditorScroll(page)
    scroll.setObjectName("editorScroll")
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    scroll.setWidget(body)
    outer = QVBoxLayout(page)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(8)
    outer.addWidget(scroll, 1)

    bar = QFrame(page)
    bar.setObjectName("editorActions")
    bar.setLayout(actions)
    actions.setContentsMargins(10, 6, 10, 6)
    actions.setSpacing(8)
    for i in range(actions.count()):
        widget = actions.itemAt(i).widget()
        if isinstance(widget, QLabel):
            widget.setWordWrap(True)
            widget.setMinimumWidth(0)
            widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    outer.addWidget(bar)
    return scroll


def normalize_combos(page):
    """Long vocabulary appears in popup/tooltip, not as permanent form width."""
    for combo in page.findChildren(QComboBox):
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(10)
        combo.setToolTip(combo.toolTip() or combo.currentText())
        # Preserve pre-existing explanatory tooltips. Expose current text for
        # those that originally had no separate help.
        if not combo.property("layout_current_text_tip") and combo.toolTip() == combo.currentText():
            combo.setProperty("layout_current_text_tip", True)
            combo.currentTextChanged.connect(combo.setToolTip)
