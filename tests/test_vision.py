from farmbot.geometry import Rect, points_along, split_evenly
from farmbot.vision import match_template

from conftest import blank_screen, draw_button, draw_number, fixture, patch


def test_finds_every_copy_once():
    screen = blank_screen()
    draw_button(screen, "buttons/next", 100, 100)
    draw_button(screen, "buttons/next", 700, 400)
    matches = match_template(screen, patch(4), 0.9)
    assert sorted(m.point for m in matches) == [(130, 120), (730, 420)]


def test_region_limits_search_and_keeps_screen_coordinates():
    screen = blank_screen()
    draw_button(screen, "buttons/next", 100, 100)
    draw_button(screen, "buttons/next", 700, 400)
    matches = match_template(screen, patch(4), 0.9, Rect(600, 300, 300, 300))
    assert [m.point for m in matches] == [(730, 420)]


def test_other_buttons_do_not_match(vision):
    screen = blank_screen()
    draw_button(screen, "buttons/battle", 100, 100)
    assert vision.find(screen, "buttons/next") is None
    assert vision.find(screen, "buttons/battle").point == (130, 120)


def test_read_number(vision):
    screen = blank_screen()
    draw_number(screen, 1234567, 50, 50)
    draw_number(screen, 908, 50, 150)
    assert vision.read_number(screen, Rect(40, 40, 300, 50), "fonts/loot") == 1234567
    assert vision.read_number(screen, Rect(40, 140, 300, 50), "fonts/loot") == 908
    assert vision.read_number(screen, Rect(40, 300, 300, 50), "fonts/loot") is None


def test_a_full_height_bright_edge_beside_the_number_does_not_hide_it(vision):
    # Live, 13 Dec 2026: a bright scenery edge ran the loot region's whole
    # height beside the elixir numbers; it set the digits' usual height at
    # the region's, every digit fell under the height filter, and the loot
    # read as unreadable base after base.
    screen = blank_screen()
    draw_number(screen, 183845, 50, 50)
    screen[40:90, 260:300] = (255, 255, 255)  # the edge: the region's height, beside the digits
    assert vision.read_number(screen, Rect(40, 40, 300, 50), "fonts/loot") == 183845


def test_a_drift_nearly_the_rows_height_is_outvoted_by_the_digits(vision):
    # Live, 13 Dec 2026: a snow drift 33 px tall in a 34 px loot row,
    # beside the elixir. Taken for the digits' height it hid them; the loot
    # reader's last try takes the height most pieces stand instead.
    from farmbot.text import SCENERY

    screen = blank_screen()
    draw_number(screen, 903168, 50, 50)
    screen[41:90, 260:300] = (255, 255, 255)  # one px short of the region's height
    region = Rect(40, 40, 300, 50)
    assert vision.read_number(screen, region, "fonts/loot") != 903168  # (the usual reading misses it)
    assert vision.read_number(screen, region, "fonts/loot", SCENERY) == 903168


def test_loot_joined_by_snow_is_read_by_its_whiter_digits(make_game):
    """24 Dec: a snow patch behind the dark elixir joined its digits, and a base with 2 752 counted as having none."""
    from farmbot.config import RegionsConfig
    from farmbot.tasks import search

    game, _ = make_game(lambda _: blank_screen())
    game.refresh()
    regions = RegionsConfig()
    at = game.region(regions.rect("loot_dark"))
    screen = blank_screen()
    draw_number(screen, 2752, at.x + 40, at.y + 6)
    snow = (screen[at.y:at.y + at.h, at.x:at.x + at.w] < 128).all(axis=2)
    screen[at.y:at.y + at.h, at.x:at.x + at.w][snow] = (208, 204, 200)  # (greyish: not the blue SNOW leaves out)
    game.screen = screen
    assert search._loot_number(game, regions, "loot_dark") == 2752
    small = blank_screen()
    draw_number(small, 27, at.x + 40, at.y + 6)
    small[at.y:at.y + at.h, at.x:at.x + at.w][(small[at.y:at.y + at.h, at.x:at.x + at.w] < 128).all(axis=2)] = 204
    game.screen = small
    assert search._loot_number(game, regions, "loot_dark") is None  # (scenery passes for so small a number)


