"""Extract the Chinese release notes for a tag from CHANGELOG.md.

    python packaging/release_notes.py v1.18.0 dist/release-notes.md

Used by .github/workflows/windows-exe.yml so GitHub Releases ship clean
Simplified Chinese download instructions and changelog entries instead of
GitHub's auto-generated English commit dump.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"
REPO = "xxxxxgold/YunCOC"

HEADER = """## 下载与运行说明

1. 下载下方 **`YunCOC-windows.zip`**，解压到本地目录（例如 `D:\\YunCOC`）。
2. 安装 **MuMu 模拟器 12**、**雷电模拟器 9/14** 或 **BlueStacks 5**，登录《部落冲突》并将游戏内语言设为 **English**（设置 → Language）。
3. 双击目录中的 **`YunCOC.exe`** 启动（若 Windows SmartScreen 弹出拦截提示，选择 **更多信息 → 仍要运行**）。

> 说明：`YunCOC-files.json` 与 `YunCOC-part-*.zip` 供软件内置增量更新自动拉取使用，首次手动下载只需获取 `YunCOC-windows.zip`。

---

## 本版更新记录
"""

FOOTER = f"""
---

- 完整变更历史：[CHANGELOG.md](https://github.com/{REPO}/blob/main/CHANGELOG.md)
- 使用指南与截图：[README.zh-CN.md](https://github.com/{REPO}/blob/main/README.zh-CN.md)
"""


def extract_section(tag: str, text: str) -> str:
    """Return the markdown body under ``## [<version>]`` for ``tag``."""
    version = re.sub(r"^[vV]", "", tag.strip())
    pattern = re.compile(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
    match = pattern.search(text)
    if not match:
        raise ValueError(f"CHANGELOG.md 中未找到版本 [{version}] 的更新记录")
    body = match.group(1).strip()
    body = re.sub(r"\n---\s*$", "", body).strip()
    if not body:
        raise ValueError(f"CHANGELOG.md 中版本 [{version}] 的更新记录为空")
    return body


def build_notes(tag: str, changelog_path: Path = CHANGELOG) -> str:
    section = extract_section(tag, changelog_path.read_text(encoding="utf-8"))
    return f"{HEADER}\n{section}\n\n{FOOTER.lstrip()}"


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: python packaging/release_notes.py <tag> <output.md>", file=sys.stderr)
        return 2
    tag, out_path = argv[1], Path(argv[2])
    try:
        notes = build_notes(tag)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(notes, encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(f"::error::{exc}", file=sys.stderr)
        return 1
    print(f"Wrote Chinese release notes for {tag} to {out_path} ({len(notes)} chars)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
