"""Early Build refusals and franchise cap boundaries, with no disc or build."""
import json
import os
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(Path(__file__).parent)]

from PIL import Image
from PyQt5.QtWidgets import QApplication
from mod_editor.core import mod_build as build, nfl2k5_franchise_save as fs
from mod_editor.core import nfl2k5_roster_records as records
from mod_editor.gui.build_panel_qt import BuildPanel
from mod_editor.gui.roster_editor_panel_qt import RosterEditorPanel
from test_nfl2k5_franchise_save import synthetic_franchise
from test_roster_editor_panel_franchise import write_container


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def page(app, tmp_path, monkeypatch):
    # A bare worktree omits four packaged reports unrelated to these choices.
    monkeypatch.setattr(build, "_missing_installed_files", lambda **kw: [])
    source = tmp_path / "game.iso"
    source.write_bytes(bytes(4096))
    panel = BuildPanel()
    panel._available.update(modern_metlife=True, modern_metlife_model=True)
    state = {key: "retail" for key in panel._boxes()}
    state.update(path=str(source), container="xiso", throw=None, speed_threshold="retail", espn25_plan="available")
    panel.apply_state(state)
    panel.target_field.setText(str(tmp_path / "out.iso"))
    yield panel
    panel.deleteLater()
    app.processEvents()


def stopped(page, *labels):
    reason = page.blocker()
    assert reason and all(label in reason for label in labels), reason
    assert not page.build_button.isEnabled()


def allowed(page):
    assert not page.blocker(), page.blocker()
    assert page.build_button.isEnabled()


def roster(tmp_path, **fields):
    path = tmp_path / "roster.json"
    path.write_text(json.dumps(dict(schema=records.EDITS_SCHEMA, edits=[], **fields)))
    return str(path)


def test_01_no_profiles_also_skips_repetition_limit(page, monkeypatch):
    page.apply_preset("softdrink_experimental")
    page.cpu_play_brake_check.setChecked(True)
    plan = page._plan_for_build()
    assert plan.coach_ai and plan.cpu_play_brake
    readiness = dict(ready=False, checked=32, mismatches=[])
    monkeypatch.setattr(build.tt, "is_disc_image", lambda source: True)
    monkeypatch.setattr(build.tt.coach_ai_patch, "roster_readiness", lambda *a, **kw: readiness)
    actual, step = build._coach_ai_decision(plan, None)
    assert not actual.coach_ai and not actual.cpu_play_brake
    for box in (page.cpu_play_brake_check, page.coach_ai_check):
        assert box.text() in step["user_notes"][0]
    readiness.update(ready=True, all_ready=False, ready_clubs=["MIN"], native_clubs=["ATL"])
    monkeypatch.setattr(build.tt.coach_ai_patch, "partial_message", lambda *a: "Partial")
    assert build._coach_ai_decision(plan, None)[0].cpu_play_brake


def test_09_model_needs_stadium_only_on_original_disc(page):
    # Simulate the optional stadium artwork being installed.
    page.modern_metlife_check.setEnabled(True)
    page.modern_metlife_model_check.setEnabled(True)
    page.modern_metlife_model_check.click()
    assert page.modern_metlife_check.isChecked()
    page.modern_metlife_check.click()
    stopped(page, "Modern MetLife model", "Modern MetLife Stadium")
    page.modern_metlife_check.click()
    allowed(page)
    page._state["modern_metlife_model"] = "skin"
    page.modern_metlife_check.click()
    allowed(page)


def test_04_carousel_needs_coach_edits(page, tmp_path):
    page._boxes()["coach_carousel"].click()
    page.set_roster_edits(str(ROOT / "data/nfl2k5_qb_throw_power_roster_edits.json"))
    stopped(page, "Coaching carousel", "Include exported Rosters edits")
    page.set_roster_edits(roster(tmp_path, coaches=[{"team": "MIN"}]))
    allowed(page)
    roster(tmp_path, coaches=[], staff=[])
    page._refresh()
    stopped(page, "Coaching carousel")


def test_02_two_offenses_name_both_files(page):
    for team, other in (("min", "softdrink_option"), ("atl", "modern_gun_core")):
        files = [ROOT / "data/playbooks" / (stem + ".2k5book")
                 for stem in (f"softdrink_{team}_modern", other)]
        page.set_playbook_packs(files)
        stopped(page, files[0].name, files[1].name)
        page.set_playbook_packs(files[:1])
        allowed(page)


def test_03_read_option_needs_a_pack(page):
    page._boxes()["read_option_runtime"].click()
    stopped(page, "Read option controls", page.option_pack_button.text())
    page._add_option_pack()
    allowed(page)


def test_06_dated_roster_needs_edge_or_special(page, tmp_path):
    from test_roster_refresh import sample
    page.set_roster_edits(roster(tmp_path, roster_refresh=sample()[1]))
    stopped(page, "Use EDGE and LB throughout position pickers", "Include exported Rosters edits")
    page.position_pools_check.click()
    allowed(page)
    page.position_pools_check.click()
    page.depth_chart_rows_check.setChecked(True)
    allowed(page)


def test_05_moments_name_the_selected_roster_change(page, tmp_path):
    from mod_editor.core import nfl2k5_espn25_scenarios as moments
    path = tmp_path / "moments.json"
    path.write_text(json.dumps(dict(schema=moments.PLAN_SCHEMA, main_descriptor_sha256="0"*64, resources=[{}])))
    for key in ("reserves_16", "created_teams_extra", "position_pools", "depth_chart_rows"):
        page.restore_project_build_settings({})
        page.set_espn25_plan(str(path))
        allowed(page)
        box = page._boxes()[key]
        box.setChecked(True)
        stopped(page, box.text(), page.espn25_plan_check.text())


