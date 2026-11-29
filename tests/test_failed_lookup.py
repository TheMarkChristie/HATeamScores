"""The coordinator when the read of the game it is waiting on is refused (an error, not an empty answer). The next fixture
is still read; and a game long past its end is taken as lost once TheSportsDB answers something else, never in an outage.

The coordinator runs as it is, over the stand-ins of test_startup, with the test's own clock.

Run:  python -m unittest discover -s tests -v
"""
import asyncio
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from _load import model
from test_model import HOME_NS, NEXT_AWAY
from test_startup import _Client, _Entry, _Hass, coordinator_module

UTC = timezone.utc
T = lambda s: datetime.fromisoformat(s).replace(tzinfo=UTC)  # noqa: E731
GAME, NEXT = HOME_NS["idEvent"], NEXT_AWAY["idEvent"]      # the game: 11 Oct 15:00; a day after its end: 12 Oct 17:50
FINAL = dict(HOME_NS, strStatus="FT", intHomeScore="4", intAwayScore="2")


class _Api(_Client):
    """The game's own read is refused (until game is given); the others answer, unless all of TheSportsDB is down."""

    def __init__(self, coming):
        super().__init__()
        self.coming, self.down, self.game = coming, False, None

    async def _answer(self, what, value):
        self.asked.append(what)
        if self.down:
            raise coordinator_module.SportsDBError("HTTP 522")
        return value

    async def lookup_event(self, key, event_id):
        game = await self._answer("event", self.game)
        if game is None:
            raise coordinator_module.SportsDBError("HTTP 500 for the game")
        return game

    async def next_events(self, key, team_id):
        return await self._answer("next", self.coming)


class FailedLookupTests(unittest.TestCase):
    def setUp(self):
        self.api = _Api([NEXT_AWAY])
        self.now = T("2026-10-11T15:00:00")                  # kick-off
        self.team = coordinator_module.SportsDBCoordinator(_Hass(), _Entry(), self.api)
        model.absorb_next(self.team.memory, [model.Event.parse(HOME_NS)], self.now)
        self.team.memory.seeded = True
        self.team.data = self.team.memory                      # running: past its start-up
        self.team._team_fresh, self.team._team_checked = True, self.now

    def run_until(self, end):
        """The updates every ten minutes up to then; then the game followed and the fixtures listed."""
        async def updates():
            while self.now <= T(end):
                await self.team._async_update_data()
                self.now += timedelta(minutes=10)

        with patch.object(coordinator_module.dt_util, "utcnow", lambda: self.now):
            asyncio.run(updates())
        mem = self.team.memory
        return mem.tracked and mem.tracked.id, [e.id for e in mem.upcoming]

    def test_the_next_fixture_is_listed_and_the_game_kept_for_its_day(self):
        self.assertEqual(self.run_until("2026-10-12T17:40:00"), (GAME, [GAME, NEXT]))

    def test_after_that_day_it_is_taken_as_lost(self):
        self.assertEqual(self.run_until("2026-10-12T18:30:00"), (NEXT, [NEXT]))
        asked = len(self.api.asked)
        self.run_until("2026-10-12T20:00:00")
        self.assertNotIn("event", self.api.asked[asked:])

    def test_it_is_not_taken_up_again_while_still_listed_as_coming(self):
        self.api.coming = [HOME_NS, NEXT_AWAY]
        self.assertEqual(self.run_until("2026-10-17T10:00:00"), (NEXT, [NEXT]))

    def test_with_nothing_else_listed_nothing_is_left_waiting(self):
        self.api.coming = []
        self.assertEqual(self.run_until("2026-10-13T10:00:00"), (None, []))

    def test_an_outage_loses_nothing(self):
        self.api.down = True
        self.assertEqual(self.run_until("2026-10-16T10:00:00"), (GAME, [GAME]))
        self.api.down, self.api.game = False, FINAL
        self.run_until("2026-10-16T10:30:00")
        self.assertEqual([(e.id, e.home_score) for e in self.team.memory.recent], [(GAME, 4)])

    def test_when_only_the_teams_read_was_due_the_next_fixture_is_read_at_once(self):
        self.now = T("2026-10-12T18:00:00")
        self.team.memory.checked_next = self.now                       # the list was read just now
        self.team._team_checked = self.now - timedelta(hours=25)       # the team's details are due
        self.assertEqual(self.run_until("2026-10-12T18:00:00"), (NEXT, [NEXT]))
        self.assertEqual(self.api.asked[:3], ["team", "event", "next"])


if __name__ == "__main__":
    unittest.main()
