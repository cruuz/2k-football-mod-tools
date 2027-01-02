"""Rebuild cave ownership by observing the real studio writers on a disposable disc.

Run in a dedicated CLI process: the scoped wrappers observe existing module
functions during a synchronous build. No writer implementation is replaced.
The JSON contains addresses, sizes and hashes, never XBE/disc byte payloads.
"""

from __future__ import annotations

import bisect
from contextlib import ExitStack
from dataclasses import replace
import functools
import hashlib
import importlib
import inspect
from pathlib import Path
import sys
import tempfile
from types import ModuleType
from unittest.mock import patch

from .nfl2k5_cave_oracle import MANIFEST_SCHEMA, RETAIL_SHA256, OracleError, XbeImage

ROOT = Path(__file__).resolve().parents[2]


def changed_runs(before: bytes, after: bytes, *, allow_append: bool = False):
    """Exact half-open file spans, including the final changed byte."""
    if len(before) != len(after) and not (allow_append and len(after) > len(before)):
        raise OracleError("patch resized the XBE; ownership generation refused")
    start = None
    # Skip equal pages cheaply; only enumerate changed pages in Python.
    for page in range(0, len(before), 4096):
        end = min(page + 4096, len(before))
        a, b = before[page:end], after[page:end]
        if a == b:
            if start is not None:
                yield start, page
                start = None
            continue
        for j, (x, y) in enumerate(zip(a, b)):
            off = page + j
            if x != y:
                if start is None:
                    start = off
            elif start is not None:
                yield start, off
                start = None
    if len(after) > len(before) and start is None:
        start = len(before)
    if start is not None:
        yield start, len(after)


# The owners whose sites the anniversary era rules chain (their dispatch replays each owner's instruction): the kick
# rules and the anniversary kickoff (kickoff sites, touchback, PAT), overtime, the coin toss, the decided clock and the
# defensive try. Only the era rules yield declared bytes, and only to these (Review 12/10 item 1).
ERA_RULES_CHAINED_OWNERS = frozenset({"nfl2k5_kick_rules", "nfl2k5_anniversary_kickoff", "nfl2k5_overtime",
                                      "nfl2k5_coin_defer", "nfl2k5_decided_clock", "nfl2k5_defensive_try"})


PANELS_OWNER = "nfl2k5_espn_panels"
NARROWER_CALL = 0x15116C
TRADES_CARD = 0x21B702


def declared_owner_sites() -> list[tuple[str, int, int, str]]:
    """(owner, VA, size, label) of every fixed retail-VA site of the owners this generator's builds never record.

    Review (12/10): the cfdd3c53 release executable changed 370 bytes at 71 sites outside every span of the
    inventory regenerated for its source (4c55aa68c). Their owners write in the release build but in neither build
    observed here, for three reasons:
    * options the release recipe turns on and the softdrink_experimental preset leaves off: the anniversary era rules
      (espn25_era_rules), the stock books (historic_stock_books), the venue names (espn25_named_previews) and the
      classic crowd (historic_teams_quick_game); the dormant probe installs only their allocations;
    * writers the observed preset build runs that no wrapper sees: the History screen (install), compensatory picks,
      alternate fields and captain patches (whole-image steps; the probe build skips the last two since e91ec743f);
    * writers that need the league's own data, which a retail-only build lacks: the Super Bowl hosts (the roster must
      name the host stadium) and the forward pass ruling (complete offense packs).
    Each row comes from the owner's own site table. finish() reserves them whole (Recorder.reserve_declared_sites);
    a byte another owner already holds is an error, except where the era rules chain the sites of their known
    neighbours (ERA_RULES_CHAINED_OWNERS): those bytes keep their first owner (the allocator-stack and projection
    overlap tests refuse a second owner there)."""
    from . import nfl2k5_moment_venues as venues, nfl2k5_era_rules as era, nfl2k5_stock_books as stock
    from . import nfl2k5_classic_crowd as crowd, nfl2k5_history_screen as history, nfl2k5_comp_picks as comp
    from . import nfl2k5_alt_fields as alt, nfl2k5_captain_patch as captain, nfl2k5_super_bowl_hosts as hosts
    from . import nfl2k5_mynfl_captains as mynfl, nfl2k5_espn_panels as panels
    from . import nfl2k5_throw_tuning as tt
    rows = [(venues.OWNER, va, len(retail), name) for name, va, retail in (venues.FILENAME_HOOK,) + venues.HOOKS]
    rows += [(era.OWNER, va, size, name) for name, va, size, _dispatch in era.specs(2)]
    rows += [(stock.OWNER, stock.SITE, len(stock.RETAIL), "hook")]
    rows += [(stock.OWNER, va, len(retail), name) for name, va, retail, _ in stock.gun_sites(0)]  # retail VA either way
    rows += [(crowd.OWNER, va, len(retail), name) for name, va, retail in crowd.SITES]
    rows += [(crowd.OWNER, va, len(retail), name) for name, va, retail, _form in crowd._sm2_sites()]
    rows += [(history.OWNER, va, len(retail), name) for name, va, retail, _ in history.SITE_TABLE + history.CPOY_SITE_TABLE]
    rows += [(comp.OWNER, va, len(retail), name) for name, va, retail, _ in comp.sites()]
    rows += [(alt.OWNER, va, len(retail), name) for name, va, retail, _ in alt.sites()]
    rows += [(captain.OWNER, va, len(retail), name) for name, va, retail, _ in captain.sites()]
    rows += [(mynfl.OWNER, va, len(retail), name) for name, va, retail, _ in mynfl.sites() if va != mynfl.JOIN_VA]
    rows += [(hosts.OWNER, host["va"], 6, "season-index code " + host["slot"]) for host in hosts.HOSTS]
    # the ESPN pop-ups (panels, cards and boards): their picture step writes the program too, and it needs the official
    # marks, which a retail-only build lacks
    rows += [(PANELS_OWNER, va, len(new), name) for name, (va, _retail, new) in (panels.PROGRAM | panels.SEVEN).items()]
    # b82: SportsCenter's look writes the program in its own disc step, which no wrapper sees; the player trophies stay out
    # of an observed build, because their men are only on the 2026 roster
    from . import nfl2k5_sportscenter_look as sportscenter, nfl2k5_player_trophies as trophies
    rows += [("nfl2k5_sportscenter_look", va, len(new), name) for name, (va, _retail, new) in sportscenter._program().items()]
    rows += [("nfl2k5_player_trophies", va, len(ours), "trophy " + name) for name, (va, ours) in trophies._program().items()]
    # the calls that rest and Coach's Pick ride with the CPU coaches, whom an observed build leaves out (the original roster
    # has other coaches): nine places of every finished disc stood on no list (check of 12/25)
    from . import nfl2k5_play_calling as calling, nfl2k5_coach_pick as pick
    rows += [("nfl2k5_play_calling", va, len(retail), name) for name, va, retail, _ in calling.sites()]
    rows += [("nfl2k5_coach_pick", va, len(retail), name) for name, va, retail, _ in pick.sites(0)]
    rows += [("nfl2k5_throw_tuning", tt.FORWARD_PASS_RULING_VA, len(tt.FORWARD_PASS_RULING_BEFORE), "forward pass ruling")]
    # hotfix 81.2: the coin toss says what each answer gives; written inside the 2004 game's own toss code, in place
    from . import nfl2k5_coin_toss as coin_toss
    rows += [(coin_toss.OWNER, va, len(retail), name) for name, va, retail, _ in coin_toss.sites()]
    # hotfix 81.2: the sprint ring of a tapped sprint. The Studio installs the shared sprint (apply_shared), the observed
    # probe the older form of 77.1, which has no ring: the same owner, one place more
    from . import nfl2k5_human_tap_burst as human_tap
    rows.append((human_tap.ABILITIES_OWNER, human_tap.RING_HOOK[1], len(human_tap.RING_HOOK[2]), "sprint ring of a tapped sprint"))
    # the page for the season before his own: two places the rest pages write only on a disc with MyCareer, which joins the
    # observed build after them. Missing since 81; found when every byte of the finished programs was held against the table
    from . import nfl2k5_rest_pages as rest_pages
    rows += [(rest_pages.OWNER, va, len(retail), name) for va, retail, name in (rest_pages.CAREER_LOOK, rest_pages.MENU_PICTURE)]
    # two repairs in place that the observed build never runs, because a larger owner does the same work on its own page:
    # SportsCenter's trade story (every 64 MB disc; else SportsCenter news) and the room for a saved league (a build
    # without franchise history; else its footer). Only their filler: the places in the game's own code are the larger
    # owner's in this table, and the two never stand on one disc.
    from . import nfl2k5_trade_story_guard as trade_story, nfl2k5_save_room as save_room
    rows += [(owner.OWNER, va, len(retail), name) for owner in (trade_story, save_room)
             for name, va, retail, _ in owner.sites() if not retail.strip(b"\x90")]
    # the shows' recordings ride with the show block guard: five routines of the game in place and the dword that holds the open
    # file's number, which no code of the game names
    from . import nfl2k5_play_clips as clips
    rows += [(clips.OWNER, va, len(retail), name) for name, va, retail, _ in clips.SITES]
    rows.append((clips.OWNER, clips.OPENED, 4, "number of the open play file"))
    # the second sound badge: the filler in front of the command that raises a title, and its jump
    from . import nfl2k5_broadcast_look as broadcast_look
    rows += [(broadcast_look.OWNER, va, len(data), "sound badge before the second half") for va, data in broadcast_look.BADGE_ROWS]
    # LITE only, and this table is recorded from a Full build: no phone rings beside TROPHY ROOM for a call nobody can take
    from . import nfl2k5_crib_trophy_room as trophy_room
    name, va, retail, _ = trophy_room.PHONE_SIGN
    rows.append((trophy_room.OWNER, va, len(retail), name))
    return rows


def chained_owners(owner, va) -> frozenset:
    """Whose bytes a declared site of ``owner`` at ``va`` may meet, because that owner is known to work on top of it."""
    if owner == "nfl2k5_era_rules":
        return ERA_RULES_CHAINED_OWNERS
    from . import nfl2k5_majestic13_xbe as majestic, nfl2k5_super_bowl_hosts as hosts
    # the fifth franchise Super Bowl: where its host row is on the disc the hosts step writes the code first, and
    # Majestic 13's switch then takes its place. The observed builds have no host row there, so only the switch writes.
    if owner == hosts.OWNER and va == majestic.FRANCHISE_VA:
        return frozenset({majestic.OWNER})
    # ESPN.com's rows: Fantasy Leaders copies the list it finds (the History screen's with Team History in it) and puts its
    # own row in, so the word that names the list is changed by both, one after the other
    from . import nfl2k5_fantasy_leaders as fantasy, nfl2k5_history_screen as history
    if owner == history.OWNER and va == fantasy.ROWS_WORD:
        return frozenset({fantasy.OWNER})
    # the cell with a player's number: modern jersey numbers sends one call of it through its own page, and the pop-ups
    # keep that call (nfl2k5_espn_panels._shared_call)
    if owner == PANELS_OWNER and va == _panels_number_cell():
        from . import nfl2k5_modern_numbers as numbers
        return frozenset({numbers.__name__.rsplit(".", 1)[-1], numbers.OWNER})
    # the call to the rule for a text wider than its room: the ESPN cards bring the same rule and are built first, then theirs
    # stays and SportsCenter leaves the call alone (nfl2k5_sportscenter_look._Program._cards_rule); without them it is SportsCenter's
    if owner == "nfl2k5_sportscenter_look" and va == NARROWER_CALL:
        return frozenset({PANELS_OWNER})
    # the game's own trades card: every build names the draft of a traded pick there, and SportsCenter's card, which does the
    # same, takes its place afterwards (nfl2k5_sportscenter_look.BENEATH_PROGRAM knows the code beneath by its checksum)
    if owner == "nfl2k5_sportscenter_look" and va == TRADES_CARD:
        return frozenset({"nfl2k5_b81_text_fit"})
    return frozenset()


def _panels_number_cell() -> int:
    from . import nfl2k5_espn_panels as panels
    return panels.PROGRAM["position_number"][0]


#: The names under which an owner takes the program and gives it back. A writer with another name is wrapped by hand in
#: ``build_manifest``; one that is not wrapped at all stops the run at its end ("unattributed final XBE changes").
WRITERS = ("apply", "apply_xbe", "xbe_apply", "plan_patch", "apply_arc_table", "patch_xbe", "apply_chop_block",
           "apply_forward_pass_ruling", "apply_spacing", "apply_room")
#: The same for the added player pieces (nfl2k5_player_scenes): their build step calls ``install_code``, not ``apply``.
PIECE_WRITERS = ("install_code",)
#: The main menu's page (nfl2k5_main_menu_film) has a writer of a third name: one word of .rdata at 0x515668.
PAGE_WRITERS = ("install_page",)
#: Two build steps that stand in for a larger owner (SportsCenter news, the franchise footer) and do nothing where it is
#: installed. The dormant probe turns the larger owner off, so there they would run: the probe leaves both out, their filler
#: is declared (declared_owner_sites) and the places in the game's own code stay the larger owner's.
STAND_INS = ("_apply_trade_story_guard", "_apply_save_room")


def writer_names(module) -> tuple:
    """The names to observe in ``module``. nfl2k5_xbe_space has an ``install_code`` too, a helper every owner calls: never observed."""
    return WRITERS if module.__name__.endswith(".nfl2k5_xbe_space") else WRITERS + PIECE_WRITERS + PAGE_WRITERS


