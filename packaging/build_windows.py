"""Build the Windows release files into dist/.

    python packaging/build_windows.py            everything, unsigned
    python packaging/build_windows.py --program  only the program folder (PyInstaller)
    python packaging/build_windows.py --package [--sign]
                                                 the zip, installer and checksums from that folder

    dist/K5Studio/             the program folder
    dist/K5Studio-win64.zip    that folder plus portable.txt
    dist/K5Studio-Setup.exe    the installer (needs Inno Setup 6)
    dist/SHA256SUMS.txt        hashes of the two downloads

--program needs packaging/requirements-build.txt. --package uses only the standard library and Inno
Setup, so in a release nothing from PyPI runs where the signing identity is; with --sign it first has
K5Studio.exe signed, and Inno Setup the uninstaller and Setup.exe (packaging/authenticode.ps1).
"""
import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from k5studio import __version__  # noqa: E402

DIST, BUILD = ROOT / "dist", ROOT / "build"
APP = DIST / "K5Studio"
EXE = APP / "K5Studio.exe"
SETUP, ZIP = DIST / "K5Studio-Setup.exe", DIST / "K5Studio-win64.zip"
AUTHENTICODE = ROOT / "packaging" / "authenticode.ps1"
PORTABLE = """This file makes K5 Studio portable: it keeps its preferences, profiles and backups in this
folder rather than in %APPDATA%\\K5 Studio. Delete it to use %APPDATA%\\K5 Studio instead.
"""


def program():
    shutil.rmtree(DIST, ignore_errors=True)
    BUILD.mkdir(exist_ok=True)
    numbers = ", ".join(__version__.split(".")) + ", 0"
    strings = {"CompanyName": "James Cupps", "FileDescription": "K5 Studio", "FileVersion": __version__,
               "InternalName": "K5Studio", "LegalCopyright": "Copyright (c) James Cupps. MIT license.",
               "OriginalFilename": "K5Studio.exe", "ProductName": "K5 Studio", "ProductVersion": __version__}
    (BUILD / "version_info.txt").write_text(
        f"VSVersionInfo(ffi=FixedFileInfo(filevers=({numbers}), prodvers=({numbers}), mask=0x3f, flags=0x0, "
        "OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)), kids=[StringFileInfo([StringTable('040904B0', ["
        + ", ".join(f"StringStruct({k!r}, {v!r})" for k, v in strings.items())
        + "])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])\n", encoding="utf-8")
    subprocess.run([sys.executable, "-m", "PyInstaller", str(ROOT / "packaging" / "k5studio.spec"), "--noconfirm",
                    "--clean", "--distpath", str(DIST), "--workpath", str(BUILD / "pyinstaller")], check=True, cwd=ROOT)


def find_iscc():
    env = os.environ.get
    for p in (env("ISCC"), shutil.which("iscc"),
              Path(env("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Inno Setup 6" / "ISCC.exe",
              Path(env("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe"):
        if p and Path(p).is_file():
            return str(p)
    raise SystemExit("Inno Setup 6 not found: install it, or set ISCC to ISCC.exe")


def package(sign):
    if not EXE.is_file():
        raise SystemExit(f"no {EXE}: run with --program first")
    if sign:
        subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", str(AUTHENTICODE), str(EXE)], check=True)
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(APP.rglob("*")):
            if p.is_file():
                z.write(p, Path("K5Studio") / p.relative_to(APP))
        z.writestr("K5Studio/portable.txt", PORTABLE)
        for doc in ("LICENSE", "THIRD-PARTY-NOTICES.md"):
            z.write(ROOT / doc, f"K5Studio/{doc}")
    args = [find_iscc(), f"/DAppVersion={__version__}", "/Q"]
    if sign:
        # $f is the file (quoted) and $q a quote, in Inno Setup's own syntax.
        args += ["/DSign", f"/Sauthenticode=pwsh -NoProfile -NonInteractive -File $q{AUTHENTICODE}$q $f"]
    subprocess.run(args + [str(ROOT / "packaging" / "K5Studio.iss")], check=True, cwd=ROOT)
    (DIST / "SHA256SUMS.txt").write_text("".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in (SETUP, ZIP)), encoding="ascii", newline="\n")


def main(argv):
    if set(argv) - {"--program", "--package", "--sign"} or ("--sign" in argv and "--package" not in argv):
        raise SystemExit(__doc__)
    if "--package" not in argv:
        program()
    if "--program" not in argv:
        package("--sign" in argv)
    for p in sorted(DIST.iterdir()):
        if p.is_file():
            print(f"  {p.name:24} {p.stat().st_size:>12,} bytes")


if __name__ == "__main__":
    main(sys.argv[1:])