def test_digit_groups_catch_a_dropped_digit():
    from farmbot.text import digit_groups

    def boxes(groups):  # 10 px digits, 3 px apart, 9 px between groups
        out, x = [], 0
        for g in groups:
            for _ in range(g):
                out.append((x, 10))
                x += 13
            x += 6
        return out

    assert digit_groups(boxes([3, 3])) == [3, 3]
    assert digit_groups(boxes([1, 3, 3])) == [1, 3, 3]
    assert digit_groups([*boxes([2, 3]), (200, 10)]) == [2, 3]  # icon far right ignored
    assert digit_groups(boxes([3, 2])) is None  # "241 95": a digit went missing
    # "12 419 473" in the builder base's bar (seen Dec 2026): its first space
    # only half a digit wide, but its spaces still the widest gaps
    narrow = [(40, 5), (47, 12), (65, 14), (82, 6), (89, 12), (109, 14), (125, 10), (138, 11)]
    assert digit_groups(narrow) == [2, 3, 3]
    assert digit_groups(narrow[:-1]) is None  # (with a digit lost, the spaces fall in the wrong places)


def test_directory_name_matches_all_templates(vision):
    screen = blank_screen()
    draw_button(screen, "buttons/next", 100, 800)
    draw_button(screen, "buttons/battle", 200, 800)
    names = {m.name for m in vision.find_all(screen, "buttons")}
    assert names == {"buttons/next", "buttons/battle"}


def test_geometry_helpers():
    assert points_along((0, 0), (10, 0), 3) == [(0, 0), (5, 0), (10, 0)]
    assert points_along((0, 0), (10, 10), 1) == [(5, 5)]
    assert split_evenly(7, 3) == [3, 2, 2]
    assert sum(split_evenly(23, 4)) == 23


def test_rect_resolve_anchors_to_edges():
    assert Rect(0, -160, 0, 110).resolve(2000, 920) == Rect(0, 760, 2000, 110)
    assert Rect(-440, 0, 0, 180).resolve(1636, 920) == Rect(1196, 0, 440, 180)
    assert Rect(10, 20, 30, 40).resolve(2000, 920) == Rect(10, 20, 30, 40)


def test_adb_screenshot_reads_raw_pixels_then_falls_back_to_png():
    import struct

    import cv2
    import numpy as np

    from farmbot.device import AdbDevice

    image = np.zeros((4, 6, 3), np.uint8)
    image[1, 2] = (10, 20, 30)  # BGR
    rgba = cv2.cvtColor(image, cv2.COLOR_BGR2RGBA)
    calls = []

    def raw_runner(cmd):
        calls.append(cmd[-1])
        return struct.pack("<IIII", 6, 4, 1, 0) + rgba.tobytes()

    assert (AdbDevice("x", runner=raw_runner).screenshot() == image).all()
    assert calls == ["screencap"]

    png = cv2.imencode(".png", image)[1].tobytes()
    calls.clear()

    def png_only(cmd):
        calls.append(cmd[-1])
        return png if cmd[-1] == "-p" else b"garbage"

    device = AdbDevice("x", runner=png_only)
    assert (device.screenshot() == image).all()
    assert (device.screenshot() == image).all()
    assert calls == ["screencap", "-p", "-p"]  # raw tried once only


def test_a_wrongly_learned_size_falls_back_to_the_pictures_own(vision):
    screen = blank_screen()
    draw_button(screen, "buttons/next", 300, 300)
    vision.scales["buttons/next"] = 0.8  # learned once, wrongly
    assert vision.find(screen, "buttons/next") is not None
    assert vision.scales["buttons/next"] == 1.0


def test_a_button_seen_at_its_own_size_is_still_found_at_the_window_size(real_vision):
    # The Next button on an 860 x 672 screen is 0.96 of its picture, and only just
    # misses at its own size: once seen at that size (say, popping in), it must
    # not stay lost for the rest of the run.
    from conftest import fixture

    screen = fixture("scout_860x672.webp")
    real_vision.window_scale = 0.94
    real_vision.scales["buttons/next"] = 1.0
    found = real_vision.find(screen, "buttons/next")
    assert found is not None and found.w < 100
    assert real_vision.scales["buttons/next"] < 1.0


def test_an_okay_shown_at_both_sizes_is_always_tried_at_both(real_vision):
    # The Star Bonus window's Okay is the window size; the surrender Okay
    # taught the HUD size, and the Star Bonus mustn't wait for a relook.
    star = fixture("star_bonus.png")
    real_vision.window_scale = 0.94
    real_vision.scales["buttons/okay/large"] = 1.0
    real_vision._rest["buttons/okay/large"] = 5  # a relook isn't due
    assert real_vision.find(star, "buttons/okay") is None
    real_vision.two_sizes = {"buttons/okay"}
    match = real_vision.find(star, "buttons/okay")
    assert match is not None and abs(match.x - 597) < 5 and abs(match.y - 737) < 5


