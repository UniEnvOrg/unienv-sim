"""Where the examples find their assets. Set MENAGERIE_DIR to a clone of
https://github.com/google-deepmind/mujoco_menagerie (default: ./mujoco_menagerie)."""

import os
from pathlib import Path

ASSETS = Path(__file__).with_name("assets")
MENAGERIE = Path(os.environ.get("MENAGERIE_DIR", "mujoco_menagerie")).expanduser()
