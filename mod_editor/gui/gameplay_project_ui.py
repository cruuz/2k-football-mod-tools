"""One set of Gameplay/Build choices, saved with the project.

Protected panel call sites are supplied in the Discord bugs WIRING section.
No writer runs here. Synchronization only changes the effective BuildPlan.
"""
from contextlib import contextmanager
from copy import deepcopy

from PyQt5 import sip
from PyQt5.QtCore import QObject
from PyQt5.QtWidgets import QCheckBox, QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit
from mod_editor.core import nfl2k5_accelerated_clock as accelerated_clock
from mod_editor.core import nfl2k5_build_settings as saved


@contextmanager
def quiet(panel):
    children = [(child, child.blockSignals(True)) for child in panel.findChildren(QObject)]
    try:
        yield
    finally:
        # Restoring project controls can replace their Qt-owned children.
        for child, was_blocked in children:
            if not sip.isdeleted(child):
                child.blockSignals(was_blocked)


def capture(panel):
    state = saved.from_plan(panel.plan())
    state.update(panel.music_build_settings())
    artwork = panel.softdrink_project_field.text().strip()
    if artwork or panel.softdrink_project_check.isChecked():
        state.update(softdrink_project=artwork, include_softdrink_project=panel.softdrink_project_check.isChecked())
    state.update(deepcopy(panel._senior_bowl_options))
    # A prepared file can exist before its option is enabled.
    state["my_career_setup"] = panel.my_career_setup_field.text().strip() or None
    return saved.build_settings(state)


def _combo(widget, value):
    index = widget.findData(value)
    if index < 0:
        index = widget.findText(str(value))
    if index < 0:
        widget.addItem(str(value), value)
        index = widget.count() - 1
    widget.setCurrentIndex(index)


def wanted(choices, key):
    """Whether saved choices turn this Build page box on."""
    # b81 integration: a recipe leaves modern_numbers out when it is None (it follows season_2026), so it reads
    # None here; like the preset (build_panel_qt.wanted) only an explicit choice ticks it, and "retail" clears it
    value = choices.get(key) if key == "modern_numbers" else choices[key]
    return (value == "matte" if key == "helmet_finish"
            else value == "jukebox_menus" if key == "music_policy"
            else value in (True, "modern") if key == "modern_numbers"
            else value != "retail" if key == "cpu_money_downs" else bool(value))