class Recorder:
    def __init__(self, retail: bytes):
        self.retail = retail
        self.image = XbeImage(retail)
        self.spans: list[dict] = []
        self.steps: list[dict] = []
        self.covered = bytearray(len(retail))
        self.mapping_end = self.image.base + self.image.image_size

    def reserve(self, start: int, size: int, owner: str, basis: str):
        if not size:
            return
        if not self.image.base <= start < start + size <= self.mapping_end:
            raise OracleError(f"invalid declared reservation from {owner}")
        self.spans.append({"start": hex(start), "end": hex(start + size), "size": size,
                           "owner": owner, "basis": basis})

    def reserve_unowned(self, start: int, size: int, owner: str, basis: str, *, yield_to=frozenset()):
        """Reserve [start, start + size) for ``owner``, leaving out bytes an owner in ``yield_to`` already holds.

        Any other owner already holding a byte there is a conflict and refused: a declared site is never silently
        dropped (Review 12/10 item 1)."""
        held = [s for s in self.spans
                if s["owner"] != owner and int(s["start"], 0) < start + size and start < int(s["end"], 0)]
        foreign = sorted({s["owner"] for s in held} - set(yield_to))
        if foreign:
            raise OracleError(f"declared site {start:#x}..{start + size:#x} of {owner} is already held by "
                              + ", ".join(foreign))
        taken = sorted((int(s["start"], 0), int(s["end"], 0)) for s in held)
        at = start
        for lo, hi in taken + [(start + size, start + size)]:
            if at < min(lo, start + size):
                self.reserve(at, min(lo, start + size) - at, owner, basis)
            at = max(at, hi)

    def reserve_declared_sites(self):
        """declared_owner_sites(), whole; only the owners of chained_owners() yield, and only to those named there."""
        for owner, va, size, label in declared_owner_sites():
            self.reserve_unowned(va, size, owner, "declared owner site (not written by the observed builds): " + label,
                                 yield_to=chained_owners(owner, va))

    def observe(self, module: ModuleType, function: str, before: bytes, after: bytes, receipt: dict):
        owner = module.__name__.split(".")[-1]
        if owner in ("nfl2k5_qb_spy_runtime", "nfl2k5_my_career_mode", "nfl2k5_gadget_play", "nfl2k5_sim_int_tail"):
            owner = module.OWNER  # allocator budget retains the research owner name (beta 81: the gadget slots' name;
            #                       b81 sim-int-tail: the allocator row is the lane-prefixed s47int_tail)
        post_image = XbeImage(after)
        allow_append = False
        if len(before) != len(after):
            from . import nfl2k5_depth_chart_storage as storage
            from . import nfl2k5_xbe_space as space
            allow_append = (owner == "nfl2k5_depth_chart_rows" and storage.state(before) == "retail"
                            and storage.state(after) == "applied")
            allow_append |= (owner in (space.OWNER, "nfl2k5_backfield_cards", "nfl2k5_gadget_proof", "nfl2k5_offset_toss", "nfl2k5_rain_snow", "nfl2k5_snow_ground", "nfl2k5_camera", "nfl2k5_dynamic_kickoff_relocated", "nfl2k5_scorebug_runtime", "nfl2k5_momentum", "nfl2k5_defensive_try", "nfl2k5_zone_drop", "nfl2k5_roster_storage", "nfl2k5_coverage_slider", "nfl2k5_scramble_tuning", "nfl2k5_music_playlist", "nfl2k5_practice_squad_screen", "nfl2k5_abilities_runtime", "nfl2k5_qb_spy", "nfl2k5_calendar_engine", "nfl2k5_read_option_runtime", "nfl2k5_franchise_2026", "nfl2k5_senior_bowl", "nfl2k5_guardian_overlay", "nfl2k5_my_career", "nfl2k5_screen_hooks", "nfl2k5_xbe_space", "nfl2k5_music_metadata", "nfl2k5_seven_on_seven", "nfl2k5_seven_on_seven_book", "nfl2k5_module_loader", "nfl2k5_roster_arena_growth", "nfl2k5_franchise_autosave", "nfl2k5_coverage_trail", "nfl2k5_deep_zone", "nfl2k5_playbook_pair", "nfl2k5_weekly_prep", "nfl2k5_cpu_money_downs", "nfl2k5_accelerated_clock", "nfl2k5_franchise_edit_player", "nfl2k5_k128", "nfl2k5_letter_grades", "nfl2k5_period_goalposts", "nfl2k5_honors", "nfl2k5_coach_ai", "nfl2k5_cpu_third_down", "nfl2k5_draft_picks", "nfl2k5_hback", "nfl2k5_team_ratings")
                             and space.status(before) == "retail" and space.status(after) == "applied")
            # b778-xs1: a late owner appended to a sealed image may grow the v4 pool (the last section, end of file).
            allow_append |= (space.is_scaleout(after) and space.scale_version(after) == 4
                             and space.status(before) == "applied" and space.status(after) == "applied")
            if owner == 'nfl2k5_music_metadata':
                from . import nfl2k5_music_metadata as music
                allow_append |= music.status(before) == 'retail' and music.status(after) == 'applied'
        from . import nfl2k5_xbe_space as space
        grown_regions = space.layout(after)["regions"] if space.status(after) == "applied" else []
        runs = list(changed_runs(before, after, allow_append=allow_append))
        delegated = []
        if owner == 'nfl2k5_music_metadata':
            # Metadata installs the collection-list dependency. Attribute
            # those exact verified live bytes to their own writer even when
            # observing only the parent transaction (or a nested wrapper).
            from . import nfl2k5_jukebox_list as jukebox
            if jukebox.status(after) == 'applied':
                delegated = [(int(r['start'], 0), int(r['end'], 0), r['owner'])
                             for r in jukebox.reservations(after)]
        if module.__name__.endswith(".nfl2k5_my_career_mode"):
            # b82: installing MyCareer finishes the economy's own places that leave MyPlayer alone.
            from . import nfl2k5_franchise_economy as economy
            if economy.career_pick_status(after) == "applied":
                delegated = [(va, va + len(data), "nfl2k5_franchise_economy") for va, _before, data in
                             economy.career_pick_sites(economy._career_state(after))]
        self.mapping_end = max(self.mapping_end, post_image.base + post_image.image_size)
        if len(after) > len(self.covered):
            self.covered.extend(bytes(len(after) - len(self.covered)))
        for a, b in runs:
            self.covered[a:b] = b"\x01" * (b - a)
            # Split at mapping boundaries; raw padding is retained as a file-only
            # receipt below and cannot become an offline cave candidate.
            at = a
            while at < b:
                va = post_image.va_for_offset(at)
                stop = at + 1
                while stop < b and post_image.va_for_offset(stop) == (va + stop - at if va is not None else None):
                    stop += 1
                if va is not None:
                    from . import nfl2k5_xbe_space as space
                    page_owner = space.OWNER if any(r["va"] <= va < r["va"] + r["size"]
                        for r in grown_regions if not r.get("music")) else owner
                    for lo, hi, child in delegated:
                        if lo <= va and va + stop-at <= hi:
                            page_owner = child
                    self.reserve(va, stop - at, page_owner, "observed byte diff")
                at = stop
        self.steps.append({"owner": owner, "function": function,
                           "before_sha256": hashlib.sha256(before).hexdigest(),
                           "after_sha256": hashlib.sha256(after).hexdigest(),
                           "changed_bytes": sum(b - a for a, b in runs),
                           "file_runs": [[hex(a), hex(b)] for a, b in runs]})
        # MyCareer M3's second RW page and defensive_try's stat extension are
        # named children of their complete request unions. finish() publishes
        # them from the final layout, never from a different probe layout.
        # defensive_try is one writer with two named allocator owners. finish()
        # publishes both children, including the immutable stat descriptors.
        if owner == "nfl2k5_backfield_cards":
            from . import nfl2k5_backfield_cards as cards
            self.reserve(cards.SITE, len(cards.RETAIL), owner, "full owner site")
        if owner == "nfl2k5_gadget_proof":  # beta 81 Q62: the builder call and the ordinal helper entry, whole
            from . import nfl2k5_gadget_play as gadget
            for _label, va, retail_site, _patched in gadget._hooks():
                self.reserve(va, len(retail_site), owner, "full owner site")
        if owner == "nfl2k5_franchise_ownership":
            from . import nfl2k5_franchise_ownership as custody
            for va, before, _, _ in custody.HOOKS:
                self.reserve(va, len(before), owner, "full trade, release and contract guard sites")
        if owner == "nfl2k5_sim_qb_injuries":
            from . import nfl2k5_sim_qb_injuries_code as qb_runtime
            for va, width in qb_runtime.FIXED_SPANS:
                self.reserve(va, width, owner, "full scheduled quarterback instruction")
            from . import nfl2k5_sim_scoring as kicking  # b81 scoring: in-place simulated kicking, installed by this owner
            for name, va, retail, _ in kicking.edits():
                self.reserve(va, len(retail), owner, "full in-place site: " + name)
        if owner == "nfl2k5_cpu_kick_aim":
            from . import nfl2k5_cpu_kick_aim as kick_aim  # b81 scoring: in-place CPU place-kick aim
            self.reserve(kick_aim.SITE_VA, kick_aim.SITE_SIZE, owner, "full owner site")
        if owner == "nfl2k5_cpu_kick_range":  # b81 sim kickoff (SC3): the launch power call and the range routine's tail
            from . import nfl2k5_cpu_kick_range as kick_range
            for name, va, retail, _ in kick_range.sites(0):
                self.reserve(va, len(retail), owner, "full owner site: " + name)
            from . import nfl2k5_xbe_space as space
            for reservation in space.reservations(after):
                if reservation["owner"] == owner and not reservation["basis"].startswith("named "):
                    self.reserve(int(reservation["start"], 0), reservation["size"], owner, reservation["basis"])
        if owner == "nfl2k5_carrier_burst":  # b81: its one in-place site
            from . import nfl2k5_carrier_burst as carrier_burst
            for name, va, retail, _ in carrier_burst.sites(0):
                self.reserve(va, len(retail), owner, "full owner site: " + name)
            from . import nfl2k5_xbe_space as space
            for reservation in space.reservations(after):
                if reservation["owner"] == owner and not reservation["basis"].startswith("named "):
                    self.reserve(int(reservation["start"], 0), reservation["size"], owner, reservation["basis"])
        if owner == "nfl2k5_person_runs":  # b81: its calls in the engaged block code
            from . import nfl2k5_person_runs as person_runs
            for name, va, retail, _ in person_runs.sites(0):
                self.reserve(va, len(retail), owner, "full owner site: " + name)
            from . import nfl2k5_xbe_space as space
            for reservation in space.reservations(after):
                if reservation["owner"] == owner and not reservation["basis"].startswith("named "):
                    self.reserve(int(reservation["start"], 0), reservation["size"], owner, reservation["basis"])
        if owner == "nfl2k5_super_bowl_sites":  # b81: its one in-place site
            from . import nfl2k5_super_bowl_sites as super_bowl_sites
            for name, va, retail, _ in super_bowl_sites.sites(0):
                self.reserve(va, len(retail), owner, "full owner site: " + name)
            from . import nfl2k5_xbe_space as space
            for reservation in space.reservations(after):
                if reservation["owner"] == owner and not reservation["basis"].startswith("named "):
                    self.reserve(int(reservation["start"], 0), reservation["size"], owner, reservation["basis"])
        if owner == "nfl2k5_cpu_passer_rules":  # b81: its eleven in-place sites
            from . import nfl2k5_cpu_passer_rules as passer_rules
            for name, va, retail, _ in passer_rules.sites(0):
                self.reserve(va, len(retail), owner, "full owner site: " + name)
            from . import nfl2k5_xbe_space as space
            for reservation in space.reservations(after):
                if reservation["owner"] == owner and not reservation["basis"].startswith("named "):
                    self.reserve(int(reservation["start"], 0), reservation["size"], owner, reservation["basis"])
        if owner == "nfl2k5_line_play":  # b81 line play: the contact roll's three sites, the reach hook, its pool helper
            from . import nfl2k5_line_play as line_play
            for name, va, retail, _ in line_play.sites(0):
                self.reserve(va, len(retail), owner, "full owner site: " + name)
            from . import nfl2k5_xbe_space as space
            for reservation in space.reservations(after):
                if reservation["owner"] == owner and not reservation["basis"].startswith("named "):
                    self.reserve(int(reservation["start"], 0), reservation["size"], owner, reservation["basis"])
        if owner in ("nfl2k5_practice_places", "nfl2k5_practice_club_lock", "nfl2k5_two_minute_drill"):
            # b81 practice: seen in the preset build only (the drill and the dormant 7-on-7 share the Practice Type code)
            sites = ([("match loader call", module.SITE_VA, len(module.SITE_RETAIL))] if owner == "nfl2k5_practice_places"
                     else module.PAGE.site_spans())
            for name, va, size in sites:
                self.reserve(va, size, owner, "full owner site: " + name)
            from . import nfl2k5_xbe_space as space
            for reservation in space.reservations(after):
                if reservation["owner"] in (owner, owner + "_state", space.OWNER) and not reservation["basis"].startswith("named "):
                    self.reserve(int(reservation["start"], 0), reservation["size"], reservation["owner"], reservation["basis"])
        if owner == "nfl2k5_cpu_long_fg":  # b81 sim kickoff (SC3b): fourth-down range routine site and late pool helper
            from . import nfl2k5_cpu_long_fg as long_fg
            for name, va, retail, _ in long_fg.sites(0):
                self.reserve(va, len(retail), owner, "full owner site: " + name)
            from . import nfl2k5_xbe_space as space
            for reservation in space.reservations(after):
                if reservation["owner"] == owner and not reservation["basis"].startswith("named "):
                    self.reserve(int(reservation["start"], 0), reservation["size"], owner, reservation["basis"])
        if owner == "nfl2k5_modern_numbers":  # b81 modern numbers: the jersey routine's entry (6 bytes)
            from . import nfl2k5_modern_numbers as numbers
            for name, va, retail, _ in numbers.sites(numbers.PLACEHOLDER_VA):
                self.reserve(va, len(retail), owner, "full owner site: " + name)
        if owner == "nfl2k5_sim_outcomes":  # b81 game outcomes: its pinned live sites (commit, two-point, ties, kickoffs, punts, kick rules, PAT)
            from . import nfl2k5_sim_outcomes as outcomes
            for name, va, retail, _ in outcomes.sites(outcomes.PLACEHOLDER_VA):
                self.reserve(va, len(retail), owner, "full owner site: " + name)
        if owner == "nfl2k5_sim_outcomes_r3":  # b81 R3-1..R3-3: 5 pinned live sites + late pool helper + 16-byte RW state
            from . import nfl2k5_sim_outcomes_r3 as outcomes_r3
            for name, va, retail, _ in outcomes_r3.sites(0):
                self.reserve(va, len(retail), owner, "full owner site: " + name)
            from . import nfl2k5_xbe_space as space
            for reservation in space.reservations(after):
                if reservation["owner"] == owner and not reservation["basis"].startswith("named "):
                    self.reserve(int(reservation["start"], 0), reservation["size"], owner, reservation["basis"])
        if owner == "s47int_tail":  # b81 sim-int-tail: the interception roll's 8-byte site + its fixed page
            from . import nfl2k5_sim_int_tail as int_tail
            for name, va, retail, _ in int_tail.sites():
                self.reserve(va, len(retail), owner, "full owner site: " + name)
            from . import nfl2k5_xbe_space as space
            for reservation in space.reservations(after):
                if reservation["owner"] == owner and not reservation["basis"].startswith("named "):
                    self.reserve(int(reservation["start"], 0), reservation["size"], owner, reservation["basis"])
        if owner == "nfl2k5_rookie_caps":  # b81: the class generator's one call and its pool code
            from . import nfl2k5_rookie_caps as rookie_caps
            self.reserve(rookie_caps.HOOK_VA, 5, owner, "full owner site: rookie_caps")
            from . import nfl2k5_xbe_space as space
            for reservation in space.reservations(after):
                if reservation["owner"] == owner and not reservation["basis"].startswith("named "):
                    self.reserve(int(reservation["start"], 0), reservation["size"], owner, reservation["basis"])
        if owner == "nfl2k5_stadium_sound":  # b81: the action table's row, the new-down tail jump, its page and state
            from . import nfl2k5_stadium_sound as stadium_sound
            for name, va, retail, _ in stadium_sound.sites():
                self.reserve(va, len(retail), owner, "full owner site: " + name)
            from . import nfl2k5_xbe_space as space
            for reservation in space.reservations(after):
                if reservation["owner"] == owner and not reservation["basis"].startswith("named "):
                    self.reserve(int(reservation["start"], 0), reservation["size"], owner, reservation["basis"])
        if owner == "nfl2k5_qb_room":  # b81 qb34: whole weekly-advance calls, every stage's site
            from . import nfl2k5_qb_room_code as room_runtime
            for va, before, _label, _stage in room_runtime.HOOKS:
                self.reserve(va, len(before), owner, "full weekly advance call")
        if owner == "nfl2k5_cpu_trades":  # b81 trades-all: every whole call site the owner writes
            from . import nfl2k5_cpu_trades_code as cpu_trades_runtime, nfl2k5_xbe_space as fixed
            sites = (cpu_trades_runtime.sites(fixed.CPU_TRADES_VA) if hasattr(cpu_trades_runtime, "sites")
                     else [cpu_trades_runtime.site(fixed.CPU_TRADES_VA)])
            for at, before, _after in sites:
                self.reserve(at, len(before), owner, "full owner site")
        if owner == "nfl2k5_helmet_side_numbers":  # b81 helmet-sides: the route-table operand and the registration tail
            from . import nfl2k5_helmet_side_numbers as sides
            for name, va, retail, _ in sides.sites(0x14DA000):
                self.reserve(va, len(retail), owner, "full owner site: " + name)
        if owner == "nfl2k5_sportscenter_news":  # b81 sportscenter: its four whole call/load sites (both modes)
            from . import nfl2k5_sportscenter_news as news
            for va, retail in news.ALL_SITES:
                self.reserve(va, len(retail), owner, "full owner site")
        if owner == "nfl2k5_injured_reserve_screen":  # b81 ir-screen: its whole sites
            from . import nfl2k5_injured_reserve_screen as ir_screen
            for name, va, retail, _ in ir_screen._sites():
                self.reserve(va, len(retail), owner, "full owner site: " + name)
        if owner == "nfl2k5_roster_refusals":  # b81: its whole sites, the 64 MB ones too
            from . import nfl2k5_roster_refusals as refusals
            for name, va, retail, _ in refusals.offer_sites() + refusals.trade_sites() + refusals.chart_sites():
                self.reserve(va, len(retail), owner, "full owner site: " + name)
        if owner == "nfl2k5_playing_hurt":  # hf812: its two whole routines
            from . import nfl2k5_playing_hurt as hurt
            for name, va, retail, _ in hurt.sites():
                self.reserve(va, len(retail), owner, "full owner site: " + name)
        if owner == "nfl2k5_trade_slots":  # b82: the whole run of unused getters it replaces
            from . import nfl2k5_trade_slots as slots
            for name, va, retail, _ in slots.sites():
                self.reserve(va, slots.DEAD_SIZE if va == slots.VA else len(retail), owner, "full owner site: " + name)
        if owner == "nfl2k5_trade_value":  # b81: the whole routine it replaces
            from . import nfl2k5_trade_value as value
            for name, va, retail, _ in value.sites():
                self.reserve(va, value.DEAD_SIZE if va == value.VA else len(retail), owner, "full owner site: " + name)
        if owner == "nfl2k5_guardian_cap_nxt":  # b81 helmets: the helmet binder's return
            from . import nfl2k5_guardian_cap_nxt as guardian_cap_nxt
            for name, va, retail, _ in guardian_cap_nxt.sites(0x14DA000):
                self.reserve(va, len(retail), owner, "full owner site: " + name)
        if owner == "nfl2k5_super_bowl_patch":  # b81: after the captain's C
            from . import nfl2k5_super_bowl_patch as super_bowl_patch
            for name, va, retail, _ in super_bowl_patch.sites(0x14DA000):
                self.reserve(va, len(retail), owner, "full owner site: " + name)
        if owner == "nfl2k5_equipment_pieces":  # b81 equipment: the player builder's turtleneck test
            from . import nfl2k5_equipment_pieces as equipment_pieces
            for name, va, retail, _ in equipment_pieces.sites(0x14DA000):
                self.reserve(va, len(retail), owner, "full owner site: " + name)
        if owner == "nfl2k5_moments_name":  # b81: the five texts with the mode's name, each with its whole room
            for label, va, room, _old, _new in module.XBE_SITES:
                self.reserve(va, room, owner, "full owner site: " + label)
        if owner == "nfl2k5_play_calling":  # b81-playbooks: its whole sites
            from . import nfl2k5_play_calling as calling
            for name, va, retail, _ in calling.sites():
                self.reserve(va, len(retail), owner, "full owner site: " + name)
        if owner == "nfl2k5_coach_pick":  # b81-playbooks: its two whole call sites
            from . import nfl2k5_coach_pick as pick
            for name, va, retail, _entry in pick.HOOKS:
                self.reserve(va, len(retail), owner, "full owner site: " + name)
        if owner == "nfl2k5_run_lane":  # b81-playbooks: the whole function
            from . import nfl2k5_run_lane as run_lane
            for name, va, retail, _ in run_lane.SITES:
                self.reserve(va, len(retail), owner, "full owner site: " + name)
        if owner == "nfl2k5_helmet_types":  # b81 helmets: right after the helmet's number
            from . import nfl2k5_helmet_types as helmet_types
            for name, va, retail, _ in helmet_types.sites(0x14DA000):
                self.reserve(va, len(retail), owner, "full owner site: " + name)
        if owner == "nfl2k5_snow_ground":  # b81 snow on the field: two calls and the stock flake loop's head
            from . import nfl2k5_snow_ground as ground
            for label, va, stock, *_rest in ground.HOOKS:
                self.reserve(va, len(stock), owner, "full owner site: " + label)
            self.reserve(ground.SWEEP_VA, 8 * (ground.LINES + ground.NUMBERS), owner, "full owner site: snow_ground_sweep")
        if owner == "nfl2k5_rain_snow":  # b81 rain and snow: its two calls and two jumps
            from . import nfl2k5_rain_snow as weather
            for label, va, stock, _name, _op in weather.HOOKS:
                self.reserve(va, len(stock), owner, "full owner site: " + label)
        if owner == "nfl2k5_offset_toss":
            from . import nfl2k5_offset_toss as toss
            self.reserve(toss.SITE, len(toss.RETAIL), owner, "full owner site")
        if owner in ("nfl2k5_backfield_cards", "nfl2k5_gadget_proof", "nfl2k5_offset_toss", "nfl2k5_rain_snow", "nfl2k5_snow_ground", "nfl2k5_xbe_space", "nfl2k5_camera", "nfl2k5_dynamic_kickoff_relocated", "nfl2k5_scorebug_runtime", "nfl2k5_music_metadata", "nfl2k5_momentum", "nfl2k5_defensive_try", "nfl2k5_zone_drop", "nfl2k5_roster_storage", "nfl2k5_coverage_slider", "nfl2k5_scramble_tuning", "nfl2k5_music_playlist", "nfl2k5_practice_squad_screen", "nfl2k5_abilities_runtime", "nfl2k5_qb_spy", "nfl2k5_calendar_engine", "nfl2k5_read_option_runtime", "nfl2k5_franchise_2026", "nfl2k5_senior_bowl", "nfl2k5_guardian_overlay", "nfl2k5_my_career", "nfl2k5_screen_hooks", "nfl2k5_seven_on_seven", "nfl2k5_seven_on_seven_book", "nfl2k5_module_loader", "nfl2k5_roster_arena_growth", "nfl2k5_franchise_autosave", "nfl2k5_coverage_trail", "nfl2k5_deep_zone", "nfl2k5_playbook_pair", "nfl2k5_weekly_prep", "nfl2k5_cpu_money_downs", "nfl2k5_accelerated_clock", "nfl2k5_franchise_edit_player", "nfl2k5_k128", "nfl2k5_letter_grades", "nfl2k5_period_goalposts", "nfl2k5_honors", "nfl2k5_coach_ai", "nfl2k5_cpu_third_down", "nfl2k5_draft_picks", "nfl2k5_hback", "nfl2k5_team_ratings") and space.status(after) == "applied":
            # Owners that can also run on a retail-space image (seven-on-seven in the
            # gate composition, before the allocator) have no allocator reservations
            # yet; the allocator's planned pages lie outside that image's mapping.
            from . import nfl2k5_xbe_space as space
            for reservation in space.reservations(after):
                # The preset and the dormant-owner probe can assign different
                # offsets within the same owned pages. Keep their byte writes
                # covered here; publish named children from the final layout.
                if reservation["basis"].startswith("named "):
                    continue
                self.reserve(int(reservation["start"], 0), reservation["size"],
                             reservation["owner"], reservation["basis"])
        if owner == "nfl2k5_indicator_names":
            # nm1 receipts use code[] rather than edits[]. Reserve exactly the
            # verified native sites of the style this call installed (nl1: scorebug
            # writes all three, retail_persistent the two collector sites, retail
            # none), including bytes unchanged from retail. The dormant union's
            # scorebug call still reserves all three.
            style = receipt.get("style", "scorebug") if isinstance(receipt, dict) else "scorebug"
            style_edits = getattr(module, "style_edits", None)
            for va, _before, expected, label in (style_edits(style) if style_edits else module.code_edits()):
                if post_image.read(va, len(expected)) != expected:
                    raise OracleError("indicator-name declared site differs from generated code")
                self.reserve(va, len(expected), owner, "declared edit: " + label)
        if not runs:
            return
        # Include bytes in declared sites that happen to equal retail, plus cave
        # capacity beyond today's generated instructions. Diff runs alone cannot
        # reserve a zero-initialized variable or the unchanged first cave byte.
        for name, va in vars(module).items():
            if not isinstance(va, int) or not name.endswith("_VA"):
                continue
            stem = name[:-3]
            if "CAVE" in stem or stem in ("HOST", "STUB"):
                size = getattr(module, stem + "_SIZE", None)
                if isinstance(size, int) and size > 0:
                    self.reserve(va, size, owner, "declared capacity: " + name)
        for edit in receipt.get("edits", []):
            if not isinstance(edit, dict):
                continue
            size = edit.get("bytes", edit.get("size"))
            if not isinstance(size, int):
                value = edit.get("after")
                if isinstance(value, str):
                    try:
                        size = len(bytes.fromhex(value))
                    except ValueError:
                        continue
            va = edit.get("va")
            if va is not None:
                va = int(va, 0) if isinstance(va, str) else va
            elif "file_offset" in edit:
                off = edit["file_offset"]
                off = int(off, 0) if isinstance(off, str) else off
                va = post_image.va_for_offset(off)
            if isinstance(va, int) and isinstance(size, int) and size > 0:
                if owner == "nfl2k5_camera" and edit.get("label") == "owned_camera_wrappers":
                    allocation = module.allocation(after)
                    if allocation is None or (va, size) != (allocation["va"], allocation["size"]):
                        raise OracleError("camera wrapper receipt differs from its named allocation")
                # An owner's write into its own named allocation is published from the
                # FINAL layout by finish(); the dormant-owner probe can place the same
                # owner at a different offset, so a declared edit inside a grown page
                # would pin a stale address (the camera owner's wrapper slot did).
                if any(r["va"] <= va < r["va"] + r["size"] for r in grown_regions if not r.get("music")):
                    continue
                self.reserve(va, size, owner, "declared edit: " + str(edit.get("label", "site")))
        if owner == "nfl2k5_season_length":
            for group in receipt.get("groups", ()):   # b81 integration: the repairs' receipts name no groups
                subowner = {"playoffs_14": "nfl2k5_playoffs14", "preseason": "nfl2k5_preseason"}.get(group, owner)
                for site in module.group_sites(group):
                    self.reserve(site.va, site.size, subowner, "season group site: " + site.label)

    def wrapper(self, module: ModuleType, name: str):
        original = getattr(module, name)

        @functools.wraps(original)
        def observe(*args, **kwargs):
            result = original(*args, **kwargs)
            # b82: two areas of the menus (the scores under the scorebar, NFL Moments) give the program back alone, without a
            # receipt; unobserved, their calls stopped the run at its end (0x63006, 0x646BB, 0xA2960, ...; 12/25)
            after, receipt = result if isinstance(result, tuple) and len(result) == 2 else (result, None)
            if (args and isinstance(args[0], bytes) and args[0][:4] == b"XBEH"
                    and isinstance(after, bytes) and after[:4] == b"XBEH"):
                self.observe(module, name, args[0], after, receipt if isinstance(receipt, dict) else {})
            return result

        return observe

    def finish(self, final: bytes):
        if len(final) > len(self.covered):
            raise OracleError("unattributed final XBE growth")
        missing = [a for a, b in changed_runs(self.retail, final, allow_append=True) if not all(self.covered[a:b])]
        if missing:
            raise OracleError(f"unattributed final XBE changes, {len(missing)} in all, at {[hex(a) for a in missing[:60]]}")
        # Shared-page runtime storage is intentionally reserved even though zero
        # initialization makes it invisible to any offline diff.
        from . import nfl2k5_seven_on_seven as seven, nfl2k5_uniform_choice as uniform
        from . import nfl2k5_playoffs14 as playoffs
        from . import nfl2k5_boot_logo as logo
        self.reserve(seven.FLAG_VA, 1, "nfl2k5_seven_on_seven", "runtime byte, zero at retail; module declaration")
        for name in ("HOME_FLIP_VA", "AWAY_FLIP_VA", "AWAY_VALUE_VA"):
            self.reserve(getattr(uniform, name), 4, "nfl2k5_uniform_choice", "runtime dword: " + name)
        self.reserve(playoffs.LAST7_VA, 4, "nfl2k5_playoffs14", "runtime saved seed dword: LAST7_VA")
        self.reserve(logo._fields(final)[0], logo.LOGO_SIZE, "nfl2k5_boot_logo", "complete relocated loader bitmap")
        from . import nfl2k5_xbe_space as space
        if space.status(final) == "applied":
            for reservation in space.reservations(final):
                self.reserve(int(reservation["start"], 0), reservation["size"],
                             reservation["owner"], reservation["basis"])
        from . import nfl2k5_weather_haze as weather_haze
        if weather_haze.status(final) == "applied":
            for reservation in weather_haze.reservations(final):
                self.reserve(int(reservation["start"], 0), reservation["size"],
                             reservation["owner"], reservation["basis"])
        # b82: the Majestic 13 venue's six in-place sites (and the fifth franchise Super Bowl's venue code when that
        # switch is on, as the probe below sets it); no cave, no runtime space
        from . import nfl2k5_majestic13_xbe as majestic13_xbe
        if majestic13_xbe.status(final) == "applied":
            for reservation in majestic13_xbe.reservations(final):
                self.reserve(int(reservation["start"], 0), reservation["size"],
                             reservation["owner"], reservation["basis"])
        from . import nfl2k5_practice_places as practice_places  # b81: the match loader's call (its two owners are rows above)
        if practice_places.status(final) == "applied":
            self.reserve(practice_places.SITE_VA, len(practice_places.SITE_RETAIL), practice_places.OWNER,
                         "pinned 5-byte call in the match loader, sent through the practice page")
        from . import nfl2k5_practice_club_lock as club_lock  # b81: four calls of the practice Team Select screen
        if club_lock.status(final) == "applied":
            for name, start, size in club_lock.PAGE.site_spans():
                self.reserve(start, size, club_lock.OWNER, f"pinned 5-byte call {name}, sent through the club lock's page")
        from . import nfl2k5_two_minute_drill as drill  # b81: the drill's calls, checks and the Game Modes row pointer
        if drill.status(final) == "applied":
            for name, start, size in drill.PAGE.site_spans():
                self.reserve(start, size, drill.OWNER, f"pinned site {name} of the 2-Minute Drill")
        from . import nfl2k5_broadcast_look as broadcast_look  # b81: every place of the four pieces of the broadcast look
        for reservation in broadcast_look.reservations(final):
            self.reserve(int(reservation["start"], 0), reservation["size"], reservation["owner"], reservation["basis"])
        from . import nfl2k5_menu_areas as menu_areas  # b82: every place of the areas of the menus
        for reservation in menu_areas.reservations(final):
            self.reserve(int(reservation["start"], 0), reservation["size"], reservation["owner"], reservation["basis"])
        from . import nfl2k5_new_league as new_league  # b82: the two pointers of the new league page
        for name, start, before, _after in new_league.installed_sites(final):
            self.reserve(start, len(before), new_league.OWNER, f"pointer of the MyNFL Options page: {name}")
        from . import nfl2k5_open_catch as open_catch  # b81: the first instruction of the two routines it takes over
        if open_catch.status(final) == "applied":
            for name, start, before, _after in open_catch.sites():
                self.reserve(start, len(before), open_catch.OWNER, "open receiver's catch: " + name)
        from . import nfl2k5_qb_break as qb_break  # b81: the last jump of the quarterback's sure tackle
        if qb_break.status(final) == "applied":
            for name, start, before, _after in qb_break.sites():
                self.reserve(start, len(before), qb_break.OWNER, "quarterback's broken tackle: " + name)
        from . import nfl2k5_overturn_log as overturn_log  # hotfix 81.1: the overturn's one booking call
        if overturn_log.status(final) == "applied":
            for name, start, before, _after in overturn_log.sites():
                self.reserve(start, len(before), overturn_log.OWNER, "overturned ruling booked to the reviewed play: " + name)
        from . import nfl2k5_suggested_call as suggested_call  # hotfix 81.2: three calls of the defense's call screen
        if suggested_call.status(final) == "applied":
            for name, start, before, _after in suggested_call.sites():
                self.reserve(start, len(before), suggested_call.OWNER, "the coach's suggested defense on its own page: " + name)
        from . import nfl2k5_career_starter as career_starter  # hotfix 81.2: the playbook loader's call
        if career_starter.status(final) == "applied":
            for name, start, before, _after in career_starter.sites():
                self.reserve(start, len(before), career_starter.OWNER, "a healthy first MyPlayer starts: " + name)
        from . import nfl2k5_fantasy_pool as fantasy_pool  # hotfix 81.2: the fantasy draft's start, its two fillers and its end
        if fantasy_pool.status(final) == "applied":
            for name, start, before, _after in fantasy_pool.sites():
                self.reserve(start, len(before), fantasy_pool.OWNER, "a fantasy draft keeps every man of the league: " + name)
        # b82 7c: the venue's own light rig, its three 5-byte selector hooks (its page is the allocator's row above)
        from . import nfl2k5_majestic13_rig as majestic13_rig
        if majestic13_rig.status(final) == "applied":
            hooks = {va for _label, va, _retail, _offset in majestic13_rig.sites_for(final)}
            for reservation in majestic13_rig.reservations(final):
                if int(reservation["start"], 0) in hooks:
                    self.reserve(int(reservation["start"], 0), reservation["size"],
                                 reservation["owner"], reservation["basis"])
        from . import nfl2k5_number_kerning as number_kerning  # b76-k2: in-place number binder, no cave
        if "applied" in (number_kerning.status(final), number_kerning.spacing_status(final)):
            for reservation in number_kerning.reservations(final):
                self.reserve(int(reservation["start"], 0), reservation["size"],
                             reservation["owner"], reservation["basis"])
        from . import nfl2k5_officials_faces as officials_faces  # b81: in-place face choice of the officials, no cave
        if officials_faces.status(final) == "applied":
            for reservation in officials_faces.reservations(final):
                self.reserve(int(reservation["start"], 0), reservation["size"],
                             reservation["owner"], reservation["basis"])
        from . import nfl2k5_rookie_faces as rookie_faces  # b778-rh1: in-place rewrite of retail code, table and string
        if rookie_faces.xbe_status(final) == "applied":
            for reservation in rookie_faces.reservations(final):
                self.reserve(int(reservation["start"], 0), reservation["size"],
                             reservation["owner"], reservation["basis"])
        from . import nfl2k5_alien_prospect as alien_prospect  # b778-ee1/ee2: in-place coin-block rewrite, 6 hooks, string
        if alien_prospect.xbe_status(final) == "applied":
            for reservation in alien_prospect.reservations(final):
                self.reserve(int(reservation["start"], 0), reservation["size"],
                             reservation["owner"], reservation["basis"])
        from . import nfl2k5_team_number_scale as number_scale  # b776-ns1: late allocator owner + its hook
        if number_scale.status(final) == "applied":
            for reservation in number_scale.reservations(final):
                if reservation["basis"].startswith("pinned live"):   # the allocation itself comes from the space rows
                    self.reserve(int(reservation["start"], 0), reservation["size"],
                                 reservation["owner"], reservation["basis"])
        from . import nfl2k5_modern_color as modern_color
        if modern_color.status(final) == "applied":
            for reservation in modern_color.reservations(final):
                self.reserve(int(reservation["start"], 0), reservation["size"],
                             reservation["owner"], reservation["basis"])
        from . import nfl2k5_team_names_2026 as team_names
        if team_names.xbe_status(final) == "applied":
            for reservation in team_names.xbe_reservations(final):
                self.reserve(int(reservation["start"], 0), reservation["size"],
                             reservation["owner"], reservation["basis"])
        elif team_names.xbe_status(final, keep_washington=True) == "applied":
            # b81 stream-redskins: a kept-Washington build writes a subset of the same in-place sites.
            for reservation in team_names.xbe_reservations(final, keep_washington=True):
                self.reserve(int(reservation["start"], 0), reservation["size"],
                             reservation["owner"], reservation["basis"])
        from . import nfl2k5_kick_meter_2026 as kick_meter  # b76-km: the wind digits' font lookup
        if kick_meter.xbe_status(final) == "applied":
            for reservation in kick_meter.xbe_reservations(final):
                self.reserve(int(reservation["start"], 0), reservation["size"],
                             reservation["owner"], reservation["basis"])
        from . import nfl2k5_modern_goalposts as goalposts  # b77-v1: the upright lines and collision top
        if goalposts.xbe_status(final) == "applied":
            for reservation in goalposts.xbe_reservations(final):
                self.reserve(int(reservation["start"], 0), reservation["size"],
                             reservation["owner"], reservation["basis"])
        from . import nfl2k5_stadium_sun as stadium_sun  # b81: day shadows by stadium number, the field shadow's shader words
        for reservation in stadium_sun.xbe_reservations(final):
            self.reserve(int(reservation["start"], 0), reservation["size"], reservation["owner"], reservation["basis"])
        # b76-fc3: the 2026 franchise economy (off in the presets) owns its guarded windows whole, and with the practice
        # squad it chains the CPU roster-fill entry: both shared spans belong to the composition module (fc3's
        # bounded revalidation reserved the same rows).
        from . import nfl2k5_franchise_economy as economy
        from . import nfl2k5_practice_squad as squad
        from . import nfl2k5_roster_fill_composition as fill
        if economy.status(final) == "applied":
            for site in economy.sites():
                self.reserve(site.va, len(site.patched), "nfl2k5_franchise_economy", "full owner site")
            self.reserve(economy.TRADE_CALL, len(economy.TRADE_RETAIL), "nfl2k5_franchise_economy",
                         "the computer's trades leave MyPlayer alone (beside MyCareer)")
            if squad.status(final) == "applied":
                self.reserve(fill.ENTRY, 6, "nfl2k5_roster_fill_composition", "shared roster-fill entry")
                self.reserve(fill.CONTINUATION, len(fill.CHAIN), "nfl2k5_roster_fill_composition",
                             "shared roster-fill continuation")
        from . import nfl2k5_team_building as team_building  # b81: whole windows and both branches, padding included
        if team_building.status(final) == "applied":
            for va, blob in team_building._code().WINDOWS.items():
                self.reserve(va, len(blob), "nfl2k5_team_building", "full owner window")
            for va in (team_building.HEAD_CALL_VA, team_building.WISH_JUMP_VA):
                self.reserve(va, 5, "nfl2k5_team_building", "retargeted draft-AI branch")
            # b81 #45: the free-agency day calls (the stage action's and the free-agency screen's three), to the pace
            # page's day entry (the pages themselves are the allocator's row for nfl2k5_team_building_pace)
            for va in team_building.DAY_CALL_SITES:
                self.reserve(va, 5, "nfl2k5_team_building", "free-agency day call to the pace page")
        # Preserve the whole shared host, including alignment padding between owners.
        self.reserve(0xB4A60, 16, "nfl2k5_penalties", "shared host allocation including stub padding")
        self.reserve(0xB4A70, 32, "nfl2k5_prospect_names", "shared host allocation")
        self.reserve(0x2BA840, 32, "nfl2k5_position_pools", "complete helper allocation including trailing padding")
        # b81 triage T: the economy's rank memo, written only where team building is not installed (never in this union;
        # in a build with the economy and without team building): the day routine's entry (6 B) and padding (11 B), the
        # two rating calls and the pieces (inside the economy's own windows, reserved whole above), and its day pointer
        # in retail .bss (runtime only, invisible to a byte diff). reserve_unowned: another owner's byte there fails.
        if economy.status(final) == "applied":
            for va, data in economy.rank_memo_sites():
                self.reserve_unowned(va, len(data), "nfl2k5_franchise_economy", "rank memo site (without team building)")
            self.reserve_unowned(economy.MEMO_STATE_VA, 4, "nfl2k5_franchise_economy", "rank memo day pointer (.bss)")
        # Review (12/10): the fixed sites of the owners neither build here records (declared_owner_sites).
        self.reserve_declared_sites()
        unique ={(s["start"], s["end"], s["owner"], s["basis"]): s for s in self.spans}
        return sorted(unique.values(), key=lambda s: (int(s["start"], 0), int(s["end"], 0), s["owner"], s["basis"]))


