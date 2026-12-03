#!/usr/bin/env python3
"""Private path config for the b81 stream-roster-logic lane tools.

The lane tools are development helpers, but they live under ``tools/``, which the
release gate greps for host paths.  Keep every absolute path in a git-ignored
JSON file (``B81/stream-roster-logic/paths.local.json``) or in environment
variables, and load them here.

Keys: release, base_128, base_64, base_body, xbe, roster, model_inputs,
nflverse, assets, project, contracts.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = Path(os.environ.get("B81_STREAM_PATHS", ROOT / "B81/stream-roster-logic/paths.local.json"))


def _load() -> dict:
    if CONFIG.is_file():
        data = json.loads(CONFIG.read_text(encoding="utf-8"))
    else:
        data = {}
    for key in ("release", "base_128", "base_64", "base_body", "xbe", "roster",
                "model_inputs", "nflverse", "assets", "project", "contracts"):
        value = os.environ.get(f"B81_STREAM_{key.upper()}") or data.get(key)
        if value:
            data[key] = Path(value)
    missing = [key for key in ("release", "base_128", "base_64", "base_body", "xbe", "roster",
                               "model_inputs", "nflverse", "assets", "project", "contracts") if key not in data]
    if missing:
        raise SystemExit(f"{CONFIG}: define {', '.join(missing)} or set B81_STREAM_<KEY>")
    return data


PATH = _load()
RELEASE = PATH["release"]
BASE_128 = PATH["base_128"]
BASE_64 = PATH["base_64"]
BASE_BODY = PATH["base_body"]
XBE = PATH["xbe"]
ROSTER = PATH["roster"]
MODEL_INPUTS = PATH["model_inputs"]
NFLVERSE = PATH["nflverse"]
ASSETS = PATH["assets"]
PROJECT = PATH["project"]
CONTRACTS = PATH["contracts"]