def restore(panel, state):
    choices = {**saved.from_plan(saved.to_plan({}, "", "")), **saved.build_settings(state)}
    choices["music_shuffle"] = False      # b81: not offered, the game's menus stay silent with it (ux_text.SHUFFLE_HELP)
    if choices.get("music_shuffle_selection"):
        choices["music_shuffle_selection"] = {**choices["music_shuffle_selection"], "music_shuffle": False}
    with quiet(panel):
        if hasattr(panel, "set_console_memory"):
            # b780-m64b: the target first, so the boxes below land under its rules; an older project reads 128 MB
            panel.set_console_memory(choices.get("console_memory", 128), keep_ticks=False, refresh=False)
        # b81 W4. With NO disc open every box simply holds the project's choice until a disc decides (a gated box is disabled
        # only because it waits for one). With a disc open a saved project never changes a disabled box: it is disabled
        # because the disc cannot take the change (not recognized, a bare executable, an unavailable option) or already
        # carries it, and either way its ticked value comes from the disc state (apply_state, then _refresh). A box the
        # 64 MB target holds is a box this disc could take (locks[key][0] is its enabled state before the lock), so it
        # takes the choice and the lock gives it back at 128 MB. Boxes a parent switch enables are done in a second pass,
        # once the first has set the switches. The choices a disabled box could not take are kept as the panel's wishes:
        # when the league project is carried to the next disc they are made where that disc allows them.
        no_disc = getattr(panel, "_state", None) is None
        locks = getattr(panel, "_memory_locks", {})
        done = set()
        for _pass in range(2):
            for key, box in panel._boxes().items():
                if key in done:
                    continue
                if not (no_disc or box.isEnabled() or (key in locks and locks[key][0])):
                    continue
                box.setChecked(wanted(choices, key))
                done.add(key)
            if _pass == 0 and not no_disc:
                panel._refresh()
        panel._project_wishes = {key: choices[key] for key in panel._boxes() if key not in done and wanted(choices, key)}
        panel.colour_lighting.set_settings(choices["modern_color_settings"])
        panel.colour_lighting.set_active(choices["modern_color"])
        panel.ceiling_spin.setValue(round(choices["max_deep_yards"]))
        panel.arc_spin.setValue(round(choices["arc"] * 100))
        if hasattr(panel, "speed_threshold_spin"):  # b780-cv5: the Build page's Speed separation strength
            panel.speed_threshold_spin.setValue(choices["speed_threshold"])
        if hasattr(panel, "qb_injury_mode"):
            mode = choices.get("sim_qb_injuries")
            panel.qb_injury_mode.setCurrentIndex(0 if mode is None else panel.qb_injury_mode.findData(mode))
            panel.qb_injury_rate.setValue(choices.get("sim_qb_injury_rate", saved.defaults()["sim_qb_injury_rate"]))
        if hasattr(panel, "cpu_trades_mode"):  # b81 trades-all (R6): unnamed (it follows) or Retail / Realistic
            level = choices.get("cpu_trades")
            panel.cpu_trades_mode.setCurrentIndex(0 if level is None else panel.cpu_trades_mode.findData(level))
        panel._momentum_last_positive = choices["momentum"] or 50
        panel._collision_last_positive = choices["momentum_collision_level"] or 50
        for field, value in (("scorebug_watermark_combo", choices["scorebug_watermark"]),
                             ("momentum_level", choices["momentum"]),
                             ("momentum_collision_level", choices["momentum_collision_level"]),
                             ("cpu_money_downs_level", choices["cpu_money_downs"] or "retail"),
                             ("accelerated_clock_minimum", accelerated_clock.offered_minimum(choices["accelerated_clock_minimum_seconds"])),
                             ("decided_clock_margin", choices["decided_clock_margin"]),
                             ("decided_clock_seconds", choices["decided_clock_seconds"]),
                             ("cpu_scrambles_level", choices["cpu_scrambles"]),
                             ("abilities_week", choices["abilities_off_week"]),
                             ("uniform_choice_mode", choices["uniform_choice"] or "choice"),
                             ("helmet_finish_combo", choices["helmet_finish"] or "glossy"),
                             ("hires_scale_combo", choices["hires_scale"]),
                             ("hires_target_combo", choices["hires_target"])):
            _combo(getattr(panel, field), value)
        panel.screen_timing_combo.setCurrentText(choices["screen_timing"] or "D")
        for key, box in getattr(panel, "abilities_lock_checks", {}).items():
            box.setChecked(bool(choices.get(key, True)))
        panel._apply_abilities_star_boxes(choices)
        panel._apply_abilities_access(choices["abilities_star_access"])
        panel._team_number_scale = deepcopy(choices["team_number_scale"])
        _combo(panel.stock_age_combo, choices["stock_age_policy"])
        panel.honors_history_field.setText("" if choices["honors_history"] == "builtin" else choices["honors_history"])
        artwork = choices.get("softdrink_project", "")
        panel.softdrink_project_field.setText(artwork)
        panel.softdrink_project_check.setChecked(choices.get("include_softdrink_project", bool(artwork)))
        for widget in (panel.softdrink_project_field, panel.softdrink_project_check, panel.softdrink_art_button):
            widget.setVisible(bool(artwork) or panel.softdrink_project_check.isChecked())
        for key in ("team_history", "career_stats", "prospect_names", "roster_edits", "espn25_plan", "weather_plan", "music_project",
                    "music_library", "hires_folder", "scorebug_folder", "my_career_setup", "name", "author"):
            getattr(panel, key + "_field").setText(choices[key] or "")
        panel.notes_field.setPlainText(choices["notes"])
        panel.set_star_players(choices["player_tags"])
        panel.set_playbook_packs(choices["playbook_packs"])
        panel.set_commentary(saved.to_plan(choices, "", "").commentary)
        panel._music_shuffle_selection = deepcopy(choices["music_shuffle_selection"])
        panel._guardian_players = deepcopy(choices["guardian_players"])
        panel.guardian_everyone_practice_check.setChecked(choices["guardian_everyone_practice"])
        panel.set_senior_bowl_options({key: choices[key] for key in ("senior_bowl", "senior_bowl_settings", "senior_bowl_seed")})
        for family, box in panel._hires_family_checks.items():
            box.setChecked(family in choices["hires_families"])
        panel._refresh()


