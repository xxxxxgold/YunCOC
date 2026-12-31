"""Modular Simplified Chinese display-only log translation rules for COCFARM.

Each submodule exports:
- EXACT: dict[str, str]
- TEMPLATES: list[tuple[str, str]]  # (printf-style English log fmt, Chinese template with {1}, {2:res}, ...)
- REGEX_RULES: list[tuple[str, object]]  # optional raw (regex_str, repl_or_fn) for complex patterns
"""

from __future__ import annotations

from importlib import import_module

_MODULES = ("battle", "builder_war", "village_clan", "system")


def load_all() -> tuple[dict[str, str], list[tuple[str, str]], list[tuple[str, object]]]:
    exact: dict[str, str] = {}
    templates: list[tuple[str, str]] = []
    regex_rules: list[tuple[str, object]] = []
    for name in _MODULES:
        try:
            mod = import_module(f"farmbot.zh_log_rules.{name}")
        except ModuleNotFoundError:
            continue
        exact.update(getattr(mod, "EXACT", ()))
        templates.extend(getattr(mod, "TEMPLATES", ()))
        regex_rules.extend(getattr(mod, "REGEX_RULES", ()))
    return exact, templates, regex_rules
