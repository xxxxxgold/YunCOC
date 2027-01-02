"""Command line: run the bot, open the GUI, and calibrate from screenshots."""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

import cv2
import numpy as np

from farmbot import bluestacks, catalog, imagefile, platform, text
from farmbot.accounts import load_active
from farmbot.bot import Bot
from farmbot.config import EMULATORS, Config, ensure_config
from farmbot.device import AdbDevice, DeviceError
from farmbot.game import Game, T, normalize_screen
from farmbot.geometry import Rect
from farmbot.vision import TemplateLibrary, Vision


def _config(args: argparse.Namespace) -> Config:
    # Like the GUI, use farmbot.toml when no file is named, creating it from
    # the starting profile on first run.
    if args.config is None:
        ensure_config("farmbot.toml")
        return load_active("farmbot.toml")
    return load_active(args.config)


def _device(args: argparse.Namespace, cfg: Config, retry: bool = False) -> AdbDevice:
    """The device; with ``retry``, an emulator that doesn't answer is restarted (see open_device_retrying)."""
    if args.serial:  # an explicit address always wins
        cfg.device.mode, cfg.device.serial = "manual", args.serial
    return platform.open_device(cfg.device, retry=retry)


def _screen(args: argparse.Namespace, cfg: Config) -> np.ndarray:
    if getattr(args, "image", None):
        image = imagefile.read(args.image, cv2.IMREAD_COLOR)
        if image is None:
            raise FileNotFoundError(f"cannot read {args.image}")
    else:
        image = _device(args, cfg).screenshot()
    return normalize_screen(image, _vision(cfg), cfg.device.ui_scale)


def _vision(cfg: Config) -> Vision:
    return Vision(TemplateLibrary(cfg.bot.templates), cfg.bot.threshold)


class StillDevice:
    """A device that always shows the same screenshot (for ``inspect``)."""

    def __init__(self, screen: np.ndarray):
        self._screen = screen

    def screenshot(self) -> np.ndarray:
        return self._screen


def cmd_screenshot(args: argparse.Namespace) -> int:
    cfg = _config(args)
    image = _screen(args, cfg)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    imagefile.write(str(out), image)
    print(f"saved {out} ({image.shape[1]}x{image.shape[0]}, scaled to the bot's coordinates)")
    return 0


def cmd_crop(args: argparse.Namespace) -> int:
    if args.x < 0 or args.y < 0 or args.w <= 0 or args.h <= 0:
        print("crop rectangle must have x >= 0, y >= 0, w > 0, h > 0", file=sys.stderr)
        return 1
    cfg = _config(args)
    image = _screen(args, cfg)
    r = Rect(args.x, args.y, args.w, args.h)
    if r.y >= image.shape[0] or r.x >= image.shape[1]:
        print("crop rectangle is outside the image", file=sys.stderr)
        return 1
    crop = image[r.y:r.y + r.h, r.x:r.x + r.w]
    if crop.size == 0:
        print("crop rectangle is outside the image", file=sys.stderr)
        return 1
    out = Path(cfg.bot.templates) / f"{args.name}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    imagefile.write(str(out), crop)
    print(f"saved template {out}")
    return 0


def cmd_locate(args: argparse.Namespace) -> int:
    cfg = _config(args)
    matches = _vision(cfg).find_all(_screen(args, cfg), args.name, args.threshold)
    for m in matches:
        print(f"{m.name}\t({m.x}, {m.y})\tscore {m.score:.3f}")
    if not matches:
        print("no match")
    return 0 if matches else 2


def cmd_learn_digits(args: argparse.Namespace) -> int:
    cfg = _config(args)
    region = Rect(args.x, args.y, args.w, args.h)
    saved = text.learn(_screen(args, cfg), region, args.text, Path(cfg.bot.templates) / T.LOOT_FONT, replace=args.replace)
    print(f"saved {len(saved)} glyph(s): {', '.join(p.name for p in saved) or 'none new'}")
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    """Show what the bot sees on a scouting screen."""
    from farmbot.inspect import describe

    cfg = _config(args)
    lines, overlay = describe(_screen(args, cfg), cfg, _vision(cfg))
    print("\n".join(lines))
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    imagefile.write(str(out), overlay)
    print(f"overlay: {out}")
    return 0


