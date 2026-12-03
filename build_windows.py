"""Build the Windows x64 portable ZIP in dist/."""

import os
from pathlib import Path
import shutil
import sys

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parent
APP = "ChiikawaFriends"


def main():
    if sys.platform != "win32" or os.environ.get("PROCESSOR_ARCHITECTURE") != "AMD64":
        raise SystemExit("Build this ZIP with x64 Python on Windows.")
    dist = ROOT / "dist"
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    PyInstaller.__main__.run([
        "--windowed", "--onedir", "--noupx", "--noconfirm",
        "--name", APP, "--icon", str(ROOT / "art" / "friends.ico"),
        "--distpath", str(dist), "--workpath", str(build), "--specpath", str(build),
        *(f"--add-data={ROOT / directory}:{directory}"
          for directory in ("art", "fonts", "frames", "friends_frames")),
        str(ROOT / "friends.pyw"),
    ])
    shutil.copy2(ROOT / "README.md", dist / APP / "README.md")
    archive = shutil.make_archive(str(dist / "chiikawa-desktop-friends-windows-x64"), "zip", dist, APP)
    print(f"Built {archive}")


if __name__ == "__main__":
    main()
