from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

APP_NAME = "PhotoWatermark"
ROOT = Path(__file__).resolve().parent
ICON_PNG = ROOT / "icon.png"
BUILD_DIR = ROOT / "build"
DIST_DIR = ROOT / "dist"
ICON_ICO = BUILD_DIR / "app_icon.ico"
ENTRYPOINT = ROOT / "app.py"

DATA_FILES = [
    ROOT / "icon.png",
    ROOT / "assets" / "fonts" / "NotoSansTC-VariableFont_wght.ttf",
]


def require_file(path: Path) -> None:
    if not path.exists():
        raise SystemExit(f"Missing required file: {path}")


def make_ico() -> None:
    require_file(ICON_PNG)
    BUILD_DIR.mkdir(exist_ok=True)
    image = Image.open(ICON_PNG).convert("RGBA")
    image.save(
        ICON_ICO,
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )


def add_data_arg(path: Path) -> str:
    target_dir = path.relative_to(ROOT).parent
    target = "." if str(target_dir) == "." else str(target_dir)
    return f"{path}{os.pathsep}{target}"


def build() -> None:
    require_file(ENTRYPOINT)
    make_ico()

    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        APP_NAME,
        "--icon",
        str(ICON_ICO),
    ]

    for data_file in DATA_FILES:
        if data_file.exists():
            command.extend(["--add-data", add_data_arg(data_file)])

    command.append(str(ENTRYPOINT))
    subprocess.run(command, cwd=ROOT, check=True)
    print(f"Built {DIST_DIR / (APP_NAME + '.exe')}")


if __name__ == "__main__":
    build()
