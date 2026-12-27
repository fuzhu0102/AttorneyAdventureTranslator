"""Prepare the Windows version resource and notices for the release build."""

from importlib.metadata import distribution
from pathlib import Path
import re
import shutil
import sys

from src.version import APP_BASENAME, APP_VERSION


ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
PACKAGES = (
    "PySide6-Essentials", "shiboken6", "tree-sitter", "tree-sitter-javascript",
    "PyInstaller", "PyJWT", "cryptography", "cffi", "pycparser",
)


def windows_version(version: str) -> tuple[int, int, int, int]:
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:(?:\.(\d+))|(?:-beta\.(\d+)))?", version)
    if not match:
        raise ValueError(f"Invalid application version: {version}")
    major, minor, patch, revision, beta = match.groups()
    number = tuple(int(part or 0) for part in (major, minor, patch, revision or beta))
    if any(part > 65535 for part in number):
        raise ValueError(f"Windows version component exceeds 65535: {version}")
    return number


def write_version_resource():
    number = windows_version(APP_VERSION)
    (BUILD / "version-info.txt").write_text(f"""VSVersionInfo(
    ffi=FixedFileInfo(
        filevers={number}, prodvers={number}, mask=0x3f, flags={0x2 if "-beta." in APP_VERSION else 0},
        OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
    kids=[
        StringFileInfo([StringTable('040904B0', [
            StringStruct('FileDescription', 'Attorney Adventure Translator'),
            StringStruct('FileVersion', '{APP_VERSION}'),
            StringStruct('OriginalFilename', '{APP_BASENAME}.exe'),
            StringStruct('ProductName', 'Attorney Adventure Translator'),
            StringStruct('ProductVersion', '{APP_VERSION}')
        ])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])
    ]
)
""", encoding="utf-8")


def write_notices():
    notices = BUILD / "notices"
    if notices.resolve() != notices:
        raise ValueError("The release notice directory must be inside the project without redirects.")
    if notices.exists():
        shutil.rmtree(notices)
    notices.mkdir(parents=True)
    for name in ("LICENSE", "LGPL-3.0.txt", "THIRD_PARTY_NOTICES.md"):
        shutil.copyfile(ROOT / name, notices / name)
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if python_license.is_file():
        shutil.copyfile(python_license, notices / "Python-LICENSE.txt")
    for name in PACKAGES:
        installed = distribution(name)
        for path in installed.files or ():
            if len(path.parts) < 2 or not path.parts[0].endswith(".dist-info"):
                continue
            relative = Path(*path.parts[1:])
            if relative.parts[0] == "licenses" or relative.name.upper().startswith(("LICENSE", "COPYING", "NOTICE")):
                target = notices / name / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(installed.locate_file(path), target)


if __name__ == "__main__":
    BUILD.mkdir(exist_ok=True)
    write_version_resource()
    write_notices()
