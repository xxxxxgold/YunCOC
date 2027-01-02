"""Regression tests for Cycle 60 P0/P1/P2 fixes across claims, walk, notify, upgradable, history, and tasks."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from farmbot import accounts, claims, history, notify, upgradable
from farmbot.botparts.village import VillageMixin
from farmbot.config import Config, DeviceConfig
from farmbot.device import GameNotInstalled
from farmbot.game import T
from farmbot.tasks import capital_army, darkrun, export, upgrade, walk, war_donate
from farmbot.tasks.search import Loot


def test_claims_played_elsewhere_matches_default_bluestacks_and_ldplayer_holder(tmp_path, monkeypatch):
    monkeypatch.setattr(claims, "_alive", lambda pid: True)
    monkeypatch.setattr(claims, "_started", lambda pid: 12345)
    bs_name = claims.instance_name(DeviceConfig(mode="bluestacks", bluestacks_instance=""))
    assert claims.claim(bs_name, farm=2, folder=tmp_path, pid=99991) is None
    assert (tmp_path / "instance_bluestacks.json").exists()
    assert claims.played_elsewhere("bluestacks", folder=tmp_path, pid=99992) == 2

    ld_name = claims.instance_name(DeviceConfig(mode="ldplayer", ldplayer="LDPlayer 9", ldplayer_index=0))
    assert claims.claim(ld_name, farm=3, folder=tmp_path, pid=99991) is None
    assert claims.holder_elsewhere(ld_name, folder=tmp_path, pid=99992) == 3


def test_walk_there_buckets_health_to_avoid_redundant_hsv(monkeypatch):
    cvt_calls = [0]
    real_cvt = cv2.cvtColor

    def count_cvt(img, code):
        cvt_calls[0] += 1
        return real_cvt(img, code)

    monkeypatch.setattr(cv2, "cvtColor", count_cvt)
    monkeypatch.setattr(walk, "_bars", lambda s, h, hsv=None: [])
    walk._THERE.clear()
    frame = np.zeros((100, 100, 3), np.uint8)
    assert walk._there(frame, 0.90) == []
    assert walk._there(frame, 0.85) == []
    assert cvt_calls[0] == 1  # same "g" bucket and shortest=8.0


def test_export_and_war_donate_propagate_game_not_installed_without_cleanup(monkeypatch):
    closed = []
    monkeypatch.setattr(export, "can_copy", lambda g, c: True)
    monkeypatch.setattr(export, "_copy", lambda g, c, n: (_ for _ in ()).throw(GameNotInstalled("pkg", "ser")))
    monkeypatch.setattr(export, "close_all_windows", lambda g: closed.append("export"))
    cb = SimpleNamespace(text=lambda: "orig", set_text=lambda t: None)
    game = SimpleNamespace(stop_event=SimpleNamespace(is_set=lambda: False))
    with pytest.raises(GameNotInstalled):
        export.copy_village(game, clipboard=cb)
    assert closed == []

    monkeypatch.setattr(war_donate, "_has", lambda g, n: True)
    monkeypatch.setattr(war_donate.donate, "_pictures", lambda p: [])
    monkeypatch.setattr(war_donate.war, "open_war", lambda g, any_day=True: (_ for _ in ()).throw(GameNotInstalled("pkg", "ser")))
    monkeypatch.setattr(war_donate.war, "leave", lambda g: closed.append("war"))
    cfg = Config().war
    cfg.donate_army = ["Giant"]
    wg = SimpleNamespace(vision=SimpleNamespace(library=SimpleNamespace(root=Path("."))),
                         stop_event=SimpleNamespace(is_set=lambda: False))
    with pytest.raises(GameNotInstalled):
        war_donate.donate_to_all(wg, cfg)
    assert closed == []


def test_capital_army_set_army_cancels_on_unexpected_fill_error(monkeypatch):
    clicked = []

    class _Game:
        stop_event = SimpleNamespace(is_set=lambda: False)
        screen = np.zeros((10, 10, 3), np.uint8)

        def click_when_visible(self, name, timeout=0):
            return True

        def wait_for(self, name, timeout=0):
            return True

        def has(self, name):
            return True

        def refresh(self):
            return self.screen

        def wait(self, s):
            pass

        def click(self, name):
            clicked.append(name)
            return True

    monkeypatch.setattr(capital_army, "_read_unlocked_pages", lambda g, c: ({"super_miner"}, [{}, {}], 1))
    monkeypatch.setattr(capital_army, "choose", lambda d, u, h: capital_army.Plan("m", [("super_miner", 0)], []))
    monkeypatch.setattr(capital_army, "fill", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(RuntimeError, match="boom"):
        capital_army.set_army(_Game(), "Capital Peak", {}, None, T)
    assert T.CAPITAL_ARMY_CANCEL in clicked


def test_notify_cn_webhook_extra_error_code_and_desktop_whitespace(monkeypatch):
    sent_bodies = []

    class _Resp:
        def __init__(self, body: bytes):
            self._body = body

        def read(self):
            return self._body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

    def fake_urlopen(req, timeout=0):
        sent_bodies.append(json.loads(req.data.decode("utf-8")))
        return _Resp(b'{"errcode": 0, "errmsg": "ok"}')

    monkeypatch.setattr(notify.urllib.request, "urlopen", fake_urlopen)
    payload = notify.message("Daily", "Done", image=True)
    notify._post("https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=abc", payload, {}, extra=["Loot: gold 1M"])
    assert "Loot: gold 1M" in sent_bodies[-1]["markdown"]["content"]

    monkeypatch.setattr(notify.urllib.request, "urlopen",
                        lambda req, timeout=0: _Resp(b'{"errcode": 93000, "errmsg": "invalid webhook"}'))
    with pytest.raises(OSError, match="93000"):
        notify._post("https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=abc", payload, {})

    monkeypatch.setattr(notify.sys, "platform", "win32")
    monkeypatch.setattr(notify.subprocess, "run",
                        lambda *a, **k: SimpleNamespace(returncode=1, stderr="\r\n  \n", stdout=""))
    with pytest.raises(OSError, match="PowerShell exit code 1"):
        notify._desktop("Hi", "Body")


def test_upgradable_path_for_accounts_tagged_and_history_rewrite_cache(tmp_path):
    assert upgradable.path_for(tmp_path / "myvillage.village.json") == tmp_path / "myvillage.upgradable.json"
    assert upgradable.path_for(tmp_path / "village.json") == tmp_path / "upgradable.json"

    linked = []
    profiles = SimpleNamespace(player_tags=SimpleNamespace(kept=lambda n: True, link=lambda t, n: linked.append((t, n))))
    assert accounts._tagged(profiles, "#TAG1", False, (accounts.ASK, False)) == (accounts.ASK, False)
    assert linked == []

    csv_path = tmp_path / "attacks.csv"
    when = datetime.now().replace(microsecond=0).isoformat(timespec="seconds")
    csv_path.write_text(
        "time,account,gold,elixir,dark,stars,damage,duration\n"
        f"{when},Bob,1000,1000,10,1,50,30\n",
        encoding="utf-8",
    )
    assert [r.account for r in history.book(csv_path).rows] == ["Bob"]
    history.rename_accounts(csv_path, {"Bob": "Jim"})  # same length rewrite
    assert [r.account for r in history.book(csv_path).rows] == ["Jim"]


def test_war_donate_darkrun_village_idle_and_upgrade_free_lab(monkeypatch):
    refreshes = [0]
    flicks = [0]
    monkeypatch.setattr(war_donate.donate, "_flick_along", lambda *a, **k: flicks.__setitem__(0, flicks[0] + 1))
    g = SimpleNamespace(size=(1177, 920), refresh=lambda: refreshes.__setitem__(0, refreshes[0] + 1))
    shown = [SimpleNamespace(name="Archer", available=True)]
    assert war_donate._nothing_fits(g, [], 0, "Ice Golem", shown=shown, at_start=True) is False
    assert refreshes[0] == 0 and flicks[0] == 0

    # darkrun._zap_fast skips trailing refresh on last turn
    z_ref = [0]
    dg = SimpleNamespace(screen=np.zeros((10, 10, 3), np.uint8), bar_page=0,
                         refresh=lambda: z_ref.__setitem__(0, z_ref[0] + 1) or np.zeros((10, 10, 3), np.uint8))
    monkeypatch.setattr(darkrun, "aim_point", lambda g, at, cfg: at)
    monkeypatch.setattr(darkrun.attack, "cast_burst", lambda *a, **k: None)
    monkeypatch.setattr(darkrun.attack, "_wait", lambda *a, **k: None)
    monkeypatch.setattr(darkrun, "_dark_after", lambda g, cfg, left: 0)
    cfg = Config()
    cfg.attack.dark_lightning = 2
    darkrun._zap_fast(dg, cfg, [(100, 100)], SimpleNamespace(), 2, 1000, [], lambda: False)
    assert z_ref[0] == 0

    # VillageMixin _idle_home=(None, None) keeps caching active after invalidation
    bot = VillageMixin.__new__(VillageMixin)
    s1 = object()
    v_ref = [0]
    bot.game = SimpleNamespace(screen=None, refresh=lambda: (v_ref.__setitem__(0, v_ref[0] + 1), setattr(bot.game, "screen", s1), s1)[2])
    bot._idle_home = (None, None)
    assert bot._idle_refresh() is s1 and bot._idle_refresh() is s1
    assert v_ref[0] == 1

    # upgrade.upgrade uses free_lab(refresh=False) == 0 before opening Build list
    called_kinds = []
    ug = SimpleNamespace(
        vision=object(),
        screen=np.zeros((10, 10, 3), np.uint8),
        has=lambda n: True,
        find=lambda n: None,
        clock=lambda: 0.0,
        stop_event=SimpleNamespace(is_set=lambda: False),
    )
    monkeypatch.setattr(upgrade, "goblins", lambda g: set())
    monkeypatch.setattr(upgrade, "free_builders", lambda g: 1)
    monkeypatch.setattr(upgrade, "_open_list", lambda g: True)
    monkeypatch.setattr(upgrade, "_in_order", lambda g, kinds, *a, **k: called_kinds.extend(kinds) or 0)
    monkeypatch.setattr(upgrade, "_put_helpers_to_work", lambda *a, **k: None)
    monkeypatch.setattr(upgrade, "close_all_windows", lambda g: None)
    monkeypatch.setattr(upgrade, "deselect", lambda g: None)
    from farmbot.buildlistparts import counters
    monkeypatch.setattr(counters, "free_lab", lambda g, refresh=True: 0)
    monkeypatch.setattr(upgrade, "free_lab", counters.free_lab)
    uc = Config()
    uc.upgrade.enabled = uc.upgrade.lab = uc.upgrade.buildings = True
    uc.upgrade.pets = uc.upgrade.heroes = uc.upgrade.equipment = False
    upgrade.upgrade(ug, uc, lambda *a: Loot(9_000_000, 9_000_000, 0), {"gold", "elixir"})
    assert "research" not in called_kinds
