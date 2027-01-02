"""The window's languages: ``locales/{code}.json``, one nested file per
language, each with a ``meta`` block (``code``, ``name``, ``native_name``)
and the same keys as ``locales/en.json``.

The window's text is written in English in the code; :func:`tr` turns an
English text into the chosen language's. It finds the English text's key
in ``en.json`` and takes that key's text from the chosen language's file.
Text made while the window runs ("Town Hall 7") is matched against the
English texts with placeholders (``"Town Hall {level}"``), and the
placeholders' values carried over into the translation. Anything not
found (a key missing from the language's file, a text with no key, a
language with no file) stays in English.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

log = logging.getLogger(__name__)

LOCALES = Path(__file__).resolve().parent.parent / "locales"
ENGLISH = "en"
PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
RIGHT_TO_LEFT = {"ar", "fa", "he", "ur"}  # languages written right to left: the window is mirrored for them
RLM = "\u200f"  # the right-to-left mark (invisible): what follows starts a right-to-left text
LATIN_START = re.compile(r"\s*[A-Za-z]")  # a text starting with an English word or name
TEMPLATE_LETTERS = 4  # a text with placeholders needs this many letters besides them to be matched by its shape


def flatten(tree: dict, prefix: str = "") -> dict[str, str]:
    """``{"a": {"b": "text"}}`` -> ``{"a.b": "text"}`` (``meta`` left out)."""
    out: dict[str, str] = {}
    for key, value in tree.items():
        if not prefix and key == "meta":
            continue
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            out.update(flatten(value, path))
        elif isinstance(value, str):
            out[path] = value
    return out


_GRP_RE = re.compile(r"([A-Za-z][A-Za-z /&-]*?)\s*\((\d+)\)")
_COLON_RE = re.compile(r":\s+")
_CACHE_MAX = 4096


def read(code: str, folder: Path | None = None) -> dict:
    """A language's file as it is ({} if it's missing or unreadable)."""
    path = (folder or LOCALES) / f"{code}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        log.warning("Couldn't read the %s language file", code, exc_info=True)
        return {}


def available(folder: Path | None = None, first: str = "") -> list[tuple[str, str, str]]:
    """Every language with a file: (code, English name, own name), ``first``
    first (the language Windows is in), then English, then by English name."""
    found = []
    for path in sorted((folder or LOCALES).glob("*.json")):
        if path.stem.endswith(".extra"):
            continue
        raw_meta = read(path.stem, folder).get("meta")
        meta = raw_meta if isinstance(raw_meta, dict) else {}
        found.append((str(meta.get("code") or path.stem),
                      str(meta.get("name") or path.stem),
                      str(meta.get("native_name") or path.stem)))
    return sorted(found, key=lambda lang: (lang[0] != first, lang[0] != ENGLISH, lang[1]))


def match(tags, codes) -> str:
    """The language to show for Windows' display languages ``tags``, most
    wanted first ("de-DE", "pt-PT", "zh-Hant-TW"), among the ``codes`` with a
    file. The first tag with a file of its own wins, English included (a
    German speaker whose Windows is in English first gets English): its
    exact code, else its language's (pt-PT -> pt-BR). Chinese goes by its
    script: Traditional (zh-Hant, zh-TW, zh-HK, zh-MO) -> zh-TW, else zh-CN,
    and either takes the other when only the other has a file. Tagalog
    (tl) is Filipino (fil). English when none has one."""
    by_code = {c.lower(): c for c in codes}
    by_language: dict[str, str] = {}
    for code in codes:
        by_language.setdefault(code.split("-")[0].lower(), code)
    for tag in tags:
        tag = str(tag).replace("_", "-").strip()
        if not tag:
            continue
        exact = by_code.get(_meant(tag))
        found = exact or by_language.get(tag.split("-")[0].lower())
        if found:
            return found
    return ENGLISH


def _meant(tag: str) -> str:
    """The code a Windows language tag means, in lower case: Chinese by its
    script ("zh-Hant-TW" -> "zh-tw"), Tagalog as Filipino."""
    parts = tag.lower().split("-")
    if parts[0] == "zh":
        return "zh-tw" if any(p in ("hant", "tw", "hk", "mo") for p in parts[1:]) else "zh-cn"
    if parts[0] == "tl":
        return "fil"
    return tag.lower()


def right_to_left(code: str) -> bool:
    """``code``'s language is written right to left (Arabic, Persian)."""
    return code.split("-")[0].lower() in RIGHT_TO_LEFT


