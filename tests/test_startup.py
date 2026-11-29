"""Start-up. Home Assistant waits for every team's first refresh before it finishes starting, and the teams' reads queue
one behind another, so with fixtures saved from last time TheSportsDB is asked nothing then: the follow-up refresh asks.
The TV guides' refresh of the teams must not be waited for either.

The coordinator and the guide store run as they are, over stand-ins for the few Home Assistant classes they use (in
place only while they are imported), so this runs on plain Python like the other tests.

Run:  python -m unittest discover -s tests -v
"""
import asyncio
import importlib
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from _load import COMPONENT, model

UTC = timezone.utc


def _module(name, **content):
    module = types.ModuleType(name)
    module.__dict__.update(content)
    return module


class _Store:
    """Home Assistant's Store over a dictionary the test fills (hass.storage)."""

    def __init__(self, hass, version, key):
        self.hass, self.key = hass, key

    @classmethod
    def __class_getitem__(cls, item):
        return cls

    async def async_load(self):
        return self.hass.storage.get(self.key)

    async def async_save(self, data):
        self.hass.storage[self.key] = data


class _Coordinator:
    @classmethod
    def __class_getitem__(cls, item):
        return cls

    def __init__(self, hass, logger, *, config_entry, name, update_interval):
        self.hass, self.name, self.update_interval, self.data = hass, name, update_interval, None


def _import_component():
    """coordinator.py and guide.py, as a package of their own so the other tests' modules are left alone."""
    dt = _module("homeassistant.util.dt", utcnow=lambda: datetime.now(UTC), as_local=lambda d: d)
    stand_ins = {
        "homeassistant": _module("homeassistant"),
        "homeassistant.config_entries": _module("homeassistant.config_entries", ConfigEntry=object),
        "homeassistant.core": _module("homeassistant.core", HomeAssistant=object, callback=lambda f: f),
        "homeassistant.helpers": _module("homeassistant.helpers"),
        "homeassistant.helpers.aiohttp_client": _module("homeassistant.helpers.aiohttp_client",
                                                        async_get_clientsession=lambda hass: None),
        "homeassistant.helpers.storage": _module("homeassistant.helpers.storage", Store=_Store),
        "homeassistant.helpers.update_coordinator": _module(
            "homeassistant.helpers.update_coordinator", DataUpdateCoordinator=_Coordinator,
            UpdateFailed=type("UpdateFailed", (Exception,), {})),
        "homeassistant.util": _module("homeassistant.util", dt=dt),
        "homeassistant.util.dt": dt,
    }
    package = _module("sportsdb_startup")
    package.__path__ = [str(COMPONENT)]
    with patch.dict(sys.modules, {**stand_ins, "sportsdb_startup": package}):
        return importlib.import_module("sportsdb_startup.coordinator"), importlib.import_module("sportsdb_startup.guide")


coordinator_module, guide_module = _import_component()


class _Hass:
    def __init__(self):
        self.data, self.storage = {}, {}
        self.waited_for, self.background = [], []     # tasks start-up waits for, and tasks it does not

    def async_create_task(self, target, name=None, eager_start=True):
        self.waited_for.append(name)
        target.close()

    def async_create_background_task(self, target, name, eager_start=True):
        self.background.append(name)
        target.close()


class _Client:
    """TheSportsDB, noting what it is asked. failing: every read hangs, as during a run of 522s."""

    def __init__(self, failing=False):
        self.asked, self.failing = [], failing

    async def _answer(self, what, value):
        self.asked.append(what)
        if self.failing:
            await asyncio.Event().wait()
        return value

    async def lookup_team(self, key, team_id):
        return await self._answer("team", None)

    async def lookup_event(self, key, event_id):
        return await self._answer("event", None)

    async def next_events(self, key, team_id):
        return await self._answer("next", [])

    async def last_events(self, key, team_id):
        return await self._answer("last", [])

    async def lookup_tv(self, key, event_id):
        return await self._answer("tv", [])

    async def lookup_timeline(self, key, event_id):
        return await self._answer("timeline", [])


class _Entry:
    entry_id, title, options = "abc", "Glasgow Clan", {}
    data = {"team_id": "136520", "team_name": "Glasgow Clan", "sport": "Ice Hockey"}


def _saved(kick_off):
    """What was stored for the team: a fixture kicking off then (None: the off-season, nothing listed), last read two
    days ago, so it is due a read."""
    memory = model.Memory(seeded=True, checked_next=datetime.now(UTC) - timedelta(days=2))
    if kick_off is not None:
        memory.tracked = model.Event(id="1", sport="Ice Hockey", start=kick_off, home_id="136520", away_id="2",
                                     home_name="Glasgow Clan", away_name="Guildford Flames")
        memory.upcoming = [memory.tracked]
    return {"memory": memory.to_dict(), "team": {"id": "136520", "name": "Glasgow Clan", "sport": "Ice Hockey"},
            "team_checked": (datetime.now(UTC) - timedelta(days=2)).isoformat()}


class StartUpTests(unittest.TestCase):
    def start(self, saved, client):
        async def run():
            hass = _Hass()
            if saved is not None:
                hass.storage["sportsdb_tracker.abc"] = saved
            team = coordinator_module.SportsDBCoordinator(hass, _Entry(), client)
            await team.async_load()
            team.data = await asyncio.wait_for(team._async_update_data(), timeout=2)   # the first refresh
            return team

        return asyncio.run(run())

    def test_saved_fixtures_are_shown_without_asking_thesportsdb(self):
        now = datetime.now(UTC)
        for name, kick_off in (("coming", now + timedelta(days=3)), ("in play", now - timedelta(hours=1)), ("none", None)):
            with self.subTest(name):
                client = _Client(failing=True)
                team = self.start(_saved(kick_off), client)
                self.assertEqual(client.asked, [])
                self.assertEqual([e.start for e in team.data.upcoming], [kick_off] if kick_off else [])
                self.assertLessEqual(team.update_interval, timedelta(minutes=5), "the reads follow within minutes")

    def test_the_follow_up_refresh_reads_what_was_due(self):
        client = _Client()
        team = self.start(_saved(datetime.now(UTC) - timedelta(hours=1)), client)
        asyncio.run(team._async_update_data())
        self.assertEqual(client.asked[:2], ["team", "event"])
        client = _Client()
        team = self.start(_saved(None), client)
        asyncio.run(team._async_update_data())
        self.assertEqual(client.asked, ["team", "next"])

    def test_a_team_with_nothing_saved_is_read_at_once(self):
        client = _Client()
        self.start(None, client)
        self.assertEqual(client.asked, ["team", "next", "last"])

    def test_start_up_does_not_wait_for_the_refresh_after_the_tv_guides(self):
        called = []

        class Team:
            """async_refresh runs the refresh in the caller's task. async_request_refresh does not: Home Assistant's
            coordinator runs it through its debouncer as a task start-up waits for, whoever asked."""

            def _refresh(self, how):
                called.append(how)
                return asyncio.sleep(0)

            def async_refresh(self):
                return self._refresh("async_refresh")

            def async_request_refresh(self):
                return self._refresh("async_request_refresh")

        async def nothing(now):
            pass

        async def run():
            hass = _Hass()
            guide = guide_module.GuideStore(hass)
            guide._uk_refresh = guide._no_refresh = nothing
            guide.add_listener(Team())
            await guide._refresh()
            return hass

        hass = asyncio.run(run())
        self.assertEqual((hass.waited_for, len(hass.background), called), ([], 1, ["async_refresh"]))
