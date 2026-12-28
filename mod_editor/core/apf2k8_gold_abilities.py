"""Opt-in Xenia patch: five abilities for Gold created players without the 50 trophies.

The game already has this rule. Create Player allows one ability for Bronze, two
for Silver and three for Gold, and five for Gold once the profile has unlocked
all 50 trophies. One routine decides it, at 0x84A4C488 in the base game:

    bl   all_trophies_unlocked
    ...                          ; r11 = 2 when unlocked, else 0
    addi r11, r11, 3             ; Gold limit: 3 or 5   <- LIMIT_SITE
    addi r4, r11, -1

The patch replaces that one word with ``li r11, 5``. Bronze and Silver branch
past it and keep their limits. Nothing is written to the profile or the save;
players are stored by the game's own Create Player screen.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct
import tomllib

from .apf2k8_playcall_patch import IMAGE_BASE, PROFILES, TITLE_ID, check_image, export_patch
from .errors import ValidationError

DEFAULT_ENABLED = False
CLASSIFICATION = "EXPERIMENTAL"
FILENAME = "54540807-studio-gold-abilities.patch.toml"
NAME = "Five abilities for Gold created players"
LIMIT_SITE = 0x84A4C4EC
TU_DELTA = 0xED8  # the routine is 0x84A4D360 in Title Update 1.1
RETAIL_WORD = 0x396B0003  # addi r11,r11,3
PATCH_WORD = 0x39600005  # li r11,5
# From the trophy test's result to the tier check: position independent, so the
# same four words must surround the limit in both images.
CONTEXT = (0x7D6B5910, 0x556B07BC, RETAIL_WORD, 0x388BFFFF)


def address(profile) -> int:
    if profile not in PROFILES:
        raise ValidationError("Choose BASE or Title Update 1.1")
    return LIMIT_SITE + (TU_DELTA if profile == PROFILES[1] else 0)


@dataclass(frozen=True)
class PatchDocument:
    profile: object
    enabled: bool = DEFAULT_ENABLED

    def __post_init__(self):
        if self.profile not in PROFILES or type(self.enabled) is not bool:
            raise ValidationError("Choose a supported image and a boolean enable flag")

    @property
    def words(self):
        return ((address(self.profile), PATCH_WORD),)

    @property
    def receipt(self):
        return {"schema": "apf2k8_gold_abilities/v1", "classification": CLASSIFICATION,
                "profile": self.profile.name, "image_sha256": self.profile.sha256, "enabled": self.enabled,
                "scope": "Create Player and Edit Player, Gold tier only."}

    def as_toml(self) -> str:
        site, word = self.words[0]
        return "\n".join((
            'title_name = "All-Pro Football 2K8"', f'title_id = "{TITLE_ID}"',
            f'hash = "{self.profile.module_hash}"', "", "[[patch]]", f'name = "{NAME}"',
            'desc = "Gold created players can have five abilities without unlocking all 50 trophies. '
            'Silver stays at two and Bronze at one."',
            'author = "2K Football Mod Tools"', f"is_enabled = {str(self.enabled).lower()}", "",
            "[[patch.be32]]", f"address = 0x{site:08X}", f"value = 0x{word:08X}")) + "\n"


def parse_payload(payload: bytes) -> PatchDocument:
    try:
        parsed = tomllib.loads(payload.decode("utf-8"))
        profile = next(p for p in PROFILES if p.module_hash == parsed["hash"])
        row, = parsed["patch"]
        document = PatchDocument(profile, row["is_enabled"])
        if parsed != tomllib.loads(document.as_toml()):
            raise ValueError("Metadata or instructions differ from the canonical patch")
        return document
    except (UnicodeError, ValueError, TypeError, KeyError, StopIteration) as exc:
        raise ValidationError(f"Choose a canonical Studio Gold-abilities patch: {exc}") from exc


def canonical_payload(payload: bytes):
    document = parse_payload(payload)
    return document.profile, document.enabled


def verify_image(image: bytes, document: PatchDocument) -> dict:
    """Prove the retail limit is where this patch writes, on the exact game image."""
    if check_image(image) != document.profile:
        raise ValidationError("Gold-abilities document and executable profiles differ")
    if struct.unpack_from(">4I", image, address(document.profile) - 8 - IMAGE_BASE) != CONTEXT:
        raise ValidationError("The Gold ability limit is not where this patch expects it")
    return document.receipt


def write_patch(document: PatchDocument, output: Path) -> dict:
    output = Path(output)
    if output.is_symlink():
        raise ValidationError("Choose a regular patch output file")
    receipt = export_patch(document, output, {"input_paths": []})
    if parse_payload(output.read_bytes()) != document:
        raise ValidationError("Gold-abilities patch readback differs")
    return receipt
