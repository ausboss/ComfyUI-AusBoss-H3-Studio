"""Loads the pack's modules without a running server."""

import importlib
from pathlib import Path
import sys
import types

ROOT = Path(__file__).resolve().parents[1]
if "h3_studio_pack" not in sys.modules:
    package = types.ModuleType("h3_studio_pack")
    package.__path__ = [str(ROOT / "nodes")]
    sys.modules["h3_studio_pack"] = package


def load(name):
    return importlib.import_module(f"h3_studio_pack.{name}")


def fake_folders(base):
    """A folder_paths with input, output and temp under base."""
    folders = types.ModuleType("folder_paths")
    for kind in ("input", "output", "temp"):
        (Path(base) / kind).mkdir(parents=True, exist_ok=True)
        setattr(folders, f"get_{kind}_directory", lambda kind=kind: str(Path(base) / kind))

    def annotated(name):
        for kind in ("output", "input", "temp"):
            if name.endswith(f"[{kind}]"):
                return name[: -len(kind) - 3], str(Path(base) / kind)
        return name, None

    folders.annotated_filepath = annotated
    folders.get_save_image_path = lambda prefix, output, *_: (output, prefix, len(list(Path(output).glob(f"{prefix}_*.mp4"))) + 1, "", prefix)
    sys.modules["folder_paths"] = folders
    return folders