def test_07_growth_needs_memory_only_on_full(page, tmp_path):
    page.set_roster_edits(roster(tmp_path, free_agent_capacity={"records": 1}))
    stopped(page, "roster.json", "128 MB memory")
    page.k128_memory_check.click()
    allowed(page)
    plan = page._plan_for_build()
    plan.k128_memory = False
    plan.console_memory = 64
    assert not any("roster.json" in problem for problem in build._option_rule_problems(plan))


def test_08_scorebug_art_checks_actual_budget_families(page, tmp_path):
    from mod_editor.core import nfl2k5_hires_pack as hires
    Image.new("RGBA", (128, 128), "red").save(tmp_path / "scorebug.png")
    page.hires_folder_field.setText(str(tmp_path))
    page.hires_pack_check.click()
    for name, box in page._hires_family_checks.items():
        box.setChecked(name == "scorebug")
    report = hires.preflight_budget(tmp_path, families=("scorebug",))
    page._hires_budget_done(page._hires_identity(), report)
    allowed(page)
    page.scorebug_check.click()
    stopped(page, "Scorebug art", "ESPN scorebar")
    page.scorebug_runtime_check.click()
    stopped(page, "Scorebug art", "Sprite scorebug")
    page._hires_budget_done(page._hires_identity(), dict(report, families={"helmets": {}}))
    allowed(page)


def test_11_prepared_lineman_needs_matching_overall(page, tmp_path):
    from tests.nfl2k5_my_career_fixture import prepared
    path = tmp_path / "MyCareer.json"
    path.write_text(json.dumps(prepared(12, weight=360, prospect_tier=1)[1]))
    page._boxes()["my_career"].click()
    page.set_my_career_setup(str(path))
    allowed(page)
    page.the1wam_lineman_rating_check.click()
    stopped(page, "74", "64", "MyCareer", page.the1wam_lineman_rating_check.text())
    page.set_my_career_setup("")
    allowed(page)


def test_10_boards_follow_project_revision(page):
    edit = dict(kind="stadium_texture", target="nfl2k5.stadium.o3149.c0006.scene2036.texture0019")
    doc = dict(edits=[edit])
    session = SimpleNamespace(model_records=[], mutation_revision=1, canonical_document=lambda: doc)
    page._facade = SimpleNamespace(_session=session, modified_count=1, source_path=page.source_field.text())
    page._boxes()["modern_board_kit"].click()
    stopped(page, "Modern stadium boards")
    edit["target"] = "nfl2k5.stadium.o0000.c0006.scene2036.texture0019"
    session.modified_stadium_asset_ids = {edit["target"]}
    session.mutation_revision += 1
    page._refresh()
    allowed(page)


def test_12_music_project_songs_and_separate_library(page, tmp_path):
    path = tmp_path / "mix.2k5music"
    def project(songs):
        with ZipFile(path, "w") as archive:
            archive.writestr("music.json", json.dumps(dict(songs=songs)))
    project([{}])
    page.music_project_field.setText(str(path))
    page.music_library_field.setText(str(tmp_path / "library.json"))
    page.music_project_check.click()
    page.music_library_check.click()
    stopped(page, "Include Music tab replacements", "Include my music library")
    project([])
    page._refresh()
    allowed(page)


@pytest.fixture
def editor(app):
    panel = RosterEditorPanel()
    yield panel
    panel.deleteLater()
    app.processEvents()


def test_13_only_user_clubs_pay_dead_cap(editor, tmp_path):
    data = bytearray(synthetic_franchise())
    save = fs.FranchiseSave(bytes(data))
    struct.pack_into("<I", data, save.front_office_block + fs.F_SALARY_CAP, 75300)
    for team in (0, 1):
        struct.pack_into("<I", data, save.team_offset(team) + fs.TEAM_SALARY, 74000)
        struct.pack_into("<H", data, save.team_offset(team) + 0x19c, 2000)
    assert editor.load_save(write_container(tmp_path / "regular", bytes(data)))
    table = editor.franchise_panel.salary_table
    assert table.item(0, 2).text() == "-$0.7M"
    assert table.item(0, 3).text() == "over the cap"
    assert table.item(1, 2).text() == "$1.3M"
    struct.pack_into("<H", data, save.team_offset(0) + 0x19c, 65535)
    assert editor.load_save(write_container(tmp_path / "blocked", bytes(data)))
    assert table.item(0, 2).text() == "-$74.0M"


def test_14_salary_cap_stops_before_signed_doubling_overflows(editor, tmp_path):
    def last_safe_budget(year):
        budget = 2 * ((885 + 45 * year + 3) // 4)
        while 2 * budget <= 0x7fffffff:
            budget *= 2
        return budget
    limit = min(last_safe_budget(year) for year in range(5)) + 10
    page = editor.franchise_panel
    assert page.cap_spin.maximum() == limit / 1000
    save = fs.FranchiseSave(synthetic_franchise())
    save.set_salary_cap(limit)
    assert editor.load_save(write_container(tmp_path / "safe", save.to_bytes()))
    assert page.save.salary_cap == limit
    assert not page.set_salary_cap(limit + 1)
    save.set_salary_cap(limit + 1)
    # A save that already holds more still opens, shows the real number, says so and can be put right.
    assert editor.load_save(write_container(tmp_path / "unsafe", save.to_bytes()))
    assert page.save.salary_cap == limit + 1
    assert page.cap_spin.value() == (limit + 1) / 1000
    assert "too high" in page.cap_raw_label.text()
    assert page.set_salary_cap(301200)
    assert "too high" not in page.cap_raw_label.text()
    assert page.cap_spin.maximum() == limit / 1000


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q", "-rs"]))
