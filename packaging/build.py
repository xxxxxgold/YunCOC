"""Build COCFARM (farmbot) as a folder with COCFARM.exe in it, and zip it.

    pip install -e . pyinstaller
    python packaging/build.py            # texts may still wait for their translation
    python packaging/build.py --release  # none may: what the workflow runs for a release
    python packaging/build.py --folder   # only dist/COCFARM/, to try a change: no zips

What didn't change since the last build here (build/) is used again, but for a release.

Run it on Windows to get a Windows exe (PyInstaller can't cross-compile);
the GitHub Actions "windows-exe" workflow does that on every push, and
publishes the zip as a GitHub Release for every v* tag. The result is dist/COCFARM/,
dist/COCFARM-windows.zip, and the same files in parts for updates
(dist/COCFARM-part-*.zip, listed in dist/COCFARM-files.json).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
NAME = "YunCOC"
APP = DIST / NAME

UNUSED_QT = [f"PySide6.{m}" for m in (
    "QtWebEngineCore", "QtWebEngineWidgets", "QtWebEngineQuick", "QtWebChannel", "QtWebSockets",
    "QtMultimedia", "QtMultimediaWidgets", "QtSpatialAudio", "QtQuick", "QtQuickWidgets", "QtQuick3D",
    "QtQml", "QtQuickControls2", "QtPositioning", "QtLocation", "QtPdf", "QtPdfWidgets", "Qt3DCore",
    "Qt3DRender", "QtDataVisualization", "QtGraphs", "QtBluetooth", "QtNfc", "QtSensors",
    "QtSerialPort", "QtSql", "QtTest", "QtDesigner", "QtHelp", "QtUiTools", "QtTextToSpeech",
    "QtRemoteObjects", "QtScxml", "QtStateMachine", "QtHttpServer", "QtNetworkAuth", "QtOpenGLWidgets",
)] + ["qfluentwidgets.multimedia", "PIL", "tkinter"]

# PyInstaller, but for one thing: after each of the thousand times it looks into a DLL, the library it does that
# with has Python go through everything in memory for what can be let go of. That was over half of the build.
PYINSTALLER = """
import gc, types, pefile
pefile.gc = types.SimpleNamespace(collect=lambda: 0)
gc.freeze()
from PyInstaller.__main__ import run
run()
"""

# Parts of Python and numpy that nothing in COCFARM loads: their own test, debugging and Fortran tools, and
# what they'd only use for things COCFARM doesn't do (tests/test_build_keeps_imports.py checks that it doesn't).
UNUSED_PYTHON = [
    "asyncio", "bdb", "doctest", "ftplib", "multiprocessing", "pdb", "pydoc", "pydoc_data", "unittest", "xmlrpc",
    "_pydecimal", "yaml", "numpy.ctypeslib", "numpy.f2py", "numpy.fft", "numpy.polynomial",
    "numpy.random", "numpy.testing", "numpy.typing",
]

START_HERE = """YunCOC 使用说明
===============

1. 安装受支持的安卓模拟器（推荐 MuMu 模拟器 12、雷电模拟器 9/14 或 BlueStacks 5），并登录《部落冲突》。
2. 将游戏内语言设为 English（游戏设置 → Language），以便视觉模板与 OCR 稳定识别。
3. 双击 YunCOC.exe 启动（若 Windows SmartScreen 弹出提示，点击「更多信息 → 仍要运行」）。
4. 首次启动会打开引导：选择模拟器、检查游戏画面与打鱼方案，点击开始即可后台运行。

配置（farmbot.toml）、模板图片（templates）、进攻记录（attacks.csv）与错误截图（screens）均保存在当前目录。
若窗口未正常打开，请查看同目录下的 farmbot.log。