def english_endings(english: str) -> set[str]:
    """The placeholders that only make an English plural: ``{attacks2}``
    right after a word ("attack{attacks2}" -> "attack" or "attacks"). A
    second value of the same name elsewhere ("{amount} gold and {amount2}
    elixir") is a value of its own."""
    names = PLACEHOLDER.findall(english)
    return {m.group(1) for m in re.finditer(r"[^\W\d_]\{([A-Za-z_]\w*2)\}", english) if m.group(1)[:-1] in names}


def same_placeholders(english: str, translated: str) -> bool:
    """``translated`` has ``english``'s placeholders: all of them, and no
    others, except that it may leave out an English plural's ending
    (``{attacks2}`` beside ``{attacks}``: "attack{attacks2}" -> "attack" or
    "attacks"), which only English needs."""
    want, have = set(PLACEHOLDER.findall(english)), set(PLACEHOLDER.findall(translated))
    return have <= want and want - have <= english_endings(english)


def _shape(english: str) -> tuple[re.Pattern, list[str]] | None:
    """A text with placeholders as a pattern matching what it becomes."""
    names = PLACEHOLDER.findall(english)
    if not names or len(re.findall(r"[^\W\d_]", PLACEHOLDER.sub("", english))) < TEMPLATE_LETTERS:
        return None
    if re.fullmatch(r"(?:\{[A-Za-z_]\w*\}){2,}\s+[A-Za-z]{1,5}", english):
        return None
    endings = english_endings(english)
    parts, at, seen = [], 0, set()
    for m in PLACEHOLDER.finditer(english):
        parts.append(re.escape(english[at:m.start()]))
        name = m.group(1)
        # An English plural's ending ("attack{attacks2}") is "s" or nothing, never more of a word
        # ("{len} farm{len2}" mustn't take "Start farming").
        value = r"(?:s|es)?" if name in endings else ".+?"
        parts.append(f"(?P={name})" if name in seen else f"(?P<{name}>{value})")
        seen.add(name)
        at = m.end()
    parts.append(re.escape(english[at:]))
    return re.compile("".join(parts), re.DOTALL), names


