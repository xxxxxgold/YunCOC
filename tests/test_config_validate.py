"""Settings that end up in URLs and emulator shell commands are checked at
load: a shared settings file must not be able to aim them anywhere."""

import pytest

from farmbot.config import Config


def test_the_defaults_pass():
    Config().validate()


@pytest.mark.parametrize("set_bad, message", [
    (lambda c: setattr(c.device, "package", "com.evil; reboot"), "device.package"),
    (lambda c: setattr(c.device, "serial", "x;evil"), "device.serial"),
    (lambda c: setattr(c.bot, "update_repo", "https://evil.example/x"), "bot.update_repo"),
    (lambda c: setattr(c.notify, "discord_webhook", "http://127.0.0.1:9/hook"), "discord_webhook"),
    (lambda c: setattr(c.notify, "discord_webhook", "https://example.com/api/webhooks/1/x"), "discord_webhook"),
    (lambda c: setattr(c.notify, "telegram_token", "not-a-token"), "telegram_token"),
    (lambda c: setattr(c.ai, "ollama_url", "file:///etc/passwd"), "ai.ollama_url"),
])
def test_validate_rejects_aimed_addresses(set_bad, message):
    cfg = Config()
    set_bad(cfg)
    with pytest.raises(ValueError, match=message):
        cfg.validate()


def test_validate_accepts_real_addresses():
    cfg = Config()
    cfg.notify.discord_webhook = "https://discord.com/api/webhooks/123456789012345678/abcdef"
    cfg.notify.telegram_token = "123456789:AAE-abc_def-1234567890abc"
    cfg.ai.ollama_url = "http://192.168.1.50:11434"
    cfg.validate()  # (no raise)


@pytest.mark.parametrize("set_ok", [
    lambda c: setattr(c.ai, "ollama_url", "localhost:11434"),  # (no http://: the AI adds it)
    lambda c: setattr(c.notify, "discord_webhook", "https://discord.com/api/webhooks/1/ab-c?thread_id=22"),
    lambda c: setattr(c.notify, "discord_webhook", "https://discordapp.com/api/webhooks/1/ab/slack"),
    lambda c: setattr(c.notify, "discord_webhook", "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=abc-123"),
    lambda c: setattr(c.notify, "discord_webhook", "https://oapi.dingtalk.com/robot/send?access_token=abc123"),
    lambda c: setattr(c.notify, "discord_webhook", "https://open.feishu.cn/open-apis/bot/v2/hook/abc-123"),
    lambda c: setattr(c.device, "serial", ""),  # (blank: the one found)
    lambda c: setattr(c.device, "serial", "emulator-5554"),
    lambda c: setattr(c.bot, "update_repo", ""),  # (update checks off)
])
def test_addresses_people_really_use_still_pass(set_ok):
    cfg = Config()
    set_ok(cfg)
    cfg.validate()  # (no raise)


def test_a_number_outside_its_limits_is_refused_in_the_window():
    from farmbot import form

    limited = [f for f in form.FIELDS if f.kind in ("int", "float") and None not in (f.low, f.high)]
    assert len(limited) > 10
    for field in limited:
        for wrong in (field.low - 1, field.high + 1):
            values, errors = form.validate({field.path: str(wrong)})
            assert field.path in errors and field.path not in values, (field.path, wrong)
        for right in (field.low, field.high):
            values, errors = form.validate({field.path: str(right)})
            assert field.path not in errors and values[field.path] == right, (field.path, right)


def test_save_config_escapes_control_chars_and_strips_urls(tmp_path):
    from farmbot.config import Config, load_config, save_config

    cfg = Config()
    cfg.notify.discord_webhook = "  https://discord.com/api/webhooks/123456/abcdef\n"
    cfg.notify.telegram_chat_id = "chat\nline2\r\t\x7f"
    cfg.attack.recipe = "my\nrecipe"
    path = tmp_path / "farmbot.toml"
    save_config(cfg, path)
    loaded = load_config(path)
    assert loaded.notify.discord_webhook == "https://discord.com/api/webhooks/123456/abcdef"
    assert loaded.notify.telegram_chat_id == "chat\nline2\r\t\x7f"
    assert loaded.attack.recipe == "my\nrecipe"
    # Second save exercises _updated_toml line-by-line path too.
    loaded.attack.recipe = "updated\nrecipe"
    save_config(loaded, path)
    assert load_config(path).attack.recipe == "updated\nrecipe"


def test_non_ascii_dict_keys_and_commented_table_headers_round_trip(tmp_path):
    from farmbot.config import Config, load_config, save_config
    from farmbot.configparts import older

    path = tmp_path / "farmbot.toml"
    path.write_text("# top note\n[attack] # keep my section note\nwaves = 2\n", encoding="utf-8")
    cfg = load_config(path)
    cfg.attack.waves = 3
    cfg.device.picture_scales["中文按钮"] = 1.15
    cfg.upgrade.plans["十六本"] = ["Cannon"]
    save_config(cfg, path)
    raw = path.read_text(encoding="utf-8")
    assert "# top note" in raw and "# keep my section note" in raw
    reloaded = load_config(path)
    assert reloaded.attack.waves == 3
    assert reloaded.device.picture_scales["中文按钮"] == 1.15
    assert reloaded.upgrade.plans["十六本"] == ["Cannon"]

    # Siege slugs in donate_main move to donate_siege as canonical names.
    cfg2 = Config()
    cfg2.clan.donate_main = ["Dragon", "battle_blimp"]
    cfg2.clan.donate_siege = []
    older._siege_out_of_main(cfg2.clan)
    assert cfg2.clan.donate_main == ["Dragon"]
    assert cfg2.clan.donate_siege == ["Battle Blimp"]


def test_validate_rejects_bool_nan_bad_port_donate_by_and_coords():
    cfg = Config()
    for mutate, msg in (
        (lambda c: setattr(c.search, "settle_reads", float("nan")), "settle_reads"),
        (lambda c: setattr(c.attack, "waves", True), "waves"),
        (lambda c: setattr(c.web, "port", 0), "web.port"),
        (lambda c: setattr(c.web, "port", True), "web.port"),
        (lambda c: setattr(c.clan, "donate_by", "bogus"), "clan.donate_by"),
        (lambda c: setattr(c.regions, "loot_gold", [1, 2, 3]), "regions.loot_gold"),
        (lambda c: c.attack.deploy_lines.__setitem__("ne", [1, True, 3, 4]), "deploy_lines.ne"),
    ):
        bad = Config()
        mutate(bad)
        with pytest.raises(ValueError, match=msg):
            bad.validate()


def test_save_config_creates_parent_and_strips_web_token_after_array_table(tmp_path):
    from farmbot.config import Config, clean_army, load_config, save_config

    assert clean_army([]) == []
    nested = tmp_path / "sub" / "dir" / "farmbot.toml"
    save_config(Config(), nested)
    assert nested.is_file()

    legacy = tmp_path / "legacy.toml"
    legacy.write_text('[web]\n"token" = "secret"\nlan = true\n[[attack.army]]\nid = 4000000\ncount = 10\n', encoding="utf-8")
    cfg = load_config(legacy)
    assert cfg.web.lan is False and cfg.attack.army == [{"id": 4000000, "count": 10}]
    cfg.web.lan = True
    save_config(cfg, legacy)
    assert "secret" not in legacy.read_text(encoding="utf-8")
    reloaded = load_config(legacy)
    assert reloaded.web.lan is True and reloaded.attack.army == [{"id": 4000000, "count": 10}]