def cmd_devices(args: argparse.Namespace) -> int:
    install = bluestacks.find_install()
    if install is None:
        print("BlueStacks 5 not found.")
        return 2
    print(f"BlueStacks: {install.install_dir}")
    print(f"ADB access: {'on' if install.adb_enabled else 'OFF (Settings > Advanced > Android Debug Bridge)'}")
    print(f"Running:    {'yes' if bluestacks.is_running() else 'no'}")
    for inst in install.instances:
        print(f"  - {inst.label}")
    return 0


def cmd_pictures(args: argparse.Namespace) -> int:
    library = TemplateLibrary(_config(args).bot.templates)
    feature = None
    for p in catalog.PICTURES:
        if p.feature != feature:
            feature = p.feature
            print(f"\n{feature}{' (required)' if p.required else ''}")
        count = len(library.paths(p.name))
        mark = "ok " if count else "MISSING" if p.required else "ADD" if p.feature == catalog.QUICK_EXIT else "-  "
        extra = f" x{count}" if p.folder and count else ""
        print(f"  {mark:7} {p.name}{extra}: {p.where}")
    missing = catalog.missing(library, required_only=True)
    if missing:
        print(f"\n{len(missing)} required picture(s) missing. Add them under Settings → Pictures in the window, or with 'farmbot crop'.")
    return 2 if missing else 0


def cmd_run(args: argparse.Namespace) -> int:
    from farmbot import instances

    if args.farm < 1:
        print(f"error: farm number must be 1 or higher (got {args.farm})", file=sys.stderr)
        return 1
    if args.farm > 1:  # another farm's settings (the Farms page adds them)
        instances.mend_sizes()
        path = instances.config_path(args.farm)
        if not path.is_file():
            print(f"error: there's no farm {args.farm} (add it on the Farms page)", file=sys.stderr)
            return 1
        cfg = load_active(path)
        cfg.home = path.parent
        instances.mark(args.farm)
    else:
        cfg = _config(args)
        # The farm's folder, as the window has it: the village data is kept there and read once a
        # day, not again every run (18 Nov: each run from the command line went to Data Export).
        cfg.home = Path(args.config or "farmbot.toml").resolve().parent
        instances.mark(1)
    from farmbot import i18n, trace

    i18n.use(cfg.bot.language)
    if args.max_attacks is not None:
        cfg.bot.max_attacks = args.max_attacks
    if getattr(args, "trace", None):
        cfg.trace.mode = args.trace
    missing = [] if cfg.search.maintain_only else catalog.missing(TemplateLibrary(cfg.bot.templates), required_only=True)
    if missing:
        print("error: pictures missing: " + ", ".join(p.name for p in missing) + " (see 'farmbot pictures')", file=sys.stderr)
        return 1
    if not cfg.search.maintain_only and catalog.slow_exit(TemplateLibrary(cfg.bot.templates)):
        print("note: without buttons/return_home and buttons/okay the bot closes the game to leave each battle")
    from farmbot import claims

    instance = claims.instance_name(cfg.device)
    elsewhere = claims.claim(instance, args.farm)
    if elsewhere is not None:
        print(f"error: {instances.describe(cfg.device)} is already played by farm {elsewhere} "
              "in another COCFARM process: stop it first", file=sys.stderr)
        return 1
    recorder = None
    try:
        device = _device(args, cfg, retry=True)
        stop = threading.Event()
        signal.signal(signal.SIGINT, lambda *_: stop.set())
        reopen = (lambda: bluestacks.restart_emulator(cfg.device)) if cfg.device.mode in EMULATORS else None
        recorder = trace.open_recorder(cfg, farm=args.farm, device=device)
        Bot(Game(device, _vision(cfg), stop_event=stop, ui_scale=cfg.device.ui_scale,
                 window_scale=cfg.device.window_scale,
                 picture_scales=cfg.device.picture_scales,
                 recorder=recorder), cfg, reopen_device=reopen).run()
    finally:
        if recorder is not None:
            saved = recorder.close()
            if saved is not None:
                print(f"trace saved: {saved}")
        claims.release(instance)
        current_instance = claims.instance_name(cfg.device)
        if current_instance != instance:
            claims.release(current_instance)
    return 0


