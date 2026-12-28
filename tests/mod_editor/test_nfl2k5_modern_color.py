"""Modern colour and lighting: pure transforms, light-rig receipts, and retail-gated bundle proofs."""
from __future__ import annotations

import colorsys
import hashlib
import os
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mod_editor.core import nfl2k5_modern_color as mc  # noqa: E402

RETAIL = Path(os.environ.get("NFL2K5_RETAIL_INDEX", "/media/noah/Storage/for codex 1.0/extracted/ESPN NFL 2K5 (USA)/vc_53450030/0"))
GAME = mc._game_folder(RETAIL) if RETAIL.exists() else None
XBE = GAME / "default.xbe" if GAME else None


def _hsv(b, g, r):
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    return h * 360, s, v


def full():
    doc = mc.default_settings()
    doc["values"]["master.strength"] = 1.0
    return doc


class PaletteTransformTests(unittest.TestCase):
    def test_green_entries_move_toward_target_brighter_and_more_saturated(self):
        pal = bytearray(1024)
        pal[0:4] = bytes((66, 125, 100, 255))   # retail Arrowhead colour-map median, B,G,R,A
        pal[4:8] = bytes((10, 10, 200, 255))    # red: untouched
        pal[8:12] = bytes((240, 240, 240, 255))  # white line: untouched
        out = mc.regrade_palette(bytes(pal), settings=full())
        h0, s0, v0 = _hsv(*pal[0:3]); h1, s1, v1 = _hsv(*out[0:3])
        self.assertLess(abs(h1 - mc.HUE_TARGET), abs(h0 - mc.HUE_TARGET), "hue pulled toward the target")
        self.assertGreater(s1, s0); self.assertGreater(v1, v0 * 1.5, "lifted well above retail"); self.assertLessEqual(v1, 1.0)
        half = mc.regrade_palette(bytes(pal))
        self.assertTrue(all(abs(half[i] - round((pal[i] + out[i]) / 2)) <= 1 for i in range(3)), "the default strength sits halfway to the full grade")
        self.assertAlmostEqual(mc.lift_value(0.49), 1 - 0.51 ** mc.VAL_GAMMA); self.assertEqual(mc.lift_value(1.0), 1.0)
        far = bytes((30, 120, 120, 255)) * 256  # a yellow-green at 60 degrees moves up toward the target
        fh0 = _hsv(*far[0:3])[0]; fh1 = _hsv(*mc.regrade_palette(far, settings=full())[0:3])[0]
        self.assertGreater(fh1, fh0); self.assertLess(fh1, mc.HUE_TARGET)
        self.assertEqual(out[4:12], bytes(pal[4:12]))
        self.assertEqual(out[3], 255)
        self.assertEqual(len(out), 1024)
        self.assertEqual(mc.regrade_palette(out), mc.regrade_palette(out), "deterministic")

    def test_end_zone_pass_grades_grass_and_keeps_paint(self):
        """b76 u6: the end-zone pass grades the entries that are the field's own turf and keeps team paint that sits
        in the hue window: the Rams' sol, the Seahawks' action green, a 2004 Saints gold, a Packers cream."""
        turf = bytearray(1024)
        grass = [(56, 121, 94), (48, 110, 86), (64, 132, 102), (40, 96, 74)]  # B,G,R: retail grass, 80 to 90 degrees
        for i, (b, g, r) in enumerate(grass):
            turf[i * 4:i * 4 + 4] = bytes((b, g, r, 255))
        envelope = mc.turf_envelope(bytes(turf), [400, 300, 200, 100] + [0] * 252)
        pal = bytearray(1024)
        entries = grass + [(0, 209, 255), (40, 190, 105), (39, 201, 243), (154, 195, 208), (30, 36, 24), (157, 187, 173)]
        for i, (b, g, r) in enumerate(entries):
            pal[i * 4:i * 4 + 4] = bytes((b, g, r, 255))
        flags = mc.turf_like_entries(bytes(pal), envelope)
        self.assertEqual(flags[:4], [True] * 4, "the turf's own colours are grass")
        self.assertEqual(flags[4:8], [False] * 4, "sol, action green, 2004 Saints gold and cream are paint")
        self.assertTrue(flags[8], "a dark blade is grass")
        self.assertTrue(flags[9], "white paint blended into grass follows the grass")
        doc = full()
        masked = mc.regrade_palette(bytes(pal), settings=doc, surface="endzones", only=flags)
        plain = mc.regrade_palette(bytes(pal), settings=doc, surface="endzones")
        for i in range(10):
            if flags[i]:
                self.assertEqual(masked[i * 4:i * 4 + 4], plain[i * 4:i * 4 + 4], i)
            else:
                self.assertEqual(masked[i * 4:i * 4 + 4], bytes(pal[i * 4:i * 4 + 4]), i)
        self.assertNotEqual(plain[16:20], bytes(pal[16:20]), "without the mask the pass moved sol")
        self.assertIsNone(mc.turf_like_entries(bytes(pal), None), "no turf: the pass is unchanged")
        one = mc.turf_envelope(bytes((59, 104, 55, 255)))  # a material-only field's grass colour word
        self.assertAlmostEqual(one[0], one[1])

    def test_material_colour_word_regrade_keeps_alpha_and_non_greens(self):
        self.assertNotEqual(mc.regrade_colour_word(0xFF37683B), 0xFF37683B)
        self.assertEqual(mc.regrade_colour_word(0xFF37683B) >> 24, 0xFF)
        self.assertEqual(mc.regrade_colour_word(0xFFFFFFFF), 0xFFFFFFFF)
        self.assertEqual(mc.regrade_colour_word(0xFF6C7933) >> 24, 0xFF)

    def test_normal_flatten_raises_z_and_leaves_non_normal_palettes(self):
        pal = bytearray()
        for i in range(256):
            x, y = (i % 16) / 8 - 1, (i // 16) / 8 - 1
            z = (max(0.0, 1 - x * x - y * y)) ** 0.5
            enc = lambda c: min(255, max(0, round((c + 1) * 127.5)))
            pal += bytes((enc(z), enc(y), enc(x), 255))
        out = mc.flatten_normal_palette(bytes(pal))
        self.assertTrue(mc.looks_like_normal_palette(bytes(pal)))
        zs_before = sum(pal[i * 4] for i in range(256)); zs_after = sum(out[i * 4] for i in range(256))
        self.assertGreater(zs_after, zs_before)
        self.assertEqual(out[3], 255)
        plain = bytes(range(256)) * 4
        self.assertEqual(mc.flatten_normal_palette(plain), plain)

    def test_divots_palette_fades_and_regrades(self):
        pal = bytearray(1024)
        pal[0:4] = bytes((48, 88, 70, 200))     # divot green, B,G,R,A
        pal[4:8] = bytes((30, 40, 80, 120))     # brown dirt: alpha scaled, colour kept
        out = mc.regrade_palette(bytes(pal), alpha_scale=mc.DIVOTS_ALPHA, settings=full())
        self.assertEqual(out[3], round(200 * mc.DIVOTS_ALPHA)); self.assertEqual(out[7], round(120 * mc.DIVOTS_ALPHA))
        self.assertEqual(out[4:7], bytes(pal[4:7]))
        self.assertGreater(_hsv(*out[0:3])[2], _hsv(*pal[0:3])[2], "divot green lifted")
        half = mc.regrade_palette(bytes(pal), alpha_scale=mc.DIVOTS_ALPHA)
        self.assertEqual(half[3], round((200 + round(200 * mc.DIVOTS_ALPHA)) / 2), "the default strength fades the wear layer halfway")
        lifted = mc.regrade_palette(bytes(pal), gain=1.3, settings=full())
        self.assertGreater(_hsv(*lifted[0:3])[2], _hsv(*out[0:3])[2], "gain raises the value")

    def test_tints(self):
        self.assertEqual(mc.TINTS[0xFFFFEECD], 0xFFFFF5E6)
        self.assertEqual(mc.TINTS[0xFFF2FFFF], 0xFFFFFFFF)
        for before, after in mc.VERTEX_TINTS.items():
            self.assertEqual(after[3], 255)
            self.assertLessEqual(max(after[:3]) - min(after[:3]), max(before[:3]) - min(before[:3]), "tint moves toward neutral")
        for before, after in mc.TINTS.items():
            spread = lambda w: max((w >> 16) & 255, (w >> 8) & 255, w & 255) - min((w >> 16) & 255, (w >> 8) & 255, w & 255)
            self.assertLessEqual(spread(after), spread(before)); self.assertEqual(after >> 24, 0xFF)


class LightRigTests(unittest.TestCase):
    def test_players_under_lamps_keep_the_colour_of_shoulder_numbers(self):
        """The game multiplies a colour by ambient + lamps and cuts at white. A shoulder top faces all three overhead lamps
        (one straight down, two at 45 degrees), a chest almost none."""
        import colorsys
        retail = mc._retail_table("night_indoor")
        top = lambda rig: rig["ambient_intensity"] + sum(rig["lights"][i][1] * f for i, f in enumerate((1.0, 0.7071, 0.7071)))
        before, now = (mc.read_rig(mc.modern_table(retail, calm=c)) for c in (False, True))
        hue = lambda c, k: colorsys.rgb_to_hsv(*(min(1.0, v / 255 * k) for v in c))[0] * 360
        for name, colour in (("gold", (200, 164, 68)), ("Honolulu blue", (0, 118, 182)), ("red", (200, 30, 45))):
            with self.subTest(colour=name):
                self.assertLessEqual(abs(hue(colour, top(now)) - hue(colour, 1)), 8.0)
        self.assertGreater(abs(hue((200, 164, 68), top(before)) - hue((200, 164, 68), 1)), 8.0, "the old light did turn gold yellow")
        self.assertGreater(now["ambient_intensity"], before["ambient_intensity"], "the chest gets no darker")
        self.assertGreater(top(now), 1.2, "a white shoulder still reads as lit from above")

    def test_calm_lamps_leave_the_field_model_and_strength_zero_alone(self):
        retail = mc._retail_table("night_indoor")
        off = mc.default_settings(); off["values"]["master.strength"] = 0
        self.assertEqual(mc.modern_table(retail, off), retail)
        self.assertEqual(mc.read_rig(mc.modern_table(retail, calm=False))["ambient_intensity"],
                         struct.unpack("<f", struct.pack("<f", mc.configured_rig("night_indoor")["ambient_intensity"]))[0])
        for name in ("day", "afternoon", "rain", "snow", "alt_day", "alt_dynamic"):
            table = mc._retail_table(name)
            self.assertEqual(mc.modern_table(table), mc.modern_table(table, calm=False), name)

    @unittest.skipUnless(XBE and XBE.is_file(), "retail executable not available")
    def test_a_disc_of_an_earlier_beta_is_recognised_renewed_and_restored(self):
        payload = XBE.read_bytes(); new = mc.apply(payload)[0]; image = mc.XbeImage(new)
        va = dict((n, v) for n, v, _d in mc.LIGHT_TABLES)["night_indoor"]; at = image.offset(va, mc.TABLE_SIZE)
        old = bytearray(new); old[at:at + mc.TABLE_SIZE] = mc.modern_table(mc._retail_table("night_indoor"), calm=False); old = bytes(old)
        self.assertEqual(mc.xbe_status(old), "applied")
        with self.assertRaises(mc.ModernColorError):
            mc.verify(old)
        self.assertEqual(mc.apply(old)[0], new)
        self.assertEqual(mc.apply(old, enabled=False)[0], payload)

    def test_rig_definitions_match_retail_light_counts(self):
        counts = {"day": 2, "night_indoor": 3, "alt_day": 3, "alt_dynamic": 3, "rain": 3, "snow": 3, "afternoon": 3}
        for name, rig in mc.MODERN_RIGS.items():
            self.assertEqual(len(rig["lights"]), counts[name], name)
            for channel in rig["ambient"]:
                self.assertTrue(0.5 <= channel <= 1.0)
            # W1: the rain rig carries the wet-white ambient lift (0.70 at full strength, about 0.52 at the default)
            self.assertTrue(0.3 <= rig["ambient_intensity"] <= (0.75 if name == "rain" else 0.6))
            for colour, intensity in rig["lights"]:
                self.assertTrue(all(0.0 <= c <= 1.0 for c in colour))
                self.assertTrue(0.15 <= intensity <= 2.0, name)
            # Warm daylight keys stay within the bounded broadcast recipe.
            key = rig["lights"][0][0]
            self.assertGreaterEqual(min(key) / max(key), 0.78, name)

    @unittest.skipUnless(XBE and XBE.is_file(), "retail executable not available")
    def test_retail_tables_apply_replay_restore_and_foreign(self):
        payload = XBE.read_bytes()
        self.assertEqual(mc.xbe_status(payload), "retail")
        patched, receipt = mc.apply(payload)
        self.assertEqual(mc.xbe_status(patched), "applied")
        self.assertEqual(receipt["state"], "applied")
        self.assertEqual(len(receipt["edits"]), len(mc.LIGHT_TABLES) + 2, "seven rigs, the rain and the snow fog row")
        self.assertEqual(receipt["changed_bytes"], sum(a != b for a, b in zip(payload, patched)))
        again, again_receipt = mc.apply(patched)
        self.assertEqual(again, patched); self.assertEqual(again_receipt["edits"], [])
        restored, _ = mc.apply(patched, enabled=False)
        self.assertEqual(restored, payload)
        image = mc.XbeImage(payload)
        for name, va, _digest in mc.LIGHT_TABLES:
            before = image.read(va, mc.TABLE_SIZE); after = mc.XbeImage(patched).read(va, mc.TABLE_SIZE)
            self.assertEqual(before[0x14:0x18], after[0x14:0x18], "light count")
            self.assertEqual(before[0x104:0x120], after[0x104:0x120], "tail")
            if name not in ("day", "afternoon"):
                self.assertEqual(before[0x100:0x104], after[0x100:0x104], "unchanged shadow")
            count = struct.unpack_from("<I", before, 0x14)[0]
            for i in range(count):
                base = 0x20 + i * 0x40
                self.assertEqual(before[base + 0x10:base + 0x20], after[base + 0x10:base + 0x20], "direction")
        broken = bytearray(patched); at = image.offset(mc.LIGHT_TABLES[0][1], 4); broken[at] ^= 1
        self.assertEqual(mc.xbe_status(bytes(broken)), "foreign")
        with self.assertRaises(ValueError):
            mc.apply(bytes(broken))
        self.assertEqual(len(mc.reservations(patched)), len(mc.LIGHT_TABLES) + 2)
        mc.verify(patched); mc.verify(payload, enabled=False)


def _ambient(table):
    """Ambient the engine adds to every surface (c5): trunc(255 c) / 255 x intensity, per channel (cave model, W1)."""
    intensity = struct.unpack_from("<f", table, 0x10)[0]
    return tuple(int(min(1.0, struct.unpack_from("<f", table, 4 * i)[0]) * 255) / 255.0 * intensity for i in range(3))


class WetWhiteTests(unittest.TestCase):
    """W1 (beta 77): rain must leave a sideline-facing white jersey white, not grey, and the rain fog must not eat the
    Broadcast camera's players. The retail rain rig lights nothing that faces a sideline, so only ambient reaches it."""

    @unittest.skipUnless(XBE and XBE.is_file(), "retail executable not available")
    def test_rain_ambient_lift_is_neutral_and_other_rigs_are_unchanged(self):
        image = mc.XbeImage(XBE.read_bytes())
        retail = image.read(0x4e7830, mc.TABLE_SIZE)
        retail_c5 = _ambient(retail)
        new_c5 = _ambient(mc.modern_table(retail))
        self.assertGreater(min(new_c5), 0.47, "sideline-facing white texel 0.92 x 2 x D0 stays above about 0.86")
        self.assertLess(max(new_c5) - min(new_c5), 0.03, "neutral, not the retail pink")
        self.assertGreater(min(new_c5), max(retail_c5) * 1.2)
        # the three rain lights and their directions are what v0.5 carried
        new = mc.modern_table(retail)
        for i in range(3):
            self.assertEqual(new[0x30 + 0x40 * i:0x40 + 0x40 * i], retail[0x30 + 0x40 * i:0x40 + 0x40 * i], "directions")

    def test_rain_fog_row_default_blend_and_restore(self):
        retail = mc.RETAIL_FOG
        default = mc.modern_fog()
        density_lo, density_hi, start, end = struct.unpack_from("<4f", default)
        self.assertEqual(default[:8], retail[:8], "density flag floats unchanged")
        self.assertEqual(default[16:], retail[16:], "fog colour unchanged")
        self.assertEqual((start, end), (5000.0, 13500.0))
        full_fog = mc.modern_fog(full())
        self.assertEqual(struct.unpack_from("<2f", full_fog, 8), (7000.0, 21000.0))
        none = full(); none["values"]["master.strength"] = 0.0
        self.assertEqual(mc.modern_fog(none), retail)
        off = mc.default_settings(); off["enabled"]["rig_rain"] = False
        self.assertEqual(mc.modern_fog(off), retail)
        self.assertEqual(mc.sha(retail), mc.RAIN_FOG[3])

    @unittest.skipUnless(XBE and XBE.is_file(), "retail executable not available")
    def test_fog_row_apply_verify_restore_and_foreign(self):
        payload = XBE.read_bytes()
        patched, receipt = mc.apply(payload)
        image = mc.XbeImage(patched)
        self.assertEqual(image.read(mc.RAIN_FOG[1], mc.FOG_SIZE), mc.modern_fog())
        self.assertIn("rain_fog", [e["label"] for e in receipt["edits"]])
        restored, _ = mc.apply(patched, enabled=False)
        self.assertEqual(restored, payload)
        broken = bytearray(patched); broken[image.offset(mc.RAIN_FOG[1] + 8, 4)] ^= 1
        self.assertEqual(mc.xbe_status(bytes(broken)), "foreign")
        # the dry-weather haze row beside it is not ours
        self.assertEqual(image.read(0xA867F0, 20), mc.XbeImage(payload).read(0xA867F0, 20))
        changed = [i for i, (a, b) in enumerate(zip(payload, patched)) if a != b]
        ranges = [(image.offset(va, size), image.offset(va, size) + size) for va, size in
                  [(v, mc.TABLE_SIZE) for _n, v, _d in mc.LIGHT_TABLES] + [(row[1], mc.FOG_SIZE) for row in (mc.RAIN_FOG, mc.SNOW_FOG)]]
        sections = {s.header_offset + 36 for s in mc._sections(patched)}
        for i in changed:
            self.assertTrue(any(a <= i < b for a, b in ranges) or any(h <= i < h + 20 for h in sections), hex(i))

    def test_snow_fog_row_keeps_strength_and_colour_and_starts_behind_the_tv_camera(self):
        retail, default = mc.RETAIL_SNOW_FOG, mc.modern_fog(rig="snow")
        self.assertEqual(mc.sha(retail), mc.SNOW_FOG[3])
        self.assertEqual(default[:8] + default[16:], retail[:8] + retail[16:], "fog strength and colour unchanged")
        start, end = struct.unpack_from("<2f", default, 8)
        self.assertEqual(struct.unpack_from("<2f", retail, 8), (3000.0, 6000.0))
        self.assertGreaterEqual(start, 4900.0, "the Broadcast camera stands about 49 m from the ball")
        self.assertGreater(end, start)
        none = full(); none["values"]["master.strength"] = 0.0
        self.assertEqual(mc.modern_fog(none, "snow"), retail)
        # each row follows its own rig's switch
        off = mc.default_settings(); off["enabled"]["rig_snow"] = False
        self.assertEqual(mc.modern_fog(off, "snow"), retail)
        self.assertEqual(mc.modern_fog(off), mc.modern_fog())

    @unittest.skipUnless(XBE and XBE.is_file(), "retail executable not available")
    def test_snow_fog_row_apply_restore_foreign_and_a_disc_of_an_earlier_beta(self):
        payload = XBE.read_bytes()
        patched, receipt = mc.apply(payload)
        image = mc.XbeImage(patched)
        at = image.offset(mc.SNOW_FOG[1], mc.FOG_SIZE)
        self.assertEqual(patched[at:at + mc.FOG_SIZE], mc.modern_fog(rig="snow"))
        self.assertIn("snow_fog", [e["label"] for e in receipt["edits"]])
        broken = bytearray(patched); broken[at + 8] ^= 1
        self.assertEqual(mc.xbe_status(bytes(broken)), "foreign")
        # betas 77 to 81: everything but the snow row
        for settings in (None, full()):
            new, _ = mc.apply(payload, settings=settings)
            old = bytearray(new); old[at:at + mc.FOG_SIZE] = mc.RETAIL_SNOW_FOG
            for s in mc._sections(old):
                if s.header_offset == image.section(mc.SNOW_FOG[1]).header:
                    old[s.header_offset + 36:s.header_offset + 56] = mc.section_digest(old, s)
            old = bytes(old)
            self.assertEqual(mc.xbe_status(old, settings), "applied (custom)" if settings else "applied")
            with self.assertRaisesRegex(ValueError, "earlier beta"):
                mc.verify(old, settings=settings)
            again, receipt = mc.apply(old, settings=settings)
            self.assertEqual(again, new)
            self.assertEqual([e["label"] for e in receipt["edits"]], ["snow_fog"])
            self.assertEqual(mc.apply(old, enabled=False, previous_settings=settings)[0], payload)
        # with the Snow rig switched off the retail row is what the settings ask for
        off = mc.default_settings(); off["enabled"]["rig_snow"] = False
        mc.verify(mc.apply(payload, settings=off)[0], settings=off)


class BundleStateTests(unittest.TestCase):
    def test_sites_the_option_leaves_alone_do_not_make_a_bundle_mixed(self):
        class Entry:
            name_id, size, virtual_offset = 7, 64, 0

        class Archive:
            entries = {3: Entry()}

            def __init__(self, blob):
                self.blob = blob

            def read(self, at, size):
                return self.blob[at:at + size]
        retail = bytes(range(64)); after = bytearray(retail); after[0] ^= 1; after = bytes(after)
        pin = dict(name="x", outer=3, name_id=7, size=64, sites=[
            dict(kind="field", offset=0, size=8, retail=hashlib.sha256(retail[:8]).hexdigest(), applied=hashlib.sha256(after[:8]).hexdigest()),
            dict(kind="tint", offset=8, size=4, retail=hashlib.sha256(retail[8:12]).hexdigest(), applied=hashlib.sha256(retail[8:12]).hexdigest())])
        self.assertEqual(mc._bundle_state(Archive(retail), pin), "retail")
        self.assertEqual(mc._bundle_state(Archive(after), pin), "applied")
        broken = bytearray(after); broken[9] ^= 1
        self.assertEqual(mc._bundle_state(Archive(bytes(broken)), pin), "foreign")
        untouched = dict(pin, sites=[pin["sites"][1]])
        self.assertEqual(mc._bundle_state(Archive(retail), untouched), "applied")


class BundleTests(unittest.TestCase):
    @unittest.skipUnless(GAME and (GAME / "vc_53450030").is_dir(), "retail extraction not available")
    def test_arrowhead_night_bundle_transform_matches_pins(self):
        pins = mc._pins()
        row = next(r for r in pins["bundles"] if r["name"] == "s13nd.iff")
        from tests.nfl2k5_retail_fixtures import require_nfl_retail_packs
        require_nfl_retail_packs(GAME)
        with mc._outer_image()(GAME / "vc_53450030") as archive:
            entry = archive.entries[row["outer"]]
            data = archive.read(entry.virtual_offset, entry.size)
        self.assertEqual(hashlib.sha256(data).hexdigest(), row["retail_sha256"])
        after, edits = mc.modern_bundle(data, outer_index=row["outer"])
        self.assertEqual(len(after), len(data))
        self.assertEqual(hashlib.sha256(after).hexdigest(), row["applied_sha256"])
        after_full, _ = mc.modern_bundle(data, outer_index=row["outer"], settings=full())
        self.assertNotEqual(after_full, after, "the default strength is half of the full grade")
        kinds = [e["kind"] for e in edits]
        self.assertEqual(kinds[0], "field"); self.assertEqual(sorted(kinds), ["divots", "field", "normal", "tint"])
        field = edits[0]
        self.assertTrue(field["refit"])
        regraded = {row["material"]: row for row in field["palettes"]}
        for name in (mc.COLOR_MAP_MATERIAL, mc.OUTSIDE_MATERIAL, "endzone_N_M"):
            self.assertIn(name, regraded); self.assertGreater(regraded[name]["changed"], 0, name)
        self.assertEqual(field["outside"]["link_amount"], mc.STRENGTH_DEFAULT, "outside grass linked to the field prediction at the default strength")
        divots = edits[kinds.index("divots")]
        self.assertNotEqual(divots["before_sha256"], divots["after_sha256"], "divots layer faded")
        tint = edits[kinds.index("tint")]
        self.assertNotEqual(tint["before_sha256"], tint["after_sha256"], "night tint softened")
        # Decoded colour map moved toward the broadcast turf: about 1.7x brighter, a little more saturated, hue toward the target.
        tx, inv, ResourceRecord, HEADER = mc._tools()
        means = {}
        for payload in (data, after, after_full):
            chunk = tx.parse_chunks(payload, allow_trailing=True)[0]
            rec, out, record = mc._scene(payload, chunk, row["outer"])
            texture = next(t for t in rec["embedded_textures"] if t.get("mapped_material_names") == ["color_premipped"])
            info = inv.texture_info(out, texture["descriptor_offset"], rec["name"], texture["index"])
            rgba = tx.texture_to_rgba(out, record.as_chunk(), info)
            pixels = [rgba[i:i + 3] for i in range(0, len(rgba), 4)]
            mean = [sum(p[c] for p in pixels) / len(pixels) for c in range(3)]
            means[id(payload)] = mean
            h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in mean))
            if payload is data:
                retail_hsv = (h * 360, s, v)
            elif payload is after_full:
                self.assertGreater(s, retail_hsv[1], "more saturated"); self.assertGreater(v, retail_hsv[2] * 1.5, "lifted well above retail")
                self.assertLessEqual(abs(h * 360 - mc.HUE_TARGET), abs(retail_hsv[0] - mc.HUE_TARGET) + 0.5, "hue at or toward the target")
        for c in range(3):
            self.assertLess(abs(means[id(after)][c] - (means[id(data)][c] + means[id(after_full)][c]) / 2), 1.5, "default map mean sits halfway between retail and the full grade")

    @unittest.skipUnless(GAME and (GAME / "vc_53450030").is_dir(), "retail extraction not available")
    def test_pins_cover_every_bundle_and_statuses(self):
        pins = mc._pins()
        self.assertEqual(len(pins["bundles"]), 477)
        self.assertEqual(len(pins["light_tables"]), len(mc.LIGHT_TABLES))
        self.assertEqual(mc.image_status(GAME / "vc_53450030"), "retail")


if __name__ == "__main__":
    unittest.main(verbosity=2)