def test_a_button_caught_popping_in_is_found_once_it_is_there(real_vision):
    # A near miss (the search's Next still popping in) rests the fine size
    # search; the button itself, showing a moment later, mustn't go unseen for
    # the whole rest: the wait for Next gave up with it on screen.
    import cv2

    screen = fixture("scout_860x672.webp")
    real_vision.window_scale = 0.94
    assert real_vision.find(cv2.GaussianBlur(screen, (15, 15), 0), "buttons/next") is None
    assert real_vision.find(screen, "buttons/next") is not None


def test_a_picture_told_apart_by_colour_alone_is_found():
    # Equal light and dark in grey: the grey first look can't see it, so the
    # half-size look is in colour (as before the grey look).
    import numpy as np
    from farmbot import vision as V

    rng = np.random.default_rng(4)
    screen = rng.integers(90, 110, (300, 400, 3), dtype=np.uint8)
    picture = np.zeros((40, 60, 3), np.uint8)
    picture[:, :30] = (0, 0, 200)  # red, then a green of the same grey level
    picture[:, 30:] = (0, 102, 0)
    assert float(V.cv2.cvtColor(picture, V.cv2.COLOR_BGR2GRAY).std()) < V.GREY_MIN_CONTRAST
    screen[120:160, 200:260] = picture
    found = V.match_template(screen, picture, 0.85)
    assert [(m.x, m.y) for m in found] == [(230, 140)]


def test_the_grey_look_finds_what_a_full_match_does():
    import numpy as np
    from farmbot import vision as V

    rng = np.random.default_rng(5)
    screen = rng.integers(0, 255, (300, 400, 3), dtype=np.uint8)
    picture = rng.integers(0, 255, (30, 50, 3), dtype=np.uint8)
    screen[50:80, 60:110] = picture
    screen[200:230, 300:350] = picture
    found = V.match_template(screen, picture, 0.85)
    assert sorted((m.x, m.y) for m in found) == [(85, 65), (325, 215)]


def test_a_screen_drawn_on_since_the_last_look_is_looked_at_afresh():
    import numpy as np
    from farmbot import vision as V

    rng = np.random.default_rng(6)
    screen = rng.integers(0, 255, (300, 400, 3), dtype=np.uint8)
    picture = rng.integers(0, 255, (30, 50, 3), dtype=np.uint8)
    assert V.match_template(screen, picture, 0.85) == []  # (its half-size copy is kept)
    screen[:] = rng.integers(0, 255, screen.shape, dtype=np.uint8)
    screen[50:80, 60:110] = picture
    assert [(m.x, m.y) for m in V.match_template(screen, picture, 0.85)] == [(85, 65)]


def test_masked_fft_matches_opencv_on_hits_and_flat_areas():
    import cv2
    import numpy as np
    from farmbot import vision as V

    rng = np.random.default_rng(7)
    screen = rng.integers(0, 255, (500, 600, 3), dtype=np.uint8)
    screen[350:450, 350:450] = 128  # flat patch: variance is zero, must not produce NaN/inf
    template = rng.integers(0, 255, (32, 40, 3), dtype=np.uint8)
    mask = np.zeros((32, 40), dtype=np.uint8)
    mask[4:28, 6:34] = 255
    mask[4:10, 6:12] = 0  # irregular cutout
    solid = mask > 0
    patch = screen[120:152, 210:250]
    patch[solid] = template[solid]  # background pixels outside mask differ

    fft_scores = V._masked_scores(screen, template, mask)
    assert fft_scores is not None and np.isfinite(fft_scores).all()
    cv_scores = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED, mask=cv2.merge([mask] * 3))
    cv_scores[~np.isfinite(cv_scores)] = -1.0
    assert abs(float(fft_scores[120, 210]) - float(cv_scores[120, 210])) < 1e-3
    assert float(fft_scores[120, 210]) > 0.999
    assert float(fft_scores[370, 370]) == -1.0  # flat area suppressed

    hits = V.match_template(screen, template, 0.95, mask=mask)
    assert len(hits) == 1 and (hits[0].x, hits[0].y) == (230, 136)

    non_binary = mask.copy()
    non_binary[10, 10] = 128
    assert V._masked_scores(screen, template, non_binary) is None
    assert len(V.match_template(screen, template, 0.95, mask=non_binary)) == 1

    # Cropped event-chest-sized regions (e.g. 180x180 = 32k px < 200k) also use FFT cleanly.
    crop = screen[80:260, 160:340]
    crop_fft = V._masked_scores(crop, template, mask)
    crop_cv = cv2.matchTemplate(crop, template, cv2.TM_CCOEFF_NORMED, mask=cv2.merge([mask] * 3))
    crop_cv[~np.isfinite(crop_cv)] = -1.0
    assert crop_fft is not None and abs(float(crop_fft[40, 50]) - float(crop_cv[40, 50])) < 1e-3


