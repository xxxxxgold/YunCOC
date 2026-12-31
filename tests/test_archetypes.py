"""Contract and runtime-invariant tests for built-in Home Village archetypes."""

from __future__ import annotations

import copy
from dataclasses import fields

from farmbot import archetypes
from farmbot.config import AttackConfig, Config
from farmbot.configparts import choices


def test_catalog_count_unique_ids_and_valid_fields() -> None:
    assert len(archetypes.ARCHETYPES) == 17
    ids = [a.id for a in archetypes.ARCHETYPES]
    assert len(ids) == len(set(ids))

    attack_fields = {f.name for f in fields(AttackConfig)}
    assert set(archetypes.BASELINE) <= attack_fields
    for arch in archetypes.ARCHETYPES:
        assert set(arch.overrides) <= set(archetypes.BASELINE), f"{arch.id} sets unmanaged keys"
        assert arch.levels.start >= 3 and arch.levels.stop <= 20
        assert arch.name_zh and arch.name_en and arch.army_zh and arch.army_en and arch.how_zh and arch.how_en


def test_all_archetypes_validate_and_satisfy_attack_runtime_invariants() -> None:
    for arch in archetypes.ARCHETYPES:
        cfg = Config()
        cfg.attack = archetypes.applied(cfg.attack, arch)
        cfg.validate()
        a = cfg.attack

        # Valid enum choices from configparts/choices.py
        assert a.placement in choices.TROOP_PLACEMENTS
        assert a.spells in choices.SPELL_CHOICES
        assert a.spell_placement in choices.SPELL_PLACEMENTS
        assert a.spell_spot in choices.SPELL_SPOTS
        assert a.hero_walk in choices.HERO_WALKS
        assert a.quake_aim in choices.QUAKE_AIMS
        assert a.funnel in choices.FUNNELS
        assert a.push_lead in choices.PUSH_LEADS
        assert a.warden_mode in choices.WARDEN_MODES
        assert a.totem_timing in choices.TOTEM_TIMINGS
        assert a.lightning_target in choices.LIGHTNING_TARGETS

        # Runtime interaction invariants verified in farmbot/tasks/attack.py:
        # 1. pair_sides is shadowed unless placement == "spread"
        if a.pair_sides:
            assert a.placement == "spread", f"{arch.id}: pair_sides requires placement='spread'"

        # 2. Multi-AD airzap only runs when lightning_target == 'auto' and dark_run is False
        if a.zap_air_defenses:
            assert a.lightning_target == "auto", f"{arch.id}: zap_air_defenses needs lightning_target='auto'"
            assert not a.dark_run, f"{arch.id}: zap_air_defenses conflicts with dark_run"

        # 3. dark_run and league_bonus are mutually exclusive
        assert not (a.dark_run and a.league_bonus), f"{arch.id}: dark_run conflicts with league_bonus"

        # 4. spells_follow only activates on quake_aim=='path' or hero_walk!='off'
        if a.spells_follow:
            assert a.quake_aim == "path" or a.hero_walk != "off", f"{arch.id}: spells_follow would be inert"

        # 5. funnel / push_lead=='heroes' / rage_ahead require quake_aim=='path' and no hero walk
        if a.funnel != "off" or a.push_lead == "heroes" or a.rage_ahead:
            assert a.quake_aim == "path", f"{arch.id}: funnel/push_lead/rage_ahead requires quake_aim='path'"
            assert a.hero_walk == "off", f"{arch.id}: hero walk disables funnel/hero-lead"


def test_switching_across_all_archetypes_clears_stale_flags_and_preserves_user_fields() -> None:
    cfg = Config()
    cfg.search.min_gold = 888_000
    cfg.search.min_dark = 6_500
    cfg.attack.recipe = "MyCustomRecipe"
    cfg.attack.sides = ["nw", "se"]
    cfg.attack.deploy_lines = {"nw": [10, 20, 30, 40], "se": [50, 60, 70, 80]}
    before_search = copy.deepcopy(cfg.search)

    for arch in archetypes.ARCHETYPES:
        cfg.attack = archetypes.applied(cfg.attack, arch)
        cfg.validate()
        assert cfg.attack.archetype == arch.id
        for key, expected in archetypes.effective_settings(arch).items():
            assert getattr(cfg.attack, key) == expected, f"{arch.id}.{key} leaked stale value"
        # User calibration, recipe, and [search] must stay untouched
        assert cfg.search == before_search
        assert cfg.attack.recipe == "MyCustomRecipe"
        assert cfg.attack.sides == ["nw", "se"]
        assert cfg.attack.deploy_lines == {"nw": [10, 20, 30, 40], "se": [50, 60, 70, 80]}


def test_town_hall_ordering_prioritizes_matching_archetypes() -> None:
    for th in (5, 8, 11, 16):
        ranked = archetypes.ordered(th)
        assert len(ranked) == len(archetypes.ARCHETYPES)
        matches = [th in a.levels for a in ranked]
        # All matching archetypes must appear before any non-matching archetype
        assert matches == sorted(matches, reverse=True)
        assert any(matches)
    assert [a.id for a in archetypes.ordered(None)] == [a.id for a in archetypes.ARCHETYPES]


def test_status_state_machine_and_live_form_overlay() -> None:
    cfg = Config()
    state, arch, diffs = archetypes.status_for(cfg.attack)
    assert state == "custom" and arch is None and diffs == []

    qw_zap = archetypes.by_id("queen_walk_zap_dragons")
    assert qw_zap is not None
    cfg.attack = archetypes.applied(cfg.attack, qw_zap)

    state, arch, diffs = archetypes.status_for(cfg.attack)
    assert state == "exact" and arch == qw_zap and diffs == []

    # Unsaved live form overlay immediately reflects modification
    state, arch, diffs = archetypes.status_for(cfg.attack, {"attack.zap_air_defenses": False})
    assert state == "modified" and arch == qw_zap and diffs == ["zap_air_defenses"]

    # Dashboard and Attacking status summaries localize cleanly in zh-CN and en
    st_zh, text_zh, _ = archetypes.status_summary(cfg.attack, {"attack.zap_air_defenses": False}, lang="zh-CN")
    st_en, text_en, _ = archetypes.status_summary(cfg.attack, {"attack.zap_air_defenses": False}, lang="en",
                                                  for_dashboard=True)
    assert st_zh == "modified" and "已微调 1 项" in text_zh
    assert st_en == "modified" and "modified 1" in text_en

    # Unknown archetype id degrades safely to custom
    cfg.attack.archetype = "nonexistent_id"
    cfg.validate()
    state, arch, _ = archetypes.status_for(cfg.attack)
    # Settings still exactly match queen_walk_zap_dragons so inferred exact match succeeds
    assert state == "exact" and arch == qw_zap