def _resolve_session(args: argparse.Namespace, cfg: Config) -> Path:
    from farmbot import instances

    raw = Path(args.session)
    if raw.is_dir():
        return raw.resolve()
    root = instances.resolve(cfg, cfg.trace.folder or "recordings")
    candidate = root / args.session
    if candidate.is_dir():
        return candidate.resolve()
    raise FileNotFoundError(f"trace session not found: {args.session} (looked in {root})")


def cmd_trace(args: argparse.Namespace) -> int:
    from farmbot import instances, trace, trace_report

    cfg = _config(args)
    cfg.home = Path(args.config or "farmbot.toml").resolve().parent
    root = instances.resolve(cfg, cfg.trace.folder or "recordings")
    action = args.trace_action
    if action == "list":
        sessions = trace.list_sessions(root, limit=args.limit)
        if not sessions:
            print(f"No trace sessions in {root}")
            return 0
        for s in sessions:
            st = s["stats"]
            mb = s["size_bytes"] / (1024 * 1024)
            print(f"{s['session_id']}\t{s['mode']}\ttrigger={s['trigger']}\t"
                  f"{s['duration_s']:.1f}s\tframes={st.get('frames_saved', 0)}\t"
                  f"errors={st.get('errors', 0)}\t{mb:.1f} MB")
        return 0
    session_dir = _resolve_session(args, cfg)
    if action == "render":
        written = trace_report.render_session(session_dir, max_frames=args.max_frames)
        trace.write_summary(session_dir)
        print(f"rendered {len(written)} annotated frame(s) in {session_dir / 'annotated'}")
        return 0
    if action == "export":
        out = Path(args.output) if args.output else None
        redact_flag = not args.raw
        dest = trace_report.export_bundle(session_dir, out=out, redact=redact_flag,
                                          templates=cfg.bot.templates, render=args.render)
        print(f"exported trace bundle: {dest}")
        return 0
    if action == "digest":
        summary = session_dir / "summary.md"
        if not summary.is_file() or args.refresh:
            trace.write_summary(session_dir)
        print(summary.read_text(encoding="utf-8"))
        return 0
    return 1


def cmd_gui(args: argparse.Namespace) -> int:
    from farmbot.gui_wake import bring_up_open, hand_over_start

    if args.start:
        if hand_over_start():  # a COCFARM is open: it starts instead
            return 0
    elif bring_up_open(Path(args.config or "farmbot.toml").resolve().parent):
        return 0  # COCFARM is open on these settings already: shown instead of a second one
    from farmbot import gui_lang, i18n, recovery, splash  # Qt is only needed here

    cfg_path = Path(args.config or "farmbot.toml")
    early_lang = ""
    if cfg_path.is_file():
        try:
            import tomllib

            early_lang = str(tomllib.loads(cfg_path.read_text(encoding="utf-8-sig")).get("bot", {}).get("language", ""))
        except Exception:
            early_lang = ""
    splash.application()
    i18n.use(early_lang or gui_lang.system_language())
    splash.show()  # while the rest loads
    if recovery.locked_folder(Path(args.config or "farmbot.toml").resolve().parent):
        return 1
    if recovery.begin():  # this version's last start never reached the window (a crash or a hang)
        code = recovery.offer("COCFARM didn't finish starting last time.", stale=True)
        if code is not None:
            return code
    from farmbot import installed
    from farmbot.gui import run_gui

    if installed.built():
        from farmbot import carry

        # Before this folder takes over Installed apps: where your farms were until now.
        carry.look(Path(args.config or "farmbot.toml").resolve().parent)
    installed.ensure()  # in the Start menu and Installed apps

    return run_gui(args.config or "farmbot.toml", args.serial, start=args.start)