def test_masked_coarse_matches_full_on_all_four_shifts_and_flat_areas():
    import cv2
    import numpy as np
    from farmbot import vision as V

    rng = np.random.default_rng(19)
    # Smooth structured foreground so half-res self-correlation passes MASKED_COARSE_KEEPS (>=0.78).
    ys, xs = np.mgrid[0:48, 0:48]
    template = np.stack([
        np.clip(80 + 120 * np.sin(xs / 6.0), 0, 255),
        np.clip(110 + 100 * np.cos(ys / 7.0), 0, 255),
        np.clip(90 + 90 * np.sin((xs + ys) / 8.0), 0, 255),
    ], axis=-1).astype(np.uint8)
    mask = np.zeros((48, 48), dtype=np.uint8)
    mask[6:42, 6:42] = 255
    mask[6:14, 6:14] = 0
    coarse = V._masked_coarse_prep(template, mask)
    assert isinstance(coarse, V._MaskedCoarse)
    solid = mask > 0

    for dy in (0, 1):
        for dx in (0, 1):
            screen = rng.integers(0, 255, (520, 620, 3), dtype=np.uint8)  # 322k px >= MASKED_COARSE_WORTH
            screen[360:480, 400:520] = 128  # flat area must not produce false hits
            y0, x0 = 140 + dy, 220 + dx
            noisy = np.clip(template.astype(np.int16) + rng.integers(-10, 11, template.shape), 0, 255).astype(np.uint8)
            screen[y0:y0 + 48, x0:x0 + 48][solid] = noisy[solid]
            raw_hits = V._masked_coarse_hits(screen, template, mask, 0.90)
            assert raw_hits is not None and any(abs(x - x0) <= 1 and abs(y - y0) <= 1 for _, x, y in raw_hits)
            hits = V.match_template(screen, template, 0.90, mask=mask)
            assert len(hits) == 1 and abs(hits[0].x - (x0 + 24)) <= 1 and abs(hits[0].y - (y0 + 24)) <= 1

    # Non-binary mask skips coarse cleanly and falls back to OpenCV.
    non_binary = mask.copy()
    non_binary[20, 20] = 128
    assert V._masked_coarse_prep(template, non_binary) is V._NO_MASKED_COARSE


def test_passing_scale_deduplicates_identical_small_resizes(monkeypatch):
    import numpy as np
    from farmbot import vision as V

    rng = np.random.default_rng(11)
    screen = rng.integers(0, 255, (160, 160, 3), dtype=np.uint8)
    tpl = rng.integers(0, 255, (13, 13, 3), dtype=np.uint8)  # 0.97..1.03 all resize identically to 13x13
    calls = []
    real_match = V.match_template

    def spy_match(scr, template, threshold, region=None, *a, **kw):
        calls.append(template.shape)
        return real_match(scr, template, threshold, region, *a, **kw)

    monkeypatch.setattr(V, "match_template", spy_match)
    scale, score = V.passing_scale(screen, tpl, [1.0, 0.94], None, 0.9, skip=(tpl,))
    assert (scale, score) == (1.0, 0.0)
    assert len(calls) == 6  # only the 6 distinct (12, 12) scales ran; all 7 identical (13, 13) scales skipped


def test_best_scale_deduplicates_identical_small_resizes(monkeypatch):
    import numpy as np
    from farmbot import vision as V

    rng = np.random.default_rng(13)
    screen = rng.integers(0, 255, (160, 160, 3), dtype=np.uint8)
    tpl = rng.integers(0, 255, (13, 13, 3), dtype=np.uint8)
    calls = []
    real_full = V._full_scores

    def spy_full(area, template):
        calls.append(template.shape)
        return real_full(area, template)

    monkeypatch.setattr(V, "_full_scores", spy_full)
    scale, score = V.best_scale(screen, tpl, [1.0, 0.94])
    assert 0.91 <= scale <= 1.03 and score > 0
    assert len(calls) == 7  # 6 distinct (12, 12) + 1 (13, 13) instead of all 13 scales