class GameplayBuildLink:
    """Last user edit wins in either view; repeated checks never enqueue work."""
    def __init__(self, build, gameplay, changed, suspended=lambda: False):
        self.build, self.gameplay, self.changed = build, gameplay, changed
        self.suspended = suspended
        self.busy = False
        self._dropped: list[str] = []      # keys whose copy was dropped while another copy was in flight (see _copy)
        self._copying = None               # (source, destination, value) of the copy in flight
        self.shared = set(build._boxes()) & set(gameplay.checks)
        self._key_of = {}
        for key in self.shared:
            self._key_of[id(build._boxes()[key])] = key
            self._key_of[id(gameplay.checks[key])] = key
        for key in self.shared:
            build._boxes()[key].toggled.connect(lambda _on, k=key: self.copy_from_build(k))
            gameplay.checks[key].toggled.connect(lambda _on, k=key: self.copy_from_gameplay(k))
        if hasattr(build, "watch_own_clicks"):
            build.watch_own_clicks([gameplay.checks[key] for key in self.shared], gameplay.momentum_level)
        for name in ("momentum_level", "momentum_collision_level", "cpu_money_downs_level", "accelerated_clock_minimum", "decided_clock_margin", "decided_clock_seconds", "cpu_scrambles_level", "screen_timing_combo", "helmet_finish_combo"):
            for origin in (build, gameplay):
                getattr(origin, name).currentIndexChanged.connect(
                    lambda _index, p=origin: self.copy_levels(p))
        for origin in (build, gameplay):
            origin.guardian_everyone_practice_check.toggled.connect(lambda _on, p=origin: self.copy_levels(p))
            origin.my_career_setup_field.textChanged.connect(lambda _text, p=origin: self.copy_levels(p))
        # b780 studio1: Build's 64 MB target greys out the options a 64 MB build cannot carry; Game Fixes shows the same lock
        # (and a click that still reaches a locked box is not copied, so nothing is recorded to come back at 128 MB)
        if hasattr(gameplay, "memory_lock_for") and hasattr(build, "_memory_locks"):
            gameplay.memory_lock_for = self.memory_lock
        if hasattr(build, "memory_locks_changed") and hasattr(gameplay, "_apply_memory_locks"):
            build.memory_locks_changed.connect(gameplay._apply_memory_locks)
        self.refresh_from_build()

    def memory_lock(self, key):
        """(tooltip, badge) while Build's 64 MB target holds this box locked, else None."""
        if key in self.shared and key in getattr(self.build, "_memory_locks", {}):
            badge = self.build._badges.get(key)
            return (self.build._boxes()[key].toolTip(), badge.text() if badge is not None else "")
        return None

    def refresh_from_build(self):
        with quiet(self.gameplay):
            for key in self.shared:
                self.gameplay.checks[key].setChecked(self.build._boxes()[key].isChecked())
            self._levels(self.build, self.gameplay)
            self.gameplay._refresh()

    def _levels(self, origin, destination):
        for name in ("momentum_level", "momentum_collision_level", "cpu_money_downs_level", "accelerated_clock_minimum", "decided_clock_margin", "decided_clock_seconds", "cpu_scrambles_level", "screen_timing_combo", "helmet_finish_combo"):
            source = getattr(origin, name)
            _combo(getattr(destination, name), source.currentData() if name != "screen_timing_combo" else source.currentText())
        destination._momentum_last_positive = origin._momentum_last_positive
        destination._collision_last_positive = origin._collision_last_positive
        destination.guardian_everyone_practice_check.setChecked(origin.guardian_everyone_practice_check.isChecked())
        destination.my_career_setup_field.setText(origin.my_career_setup_field.text())

    def copy_levels(self, origin):
        if self.busy or self.suspended():
            return
        self.busy = True
        try:
            destination = self.gameplay if origin is self.build else self.build
            with quiet(destination):
                self._levels(origin, destination)
                destination._refresh()
        finally:
            self.busy = False
        self.changed()

    def copy_from_build(self, key):
        self._copy(self.build._boxes()[key], self.gameplay.checks[key])

    def copy_from_gameplay(self, key):
        self._copy(self.gameplay.checks[key], self.build._boxes()[key])

    def _copy(self, source, destination):
        locked = self._key_of.get(id(destination))
        if locked is not None and destination is self.build._boxes()[locked] and self.memory_lock(locked) is not None:
            # a box Build's 64 MB target holds off takes no copy: it was recorded as a tick to bring back at 128 MB
            if not self.busy and not self.suspended():
                self.settle([locked])
            return
        if self.busy or self.suspended():
            if self.busy and self._copying is not None and not (
                    (source, destination) == (self._copying[1], self._copying[0]) and source.isChecked() == self._copying[2]):
                # Not the echo of the copy in flight (every effective copy toggles its destination, which asks for the copy
                # back with the value just copied): a rule on the destination page ticked or cleared another box, or put
                # this one back, while the copy ran.
                key = self._key_of.get(id(source))
                if key is not None and key not in self._dropped:
                    self._dropped.append(key)
            return
        self.busy = True
        self._copying = (source, destination, source.isChecked())
        self._dropped = []
        try:
            destination.setChecked(source.isChecked())
        finally:
            self.busy = False
            self._copying = None
        # While `busy` was set, the destination page's own rules (a child that needs its parents, a rival that must go
        # off) could tick or clear other boxes, and those toggles were dropped. Ticking ESPN scorebug effects on Game
        # Fixes left Build with the scorebug and extra patch space ticked while Game Fixes showed both unticked. The
        # Build page owns the plan, so mirror just those boxes from Build onto Game Fixes: the two pages never disagree.
        # Only those boxes, and not a full refresh: this copy may be the first of several slots of one click (Game Fixes'
        # own rule ticks a parent before the link copies the child), and a full refresh wiped the box the user had just
        # ticked because its own copy had not been made yet (b780 studio1: Stop man-coverage spins on Game Fixes).
        if self._dropped:
            dropped, self._dropped = self._dropped, []
            self.settle(dropped)
        self.changed()

    def settle(self, keys):
        """Make Game Fixes show what Build holds for these boxes (Build owns the plan)."""
        with quiet(self.gameplay):
            for key in keys:
                self.gameplay.checks[key].setChecked(self.build._boxes()[key].isChecked())
            self.gameplay._refresh()


def observe_build_choices(panel, changed):
    """Persist controls which are not shared with the Gameplay page too."""
    colour_lighting = getattr(panel, "colour_lighting", None)
    if colour_lighting is not None:
        colour_lighting.changed.connect(changed)
    for widget in panel.findChildren(QObject):
        if isinstance(widget, QCheckBox):
            widget.toggled.connect(changed)
        elif isinstance(widget, QComboBox) and widget is not getattr(panel, "equipment_refit_choice", None):
            # This picker targets a refit action; refreshing its rows is not a Build edit.
            widget.currentIndexChanged.connect(changed)
        elif isinstance(widget, (QSpinBox, QDoubleSpinBox)):
            widget.valueChanged.connect(changed)
        elif isinstance(widget, QLineEdit) and widget not in (panel.source_field, panel.target_field):
            widget.textChanged.connect(changed)
        elif isinstance(widget, QPlainTextEdit) and not widget.isReadOnly():
            # Build summaries are refreshed by the shell, not authored project choices.
            widget.textChanged.connect(changed)