def cmd_uninstall(args: argparse.Namespace) -> int:
    from farmbot import installed

    return installed.uninstall()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="farmbot", description=__doc__)
    parser.add_argument("-c", "--config", default=None, help="TOML settings file")
    parser.add_argument("-s", "--serial", default=None, help="ADB serial, overrides the config")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("gui", help="open the control window")
    p.add_argument("--start", action="store_true",
                   help="start farm 1 straight away (Windows opens COCFARM so: Close COCFARM between upgrades)")
    p.set_defaults(func=cmd_gui)

    p = sub.add_parser("uninstall", help="remove COCFARM (the built exe's folder), after asking")
    p.set_defaults(func=cmd_uninstall)

    p = sub.add_parser("run", help="start farming without the GUI (Ctrl+C to stop)")
    p.add_argument("--max-attacks", type=int, default=None)
    p.add_argument("--farm", type=int, default=1, help="which farm's settings (the GUI's Farms page adds them)")
    p.add_argument("--trace", choices=("off", "blackbox", "full"), default=None,
                   help="override AI diagnostic trace recording mode for this run")
    p.set_defaults(func=cmd_run)

    tp = sub.add_parser("trace", help="inspect, render, or export AI diagnostic trace sessions")
    tsub = tp.add_subparsers(dest="trace_action", required=True)
    tl = tsub.add_parser("list", help="list recorded trace sessions")
    tl.add_argument("--limit", type=int, default=20)
    tl.set_defaults(func=cmd_trace)
    tr = tsub.add_parser("render", help="render click/swipe/match overlays for a session")
    tr.add_argument("session", help="session folder name or path")
    tr.add_argument("--max-frames", type=int, default=200)
    tr.set_defaults(func=cmd_trace)
    te = tsub.add_parser("export", help="export a redacted diagnostic zip bundle for AI sharing")
    te.add_argument("session", help="session folder name or path")
    te.add_argument("-o", "--output", default=None, help="output .zip path")
    te.add_argument("--redact", action="store_true", default=True, help="redact personal details (default)")
    te.add_argument("--raw", action="store_true", help="skip redaction (local private use only)")
    te.add_argument("--render", action="store_true", help="include rendered annotated overlays")
    te.set_defaults(func=cmd_trace)
    td = tsub.add_parser("digest", help="print the AI summary.md for a session")
    td.add_argument("session", help="session folder name or path")
    td.add_argument("--refresh", action="store_true", help="regenerate summary.md before printing")
    td.set_defaults(func=cmd_trace)

    p = sub.add_parser("devices", help="list BlueStacks instances and their ADB ports")
    p.set_defaults(func=cmd_devices)

    p = sub.add_parser("pictures", help="list the button pictures the bot uses and which are missing")
    p.set_defaults(func=cmd_pictures)

    p = sub.add_parser("screenshot", help="save the device screen (scaled to bot coordinates)")
    p.add_argument("output", nargs="?", default="screens/screen.png")
    p.set_defaults(func=cmd_screenshot)

    p = sub.add_parser("inspect", help="show loot, troop cards and deploy points the bot sees")
    p.add_argument("--image", help="screenshot file instead of the live screen")
    p.add_argument("--output", default="screens/inspect.png")
    p.set_defaults(func=cmd_inspect)

    p = sub.add_parser("crop", help="cut a template out of a screenshot")
    p.add_argument("image")
    for name in ("x", "y", "w", "h"):
        p.add_argument(name, type=int)
    p.add_argument("name", help="template name, e.g. buttons/return_home")
    p.set_defaults(func=cmd_crop)

    p = sub.add_parser("locate", help="test a template against a screenshot or the live screen")
    p.add_argument("name")
    p.add_argument("--image", help="screenshot file instead of the live screen")
    p.add_argument("--threshold", type=float, default=None)
    p.set_defaults(func=cmd_locate)

    p = sub.add_parser("learn-digits", help="learn loot digit shapes from a number on screen")
    p.add_argument("image")
    for name in ("x", "y", "w", "h"):
        p.add_argument(name, type=int)
    p.add_argument("text", help='the number shown, e.g. "1 582 869"')
    p.add_argument("--replace", action="store_true", help="overwrite digits already learned")
    p.set_defaults(func=cmd_learn_digits)
    return parser


