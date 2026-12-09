"""Build a macOS .app and ZIP for the architecture of the active Python."""

from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parent
APP = "MjgFriends"


def main():
    architecture = platform.machine()
    if sys.platform != "darwin" or architecture not in {"arm64", "x86_64"}:
        raise SystemExit("Build this ZIP with arm64 or x86_64 Python on macOS.")

    dist = ROOT / "dist"
    bundle_dir = dist / f"macos-{architecture}"
    build = ROOT / "build" / f"macos-{architecture}"
    build.mkdir(parents=True, exist_ok=True)
    PyInstaller.__main__.run([
        "--windowed", "--onedir", "--noupx", "--noconfirm",
        "--name", APP, "--icon", str(ROOT / "art" / "friends.ico"),
        "--target-arch", architecture,
        "--hidden-import", "friends_macos", "--exclude-module", "winsound",
        "--osx-bundle-identifier", "io.github.genie4youu.mjgdesktopfriends",
        "--distpath", str(bundle_dir), "--workpath", str(build), "--specpath", str(build),
        *(f"--add-data={ROOT / directory}:{directory}"
          for directory in ("art", "fonts", "frames", "friends_frames")),
        str(ROOT / "friends.pyw"),
    ])

    archive = dist / f"mjg-desktop-friends-macos-{architecture}.zip"
    with TemporaryDirectory(dir=dist) as temp:
        temporary_archive = Path(temp) / archive.name
        subprocess.run([
            "/usr/bin/ditto", "-c", "-k", "--sequesterRsrc", "--keepParent",
            str(bundle_dir / f"{APP}.app"), str(temporary_archive),
        ], check=True)
        temporary_archive.replace(archive)
    print(f"Built {archive}")


if __name__ == "__main__":
    main()