def unreserved_changes(retail: bytes, built: bytes, spans) -> list[tuple[int, int]]:
    """[start, end) VA runs where ``built`` differs from retail and no span covers the byte.

    Compared in VA space: the headers by offset, each section by its VA; bytes past retail's file data (or outside its
    mapping) read as zero, as the loader fills them. Raw padding between sections is not mapped and never compared."""
    def mapped(data):
        image = XbeImage(data)
        return [(image.base, data[:image.headers_size])] + [
            (s.start, data[s.raw:s.raw + min(s.raw_size, s.size)]) for s in image.sections if s.raw_size]
    old_rows = sorted(mapped(retail))
    covered = []
    for lo, hi in sorted((int(s["start"], 0), int(s["end"], 0)) for s in spans):
        if covered and lo <= covered[-1][1]:
            covered[-1][1] = max(covered[-1][1], hi)
        else:
            covered.append([lo, hi])
    starts = [lo for lo, _hi in covered]
    runs = []
    for va, data in mapped(built):
        old = bytearray(len(data))
        for rva, rdata in old_rows:
            lo, hi = max(va, rva), min(va + len(data), rva + len(rdata))
            if lo < hi:
                old[lo - va:hi - va] = rdata[lo - rva:hi - rva]
        for a, b in changed_runs(bytes(old), data):
            runs.append((va + a, va + b))
    missing = []
    for a, b in sorted(runs):
        at = a
        while at < b:
            i = bisect.bisect_right(starts, at) - 1
            if i >= 0 and covered[i][1] > at:
                at = min(b, covered[i][1])
                continue
            stop = min(b, starts[i + 1]) if i + 1 < len(starts) else b
            if missing and missing[-1][1] == at:
                missing[-1] = (missing[-1][0], stop)
            else:
                missing.append((at, stop))
            at = stop
    return missing