class Catalog:
    """One language's texts, keyed by their English text."""

    def __init__(self, code: str = ENGLISH, folder: Path | None = None):
        self.code = code
        self.rtl = right_to_left(code)
        english = flatten(read(ENGLISH, folder))
        own = flatten(read(code, folder)) if code != ENGLISH else {}
        self.texts: dict[str, str] = {}
        shapes = []

        def add_pair(text: str, done: str, label: str = "") -> None:
            if not done or done == text or text in self.texts:
                return
            if not same_placeholders(text, done):
                log.debug("The %s text of %s has other placeholders than the English: left in English", code, label)
                return
            done = text[:len(text) - len(text.lstrip())] + done.strip() + text[len(text.rstrip()):]
            self.texts[text] = done
            shape = _shape(text)
            if shape is not None:
                shapes.append((len(PLACEHOLDER.sub("", text)), shape[0], done))

        for key, text in english.items():
            add_pair(text, own.get(key, ""), key)
        if code != ENGLISH:
            extra_path = (folder or LOCALES) / f"{code}.extra.json"
            if extra_path.is_file():
                try:
                    extra = json.loads(extra_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    extra = {}
                if isinstance(extra, dict):
                    for text, done in extra.items():
                        if isinstance(text, str) and isinstance(done, str):
                            add_pair(text, done, f"extra:{text[:30]}")
            if code.lower().startswith("zh"):
                from farmbot import zh_terms

                for text, done in zh_terms.ENTITY_ZH.items():
                    add_pair(text, done, f"entity:{text}")
        # What's already translated (the window shows it, and hands it back when a widget shows again).
        self.done = set(self.texts.values())
        self.upper = {text.upper(): done.upper() for text, done in self.texts.items()}
        # The longest first: "Town Hall {level} plans" before "Town Hall {level}".
        self.shapes = [(pattern, re.compile(pattern.pattern, re.I | re.S), done)
                       for _, pattern, done in sorted(shapes, key=lambda s: -s[0])]
        self._cache: dict[str, str] = {}

    def tr(self, text: str) -> str:
        done = self._tr(text)
        if self.rtl and done != text and LATIN_START.match(done):
            # Arabic or Persian that starts with an English word ("COCFARM نفسه: ...", "ADB والصوت"):
            # Qt takes a text's direction from its first letter, which ran the sentence left to right.
            return RLM + done
        return done

    def _tr(self, text: str) -> str:
        if not self.texts or not text:
            return text
        done = self.texts.get(text)
        if done is not None:
            return done
        if text in self.done:
            return text
        cached = self._cache.get(text)
        if cached is not None:
            return cached
        out = self._tr_slow(text)
        if len(self._cache) >= _CACHE_MAX:
            self._cache.clear()
        self._cache[text] = out
        return out

    def _tr_slow(self, text: str) -> str:
        inner = text.strip()
        if inner != text and inner in self.texts:
            return text.replace(inner, self.texts[inner], 1)
        if inner.isupper():  # a label shown in capitals ("BASES SEEN"): its text upper-cased
            done = self.upper.get(inner)
            if done is not None:
                return text.replace(inner, done, 1)
        if "\n" in text:
            lines = [self._tr(line) for line in text.split("\n")]
            joined = "\n".join(lines)
            if joined != text:
                return joined
        capitals = inner.isupper()
        for pattern, any_case, done in self.shapes:
            m = pattern.fullmatch(text) or (any_case.fullmatch(text) if capitals else None)
            if m:
                # What went in may be a text of its own ("Gold" in "{name} gained").
                values = {k: self._tr(v) for k, v in m.groupdict().items()}
                out = PLACEHOLDER.sub(lambda p: values.get(p.group(1), p.group(0)), done)
                return out.upper() if capitals else out
        if "&&" in text:
            unesc = self._tr(text.replace("&&", "&"))
            if unesc != text.replace("&&", "&"):
                return unesc.replace("&", "&&")
        for prefix in ("•  ", "  • ", "✓ "):
            if text.startswith(prefix):
                rest = self._tr(text[len(prefix):])
                if rest != text[len(prefix):]:
                    return prefix + rest
        m_grp = _GRP_RE.fullmatch(inner)
        if m_grp:
            head = self._tr(m_grp.group(1))
            if head != m_grp.group(1):
                return text.replace(inner, f"{head} ({m_grp.group(2)})", 1)
        if not inner.startswith(("http://", "https://")) and _COLON_RE.search(inner):
            left, right = _COLON_RE.split(inner, maxsplit=1)
            t_left, t_right = self._tr(left), self._tr(right)
            if t_left != left or t_right != right:
                sep = "：" if self.code.lower().startswith("zh") else ": "
                return text.replace(inner, f"{t_left}{sep}{t_right}", 1)
        if inner[:1].isupper() and inner[1:2].islower():
            lowered = inner[0].lower() + inner[1:]
            if lowered in self.texts:
                return text.replace(inner, self.texts[lowered], 1)
        if self.code.lower().startswith("zh"):
            from farmbot import zh_terms

            mapped = zh_terms.zh_dynamic(inner)
            if mapped != inner:
                return text.replace(inner, mapped, 1)
        return text


_catalog = Catalog(ENGLISH)
_as_is: set[str] = set()  # text already in another language: shown as written
_speak_cache: dict[tuple[str, str, int], Catalog] = {}


def _locale_mtime(code: str, folder: Path | None = None) -> int | None:
    if not code or code == ENGLISH or "/" in code or "\\" in code or code.endswith(".extra"):
        return None
    try:
        st = ((folder or LOCALES) / f"{code}.json").stat()
    except OSError:
        return None
    return st.st_mtime_ns


def use(code: str, folder: Path | None = None) -> str:
    """Show the window in ``code``'s language from now on (English when it
    has no file). Returns the code in use."""
    global _catalog
    target = code if (code == ENGLISH or _locale_mtime(code, folder) is not None) else ENGLISH
    _catalog = Catalog(target, folder)
    _as_is.clear()
    return _catalog.code


def speak(code: str, text: str, folder: Path | None = None) -> str:
    """``text`` (English) in ``code``'s language, not the one in use (to tell
    something in the language just picked), and kept so: the window shows it
    as written."""
    mtime = _locale_mtime(code, folder)
    if code != ENGLISH and mtime is not None:
        key = (code, str(folder or LOCALES), mtime)
        cat = _speak_cache.get(key)
        if cat is None:
            if len(_speak_cache) >= 4:
                _speak_cache.clear()
            cat = _speak_cache[key] = Catalog(code, folder)
        done = cat.tr(text)
    else:
        done = text
    _as_is.add(done)
    return done


def current() -> str:
    return _catalog.code


def tr(text: str) -> str:
    """``text`` (English) in the language in use."""
    return text if text in _as_is else _catalog.tr(text)
