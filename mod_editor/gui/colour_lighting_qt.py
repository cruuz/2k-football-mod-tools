"""Project colour controls. Pure preview and settings; the core owner does all writes."""
from copy import deepcopy

from PyQt5.QtCore import QSize, Qt, QSignalBlocker, pyqtSignal
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
                             QPushButton, QCheckBox, QComboBox, QSlider, QDoubleSpinBox,
                             QTabWidget, QStackedWidget, QScrollArea, QFrame)
from mod_editor.core import nfl2k5_modern_color as colour
from mod_editor.gui import option_texts
from mod_editor.gui.ux_text import WrappingCheckBox


class _SwatchLabel(QLabel):
    """A colour read-out that asks for a steady width but may narrow when the page is squeezed.

    b779 rv1: the read-outs set a fixed minimum equal to the text "255, 255, 255" (237 px under
    Windows Python), so two of them plus a slider and a spin box held the whole Build tab wide.
    """

    NARROWEST = 96

    def __init__(self, preferred_width: int, parent=None):
        super().__init__(parent)
        self._preferred_width = preferred_width
        self.setProperty("ownMinimum", True)        # ux_text.fit_narrow_windows leaves it as it is

    def sizeHint(self):
        hint = super().sizeHint()
        return QSize(max(hint.width(), self._preferred_width), hint.height())

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        return QSize(min(self._preferred_width, self.NARROWEST), hint.height())