def source_fingerprints() -> dict[str, str]:
    # Include the stack dispatcher, preset, and all NFL2K5 writer/helper sources.
    # Exclude this analysis tool to avoid its own release manifest hashing cycle.
    paths = [ROOT / "mod_editor/core/mod_build.py"]
    paths += list((ROOT / "mod_editor/core").glob("nfl2k5_*.py"))
    paths += list((ROOT / "tools").glob("nfl2k5_*.py"))
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(paths) if not p.name.startswith("nfl2k5_cave_")}


def stack_extent(final: XbeImage, spans) -> int:
    """The stack image size the manifest declares: the final stack's own size, or more when a recorded span lies past it.

    b780: the larger probe compositions (the grown kickoff, the complete owner union) grow the v4 pool past the final
    stack's end (spans to 0x1525000 against a final image ending at 0x1510000), and the loader refuses any span past the
    declared size ("invalid reserved span"). The extent is page aligned and never smaller than the final image."""
    highest = max((int(row["end"], 0) for row in spans), default=final.base)
    return max(final.image_size, -(-(highest - final.base) // 0x1000) * 0x1000)


def check_loadable(document: dict, retail: bytes) -> None:
    """Refuse to hand out a manifest the oracle's own loader rejects (b780: three regenerations wrote one)."""
    from .nfl2k5_cave_oracle import ReservationManifest  # noqa: PLC0415
    ReservationManifest(document, XbeImage(retail))


def build_manifest(retail: bytes, xiso: Path, *, work_dir: Path, progress=None, synthetic_owner_bytes=0) -> dict:
    """Actual experimental image build plus the dormant seven-on-seven owner.

    The source disc is read-only. Only the temporary target is passed to studio
    writers. Temporary image and proprietary build receipts are not exported.
    """
    if hashlib.sha256(retail).hexdigest() != RETAIL_SHA256:
        raise OracleError("manifest generation requires the pinned USA retail XBE")
    from . import mod_build as build, nfl2k5_throw_tuning as tt
    from . import nfl2k5_position_pools as pools, nfl2k5_season_length as season
    from . import nfl2k5_seven_on_seven as seven
    from . import nfl2k5_seven_on_seven_book as seven_book
    from . import nfl2k5_xbe_space as space, nfl2k5_dynamic_kickoff_relocated as relocated
    from . import nfl2k5_scorebug_runtime as runtime, nfl2k5_scorebug_ingame as scorebug_ingame
    from . import nfl2k5_music_metadata as music
    from . import nfl2k5_momentum as momentum
    from . import nfl2k5_defensive_try as defensive_try, nfl2k5_zone_drop as zone_drop
    from . import nfl2k5_roster_storage as roster_storage
    from . import nfl2k5_coverage_slider as coverage, nfl2k5_scramble_tuning as scramble
    from . import nfl2k5_throw_arc as flight
    from . import nfl2k5_music_playlist as playlist
    from . import nfl2k5_practice_squad_screen as practice_screen
    from . import nfl2k5_practice_squad as ps, nfl2k5_franchise_practice as fp
    from . import nfl2k5_practice_reserves as pr
    from . import nfl2k5_abilities_runtime as abilities
    from . import nfl2k5_qb_spy_runtime as qb_spy
    from . import nfl2k5_calendar_engine as calendar
    from . import nfl2k5_read_option_runtime as read_option
    from . import nfl2k5_franchise_2026 as franchise_2026
    from . import nfl2k5_senior_bowl as senior_bowl
    from . import nfl2k5_animation_xbe as animation_xbe
    from . import nfl2k5_guardian_overlay as guardian
    from . import nfl2k5_my_career_mode as my_career, nfl2k5_crib_reclaim as crib_reclaim
    # Includes defensive_try's scale-out stat code/RO requests, atomically
    # installed by the existing defensive_try entry in both owner lists below.
    from . import nfl2k5_screen_hooks as screen_hooks
    from . import nfl2k5_roster_arena_growth as arena_growth
    from . import nfl2k5_franchise_autosave as autosave
    from . import nfl2k5_coverage_trail as coverage_trail
    from . import nfl2k5_helmet_finish as helmet_finish
    from . import nfl2k5_weather_haze as weather_haze
    from . import nfl2k5_number_kerning as number_kerning
    from . import nfl2k5_officials_faces as officials_faces  # b81: applied by the modern_officials image step
    from . import nfl2k5_modern_color as modern_color
    from . import nfl2k5_coin_defer as coin_defer
    from . import nfl2k5_decided_clock as decided_clock
    from . import nfl2k5_cpu_scrambles as cpu_scrambles
    from . import nfl2k5_deep_zone as deep_zone
    from . import nfl2k5_playbook_pair as playbook_pair
    from . import nfl2k5_weekly_prep as weekly_prep
    from . import nfl2k5_coach_ai as coach_ai
    from . import nfl2k5_moment_coaches as moment_coaches
    from . import nfl2k5_moment_context as moment_context  # b775 mo2
    from . import nfl2k5_moment_booth as moment_booth  # b776 sbc
    from . import nfl2k5_cpu_qb_reads as cpu_qb_reads, nfl2k5_db_ball_play as db_ball_play  # b776-ai2: late CPU AI owners
    from . import nfl2k5_team_number_scale as number_scale  # b776-ns1 (int2): observed on the late-owner probe copy
    from . import nfl2k5_run_blocking as run_blocking  # b777-ol1: after the jersey number sizes, observed on the same probe copy
    from . import nfl2k5_pass_protection as pass_protection  # b778-pr1: before the module loader, observed on the same probe copy
    from . import nfl2k5_preseason_warning as preseason_warning  # b779-rc1: the 16-byte warned flag, observed on the same probe copy
    from . import nfl2k5_pass_rush_stats as pass_rush_stats  # b779-st1 (int1): after pass protection, observed on the same probe copy
    from . import nfl2k5_sim_rb_injuries as sim_rb_injuries  # b779-sim2 (int1): a late owner, observed on the same probe copy
    from . import nfl2k5_backfield_cards as backfield_cards
    from . import nfl2k5_gadget_play as gadget_play  # beta 81 Q62: observed by the preset build and on the late-owner copy
    from . import nfl2k5_offset_toss as offset_toss
    from . import nfl2k5_rain_snow as rain_snow, nfl2k5_snow_ground as snow_ground  # b81: installed by the observed Experimental build and on the late-owner copy
    from . import nfl2k5_franchise_ownership as franchise_ownership
    from . import nfl2k5_injured_reserve as injured_reserve  # b780 IR1: modern injured reserve, the last late owner, same probe copy
    from . import nfl2k5_lineup_roles as lineup_roles  # b780 sub1: the situational lineup roles, observed on the same probe copy
    from . import nfl2k5_sim_realism as sim_realism  # b779-sim2 r4-6 (int1): the last late owner, observed on the same probe copy
    from . import nfl2k5_sim_qb_injuries as sim_qb_injuries
    from . import nfl2k5_qb_room as qb_room  # b81 qb34: installed by the observed Experimental build (its preset selects it)
    from . import nfl2k5_modern_numbers as modern_numbers  # b81 modern numbers: the same (its fixed page)
    from . import nfl2k5_sim_outcomes as sim_outcomes  # b81 game outcomes: installed with Simulated season realism
    from . import nfl2k5_helmet_side_numbers as helmet_sides  # b81 helmet-sides: the same (the last late owner)
    from . import nfl2k5_classic_crowd as classic_crowd  # b81-seamen: its fixed page, observed on the preset build
    from . import nfl2k5_cpu_trades as cpu_trades  # b81 trades-all: installed by the observed Experimental build (it follows the room)
    # b81 sportscenter: every 128 MB scale-out build (review S1)
    from . import nfl2k5_sportscenter_news as sportscenter_news
    from . import nfl2k5_coach_carousel as coach_carousel  # b780-c6: the coaching carousel, the last late owner, same probe copy
    from . import nfl2k5_standings_records as standings_records  # b780-j1: Team Standings records, the last late owner, observed on the same probe copy
    from . import nfl2k5_cpu_passer_iq as cpu_passer_iq  # b780 a-passer: the last late owner, observed on the same probe copy
    from . import nfl2k5_cpu_clock2 as cpu_clock2  # b780 b-clock: modern CPU clock management, observed on the same probe copy, last
    from . import nfl2k5_runner_vision as runner_vision  # b780 cv2-runner: after sim_realism, observed on the same probe copy
    from . import nfl2k5_dive_window as dive_window  # b780-cv3: after sim realism (LATE_OWNERS order), observed on the same probe copy
    from . import nfl2k5_catch_snap_limit as catch_snap_limit  # b780-cv4: defender catch snap limit, the last late owner, observed on the same probe copy
    from . import nfl2k5_speed_threshold as speed_threshold  # b780-cv5: speed separation, the last late owner, observed on the same probe copy
    from . import nfl2k5_protection_calls as protection_calls  # b780 p1-slide: the last late owner, observed on the same probe copy
    from . import nfl2k5_intro_autoskip as intro_autoskip  # b780-mem1: the intro auto-skip (late tail owner), observed on the same probe copy
    from . import nfl2k5_scramble_blocking as scramble_blocking  # b780-int: cv7 (off in every preset), observed on the probe copy
    from . import nfl2k5_qb_accuracy as qb_accuracy  # b777-qb3: observed on the same late-owner probe copy, last
    from . import nfl2k5_formation_art_spacing as art_spacing  # b777-tp1: observed on the same probe copy
    from . import nfl2k5_force_out as force_out  # b778-fo1: observed on the same probe copy
    from . import nfl2k5_ball_carrier_ai as ball_carriers  # b778-ai5: observed on the same probe copy
    from . import nfl2k5_star_career as star_career  # b778-st2: observed on the same probe copy
    from . import nfl2k5_practice_injuries as practice_injuries  # b778-pi1: observed on the same probe copy
    from . import nfl2k5_star_retention as star_retention  # b778-fa1: observed on the same probe copy
    from . import nfl2k5_inbox_standings as inbox_standings  # b778-pc3: existing descriptor pointer only
    from . import nfl2k5_rookie_faces as rookie_faces  # b778-rh1: in-place generator rewrite + string, observed
    from . import nfl2k5_alien_prospect as alien_prospect  # b778-ee1: in-place generator + builder hooks, observed
    from . import nfl2k5_team_sleeves as team_sleeves  # b778-sl1: the in-place sleeve binding-table flag
    from . import nfl2k5_sportscenter_lineup as sportscenter_lineup  # sc2: existing native routine, no allocation
    from . import nfl2k5_draft_clock as draft_clock  # b778-dr1: observed on the same probe copy
    from . import nfl2k5_weekly_progression as weekly_progression  # b778-pg1: observed on the same probe copy
    from . import nfl2k5_player_progress_screen as player_progress  # b778-pg2: observed on the same probe copy
    from . import nfl2k5_franchise_footer as franchise_footer  # b780 j23: observed on its own disposable copy
    from . import nfl2k5_history as franchise_history_capture  # b780 j23: on the footer host's disposable copy
    from . import nfl2k5_contract_college_guard as contract_guard  # b778-cr1: observed on the same probe copy
    from . import nfl2k5_sim_cb_tackles as sim_cb_tackles  # b778-cb1: observed on the same probe copy
    from . import nfl2k5_clock_led as clock_led  # b778-sd4: observed on the same probe copy
    from . import nfl2k5_draft_picks as draft_picks, nfl2k5_hback as hback
    from . import nfl2k5_team_ratings as team_ratings
    from . import nfl2k5_indicator_names as indicator_names
    from . import nfl2k5_letter_grades_attributes as attributes
    from . import nfl2k5_cpu_money_downs as money_downs
    from . import nfl2k5_accelerated_clock as accelerated_clock
    from . import nfl2k5_franchise_edit_player as edit_player
    from . import nfl2k5_camera as camera
    from . import nfl2k5_espn25_rosters as espn25
    from . import nfl2k5_lineman_rating as lineman
    from . import nfl2k5_elbow_options as elbow
    from . import nfl2k5_music_policy as music_policy
    from . import nfl2k5_historic_teams_quick_game as historic_quick_game
    from . import nfl2k5_era_rules as era_rules
    from . import nfl2k5_stock_books as stock_books
    from . import nfl2k5_moment_venues as moment_venues
    from . import nfl2k5_classic_teams as classic_teams
    from . import nfl2k5_espn25_more_moments as more_moments
    from . import nfl2k5_anniversary_kickoff as anniversary_kickoff
    from . import nfl2k5_widescreen_menus as widescreen_menus
    from . import nfl2k5_team_logo_swap as team_logo_swap  # b76-pf P1
    from . import nfl2k5_k128 as k128
    from . import nfl2k5_letter_grades as letter_grades  # b77-f4
    from . import nfl2k5_letter_grades_progress as letter_grades_progress  # b77-f4b
    from . import nfl2k5_period_goalposts as period  # b77-v1b: the late allocator owner of the period uprights
    from . import nfl2k5_honors as honors  # b772-i3: in the union so the later coach AI owner lands where builds put it
    from . import nfl2k5_champions as champions  # b780-b13: installed inside honors.apply, observed as its own step below
    from . import nfl2k5_awards as awards  # b81 awards: installed inside honors.apply, observed as its own step below
    from . import nfl2k5_team_names_2026 as team_names
    from . import nfl2k5_kick_meter_2026 as kick_meter  # b76-km: the wind digits' font lookup
    from . import nfl2k5_modern_goalposts as goalposts  # b77-v1: the upright lines and collision top
    from . import nfl2k5_stadium_sun as stadium_sun  # b81: day shadows by stadium number, the field shadow's shader words
    from . import nfl2k5_franchise_economy as economy  # b76-fc3: the 2026 economy, chained with the practice squad
    from . import nfl2k5_star_career as star_career  # b778-st2: rookie and career stars
    from . import nfl2k5_return_coverage as return_coverage  # b778-kr1: return coverage pursuit angles, before the module loader (int3)
    from . import nfl2k5_module_loader as module_loader  # b778-xs1: on-demand Career Home, the last late owner
    from . import nfl2k5_cpu_third_down as third_down  # b778-ai8: third-down run preference
    all_requests = space.dormant_union()
    if type(synthetic_owner_bytes) is not int or synthetic_owner_bytes < 0:
        raise OracleError("synthetic owner size must be a nonnegative integer")
    # Complete synthetic plans exercise the real executable writers without
    # asserting any current roster or trade facts. Never use these as pack data.
    synthetic_source = ["https://example.org/synthetic-cave-manifest-probe"]
    synthetic_note = "Synthetic ownership probe only; not a roster or trade claim."
    picks_plan = dict(schema=draft_picks.SCHEMA, base_season=2026, as_of="2026-10-14",
                      picks=[dict(year=year, round=round_, original_team=team, owner=team,
                                  status="retained", sources=synthetic_source, resolution=synthetic_note)
                             for year in (2027, 2028) for round_ in range(1, 8) for team in draft_picks.TEAMS])
    hback_plan = dict(schema=hback.SCHEMA, as_of="2026-10-14",
                      teams=[dict(team=team, role="H-B" if team in ("LV", "HOU") else "FB",
                                  sources=synthetic_source, resolution=synthetic_note)
                             for team in draft_picks.TEAMS])
    draft_picks.table_for(picks_plan)
    hback.mask_for(hback_plan)
    probe_requests = (("synthetic_scaleout", "code", synthetic_owner_bytes, space.PAGE),) if synthetic_owner_bytes else ()
    space.plan(all_requests + probe_requests)  # refuse before any disc build
    progress = progress or (lambda _message: None)
    xiso = xiso.resolve(strict=True)
    work_dir = work_dir.resolve(strict=True)
    if build._xbe_bytes(xiso) != retail:
        raise OracleError("disc default.xbe does not match the supplied pinned retail XBE")
    # b76-vb3: the 25th Anniversary kickoff gate carries the disc's retail special-teams data (read only).
    anniversary_tables = anniversary_kickoff.disc_tables(xiso)
    recorder = Recorder(retail)
    # New discs use the stock holder reader. Reserve the two sites we still write when upgrading
    # an older disc, using the actual supported migration and its native section checksum.
    from . import nfl2k5_punter_holder as holder
    legacy_holder, _ = holder.apply(retail)
    restored, migration = holder.use_stored_holder(legacy_holder)
    if restored != retail:
        raise OracleError("The older holder override did not restore the retail executable")
    recorder.observe(holder, "use_stored_holder", legacy_holder, restored, migration)
    # The standard preset leaves the compact save messages off. Observe the real
    # writer on a separate copy so its string slots and checksum enter the union.
    from . import nfl2k5_edition_save_notes as save_notes
    compact_text, text_receipt = save_notes.apply(retail)
    if save_notes.status(compact_text) != "applied":
        raise OracleError("Compact save messages or their references failed readback")
    recorder.observe(save_notes, "apply", retail, compact_text, text_receipt)
    for label, va, code in save_notes.DEPENDENCIES:
        recorder.reserve(va, len(code), save_notes.OWNER, "guarded string reference: " + label)
    modules = {m.__name__: m for m in vars(tt).values() if isinstance(m, ModuleType)
               and m.__name__.startswith("mod_editor.core.nfl2k5_")}
    modules[inbox_standings.__name__] = inbox_standings
    modules.update({m.__name__: m for m in (tt, pools, season, space, relocated, runtime, scorebug_ingame, music, momentum, defensive_try, zone_drop, roster_storage)})
    from . import nfl2k5_my_career_home as career_home
    from . import nfl2k5_module_loader as module_loader  # b778-xs1: on-demand Career Home (off in every preset)
    from . import nfl2k5_crib_trophy_room as crib_trophy  # b778-xs1: the Crib, Trophy Room only (in place)
    # b775-int1: the image steps' own executable writers (classic teams' Quick Game helpers, the franchise Super Bowl hosts'
    # season codes) are observed when the preset build runs them, like every other recorded writer.
    from . import nfl2k5_super_bowl_hosts as super_bowl_hosts
    modules.update({m.__name__: m for m in (franchise_footer, franchise_history_capture, camera, helmet_finish, weather_haze, number_kerning, officials_faces, stadium_sun, modern_color, coin_defer, decided_clock, cpu_scrambles, coverage, scramble, flight, playlist, practice_screen, ps, fp, pr, abilities, qb_spy, calendar, read_option, franchise_2026, senior_bowl, animation_xbe, guardian, my_career, crib_reclaim, screen_hooks, arena_growth, autosave, espn25, coverage_trail, deep_zone, seven, playbook_pair, weekly_prep, money_downs, coach_ai, third_down, edit_player, accelerated_clock, lineman, elbow, music_policy, historic_quick_game, more_moments, moment_coaches, cpu_qb_reads, db_ball_play, number_scale, run_blocking, qb_accuracy, art_spacing, force_out, practice_injuries, ball_carriers, star_retention, star_career, sportscenter_lineup, draft_clock, weekly_progression, player_progress, contract_guard, sim_cb_tackles, clock_led, anniversary_kickoff, widescreen_menus, team_logo_swap, k128, letter_grades, letter_grades_progress, period, team_names, kick_meter, goalposts, economy, coach_ai, draft_picks, hback, team_ratings, indicator_names, attributes, moment_context, moment_booth, career_home, return_coverage, pass_protection, pass_rush_stats, protection_calls, intro_autoskip, preseason_warning, sim_rb_injuries, injured_reserve, franchise_ownership, offset_toss, rain_snow, snow_ground, backfield_cards, sim_realism, coach_carousel, standings_records, cpu_clock2, runner_vision, dive_window, catch_snap_limit, module_loader, crib_trophy, classic_teams, super_bowl_hosts, rookie_faces, alien_prospect, team_sleeves)})
    for name in ("nfl2k5_scorebug_layout", "nfl2k5_scorebug_position_patch"):
        module = build._tools_module(name)
        if module is None:
            raise OracleError("required image writer unavailable: " + name)
        modules[module.__name__] = module
    hud = importlib.import_module("mod_editor.core.nfl2k5_hud_layout")
    modules[hud.__name__] = hud
    modules[sim_qb_injuries.__name__] = sim_qb_injuries
    modules[gadget_play.__name__] = gadget_play
    modules[qb_room.__name__] = qb_room
    modules[modern_numbers.__name__] = modern_numbers  # b81 modern numbers: installed by the observed preset build
    modules[sim_outcomes.__name__] = sim_outcomes  # b81 game outcomes: installed by the observed preset build
    modules[helmet_sides.__name__] = helmet_sides  # b81 helmet-sides: installed last by the observed Experimental build
    from . import nfl2k5_guardian_cap_nxt as guardian_cap_nxt  # b81 helmets: the last pool owner of the preset build
    modules[guardian_cap_nxt.__name__] = guardian_cap_nxt
    from . import nfl2k5_equipment_pieces as equipment_pieces  # b81 equipment: right after it, once it is switched on
    if equipment_pieces.available():
        modules[equipment_pieces.__name__] = equipment_pieces
    from . import nfl2k5_hair_pieces as hair_pieces  # b81 hair: the last one; its code has no hook of its own
    from . import nfl2k5_helmet_types as helmet_types  # b81 helmets: the SpeedFlex
    if helmet_types.available():
        modules[helmet_types.__name__] = helmet_types
    from . import nfl2k5_super_bowl_patch as super_bowl_patch  # b81: after the hair pieces
    if super_bowl_patch.available():
        modules[super_bowl_patch.__name__] = super_bowl_patch
    modules[classic_crowd.__name__] = classic_crowd  # b81-seamen: installed after the classic teams by the same build
    # b82: the Majestic 13 venue's executable owner, installed by its image step (mod_build "majestic13") in the observed
    # Experimental build and in the probe build
    from . import nfl2k5_majestic13_xbe as majestic13_xbe
    modules[majestic13_xbe.__name__] = majestic13_xbe
    from . import nfl2k5_majestic13_rig as majestic13_rig  # b82 7c: the venue's light rig, the same step's late owner
    modules[majestic13_rig.__name__] = majestic13_rig
    modules[cpu_trades.__name__] = cpu_trades  # b81 trades-all: right after the room in the observed Experimental build
    from . import nfl2k5_cpu_kick_range as cpu_kick_range  # b81 sim kickoff (SC3): pool owner of the same build
    modules[cpu_kick_range.__name__] = cpu_kick_range
    from . import nfl2k5_cpu_passer_rules as cpu_passer_rules  # b81: CPU quarterbacks 2026, pool owner of the same build
    modules[cpu_passer_rules.__name__] = cpu_passer_rules
    from . import nfl2k5_carrier_burst as carrier_burst  # b81: the sprint limit, behind it
    modules[carrier_burst.__name__] = carrier_burst
    from . import nfl2k5_person_runs as person_runs  # b81: easier running, behind it
    modules[person_runs.__name__] = person_runs
    from . import nfl2k5_super_bowl_sites as super_bowl_sites  # b81: Super Bowls LXVI to LXX, before the light rig
    modules[super_bowl_sites.__name__] = super_bowl_sites
    from . import nfl2k5_cpu_long_fg as cpu_long_fg  # b81 sim kickoff (SC3b): the last pool owner of the same build
    modules[cpu_long_fg.__name__] = cpu_long_fg
    from . import nfl2k5_line_play as line_play  # b81 line play: the last pool owner of the same build
    modules[line_play.__name__] = line_play
    from . import nfl2k5_sim_outcomes_r3 as sim_outcomes_r3  # b81 R3-1..R3-3: late-pool helper riding with sim_outcomes
    modules[sim_outcomes_r3.__name__] = sim_outcomes_r3
    from . import nfl2k5_sim_int_tail as sim_int_tail  # b81 sim-int-tail: rides with realism in the same build (fixed page)
    modules[sim_int_tail.__name__] = sim_int_tail
    from . import nfl2k5_rookie_caps as rookie_caps  # b81: pool owner of the same build
    modules[rookie_caps.__name__] = rookie_caps
    from . import nfl2k5_stadium_sound as stadium_sound  # b81: installed last by the observed preset build (its clips)
    modules[stadium_sound.__name__] = stadium_sound
    from . import nfl2k5_practice_places as practice_places  # b81: right before Majestic 13's rig in the same build
    modules[practice_places.__name__] = practice_places
    from . import nfl2k5_practice_club_lock as club_lock  # b81: right behind it
    modules[club_lock.__name__] = club_lock
    from . import nfl2k5_two_minute_drill as drill  # b81
    modules[drill.__name__] = drill
    from . import nfl2k5_broadcast_look as broadcast_look  # b81: the four pieces of the broadcast look, the last late owners
    modules[broadcast_look.__name__] = broadcast_look
    from . import nfl2k5_menu_areas as menu_areas  # b82: the areas of the menus, behind them
    modules.update((area.module.__name__, area.module) for area in menu_areas.AREAS if area.program)
    from . import nfl2k5_main_menu_film as film_page  # b82: the main menu's page, before the areas
    modules[film_page.__name__] = film_page
    modules[menu_areas.trophies.__name__] = menu_areas.trophies  # b82: the profile pages' trophies, a writer of their own
    from . import nfl2k5_new_league as new_league  # b82: two late owners behind the menus
    modules[new_league.__name__] = new_league
    from . import nfl2k5_open_catch as open_catch  # b81: behind the new league
    from . import nfl2k5_qb_break as qb_break  # b81: the very last late owner
    modules[open_catch.__name__] = open_catch
    modules[qb_break.__name__] = qb_break
    from . import nfl2k5_overturn_log as overturn_log  # hotfix 81.1: behind it, the last late owner
    modules[overturn_log.__name__] = overturn_log
    from . import nfl2k5_suggested_call as suggested_call  # hotfix 81.2: behind that, the last late owner
    modules[suggested_call.__name__] = suggested_call
    from . import nfl2k5_career_starter as career_starter  # hotfix 81.2: behind every other owner
    modules[career_starter.__name__] = career_starter
    from . import nfl2k5_fantasy_pool as fantasy_pool  # hotfix 81.2: behind that, the last late owner
    modules[fantasy_pool.__name__] = fantasy_pool
    from . import nfl2k5_play_calling as play_calling  # b81-playbooks: rides with the CPU coaches (fixed page)
    modules[play_calling.__name__] = play_calling
    from . import nfl2k5_coach_pick as coach_pick  # b81-playbooks: Coach's Pick, after the page (two pool requests)
    modules[coach_pick.__name__] = coach_pick
    from . import nfl2k5_moments_name as moments_name  # b81: the mode's name NFL Moments, in every build (in place)
    modules[moments_name.__name__] = moments_name
    from . import nfl2k5_run_lane as run_lane  # b81-playbooks: rides with the playbooks (in place, no space)
    modules[run_lane.__name__] = run_lane
    # b81 integration: CPU team building's windows and branches are written by the probe (team_building.apply over the
    # draft AI and the economy); its writes must be recorded under its owner (the f46b51163 regeneration stopped at
    # "unattributed final XBE changes" at its windows 0x11C150, 0x137D50, 0x1B8DA0, ...)
    from . import nfl2k5_team_building as team_building
    modules[team_building.__name__] = team_building
    # b81 sportscenter (review S1): the observed Experimental build (128 MB, scale-out) installs SportsCenter news after
    # every other executable owner; its apply is recorded under its owner, whose hook above reserves its four sites
    modules[sportscenter_news.__name__] = sportscenter_news
    from . import nfl2k5_injured_reserve_screen as ir_screen  # b81 ir-screen: rides with modern injured reserve
    modules[ir_screen.__name__] = ir_screen
    from . import nfl2k5_heavy_neck as heavy_neck  # b81: four in-place values of the body weight table
    modules[heavy_neck.__name__] = heavy_neck
    from . import nfl2k5_first_person_helmet as first_person_helmet  # b82: four places in place, visor and name
    modules[first_person_helmet.__name__] = first_person_helmet
    from . import nfl2k5_full_picture as full_picture  # b81: the camera window, in place and in the unused FUN_00066C80
    modules[full_picture.__name__] = full_picture
    from . import nfl2k5_start_screen_code as start_screen, nfl2k5_title_any_button as title_any_button  # b81: in place
    modules[start_screen.__name__] = start_screen
    modules[title_any_button.__name__] = title_any_button
    from . import nfl2k5_roster_refusals as refusals  # b81: rides with the practice squad
    modules[refusals.__name__] = refusals
    from . import nfl2k5_playing_hurt as hurt  # hf812: rides with the injured reserve repair
    modules[hurt.__name__] = hurt
    from . import nfl2k5_trade_value as value  # b81: rides with the franchise economy
    modules[value.__name__] = value
    from . import nfl2k5_trade_slots as trade_slots  # b82: in place, own option
    modules[trade_slots.__name__] = trade_slots
    fingerprints = source_fingerprints()
    with tempfile.TemporaryDirectory(prefix="nfl2k5-oracle-", dir=work_dir) as temp:
        target = (Path(temp) / "stack.xiso.iso").resolve()
        preset = dict(build.PRESETS["softdrink_experimental"])
        # b772-i3: vt1 turned coach AI on in this preset. Its late profile compile needs the SOFTDRINK league
        # roster's 2026 head coaches, which this retail-only observed build does not write, so it refused
        # ("SF: roster coach 'Dennis Erickson' differs from profile coach 'Kyle Shanahan'"). Its executable
        # owner is still installed and observed with the union below (coach_ai.apply); its PLAY profiles
        # are not executable bytes.
        preset["coach_ai"] = False
        # The preset has the ESPN marks, wipes and cards on since 12/26. They need the official logos, which a retail-only build
        # lacks, and their disc step writes the program where no wrapper sees it, so both observed builds leave them out as
        # before; the places they write are declared (declared_owner_sites).
        preset["espn_marks_2026"] = preset["espn_wipes_boards_2026"] = False
        # b772-i3: the union below also carries the honors owner (dormant_union order: honors, then coach AI). Without
        # it the late-owner placement put coach AI at honors' MyCareer-gap and RW-tail addresses (0x14E1640 /
        # 0x14BBF80) instead of the 0x14E2040 / 0x14BBF70 every real build and tests/nfl2k5_allocator_stack use.
        plan = build.BuildPlan(source=str(xiso), target=str(target), **preset)
        with ExitStack() as stack:
            # v7 requires its matching atlas. Observe its actual fixed-span
            # writer, then the runtime XBE owner after all ordinary build passes.
            for module in modules.values():
                for name in writer_names(module):
                    function = getattr(module, name, None)
                    if inspect.isfunction(function) and function.__module__ == module.__name__:
                        stack.enter_context(patch.object(module, name, recorder.wrapper(module, name)))
            # b780-b13 (b779 R2 MINOR 6): the Super Bowl champions owner is installed INSIDE honors.apply (honors.apply calls
            # champions.install), so the honors step alone attributed its bytes to honors and left its two live call sites
            # (0x2485FA stage advance, 0x116E55 season awards) without a span of their own: the retail E8 opcode byte of each
            # call never changes, so the byte diff cannot see it. Observe the install as its own step: its declared edits
            # reserve both complete 5-byte sites for nfl2k5_champions and its byte diff the two rewritten call operands.
            stack.enter_context(patch.object(champions, "install", recorder.wrapper(champions, "install")))
            # b81 awards: installed inside honors.apply too (after champions); observed as its own step for the same reason
            stack.enter_context(patch.object(awards, "install", recorder.wrapper(awards, "install")))
            # b81 integration: the 2026-season step's repairs outside apply() (SportsCenter review N3/N8's injury season
            # end, 0x21DA99 and 0x21DA75; v0.6's awards timing) write bytes too; the c071f015f regeneration stopped at
            # "unattributed final XBE changes at 0x20da75, 0x20da99" (their file offsets). Observe them as season steps.
            for name in ("repair_injury_season_end", "repair_awards_timing", "repair_owner_goal_row"):
                stack.enter_context(patch.object(season, name, recorder.wrapper(season, name)))
            # b81: the drill's apply belongs to the shared late page class, so the loop above does not see it
            stack.enter_context(patch.object(drill, "apply", recorder.wrapper(drill, "apply")))
            # b81 league-aging (review M1): an in-place aging upgrade re-derives star_career's table through refresh(),
            # outside apply() (mod_build._league_aging_upgrade); observed as a star_career step. installed_body only reads.
            stack.enter_context(patch.object(star_career, "refresh", recorder.wrapper(star_career, "refresh")))
            # b81: a step that writes only pictures reserves nothing (every real build stops if it touches the program)
            for name, why in build.PICTURES_ONLY.items():
                progress(f"Left out of the address table: {name}, {why}")
                stack.enter_context(patch.object(build, name, lambda *_args, **_kwargs: None))
            receipt = build.build(plan, progress=lambda message, *_: progress(message))
            preset_xbe = build._xbe_bytes(target)
            # The dormant-owner probe needs an XBE WITHOUT an allocator directory: an installed request
            # set is immutable, so every preset option that selects an allocator owner is turned off
            # here and the complete union is installed below by the probe itself.
            if plan.scorebug_runtime or space.status(preset_xbe) != "retail":
                target.unlink()
                progress("Building the separate dormant-owner allocation probe")
                # b76-vb3: the 25th Anniversary kickoff gate rides with the dynamic kickoff on images; keep it out of
                # the dormant build too (the probe installs it below, after the relocated kickoff it gates).
                stack.enter_context(patch.object(build, "_anniversary_kickoff_wanted", lambda _plan, _is_image: False))
                stack.enter_context(patch.object(build, "_widescreen_menus_wanted", lambda _plan, _is_image: False))
                stack.enter_context(patch.object(build, "_team_logo_swap_wanted", lambda _plan, _is_image: False))
                # b780-int: p3's audible panel lift rides with the scorebug (the probe keeps the scorebug), not with
                # the legend option; it is a late allocator owner the preset build above observed, so the
                # allocator-free probe build leaves it out (it grew the XBE there: "patch resized the XBE")
                stack.enter_context(patch.object(build, "_audible_panel_choice", lambda _plan: None))
                # b780-int: sub1's situational lineup roles ride with the SPECIAL rows (no plan flag of their own); a
                # late allocator owner the preset build above observed, so the allocator-free probe build skips its step
                # (the final regen on 28c404c17 stopped there: "During Situational lineup roles: patch resized the XBE")
                stack.enter_context(patch.object(build, "_apply_lineup_roles", lambda *_args, **_kwargs: None))
                # merge round 3: stream-art's alternate field (0x1544000) and captain patch (0x1545000) pages ride with
                # the 2026 season at 128 MB (no plan flag); each would install the scale-out on this allocator-free probe
                # image. The preset build above observed both, so the probe build skips their steps.
                stack.enter_context(patch.object(build, "_apply_alt_fields", lambda *_args, **_kwargs: None))
                stack.enter_context(patch.object(build, "_apply_captain_patches", lambda *_args, **_kwargs: None))
                # b81: without this the run of e032b2c5b stopped at its end: "unattributed final XBE changes" at 0x5BFC1,
                # 0x5C0B0, 0x5C541, 0x2AFF32 and 0x2AFFB2 (file offsets), the trade story's repair in place.
                for name in STAND_INS:
                    stack.enter_context(patch.object(build, name, lambda *_args, **_kwargs: None))
                build.build(replace(plan, camera=False, scorebug_runtime=False, xbe_space=False, kickoff_relocated=False,
                                    # The first build observed the private FONT. This probe has no sprite scene;
                                    # its executable name owner is observed separately below with the full union.
                                    indicator_names_folder="", indicator_names_style="retail",
                                    scorebug=bool(plan.scorebug or plan.scorebug_runtime),
                                    season_cap=False, calendar_engine=False, momentum=0, momentum_contact=False,
                                    defensive_try=False, zone_drop_cap=False, all_stadiums=False, coverage_slider=False,
                                    scramble_tuning=False, music_shuffle=False, music_shuffle_selection=None,
                                    practice_squad_screen=False, abilities=False, abilities_off_week=None, qb_spy=False,
                                    franchise_autosave=False, coverage_trail=False, coverage_hitch_brake=False, franchise_edit_player=False,
                                    historic_teams_quick_game=False, espn25_more_moments=False, k128_memory=False, k128_roster_heap=False, k128_early=False, letter_grades=False, honors_page=False, coach_ai=False, team_ratings=False,
                                    # b77-i2: p9 made Advanced/Experimental select Modern 2; the money-downs owner is an allocator
                                    # owner like the others here, so the probe build leaves it off and the union below installs it.
                                    cpu_money_downs="retail",
                                    # b775-int1: hs1's hair styles owner is a late allocator owner its image step installs;
                                    # the probe image must stay allocator-free (the preset build above observed it).
                                    hair_styles=False,
                                    # b776-pa2: the play art owner is a late allocator owner too; the union below installs it.
                                    play_art_routes=False,
                                    # b777 ship7: run blocking (ol1) and QB accuracy (qb3/qb4) are late allocator owners
                                    # the Experimental preset now selects; the late-owner probe copy below observes both.
                                    run_blocking=False, pass_protection=False, return_coverage=False, qb_accuracy=False,
                                    # b778-fo1: modern sideline catches, the last late owner, observed on the same copy.
                                    modern_force_out=False, cpu_ball_carriers=False, franchise_draft_clock=False, weekly_progression=False, player_progress=False, player_progress_visible=False, contract_college_guard=False, sim_cb_tackles=False, modern_clock_led=False, practice_injuries=False, module_loader=False, classic_teams=False, star_career=False,
                                    # b778-fa1: CPU clubs keep their stars, the last late owner, observed on the same copy.
                                    star_retention=False,
                                    # b779-int1: st1's pass rush stats and sim2's RB injury owner are late allocator owners too.
                                    pass_rush_stats=False, sim_rb_injuries=False, sim_realism=False, coach_carousel=False, cpu_clock2=False, cpu_clock2_overtime=False, cpu_runner_vision=False, db_dive_window=False, catch_snap_limit=False, speed_threshold=0, protection_calls=False,
                                    # b779-int1: the Experimental preset now selects the CPU QB reads owner (zone windows +
                                    # gp1's skill tiers); keep it off here so the probe copy below installs one complete set.
                                    cpu_qb_zone_windows=False, cpu_qb_recheck=False, cpu_qb_tiers=False,
                                    # b780 a-passer: CPU quarterbacks throw on time (on in Experimental), observed on the copy too.
                                    cpu_passer_iq=False, cpu_passer_rules=False, cpu_return_burst=False, cpu_catch_burst=False, cpu_run_burst=False, easier_running=False,
                                    # b780-int: the wave's other late allocator owners the Experimental preset selects (the
                                    # History screen, Team Standings records, the audible legend) or the first space pass
                                    # now reserves; the preset build above observed them, so the probe image stays
                                    # allocator-free ("allocation requests differ" otherwise).
                                    history_screen=False, standings_records=False, audible_legend=False,
                                    franchise_history=False, scramble_blocking=False,
                                    # b780 IR1: modern injured reserve (Advanced/Experimental) is observed on the copy
                                    modern_injured_reserve=False, injured_reserve_guard=False,
                                    # b780-int: MEM1's intro auto-skip (on in every preset) is a late allocator owner too; the
                                    # union below reserves it and the probe copy observes it, so the allocator-free probe build
                                    # leaves it off (the a5f08ea81 regen stopped there: "During Intro auto-skip: patch resized")
                                    intro_autoskip=False, backfield_cards=False,
                                    # b81: the Experimental preset now selects Realistic quarterback injuries, which
                                    # needs K128 and sim realism (both off here). Its fixed bank is a late allocator
                                    # owner that the separate QB probe below observes, so the probe build leaves it off.
                                    # beta 81 Q62: the gadget rule (fixed gadget slots) is observed on the late-owner copy.
                                    sim_qb_injuries=None, gadget_play=False,
                                    # b81 qb34: the preset names the quarterback room Realistic, whose needs (K128, depth
                                    # chart locks, SPECIAL rows) are off here; the preset build above observed the room's
                                    # fixed page and sites, so the allocator-free probe leaves it out.
                                    qb_room=None,
                                    # b81 helmet-sides: the side numbers need Hair styles' set E (hair styles are off
                                    # here); the preset build above observed the route-5 owner, installed last, so the
                                    # allocator-free probe leaves it off too (the 70cabc00a regeneration stopped there).
                                    helmet_side_numbers=False,
                                    super_bowl_patches=False,   # b81: likewise
                                    guardian_caps_2026=False,   # b81 helmets: likewise, it needs Hair styles
                                    # b81 trades-all: computer trades follow the quarterback option (none here, so
                                    # nothing changes); the preset build observed their fixed pages and site.
                                    cpu_trades=None,
                                    # b81 integration: modern jersey numbers follow season_2026 (on in the preset), and their
                                    # fixed page is not in the union, so installing it here grew the probe's XBE (the
                                    # a3e0a6fbc regeneration stopped there: "During the modern jersey numbers: patch resized
                                    # the XBE"); the preset build above observed the owner, so the probe leaves it clear.
                                    modern_numbers=False,
                                    # merge round 3: stream-franchise I18's Front Office delegation owner is a late
                                    # allocator owner (every preset selects it); the preset build above observed it, and
                                    # the 99d48ca21 regeneration stopped here: "During Front Office delegation (Auto Sign
                                    # and Cut): patch resized the XBE".
                                    front_office_delegation=False,
                                    # b81 (12/22): Majestic 13 (on in Experimental) needs the scale-out for its light
                                    # tables and refuses a plan without it. The preset build above observed the venue's
                                    # sites and tables; the union below installs both again.
                                    majestic13=False,
                                    # b81: late owners the preset build above observed. Any of them gives this probe the
                                    # scale-out, and the drill takes the Practice Type code the dormant 7-on-7 needs (the
                                    # b20ed9074 run stopped there: "7-on-7 practice sites are foreign").
                                    practice_places=False, two_minute_drill=False, charged_rush=False, line_reach=False,
                                    rookie_caps=False, rain_snow=False, snow_ground=False,
                                    # b81: the broadcast look's four late owners; installed below, after everything
                                    # whose code they read (the pause menu copies MyCareer's dialog entry).
                                    play_call_look=False, last_play_look=False, pause_menu_look=False, field_art_look=False,
                                    menu_look=False, field_message_look=False, player_marker_look=False, audible_panel_look=False, **dict.fromkeys(build.MENU_AREAS, False),   # b82: installed below
                                    trade_slots=False,   # b82: needs the player tables, off here; in place, recorded by the preset build above
                                    new_league_settings=False),   # b82: installed below, the last owner
                            progress=lambda message, *_: progress(message))
            owner_base = build._xbe_bytes(target)
            # All current owners, even the hidden opt-in patch, reserve their space.
            extra, _ = tt._apply_all(owner_base, None, catch_slider=False, seven_on_seven=True,
                hair_styles=plan.hair_styles, cpu_qb_reads=bool(plan.cpu_qb_recheck),
                db_ball_play=plan.db_ball_play, play_art_routes=plan.play_art_routes,
                team_number_scale=bool(plan.team_number_scale), run_blocking=plan.run_blocking, pass_protection=plan.pass_protection,
                qb_accuracy=plan.qb_accuracy, modern_force_out=plan.modern_force_out,
                practice_injuries=plan.practice_injuries, cpu_ball_carriers=plan.cpu_ball_carriers, return_coverage=plan.return_coverage,
                cpu_runner_vision=plan.cpu_runner_vision,  # b780 cv2-runner
                star_retention=plan.star_retention, star_career=plan.star_career,
                franchise_draft_clock=plan.franchise_draft_clock, weekly_progression=plan.weekly_progression,
                player_progress=plan.player_progress, contract_college_guard=plan.contract_college_guard,
                sim_cb_tackles=plan.sim_cb_tackles, modern_clock_led=plan.modern_clock_led,
                module_loader=plan.module_loader)
            build._write_xbe_bytes(target, extra)
            progress("Applying dormant seven-on-seven playbook to disposable image")
            try:
                seven_book.apply(target)
                book_note = "applied"
            except Exception as exc:  # noqa: BLE001 - the book writer wants a retail practice book; the depth-roles
                # pass (ADVANCED+) rewrites its personnel bytes first. The book carries no XBE bytes, so the
                # reservation picture is complete without it; record the refusal instead of failing the manifest.
                book_note = f"refused: {exc}"
            final = build._xbe_bytes(target)
            if final != extra:
                raise OracleError("seven-on-seven book writer unexpectedly changed XBE bytes")
            # The separate probe adds dormant owners using the complete union.
            # Observe their real pure-byte writers after every disc/XBE pass.
            # The generalized writer resolves the grown extent directly, so
            # manifest generation does not depend on the protected dispatcher.
            final, _ = ps.apply(final)
            final, _ = fp.apply(final)
            final, _ = pr.apply(final)
            allocation_base = final
            final, _ = space.apply(final, all_requests, scaleout=True)
            final, _ = seven.apply(final)
            final, _ = espn25.apply_xbe(final)
            final, _ = autosave.apply(final)
            # b780 cv1: observe the template the preset selects (the moving arrival brake shares the reservation).
            final, _ = coverage_trail.apply(final, moving_arrival_brake=bool(plan.coverage_hitch_brake))
            final, _ = deep_zone.apply(final)
            final, _ = playbook_pair.apply(final)
            final, _ = weekly_prep.apply(final)
            final, _ = money_downs.apply(final, level="modern2")
            final, _ = coach_ai.apply(final)
            final, _ = third_down.apply(final)
            final, _ = accelerated_clock.apply(final, enabled=True, minimum_seconds=20)
            final, _ = edit_player.apply(final)
            final, _ = camera.apply(final)
            final, _ = helmet_finish.apply(final, finish='matte')  # beta 66: three live branch bytes, no cave
            final, _ = weather_haze.apply(final)
            # b82: the fifth franchise Super Bowl at Majestic 13 (off in the presets): the season-index-4 venue code at
            # 0xE79548, on top of the venue's six sites the build above installed
            from . import nfl2k5_cpu_passer_rules as passer_rules, nfl2k5_carrier_burst as carrier_burst, nfl2k5_person_runs as person_runs
            final, _ = passer_rules.apply(final)     # b81: CPU quarterbacks 2026
            final, _ = carrier_burst.apply(final, returns=True, catches=True, runs=True)   # b81: the sprint limit, every choice
            final, _ = person_runs.apply(final)      # b81: easier running
            final, _ = majestic13_xbe.apply(final, franchise_super_bowl=True)
            from . import nfl2k5_super_bowl_sites as super_bowl_sites
            if super_bowl_sites.status(final) == "retail":   # b81: with an empty table (a build fills it from its own disc)
                final, _ = super_bowl_sites.apply(final, super_bowl_sites.EMPTY_TABLE)
            final, _ = majestic13_rig.apply(final)   # b82 7c: the venue's light rig (late owner, three selector hooks)
            final, _ = number_kerning.apply(final)   # b76-k2: in-place number binder and selector
            final, _ = officials_faces.apply(final)  # b81: each official his own face, one in-place site
            final, _ = team_names.apply_xbe(final)   # u3: in-place key paths, Dallas rule, menu colours
            final, _ = modern_color.apply(final)
            final, _ = coin_defer.apply(final)
            final, _ = decided_clock.apply(final)
            final, _ = cpu_scrambles.apply(final)
            final, _ = roster_storage.apply(final)
            final, _ = defensive_try.apply(final)
            final, _ = zone_drop.apply(final)
            final, _ = relocated.apply(final)
            final, _ = runtime.apply(final)
            final, _ = momentum.apply(final, momentum=100, momentum_contact=True, momentum_collisions=True, momentum_collision_level=100)
            final, _ = coverage.apply(final)
            final, _ = scramble.apply(final)
            final, _ = playlist.apply(final)
            final, _ = practice_screen.apply(final)
            final, _ = abilities.apply(final, abilities_off_week=7)
            final, _ = qb_spy.apply(final)
            final, _ = calendar.apply(final)
            final, _ = read_option.apply(final)
            final, _ = franchise_2026.apply(final)
            final, _ = senior_bowl.apply(final)
            final, _ = animation_xbe.apply(final)
            final, _ = guardian.apply(final)
            final, _ = my_career.apply(final)
            # the1wam's lineman rating (opt-in; in the ultimate recipe beside MyCareer since beta 76):
            # its overall dispatch site 0x246D60 and its wrapper cave 0x1D2400 (declared CAVE_VA/SIZE).
            final, _ = lineman.apply(final)
            # The Edit Player elbow rows (opt-in; in the ultimate recipe): four fixed handler spans.
            final, _ = elbow.apply(final)
            # The data-only music policy the ultimate recipe selects (and the gate union applies): jukebox
            # menus, every collection unlocked, jukebox UserList. Its 16 .data fields; before the metadata.
            final, _ = music_policy.apply(final, music_policy="jukebox_menus", music_unlock=True, music_userlist=True)
            final, _ = crib_reclaim.apply(final)
            final, _ = crib_trophy.apply(final)  # b778-xs1: catalog popup skipped, two shop rows removed (in place)
            final, _ = screen_hooks.apply(final)
            final, _ = arena_growth.apply(final, created_teams_extra=2)
            # b76-h1: historic teams in Quick Game (its six Team Select step calls, owned code and 16 state bytes).
            final, _ = historic_quick_game.apply(final)
            # b76-m1: 25 more moments, with the fixed probe table (the whole owned code allocation), so the
            # manifest does not depend on the moments data in data/.
            final, _ = more_moments.Probe.apply(final)
            final, _ = moment_coaches.apply(final)
            final, _ = draft_picks.apply(final, picks_plan)
            final, _ = hback.apply(final, hback_plan)
            final, _ = team_ratings.apply(final)
            final, _ = moment_context.apply(final)  # b775 mo2: Super Bowl flag and moment stats
            final, _ = moment_booth.apply(final)  # b776 sbc: Super Bowl booth welcome (hook 0x67EE6, cave 0x201D50)
            final, _ = indicator_names.apply_xbe(final)
            # b76-vb3: the 25th Anniversary kickoff gate, last over the relocated kickoff and the kick rules it gates
            # (its 20 + 8 re-pointed sites, the two formation readers, the play store, owned code and RW state).
            final, _ = anniversary_kickoff.apply(final, anniversary_tables)
            # b76-vb3 D2: widescreen menus stay 4:3 (its 5-byte call at 0x2ACA1 and 128 owned RX bytes).
            final, _ = widescreen_menus.apply(final)
            # b76-pf P1: the field swap's eighth pair (64 owned RO bytes and the loop's two 4-byte bounds at 0x9C5E2
            # and 0x9C661; off in the presets).
            final, _ = team_logo_swap.apply(final)
            # b76-k1: K128 with the roster heap (its code, the XBE entry and the calls at 0x327D1, 0xC1F37 and 0x84EC2).
            final, _ = k128.apply(final, roster_heap=True)
            final, _ = letter_grades.apply(final)  # b77-f4: late owner, after K128
            # b76-km: the kick meter's wind digits (off in the presets): the 4-byte push operand at 0xBABED. Called
            # through the module's apply_xbe so the recorder observes (attributes) the edit; XbePatch.apply is the same
            # function but bypasses the recorder's module-level wrapper.
            final, _ = kick_meter.apply_xbe(final)
            # b77-v1b: the period goalposts owner (off in the presets): its cave and four in-place sites, superseding v1's three
            # operands below (goalposts.apply_xbe then finds the sites applied).
            final, _ = period.apply(final)
            # b77-v1: modern goalposts (off in the presets): three in-place 4-byte operands (the upright lines' tops at
            # 0x986AB / 0x986FC and the collision top's fadd operand at 0x1C6A2E), observed through apply_xbe.
            final, _ = goalposts.apply_xbe(final)
            # b81 stadium light: the day shadow and player light by stadium number (over Modern colour's selector) and three
            # words of the field layer's shader, all in place.
            final, _ = stadium_sun.apply(final)
            # b76-fc3: the 2026 franchise economy (off in the presets) over the practice squad: its guarded windows and
            # the shared roster-fill chain at 0x322BB0 (nfl2k5_roster_fill_composition), observed through apply.
            final, _ = economy.apply(final)
            # b81 team building (off in the presets but Experimental): its 29 windows and the two draft-AI branches it
            # retargets, observed through apply over the draft AI and the economy installed above.
            from . import nfl2k5_team_building as team_building
            if team_building.needs_met(final):
                final, _ = team_building.apply(final)
            final, _ = backfield_cards.apply(final)
            from . import nfl2k5_broadcast_look as broadcast_look
            def broadcast_piece(piece, payload):   # b81: the scenes of the disposable disc change with it
                kept = []
                broadcast_look.apply(piece, target, payload, kept.append)
                return kept[-1]
            for piece in broadcast_look.PIECES:
                if piece not in broadcast_look.LATE_PIECES:
                    final = broadcast_piece(piece, final)
            from . import nfl2k5_main_menu_film as main_menu_film   # b82: the main menu's page in the common program
            final = main_menu_film.install_page(final)
            from . import nfl2k5_menu_areas as menu_areas   # b82: the executable's side of every area of the menus
            for area in menu_areas.AREAS:
                if area.program:
                    final, _ = menu_areas.apply_xbe(final, area.key)
            for piece in broadcast_look.LATE_PIECES:   # b82: the audible panel, behind the areas
                final = broadcast_piece(piece, final)
            from . import nfl2k5_new_league as new_league
            final, _ = new_league.apply(final)   # b82: copies the page's rows, so behind Auto Save and the carousel
            from . import nfl2k5_open_catch as open_catch
            final, _ = open_catch.apply(final)   # b81: behind the new league
            from . import nfl2k5_qb_break as qb_break
            final, _ = qb_break.apply(final)   # b81: the last owner of beta 81
            from . import nfl2k5_overturn_log as overturn_log
            final, _ = overturn_log.apply(final)   # hotfix 81.1: behind it
            from . import nfl2k5_suggested_call as suggested_call
            final, _ = suggested_call.apply(final)   # hotfix 81.2: the last owner of all
            from . import nfl2k5_career_starter as career_starter
            final, _ = career_starter.apply(final)   # hotfix 81.2: with MyCareer, behind every other owner
            from . import nfl2k5_fantasy_pool as fantasy_pool
            final, _ = fantasy_pool.apply(final)   # hotfix 81.2: the last owner of all
            # b776-ai2: the CPU AI late owners (off in every preset). This complete union already holds the
            # allocator's 95-request ceiling, so they are observed on a disposable copy of the allocation base with
            # only their own three requests (like Career Home below): both options of the CPU QB reads owner (its
            # curve, three hooks, owned code and RW state) and the defender ball-play owner (its hook, the throttle
            # immediate and owned code). Their retail-VA sites are the same in every layout.
            # b776-int2: pa2's play art routes owner (its code and the 5-byte call at 0x181676) and ns1's per-kit jersey
            # number size owner (its code and the hook at 0x8F580) are late owners too; the complete union has no code page
            # left for them ("code page capacity exceeded for nfl2k5_play_art_routes"), so they are observed on the same
            # disposable copy, in the LATE_OWNERS order, with their own requests. Their hooks are retail VAs.
            from . import nfl2k5_play_art_routes as play_art
            cpu_ai_probe, _ = space.apply(allocation_base, cpu_qb_reads.REQUESTS + db_ball_play.REQUESTS + play_art.REQUESTS
                                          + number_scale.REQUESTS + run_blocking.REQUESTS + qb_accuracy.REQUESTS
                                          + art_spacing.REQUESTS + force_out.REQUESTS + practice_injuries.REQUESTS
                                          + ball_carriers.REQUESTS + star_retention.REQUESTS
                                          + draft_clock.REQUESTS
                                          + weekly_progression.REQUESTS + player_progress.REQUESTS
                                          + contract_guard.REQUESTS + sim_cb_tackles.REQUESTS + clock_led.REQUESTS
                                          + return_coverage.REQUESTS + pass_protection.REQUESTS + pass_rush_stats.REQUESTS
                                          + preseason_warning.REQUESTS + sim_rb_injuries.REQUESTS + sim_realism.REQUESTS
                                          + coach_carousel.REQUESTS
                                          + standings_records.REQUESTS
                                          + cpu_passer_iq.REQUESTS
                                          + cpu_clock2.REQUESTS
                                          + runner_vision.REQUESTS  # b780 cv2-runner
                                          + dive_window.REQUESTS
                                          + catch_snap_limit.REQUESTS
                                          + speed_threshold.REQUESTS
                                          + protection_calls.REQUESTS
                                          + scramble_blocking.REQUESTS  # b780-int: cv7, a dormant late owner
                                          + lineup_roles.REQUESTS  # b780 sub1: the situational lineup roles (with the SPECIAL rows)
                                          + intro_autoskip.REQUESTS  # b780-mem1: the intro auto-skip (on in every preset)
                                          + injured_reserve.REQUESTS + offset_toss.REQUESTS + backfield_cards.REQUESTS + rain_snow.REQUESTS + snow_ground.REQUESTS,
                                          scaleout=True)
            # b779-int1: gp1's QB skill tiers (cpu_qb_tiers, on in Advanced/Experimental) ride on the zone-defender option;
            # the allocation base carries all three options, so observe the same set (apply refuses a different one).
            cpu_ai_probe, _ = cpu_qb_reads.apply(cpu_ai_probe, zone_windows=True, recheck=True, tiers=True)
            cpu_ai_probe, _ = db_ball_play.apply(cpu_ai_probe)
            cpu_ai_probe, _ = play_art.apply(cpu_ai_probe)
            cpu_ai_probe, _ = number_scale.apply(cpu_ai_probe, {"13H0": 1.1, "13A0": 1.1})
            cpu_ai_probe, _ = run_blocking.apply(cpu_ai_probe)  # b777-ol1: its two hooks, the start-roll operand and owned code
            cpu_ai_probe, _ = qb_accuracy.apply(cpu_ai_probe)  # b777-qb3/qb4: its hooks (0x2D9F18, quick lead, screen operand) and owned code
            cpu_ai_probe, _ = art_spacing.apply(cpu_ai_probe)  # b777-tp1: its two call hooks (0x18108E, 0x1824EF) and owned code
            cpu_ai_probe, _ = force_out.apply(cpu_ai_probe)  # b778-fo1: its hook (0x15799B) and owned code
            cpu_ai_probe, _ = draft_clock.apply(cpu_ai_probe)  # b778-dr1: its hook (0x326DBC) and owned code
            cpu_ai_probe, _ = weekly_progression.apply(cpu_ai_probe)  # b778-pg1: its hook (0x134E05) and owned code
            cpu_ai_probe, _ = player_progress.apply(cpu_ai_probe)  # b778-pg2: its hooks and owned code
            cpu_ai_probe, _ = contract_guard.apply(cpu_ai_probe)  # b778-cr1: its hook (0x6E11F) and owned code
            cpu_ai_probe, _ = sim_cb_tackles.apply(cpu_ai_probe)  # b778-cb1: its hook (0x1334C3) and owned code
            cpu_ai_probe, _ = clock_led.apply(cpu_ai_probe)  # b778-sd4: its hook (0x9999A) and owned code
            cpu_ai_probe, _ = return_coverage.apply(cpu_ai_probe)  # b778-kr1: its bearing-call hook and owned code, before pass protection
            cpu_ai_probe, _ = pass_protection.apply(cpu_ai_probe)  # b778-pr1: its pass-delay hook and owned code, before the module loader
            cpu_ai_probe, _ = pass_rush_stats.apply(cpu_ai_probe)  # b779-st1: its played-game hooks, sim draws and owned code/tables
            cpu_ai_probe, _ = sportscenter_lineup.apply(cpu_ai_probe)  # b778-sc2: its identity lookup
            cpu_ai_probe, _ = ball_carriers.apply(cpu_ai_probe)  # b778-ai5: its hooks (0x2E29E6, 0x2E340E) and owned code
            cpu_ai_probe, _ = practice_injuries.apply(cpu_ai_probe)  # b778-pi1: its hook (0x61550) and owned code
            cpu_ai_probe, _ = star_retention.apply(cpu_ai_probe)  # b778-fa1: its hook (0x2BFB67) and owned code
            cpu_ai_probe, _ = preseason_warning.apply(cpu_ai_probe)  # b779-rc1: the Coach's Desk call (0x143013), its two dead windows and 16-byte RW flag
            cpu_ai_probe, _ = sim_rb_injuries.apply(cpu_ai_probe)  # b779-sim2: the weekly roll tail hook, the carrier guard and owned code
            cpu_ai_probe, _ = sim_realism.apply(cpu_ai_probe)  # b779-sim2 r4-6: the scrimmage-play hooks, owned code and hand-off state
            cpu_ai_probe, _ = coach_carousel.apply(cpu_ai_probe)  # b780-c6: the rollover call, owner check, Owner Firing row and owned code
            cpu_ai_probe, _ = standings_records.apply(cpu_ai_probe)  # b780-j1: the Team Standings sites, owned code and the 16-byte view state
            cpu_ai_probe, _ = cpu_passer_iq.apply(cpu_ai_probe)  # b780 a-passer: its hook, operands, dwell curve, owned code and state
            cpu_ai_probe, _ = cpu_clock2.apply(cpu_ai_probe, overtime=True)  # b780 b-clock: ten clock hooks and owned code
            cpu_ai_probe, _ = runner_vision.apply(cpu_ai_probe)  # b780 cv2-runner: the push-call hook (0x2E3072) and owned code
            cpu_ai_probe, _ = dive_window.apply(cpu_ai_probe)  # b780-cv3: its hook (0x1F56CB) and owned code, the last late owner
            cpu_ai_probe, _ = catch_snap_limit.apply(cpu_ai_probe)  # b780-cv4: the catch selector's success exit and owned code
            cpu_ai_probe, _ = speed_threshold.apply(cpu_ai_probe, value=speed_threshold.SOFTDRINK)  # b780-cv5: its speed mapper hook (0x2381B1) and owned code
            cpu_ai_probe, _ = protection_calls.apply(cpu_ai_probe)  # b780 p1-slide: its jumps (0x23BC4F, 0x18F8C0, 0x18FE65), owned code and call state
            cpu_ai_probe, _ = scramble_blocking.apply(cpu_ai_probe)  # b780-int: cv7, its hook and owned code
            cpu_ai_probe, _ = lineup_roles.apply(cpu_ai_probe)  # b780 sub1: its hooks and owned code (the copy carries the SPECIAL rows)
            cpu_ai_probe, _ = intro_autoskip.apply(cpu_ai_probe)  # b780-mem1: its call at 0x125C37 and the 64 B helper (legacy RX tail)
            cpu_ai_probe, _ = injured_reserve.apply(cpu_ai_probe, "modern")  # b780 IR1: twelve hooks, the Pro Bowl guard, owned code and store
            cpu_ai_probe, _ = offset_toss.apply(cpu_ai_probe)
            cpu_ai_probe, _ = run_lane.apply(cpu_ai_probe)  # b81-playbooks: the run lane function, in place
            cpu_ai_probe, _ = backfield_cards.apply(cpu_ai_probe)
            # beta 81 Q62: the gadget rule in the slots the cards reserved (the copy carries the situational lineup
            # roles it needs), with the oracle disc's own play books.
            from . import nfl2k5_depth_roles as depth_roles
            oracle_books = depth_roles._resources(xiso)
            cpu_ai_probe, _ = gadget_play.apply(cpu_ai_probe, {k: oracle_books[k] for k in gadget_play.BOOK_ASSETS})
            cpu_ai_probe, _ = rain_snow.apply(cpu_ai_probe)  # b81: its four sites, owned code and tables
            cpu_ai_probe, _ = snow_ground.apply(cpu_ai_probe)  # b81: its three sites and owned code
            # The medical option needs the standard memory boot guard. Observe its
            # own sparse standard profile without changing the older CPU probe's layout.
            # b81 slice 2: with the running-back owner installed first (the Build order), the medical option parks
            # its weekly jump at 0x133CC9, so the probe observes that write too (FIXED_SPANS reserves the site).
            qb_probe, _ = space.apply(allocation_base, k128.REQUESTS + sim_rb_injuries.REQUESTS + sim_realism.REQUESTS
                                      + lineup_roles.REQUESTS + sim_qb_injuries.REQUESTS, scaleout=True)
            qb_probe, _ = k128.apply(qb_probe, require=True)
            qb_probe, _ = sim_rb_injuries.apply(qb_probe)
            qb_probe, _ = sim_realism.apply(qb_probe)
            qb_probe, _ = lineup_roles.apply(qb_probe)
            qb_probe, _ = sim_qb_injuries.apply(qb_probe)
            if sim_qb_injuries.status(qb_probe) != 'applied':
                raise OracleError('Standard simulated quarterback injury settings failed readback')
            # The early form (k128_early) writes only inside these spans: the owned allocation (its entry at +0x1A0)
            # and the XBE entry field; it leaves 0x327D1 retail.
            # Flatter flight and the old relocated high-arc band are mutually
            # exclusive. Observe the exact alternative's table span too; this
            # reservation union does not claim both flight modes run together.
            flight.apply(retail)
            # Ownership probe only, on a disposable oracle disc. Presets never
            # enable a personal music library; no playback claim is made here.
            # ui1: Career Home takes the extra section slot the music library takes next, so the two never share
            # an image. Observe it on a disposable copy of this union (its section and the MyCareer Apartment
            # template words it re-points); the union itself continues with the music library.
            from . import nfl2k5_my_career_home as career_home
            # b778-xs1: the module loader's two screen-stack hooks, owned gate and Career Home's preload flag, observed
            # on the same disposable Career Home copy (the union continues with the music library).
            module_loader.apply(career_home.apply(final)[0])
            # b780 j23: the franchise footer host (its five save-path sites and owned code) on its own disposable copy:
            # the union carries the full Player Progress owner, beside which the host refuses (it hosts that footer).
            franchise_history_capture.apply(franchise_footer.apply(
                space.apply(allocation_base, franchise_footer.requests(static_body=True), scaleout=True)[0],
                static_body=True)[0])
            final, _ = music.apply(final, [dict(title=f'Tone {i+1:03}', artist='Synthetic', frames=256)
                                           for i in range(200)])
            from . import nfl2k5_depth_chart_storage as storage, platform_compat as io
            import os
            descriptor = os.open(target, os.O_RDWR | getattr(os, "O_BINARY", 0))
            try:
                storage.write_image_xbe(descriptor, final)
                offset, length = tt._xdvdfs_module().xbe_extent(descriptor, os.fstat(descriptor).st_size)
                if io.pread(descriptor, length, offset) != final:
                    raise OracleError("grown manifest XBE read-back differs")
            finally:
                os.close(descriptor)
        # Validate section digest scheme on the complete, observed stack.
        from .nfl2k5_bump_strength import _sections, section_digest
        if any(section_digest(final, s) != s.stored_digest for s in _sections(final)):
            raise OracleError("final stack has stale XBE section digests")
        spans = recorder.finish(final)
        # Review (12/10): finish() proves the dormant probe image only, and the probe turns many owners off, so
        # writers of the observed preset build that no wrapper saw (the History screen, compensatory picks, alternate
        # fields, captain patches) went unreserved without a word. Every byte the preset build changed must be covered.
        unreserved = unreserved_changes(retail, preset_xbe, spans)
        if unreserved:
            raise OracleError("the observed preset build changed bytes outside every reservation at "
                              + ", ".join(f"{a:#x}..{b:#x}" for a, b in unreserved[:12])
                              + f" ({len(unreserved)} runs, {sum(b - a for a, b in unreserved)} bytes)")
        synthetic_proof = None
        if synthetic_owner_bytes:
            progress(f"Building synthetic {synthetic_owner_bytes}-byte owner on the real disposable disc")
            probe, _ = space.apply(allocation_base, all_requests + probe_requests, scaleout=True)
            for module, kwargs in ((seven, {}), (money_downs, dict(level="modern2")), (coach_ai, {}), (third_down, {}), (accelerated_clock, dict(enabled=True, minimum_seconds=20)), (espn25.XbePatch, {}), (autosave, {}), (playbook_pair, {}), (weekly_prep, {}), (edit_player, {}), (camera, {}), (helmet_finish, dict(finish='matte')), (weather_haze, {}), (number_kerning, {}), (team_names.XbePatch, {}), (modern_color, {}), (coin_defer, {}), (decided_clock, {}), (cpu_scrambles, {}), (defensive_try, {}), (zone_drop, {}), (relocated, {}), (runtime, {}),
                                   (momentum, dict(momentum=100, momentum_contact=True, momentum_collisions=True, momentum_collision_level=100)),
                                   (roster_storage, {}), (coverage, {}), (scramble, {}), (playlist, {}),
                                   (practice_screen, {}), (abilities, dict(abilities_off_week=7)), (qb_spy, {}), (calendar, {}), (read_option, {}),
                                   (screen_hooks, {}),
                                   (arena_growth, dict(created_teams_extra=2)),
                                   (historic_quick_game, {}), (more_moments.Probe, {}), (moment_coaches, {}),
                                   (draft_picks, dict(plan=picks_plan)), (hback, dict(plan=hback_plan)), (team_ratings, {}), (moment_context, {}), (moment_booth, {}),
                                   (anniversary_kickoff, dict(tables=anniversary_tables)),
                                   (widescreen_menus, {}),
                                   (team_logo_swap, {}),
                                   (k128, dict(roster_heap=True)), (letter_grades, {}),
                                   (kick_meter.XbePatch, {}),
                                   (period, {}),
                                   (goalposts.XbePatch, {}),
                                   (star_career, {}),
                                   (music, dict(song_records=[dict(title=f'Tone {i+1:03}', artist='Synthetic', frames=256) for i in range(200)]))):
                probe, _ = module.apply(probe, **kwargs)
            probe, _ = indicator_names.apply_xbe(probe)
            probe, _ = space.install_code(probe, "synthetic_scaleout", b"\xc3" + b"\x90" * (synthetic_owner_bytes - 1))
            if any(module.status(probe) != "applied" for module in (space, seven, camera, helmet_finish, weather_haze, number_kerning, team_names.XbePatch, modern_color, coin_defer, decided_clock, cpu_scrambles, relocated, runtime, momentum, defensive_try, zone_drop, music, roster_storage, coverage, scramble, playlist, practice_screen, abilities, qb_spy, calendar, read_option, screen_hooks, arena_growth, autosave, espn25.XbePatch, playbook_pair, weekly_prep, money_downs, coach_ai, edit_player, accelerated_clock,
                                                               historic_quick_game, more_moments.Probe, draft_picks, hback, team_ratings, anniversary_kickoff, widescreen_menus, team_logo_swap, k128, letter_grades, period, kick_meter.XbePatch, goalposts.XbePatch, star_career)):
                raise OracleError("synthetic owner does not compose with the complete real owner union")
            descriptor = os.open(target, os.O_RDWR | getattr(os, "O_BINARY", 0))
            try:
                written = storage.write_image_xbe(descriptor, probe)
                offset, length = tt._xdvdfs_module().xbe_extent(descriptor, os.fstat(descriptor).st_size)
                if io.pread(descriptor, length, offset) != probe:
                    raise OracleError("synthetic real-disc read-back differs")
                replay = storage.write_image_xbe(descriptor, probe)
                synthetic_proof = dict(owner_bytes=synthetic_owner_bytes, xbe_sha256=hashlib.sha256(probe).hexdigest(),
                    xbe_bytes=len(probe), disc_bytes=os.fstat(descriptor).st_size, write=written, replay=replay,
                    kickoff_relocated=relocated.status(probe), section_digests_verified=True,
                    allocation=space.layout(probe), runtime_witnessed=False)
                storage.write_image_xbe(descriptor, final)
                if io.pread(descriptor, len(final), offset) != final:
                    raise OracleError("synthetic owner removal read-back differs")
                synthetic_proof["removed_from_final_disc"] = True
            finally:
                os.close(descriptor)
        if fingerprints != source_fingerprints():
            raise OracleError("patch sources changed during manifest generation")
        # Fingerprint the loaded stack, not unrelated research tools absent from
        # installed releases. The initial broad snapshot still detects changes
        # during generation; only dependencies actually loaded are exported.
        loaded_paths = {str(Path(module.__file__).resolve()) for module in tuple(sys.modules.values())
                        if getattr(module, "__file__", None)}
        used_fingerprints = {name: digest for name, digest in fingerprints.items()
                             if str((ROOT / name).resolve()) in loaded_paths}
        if preset.get("indicator_names_folder"):
            preset["indicator_names_folder"] = Path(preset["indicator_names_folder"]).relative_to(ROOT).as_posix()
        document = {"schema": MANIFEST_SCHEMA, "retail_sha256": RETAIL_SHA256, "complete": True,
                "stack_image_size": stack_extent(XbeImage(final), spans),
                "model": "observed experimental disc build plus dormant seven-on-seven, grown kickoff, scorebug runtime music metadata, Momentum, defensive try and zone drop; exact diffs union owned pages and named allocations",
                "preset": "softdrink_experimental", "preset_values": preset,
                "extra_owners": [space.GADGET_OWNER, backfield_cards.OWNER, franchise_ownership.OWNER, sim_qb_injuries.OWNER, qb_room.OWNER, helmet_sides.OWNER, guardian_cap_nxt.OWNER, *((equipment_pieces.OWNER,) if equipment_pieces.available() else ()), *((hair_pieces.OWNER,) if hair_pieces.available() else ()), *((helmet_types.OWNER,) if helmet_types.available() else ()), *((super_bowl_patch.OWNER,) if super_bowl_patch.available() else ()), classic_crowd.OWNER, cpu_trades.OWNER, sportscenter_news.OWNER, space.TEAM_BUILDING_PACE_OWNER, "nfl2k5_offset_toss", "nfl2k5_my_career_home", "nfl2k5_cpu_passer_iq", "nfl2k5_pass_protection", "nfl2k5_pass_rush_stats", "nfl2k5_protection_calls", "nfl2k5_lineup_roles", "nfl2k5_intro_autoskip", "nfl2k5_preseason_warning", "nfl2k5_sim_rb_injuries", "nfl2k5_sim_realism", "nfl2k5_coach_carousel", "nfl2k5_standings_records", "nfl2k5_cpu_clock2", "nfl2k5_runner_vision", "nfl2k5_dive_window", "nfl2k5_catch_snap_limit", "nfl2k5_speed_threshold", "nfl2k5_scramble_blocking", "nfl2k5_audible_legend", "nfl2k5_injured_reserve", "nfl2k5_history_screen", "nfl2k5_module_loader", "nfl2k5_crib_trophy_room", "nfl2k5_play_art_routes", "nfl2k5_team_number_scale", "nfl2k5_run_blocking", "nfl2k5_qb_accuracy", "nfl2k5_formation_art_spacing", "nfl2k5_force_out", "nfl2k5_practice_injuries", "nfl2k5_ball_carrier_ai", "nfl2k5_star_retention", star_career.OWNER, sportscenter_lineup.OWNER, "nfl2k5_draft_clock", "nfl2k5_weekly_progression", "nfl2k5_player_progress_screen", "nfl2k5_franchise_footer", "nfl2k5_history", "nfl2k5_contract_college_guard", "nfl2k5_sim_cb_tackles", "nfl2k5_clock_led", "nfl2k5_cpu_qb_reads", "nfl2k5_db_ball_play", draft_picks.OWNER, hback.OWNER, team_ratings.OWNER, attributes.OWNER, "nfl2k5_indicator_names", "nfl2k5_seven_on_seven", "nfl2k5_seven_on_seven_book", space.OWNER, relocated.OWNER, runtime.OWNER, music.OWNER, momentum.OWNER, defensive_try.OWNER, zone_drop.OWNER, roster_storage.OWNER, coverage.OWNER, scramble.OWNER, flight.OWNER, playlist.OWNER, practice_screen.OWNER, abilities.OWNER, qb_spy.OWNER, calendar.OWNER, read_option.OWNER, franchise_2026.OWNER, senior_bowl.OWNER, animation_xbe.OWNER, guardian.OWNER, my_career.OWNER, my_career.EXTRA_OWNER, crib_reclaim.OWNER, screen_hooks.OWNER, arena_growth.OWNER, autosave.OWNER, espn25.OWNER, coverage_trail.OWNER, deep_zone.OWNER, coverage_trail.OWNER, playbook_pair.OWNER, weekly_prep.OWNER, money_downs.OWNER, money_downs.LATE_OWNER, money_downs.LATE_STATE_OWNER, coach_ai.OWNER, third_down.OWNER, edit_player.OWNER, accelerated_clock.OWNER, helmet_finish.OWNER, weather_haze.OWNER, number_kerning.OWNER, officials_faces.OWNER, stadium_sun.OWNER, team_names.OWNER, modern_color.OWNER, coin_defer.OWNER, decided_clock.OWNER, cpu_scrambles.OWNER, historic_quick_game.OWNER, more_moments.OWNER, anniversary_kickoff.OWNER, widescreen_menus.OWNER, team_logo_swap.OWNER, k128.OWNER, letter_grades.OWNER, letter_grades.PROGRESS_OWNER, kick_meter.OWNER, goalposts.OWNER, period.OWNER, "nfl2k5_franchise_economy", "nfl2k5_roster_fill_composition", lineman.__name__.rsplit(".", 1)[-1], elbow.__name__.rsplit(".", 1)[-1],
                                 music_policy.__name__.rsplit(".", 1)[-1], save_notes.OWNER],
                "alternative_flight_probe": "flatter flight on retail; final stack keeps the selected existing flight mode",
                "seven_on_seven_book": book_note,
                "disc_size": xiso.stat().st_size, "disc_xbe_sha256": RETAIL_SHA256,
                "preset_xbe_sha256": hashlib.sha256(preset_xbe).hexdigest(),
                "stack_xbe_sha256": hashlib.sha256(final).hexdigest(),
                "section_digests_verified": True, "allocator_layout": space.layout(final),
                "momentum_settings": momentum.read_settings(final),
                "synthetic_disc_proof": synthetic_proof,
                "image_options": {"scorebug_textures": True, "runtime_panel_resources": False,
                                  "reason": "Manifest proves XBE ownership only; panel transport has its own resource tests"},
                "left_out_picture_steps": dict(build.PICTURES_ONLY),
                "image_steps": [row["step"] for row in receipt["steps"]] + ["seven_on_seven_book", "xbe_space", "kickoff_relocated", "scorebug_runtime", "music_metadata", "momentum", "defensive_try", "zone_drop_cap", "all_stadiums"],
                "source_sha256": used_fingerprints, "steps": recorder.steps, "spans": spans}
        check_loadable(document, retail)
        return document