使用自动化脚本违反 Supercell 服务条款，请自行评估并承担账号风险。
"""


# Bundled files the app never loads (it reads screenshots, not video, and
# draws its window with Qt Widgets: no QML, PDF or translations). QtNetwork
# stays: one COCFARM open at a time talks over its local pipe (gui_wake.py);
# 1.9.0 left it out and wouldn't open (issue 19).
# About 90 MB unpacked; every update downloads the zip, so this matters.
UNUSED_FILES = [
    "cv2/opencv_videoio_ffmpeg*.dll",  # video codecs
    "PySide6/opengl32sw.dll",  # software OpenGL fallback
    "PySide6/QtOpenGL.pyd", "PySide6/Qt6OpenGL.dll",  # (no other file in the build loads it)
    "PySide6/Qt6Pdf.dll", "PySide6/Qt6Qml*.dll", "PySide6/Qt6Quick*.dll", "PySide6/Qt6VirtualKeyboard.dll",
    "PySide6/translations",
    "PySide6/plugins/tls", "PySide6/plugins/networkinformation", "PySide6/plugins/platforminputcontexts",
    "PySide6/plugins/generic", "PySide6/plugins/platforms/qdirect2d.dll",
    # Windows' own C runtime: Windows 10 and later (Qt runs on nothing older) always use the one they have.
    "ucrtbase.dll", "api-ms-win-*.dll",
    *(f"PySide6/plugins/imageformats/q{f}.dll" for f in ("pdf", "tiff", "webp", "tga", "wbmp", "icns")),
]


def prune(internal: Path) -> None:
    """Delete UNUSED_FILES, and any OpenSSL that Python's own ssl module
    doesn't load (PyInstaller can pick up a second copy from Qt)."""
    removed = 0
    for pattern in UNUSED_FILES:
        for path in internal.glob(pattern):
            removed += sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.is_dir()                 else path.stat().st_size
            shutil.rmtree(path) if path.is_dir() else path.unlink()
    import pefile  # comes with PyInstaller

    used = set()
    for module in ("_ssl.pyd", "_hashlib.pyd"):
        pe = pefile.PE(str(internal / module), fast_load=True)
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
        used |= {entry.dll.decode().lower() for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", [])}
        pe.close()
    for path in [*internal.glob("libssl-*.dll"), *internal.glob("libcrypto-*.dll")]:
        if path.name.lower() not in used:
            removed += path.stat().st_size
            path.unlink()
    print(f"pruned {removed / 2**20:.0f} MB of unused files")


def add_licenses(app: Path) -> None:
    """COCFARM's license, the third-party notices, and the license files of
    the libraries whose notices travel with their binaries."""
    from importlib.metadata import distribution

    shutil.copy(ROOT / "LICENSE", app / "LICENSE.txt")
    shutil.copy(ROOT / "THIRD_PARTY_NOTICES.md", app / "THIRD_PARTY_NOTICES.md")
    shutil.copytree(ROOT / "licenses", app / "licenses")
    for package, folder in (("opencv-python-headless", "opencv-python"), ("numpy", "numpy")):
        target = app / "licenses" / folder
        target.mkdir(parents=True, exist_ok=True)
        for file in distribution(package).files or []:
            parts = file.parts
            in_metadata = bool(parts) and parts[0].endswith(".dist-info")
            is_license = "licenses" in parts[1:-1] or "licen" in file.name.lower()
            if in_metadata and is_license:
                src = Path(file.locate())
                if not src.is_file():
                    continue
                rel = Path(*parts[parts.index("licenses") + 1:]) if "licenses" in parts[1:-1] else Path(file.name)
                dst = target / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(src, dst)


def make_zip(folder: Path, archive: Path) -> Path:
    """``folder`` zipped (with it as the top folder), deflated at its best:
    every update downloads this. Plain deflate, so Explorer still opens it."""
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in sorted(folder.rglob("*")):
            zf.write(path, path.relative_to(folder.parent).as_posix())
    return archive


def languages_ready(problems: list[str], release: bool) -> bool:
    """Whether the language files (``problems``: what locales.check found)
    allow a build. New and changed texts are translated in one pass at a
    release, so only a release needs them all: any other build names them
    and goes on. Anything else wrong stops every build."""
    import locales

    waiting: list[str] = []
    wrong: list[str] = []
    for p in problems:
        if locales.waits(p) and (not release or not p.startswith("zh-CN.json:")):
            waiting.append(p)
        else:
            wrong.append(p)
    if waiting:
        texts = {p.split(": ", 1)[1] for p in waiting if locales.NEEDED in p}
        print(f"warning: {len(texts)} text(s) wait for their translation (shown in English until the next release):\n  "
              + "\n  ".join(sorted(texts)), file=sys.stderr)  # (stderr: takes any character on any console)
    if wrong:
        print("error: the language files need work first:\n  " + "\n  ".join(wrong), file=sys.stderr)
    return not wrong


def main() -> int:
    # dist/COCFARM is a working COCFARM once run (the Start menu may point to
    # it): its settings and accounts would go with it.
    kept = [name for name in ("farmbot.toml", "profiles", "instances", "attacks.csv") if (APP / name).exists()]
    if kept:
        print(f"error: {APP} holds a COCFARM's own data ({', '.join(kept)}); "
              "move them somewhere safe (or delete them) first", file=sys.stderr)
        return 1
    sys.path.insert(0, str(ROOT / "packaging"))
    import locales

    if not languages_ready(locales.check(), release="--release" in sys.argv[1:]):
        return 1
    release = "--release" in sys.argv[1:]
    if DIST.exists():
        try:
            shutil.rmtree(DIST)
        except OSError as exc:
            print(f"error: couldn't clear {DIST} (close YunCOC or anything using it first): {exc}", file=sys.stderr)
            return 1
    if release:  # (PyInstaller itself sees what changed since the last build; a release takes no chances)
        shutil.rmtree(ROOT / "build", ignore_errors=True)
    subprocess.run([
        sys.executable, "-c", PYINSTALLER, "--noconfirm", *(["--clean"] if release else []),
        "--name", NAME, "--windowed", "--onedir",
        "--icon", str(ROOT / "packaging" / "cocfarm.ico"),
        "--add-data", f"{ROOT / 'farmbot' / 'assets'}{os.pathsep}farmbot/assets",
        "--add-data", f"{ROOT / 'farmbot' / 'profiles'}{os.pathsep}farmbot/profiles",
        "--add-data", f"{ROOT / 'locales'}{os.pathsep}locales",  # the window's languages (farmbot/i18n.py)
        "--add-data", f"{ROOT / 'farmbot' / 'ocr.ps1'}{os.pathsep}farmbot",  # Windows' OCR: reads player names
        "--add-data", f"{ROOT / 'farmbot' / 'attack_knowledge.json'}{os.pathsep}farmbot",  # what suits each army
        "--add-data", f"{ROOT / 'farmbot' / 'ocr_lines.ps1'}{os.pathsep}farmbot",  # and finds war maps' text
        # Their modules only: --collect-all also copied their source next to
        # the exe (4 MB, 3 MB of it Fluent's pictures), which runs from the
        # compiled copy anyway. They have no data files of their own.
        "--collect-submodules", "qfluentwidgets",
        "--collect-submodules", "qframelesswindow",
        "--collect-submodules", "farmbot",
        # ("__main__" is one PyInstaller adds itself: unsaid, it would think every time that the list had changed.)
        # Qt add-ons the window never uses; Fluent Widgets' optional media
        # player would otherwise pull in half a gigabyte of Qt.
        *(arg for m in [*UNUSED_QT, *UNUSED_PYTHON, "__main__"] for arg in ("--exclude-module", m)),
        "--distpath", str(DIST), "--workpath", str(ROOT / "build"), "--specpath", str(ROOT / "build"),
        str(ROOT / "packaging" / "farmbot_app.py"),
    ], check=True, cwd=ROOT)
    prune(APP / "_internal")
    # Pictures stay as plain files next to the exe so new ones can be added.
    # (Not the builder's own pictures, kept out of git too: their Clan Castle, their air troop cards.)
    own = {ROOT / "templates": ["redact"]}
    shutil.copytree(ROOT / "templates", APP / "templates", ignore=lambda folder, names: own.get(Path(folder), []))
    shutil.copy(ROOT / "farmbot.example.toml", APP / "farmbot.example.toml")
    add_licenses(APP)
    (APP / "START HERE.txt").write_text(START_HERE, encoding="utf-8")
    # The tests are for developers (and their screenshots private): never in the download.
    # (COCFARM's own files only: the libraries in _internal may carry tests of their own.)
    ours = [APP / "tests", *APP.glob("*.py"), *(APP / "_internal" / "farmbot").rglob("*"), *(APP / "templates").rglob("*")]
    tests = [p for p in ours if p.exists() and (p.name in ("tests", "conftest.py") or p.name.startswith("test_"))]
    if tests:
        print(f"error: test files in the build: {', '.join(str(p.relative_to(APP)) for p in tests[:5])}",
              file=sys.stderr)
        return 1
    if "--folder" in sys.argv[1:]:
        print(f"built {APP}")
        return 0
    from concurrent.futures import ThreadPoolExecutor

    from farmbot.update import write_parts

    with ThreadPoolExecutor(2) as both:  # (packing leaves Python free: the two take as long as one)
        zipped = both.submit(make_zip, APP, DIST / f"{NAME}-windows.zip")
        # The same files in parts, with their list: an update downloads only the parts that changed.
        listing = both.submit(write_parts, APP, DIST).result()
        archive = zipped.result()
    print(f"built {APP}, {archive} and {listing} with its parts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