class ColourLightingControls(QWidget):
    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._settings = colour.default_settings()
        self.rows, self.groups, self.links = {}, {}, {}
        root = QVBoxLayout(self)
        # The enclosing Build section already provides the outer margin for these controls.
        root.setContentsMargins(0, 0, 0, 0)
        title = QLabel("Colors & lighting")
        root.addWidget(title)
        buttons = QHBoxLayout()
        self.broadcast_button = QPushButton("Broadcast (default)")
        self.retail_button = QPushButton("Original")
        buttons.addWidget(self.broadcast_button)
        buttons.addWidget(self.retail_button)
        buttons.addStretch()
        root.addLayout(buttons)
        self.broadcast_button.clicked.connect(lambda: self.reset(False))
        self.retail_button.clicked.connect(lambda: self.reset(True))
        self.state_label = QLabel()
        self.state_label.setWordWrap(True)
        root.addWidget(self.state_label)
        # b779-ui3: the two labelled combos shared one line, so "Stadium class" plus the longest class
        # name set a wide row that the Build tab copied into its minimum width. They now stack.
        selectors = QGridLayout()
        selectors.setHorizontalSpacing(8)
        selectors.setVerticalSpacing(4)
        self.class_combo, self.rig_combo = QComboBox(), QComboBox()
        self.class_combo.setAccessibleName("Preview stadium class")
        self.rig_combo.setAccessibleName("Preview light condition")
        for key, ref in colour.PREVIEW_CLASSES.items():
            self.class_combo.addItem(ref["label"].replace("olour", "olor"), key)
        for key, label in colour.RIG_LABELS.items():
            self.rig_combo.addItem(label, key)
        selectors.addWidget(QLabel("Stadium class"), 0, 0)
        selectors.addWidget(self.class_combo, 0, 1)
        selectors.addWidget(QLabel("Condition"), 1, 0)
        selectors.addWidget(self.rig_combo, 1, 1)
        selectors.setColumnStretch(1, 1)
        root.addLayout(selectors)
        self.model_note = QLabel(option_texts.COLOR_PREVIEW_NOTE)
        self.model_note.setWordWrap(True)
        root.addWidget(self.model_note)
        strength = self._group("master")
        strength.setToolTip("How strong the change is: 0 is the original game, 1 looks like a TV broadcast. The default is 0.5.")
        root.addWidget(strength)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)
        for group in ("turf", "endzones", "outside"):
            self._add_tab(self._group(group), colour.GROUPS[group])
        detail = QWidget()
        details = QVBoxLayout(detail)
        for group in ("divots", "normal", "tints"):
            details.addWidget(self._group(group))
        self._add_tab(detail, "Detail & tints")
        lights = QWidget()
        light_layout = QVBoxLayout(lights)
        light_note = QLabel("For the kind of day chosen above. Night and dome share one setting.\n"
                            "The lights stay where they are. The day and afternoon colors also set how dark shadows are.")
        light_note.setWordWrap(True)        # one long line would set the width of the whole Build tab
        light_layout.addWidget(light_note)
        self.light_stack = QStackedWidget()
        for name in colour.RIG_LABELS:
            self.light_stack.addWidget(self._group("rig_" + name))
        light_layout.addWidget(self.light_stack)
        self._add_tab(lights, "Light rigs")
        self.class_combo.currentIndexChanged.connect(self._selection)
        self.rig_combo.currentIndexChanged.connect(self._selection)
        self.set_settings(self._settings)
        self.set_active(False)
        # N34: Build & Share gives this widget its floor, not its size hint, and the five widgets on each
        # lever row were crushed to a sliver with no height of their own. Ask for the height the tabs'
        # own hints need; a page taller than the floor now scrolls inside its tab instead of clipping.
        self.setMinimumHeight(self.sizeHint().height())

    def _add_tab(self, page, label):
        scroll = QScrollArea()
        scroll.setObjectName("colourTabScroll")
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setWidget(page)
        self.tabs.addTab(scroll, label)

    def _group(self, group):
        page = QWidget()
        layout = QGridLayout(page)
        layout.setAlignment(Qt.AlignTop)
        toggle = WrappingCheckBox("Adjust " + colour.GROUPS[group].lower())
        toggle.setObjectName("colour_group_" + group)
        self.groups[group] = toggle
        layout.addWidget(toggle, 0, 0, 1, 4)
        toggle.toggled.connect(lambda on, g=group: self._group_changed(g, on))
        if group in ("endzones", "outside"):
            link = WrappingCheckBox("Link surfaces: follow field" if group == "outside" else "Follow turf color")
            if group == "outside":
                link.setToolTip("Linked outside grass follows the field target for each condition. Unlink to use your saved outside color.")
            self.links[group] = link
            layout.addWidget(link, 1, 0, 1, 4)
            link.toggled.connect(lambda on, g=group: self._link_changed(g, on))
        # b779-ui3: each lever was one five-column row (label, slider, spin, prediction, target), so the
        # row alone needed about 650 px and the Build panel copied it. The label now sits above its own
        # controls: same widgets, same fonts, two lines instead of one, and the panel can be narrow.
        for column, text in ((2, "PREDICTED outside" if group == "outside" else "PREDICTED turf"),
                             (3, "Field target" if group == "outside" else "Broadcast target")):
            heading = QLabel(text)
            heading.setWordWrap(True)       # a wide font must not hold the column, and with it the Build tab, wide
            layout.addWidget(heading, 2, column)
        swatch_width = max(108, page.fontMetrics().horizontalAdvance("255, 255, 255") + 16)
        n = 3
        for key, spec in colour.control_specs().items():
            if spec["group"] != group:
                continue
            use = WrappingCheckBox(spec["label"].replace("retail", "original").replace("olour", "olor"))
            use.setObjectName("colour_use_" + key)
            use.setToolTip("On uses the saved value. Off uses the original game's value; your saved value is kept.")
            slider, spin = QSlider(Qt.Horizontal), QDoubleSpinBox()
            steps = round((spec["maximum"] - spec["minimum"]) / spec["step"])
            slider.setRange(0, steps)
            slider.setMinimumWidth(80)
            spin.setDecimals(3)
            spin.setRange(spec["minimum"], spec["maximum"])
            spin.setSingleStep(spec["step"])
            spin.setKeyboardTracking(False)
            for w in (slider, spin):
                w.setAccessibleName(colour.GROUPS[group] + ": " + spec["label"].replace("retail", "original").replace("olour", "olor"))
            prediction, target = _SwatchLabel(swatch_width), _SwatchLabel(swatch_width)
            for label in (prediction, target):
                label.setAlignment(Qt.AlignCenter)
            self.rows[key] = dict(use=use, slider=slider, spin=spin, prediction=prediction, target=target)
            layout.addWidget(use, n, 0, 1, 4)
            layout.addWidget(slider, n + 1, 0)
            layout.addWidget(spin, n + 1, 1)
            layout.addWidget(prediction, n + 1, 2)
            layout.addWidget(target, n + 1, 3)
            use.toggled.connect(lambda on, k=key: self._use_changed(k, on))
            slider.valueChanged.connect(lambda v, k=key: self._number_changed(k, v, True))
            spin.valueChanged.connect(lambda v, k=key: self._number_changed(k, v, False))
            n += 2
        if group == "turf":
            note = QLabel("Map contrast scales existing green value differences, including stripes already in the grass picture.\n"
                          "It cannot add stripes. Material-only turf has no map contrast control.")
            note.setWordWrap(True)
            layout.addWidget(note, n, 0, 1, 4)
        layout.setColumnStretch(0, 1)
        return page

    def settings(self):
        return deepcopy(self._settings)

    def set_settings(self, settings):
        self._settings = colour.normalize_settings(settings)
        blockers = [QSignalBlocker(w) for w in self.findChildren(QWidget)]
        for group, widget in self.groups.items():
            widget.setChecked(self._settings["enabled"][group])
        for group, widget in self.links.items():
            widget.setChecked(self._settings["linked"][group])
        for key, row in self.rows.items():
            spec = colour.control_specs()[key]
            value = self._settings["values"][key]
            row["use"].setChecked(key not in self._settings["disabled"])
            row["spin"].setValue(value)
            row["slider"].setValue(round((value - spec["minimum"]) / spec["step"]))
        self.class_combo.setCurrentIndex(self.class_combo.findData(self._settings["preview_class"]))
        self.rig_combo.setCurrentIndex(self.rig_combo.findData(self._settings["preview_rig"]))
        del blockers
        self._refresh()

    def reset(self, retail=False):
        self.set_settings(colour.default_settings(retail=retail))
        self.changed.emit()

    def set_active(self, enabled):
        self.state_label.setText(("Included in this build. " if enabled else "Option is Off. These are previews of stored settings; enable the option above to build them. ") +
                                "Changes stay with this project. To change or reset colors a disc already has, start from the original disc.")

    def _number_changed(self, key, value, from_slider):
        spec = colour.control_specs()[key]
        if from_slider:
            value = round(spec["minimum"] + value * spec["step"], 6)
        self._settings["values"][key] = float(value)
        row = self.rows[key]
        other = row["spin"] if from_slider else row["slider"]
        blocker = QSignalBlocker(other)
        other.setValue(value if from_slider else round((value - spec["minimum"]) / spec["step"]))
        del blocker
        self._refresh()
        self.changed.emit()

    def _group_changed(self, group, enabled):
        self._settings["enabled"][group] = enabled
        self._refresh()
        self.changed.emit()

    def _link_changed(self, group, linked):
        self._settings["linked"][group] = linked
        self._refresh()
        self.changed.emit()

    def _use_changed(self, key, enabled):
        disabled = set(self._settings["disabled"])
        disabled.discard(key) if enabled else disabled.add(key)
        self._settings["disabled"] = sorted(disabled)
        self._refresh()
        self.changed.emit()

    def _selection(self):
        self._settings["preview_class"] = self.class_combo.currentData()
        self._settings["preview_rig"] = self.rig_combo.currentData()
        self._refresh()
        self.changed.emit()

    @staticmethod
    def _swatch(widget, rgb):
        text = "#%02x%02x%02x" % rgb
        ink = "white" if sum(rgb) < 390 else "black"
        widget.setStyleSheet(f"QLabel {{ background: {text}; color: {ink}; padding: 4px; border: 1px solid #777; }}")
        widget.setText(", ".join(map(str, rgb)))

    def _refresh(self):
        estimate = colour.preview(self._settings)
        outside = colour.preview(self._settings, surface="outside")
        if hasattr(self, "light_stack"):
            self.light_stack.setCurrentIndex(list(colour.RIG_LABELS).index(self._settings["preview_rig"]))
        for key, row in self.rows.items():
            group = colour.control_specs()[key]["group"]
            linked = group in self.links and self._settings["linked"][group] and key.split(".")[1] not in ("match", "falloff")
            available = self._settings["enabled"][group] and not linked
            if key == "outside.match":
                available = available and self._settings["linked"]["outside"]
            if key == "turf.map_contrast":
                available = available and estimate["map"]
            row["use"].setEnabled(available)
            for w in (row["slider"], row["spin"]):
                w.setEnabled(available and key not in self._settings["disabled"])
            swatch = outside if group == "outside" else estimate
            self._swatch(row["prediction"], swatch["predicted"])
            self._swatch(row["target"], swatch["target"])
            row["prediction"].setToolTip(option_texts.COLOR_PREVIEW_NOTE)
