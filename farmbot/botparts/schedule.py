"""When the bot plays: playing hours, the daily limit, days off, going
offline and the tired hand."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from farmbot import human, instances
from farmbot.device import DeviceError

log = logging.getLogger("farmbot.bot")  # (its lines keep the name they had in bot.py)


def closed_reason(config, now: datetime) -> str | None:
    """Why the schedule keeps a farm from playing all of this hour (a day off,
    an hour that isn't one of its playing hours), or None. Needs only the
    farm's settings, so it can be asked before its emulator is opened."""
    sched = config.schedule
    if human.day_off(str(instances.resolve(config, "farm").parent), now.date(), sched.day_off_every):
        return "a day off today (plays again tomorrow)"
    if not sched.enabled or now.hour in sched.active_hours:
        return None
    upcoming = next(((now.hour + i) % 24 for i in range(1, 25) if (now.hour + i) % 24 in sched.active_hours), None)
    return "outside active hours" + (f" (resumes {upcoming:02d}:00)" if upcoming is not None else "")


_DEFAULT_CLOSED_REASON = closed_reason
PLAYING_STEP = timedelta(minutes=15)  # kept for compatibility with callers/tests


def _hour_open(config, dt: datetime, seed: str, day_cache: dict) -> bool:
    if closed_reason is not _DEFAULT_CLOSED_REASON:
        return closed_reason(config, dt) is None
    sched = config.schedule
    day = dt.date()
    off = day_cache.get(day)
    if off is None:
        off = day_cache[day] = human.day_off(seed, day, sched.day_off_every)
    if off:
        return False
    return (not sched.enabled) or (dt.hour in sched.active_hours)


def playing_time(config, now: datetime, left: timedelta) -> timedelta:
    """How much of the time ``left`` from ``now`` on the schedule lets a farm
    play (playing hours and days off; not the daily limit)."""
    if left <= timedelta():
        return timedelta()
    seed = str(instances.resolve(config, "farm").parent)
    day_cache: dict = {}
    plays = timedelta()
    cur, end = now, now + left
    while cur < end:
        next_hour = cur.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        nxt = min(next_hour, end)
        if _hour_open(config, cur, seed, day_cache):
            plays += nxt - cur
        cur = nxt
    return plays


def last_hours_from(config, now: datetime, end: datetime, hours: timedelta) -> datetime:
    """From when on only ``hours`` are left to play before ``end`` (as
    :func:`playing_time` counts them), ``now`` at the earliest."""
    if hours <= timedelta() or end <= now:
        return max(end, now)
    seed = str(instances.resolve(config, "farm").parent)
    day_cache: dict = {}
    need = hours
    cur = end
    while need > timedelta() and cur > now:
        hour_start = cur.replace(minute=0, second=0, microsecond=0)
        if hour_start == cur:
            hour_start -= timedelta(hours=1)
        prev = max(hour_start, now)
        if _hour_open(config, prev, seed, day_cache):
            span = cur - prev
            if span >= need:
                return cur - need
            need -= span
        cur = prev
    return max(cur, now)


class ScheduleMixin:
    """When it plays (a part of :class:`farmbot.bot.Bot`)."""

    def pause_reason(self) -> str | None:
        """Why the bot should not play right now, or ``None``."""
        sched = self.config.schedule
        now = self._now()
        if self._today != now.date():
            if self._today is not None:
                self._daily_summary(self._today)
            self._today, self.attacks_today, self._daily_limit = now.date(), 0, None
        self._upgrades_done(now)
        closed = closed_reason(self.config, now)
        if closed or not sched.enabled:
            return closed
        edge = self._off_the_hour(now)
        if edge:
            return edge
        limit = self.daily_limit()
        if limit and self.attacks_today >= limit:
            return f"daily limit of {limit} attacks reached"
        return None

    def _off_the_hour(self, now: datetime) -> str | None:
        """"Start and stop off the hour": in the first hour of a stretch of
        playing hours, wait until today's minute; in the last, stop at
        today's minute before it ends. None: play."""
        sched = self.config.schedule
        hours = set(sched.active_hours)
        if not self.game.uses("odd_hours") or len(hours) >= 24:
            return None
        if self._edges is None or self._edges[0] != now.date():
            late, early = human.edge_minutes(self.game.rng)
            self._edges = (now.date(), late, early)
            log.info("Playing hours today: starting %d min into the hour, stopping %d min before it ends",
                     late, early)
        _, late, early = self._edges
        if (now.hour - 1) % 24 not in hours and now.minute < late:
            return f"playing hours start at {now.hour:02d}:{late:02d} today"
        if (now.hour + 1) % 24 not in hours and now.minute >= 60 - early:
            return f"playing hours ended at {now.hour:02d}:{60 - early:02d} today"
        return None

    def daily_limit(self) -> int:
        """Today's attack limit, picked at random in the range once a day (0 = none)."""
        sched = self.config.schedule
        if not sched.daily_attacks_max:
            return 0
        if self._daily_limit is None:
            low = max(1, min(sched.daily_attacks_min, sched.daily_attacks_max))
            self._daily_limit = max(1, round(self.game.rng.randint(low, sched.daily_attacks_max)
                                             * self._day_factor()))
            log.info("Attacks today: up to %d", self._daily_limit)
        return self._daily_limit

    def _seed(self) -> str:
        """What this farm's days are drawn from: its own folder, which never
        changes while it runs (the account isn't known before the first
        round), so each farm has its own days and keeps them."""
        return str(instances.resolve(self.config, "farm").parent)

    def _day_factor(self) -> float:
        """"Uneven days": today's factor (1 with the habit off)."""
        if not self.game.uses("uneven_days"):
            return 1.0
        return human.day_factor(self._seed(), self._now().date())

    def _go_offline(self, why: str) -> None:
        """"Close the game when not playing": close it for a break or a
        pause (once for each); the next round opens it again."""
        if not self.game.uses("offline_breaks") or self._closed_for == why:
            return
        self._closed_for = why
        log.info("Closing the game (%s)", why)
        try:
            self.game.device.stop_app(self.config.device.package)
        except DeviceError as exc:
            log.info("Couldn't close the game: %s", exc)
            return
        self._left_selected = self._left_zoomed_in = False  # (the game opens afresh)

    def _tire(self) -> None:
        """"Slow down over a session": how tired the hand is this round."""
        now = self.game.clock()
        if self._fresh_at is None:
            self._fresh_at = now
        on = self.game.uses("fatigue")
        self.game.tiredness = human.tiredness((now - self._fresh_at) / 60) if on else 1.0