LOG_FILE = "logs/farmbot.log"
LOG_DAYS = 14


def log_to_file(path: str) -> None:
    """Keep the activity log on disk too: a new file each midnight, the last
    ``LOG_DAYS`` days kept, so a problem can be looked at after the fact."""

    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        handler = _DailyLog(path, when="midnight", backupCount=LOG_DAYS, encoding="utf-8")
    except OSError as exc:
        logging.getLogger(__name__).warning("Not logging to %s: %s", path, exc)
        return
    handler.addFilter(_farm_tag)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(farm_tag)s%(name)s: %(message)s"))
    logging.getLogger().addHandler(handler)


class _DailyLog(TimedRotatingFileHandler):
    """A new file each midnight, unless another program (a second COCFARM
    window) has the log open: Windows won't rename it then. It carries on
    in the same file until the next midnight, rather than lose every line
    (the standard handler tries again, and fails, for each one)."""

    def rotate(self, source: str, dest: str) -> None:
        try:
            super().rotate(source, dest)
        except OSError:
            pass  # (not logged: this runs inside the log's own handler, and a line here would come back to it)


def _farm_tag(record: logging.LogRecord) -> bool:
    """Marks the lines of farm 2 and up with their farm (see farmbot/instances.py)."""
    if not hasattr(record, "farm_tag"):
        farm = getattr(record, "farm", 0)
        record.farm_tag = f"[farm {farm}] " if farm > 1 else ""
    return True


_LEVEL_ZH = {"DEBUG": "调试", "INFO": "信息", "WARNING": "警告", "ERROR": "错误", "CRITICAL": "严重"}


class _ConsoleFormatter(logging.Formatter):
    """Display-only Chinese console log formatter; disk log (farmbot.log) stays English."""

    def format(self, record: logging.LogRecord) -> str:
        from farmbot import i18n

        if not i18n.current().lower().startswith("zh"):
            return super().format(record)
        from farmbot.zh_log import translate_log

        ts = self.formatTime(record, self.datefmt)
        lvl = _LEVEL_ZH.get(record.levelname, record.levelname)
        msg, _ = translate_log(record.getMessage())
        line = f"{ts} {lvl:<4s} {msg}"
        if record.exc_info and not record.exc_text:
            record.exc_text = self.formatException(record.exc_info)
        if record.exc_text:
            line = f"{line}\n{record.exc_text}"
        return line


def gui_main() -> int:
    """``cocfarm``: open the GUI (a windowed program, so no console opens)."""
    return main(["gui", *sys.argv[1:]])


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    # Windows consoles default to a code page without characters like "→".
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    console = logging.StreamHandler()
    console.setFormatter(_ConsoleFormatter("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S"))
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        handlers=[console],
    )
    if args.func in (cmd_run, cmd_gui):
        log_to_file(LOG_FILE)
        from farmbot import diag

        diag.install(Path(LOG_FILE).parent)  # (a windowed program has no console for what nothing caught)
        logging.getLogger(__name__).info(diag.startup())  # first thing a bug report's log shows
    try:
        return args.func(args)
    except (DeviceError, FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