def test_map_fixed_gravestone_skips_adaptive_window_scale_search(tmp_path, monkeypatch):
    import cv2
    import numpy as np
    from farmbot import vision as V

    (tmp_path / "collectors").mkdir()
    rng = np.random.default_rng(7)
    tpl = rng.integers(0, 255, (13, 13, 3), dtype=np.uint8)
    assert cv2.imwrite(str(tmp_path / "collectors" / "gravestone.png"), tpl)
    screen = rng.integers(0, 255, (120, 120, 3), dtype=np.uint8)
    vis = V.Vision(V.TemplateLibrary(tmp_path))
    vis.window_scale = 0.94
    calls = []
    real_match = V.match_template

    def spy_match(scr, template, threshold, region=None, *a, **kw):
        calls.append(template.shape)
        return real_match(scr, template, threshold, region, *a, **kw)

    monkeypatch.setattr(V, "match_template", spy_match)
    monkeypatch.setattr(vis, "_fine_size", lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not run")))
    assert vis.find_all(screen, "collectors/gravestone", threshold=0.78) == []
    assert calls == [(13, 13, 3)] and vis.scales == {}


def test_halved_odd_region_dimensions_have_no_phase_drift():
    import numpy as np
    from farmbot.geometry import Rect
    from farmbot import vision as V

    rng = np.random.default_rng(6)
    btn = rng.integers(0, 256, (40, 60, 3), dtype=np.uint8)
    screen = np.full((920, 2000, 3), 40, dtype=np.uint8)
    screen[800:840, 100:160] = btn
    # Odd height (441) and odd width (599) must not shift 2x2 downsampling phase near the bottom-right.
    hits = V.match_template(screen, btn, threshold=0.85, region=Rect(0, 440, 599, 441))
    assert len(hits) == 1 and (hits[0].x, hits[0].y) == (130, 820)


def test_template_paths_preserves_dots_and_grayscale_mask_matches(tmp_path):
    import cv2
    import numpy as np
    from farmbot import vision as V

    (tmp_path / "icons").mkdir()
    img = np.full((20, 20, 3), 120, dtype=np.uint8)
    assert cv2.imwrite(str(tmp_path / "icons" / "v1.2.png"), img)
    lib = V.TemplateLibrary(tmp_path)
    assert lib.has("icons/v1.2") and lib.paths("icons/v1.2") == [tmp_path / "icons" / "v1.2.png"]

    rng = np.random.default_rng(29)
    gray_screen = rng.integers(0, 255, (120, 140), dtype=np.uint8)
    gray_tpl = rng.integers(0, 255, (20, 24), dtype=np.uint8)
    mask = np.zeros((20, 24), dtype=np.uint8)
    mask[3:17, 4:20] = 255
    gray_screen[40:60, 50:74][mask > 0] = gray_tpl[mask > 0]
    hits = V.match_template(gray_screen, gray_tpl, 0.95, mask=mask)
    assert len(hits) == 1 and (hits[0].x, hits[0].y) == (62, 50)


def test_masked_prep_replaces_stale_sentinel_and_coarse_preserves_full_level():
    import weakref
    import numpy as np
    from farmbot import vision as V

    rng = np.random.default_rng(31)
    ys, xs = np.mgrid[0:48, 0:48]
    tpl = np.stack([
        np.clip(80 + 120 * np.sin(xs / 6.0), 0, 255),
        np.clip(110 + 100 * np.cos(ys / 7.0), 0, 255),
        np.clip(90 + 90 * np.sin((xs + ys) / 8.0), 0, 255),
    ], axis=-1).astype(np.uint8)
    mask = np.zeros((48, 48), dtype=np.uint8)
    mask[6:42, 6:42] = 255
    stale = np.zeros((48, 48), dtype=np.uint8)
    key = (id(tpl), ("masked", id(mask), mask.shape))
    with V._made_lock:
        V._made[key] = (weakref.ref(tpl), (weakref.ref(stale), V._NON_BINARY_MASK))
    prep = V._masked_prep(tpl, mask)
    assert isinstance(prep, V._MaskedTemplate)
    assert V._masked_prep(tpl, mask) is prep

    screen = rng.integers(0, 255, (520, 620, 3), dtype=np.uint8)
    full_before = V._full_level(screen)
    # Low-contrast grayscale template forces spots is None -> half-res RGB _masked_scores_on_level.
    low_grey = np.stack([
        np.clip(128 + 30 * np.sin(xs / 4.0), 0, 255),
        np.clip(128 - 10 * np.sin(xs / 4.0), 0, 255),
        np.clip(128 - 20 * np.sin(xs / 4.0), 0, 255),
    ], axis=-1).astype(np.uint8)
    V._masked_coarse_hits(screen, low_grey, mask, 0.90)
    assert V._full_level(screen) is full_before
