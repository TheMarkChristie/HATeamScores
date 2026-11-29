"""The model on its own: parsing TheSportsDB records, the fixture memory through a game, and what the sensor shows.

Run:  python -m unittest discover -s tests -v
"""
import unittest
from datetime import datetime, timedelta, timezone

from _load import const, model

UTC = timezone.utc
T = lambda s: datetime.fromisoformat(s).replace(tzinfo=UTC)  # noqa: E731

# recorded from TheSportsDB on 11 Oct 2026 (free key), trimmed to the fields the model reads
CLAN = {"idTeam": "136520", "strTeam": "Glasgow Clan", "strTeamShort": "", "strSport": "Ice Hockey", "strLeague": "UK Elite Ice Hockey League",
        "idLeague": "4381", "strStadium": "Braehead Arena", "strLocation": "Glasgow", "strCountry": "Scotland",
        "strBadge": "https://r2.thesportsdb.com/images/media/team/badge/8lgdnh1554229324.png", "strGender": "Male"}
AWAY_FT = {"idEvent": "2523079", "strEvent": "Manchester Storm vs Glasgow Clan", "strSport": "Ice Hockey", "strLeague": "UK Elite Ice Hockey League",
           "idLeague": "4381", "strSeason": "2026-2027", "intRound": "1", "strTimestamp": "2026-09-23T18:30:00", "dateEvent": "2026-09-23",
           "strTime": "18:30:00", "idHomeTeam": "136522", "strHomeTeam": "Manchester Storm", "strHomeTeamBadge": "https://x/storm.png",
           "idAwayTeam": "136520", "strAwayTeam": "Glasgow Clan", "strAwayTeamBadge": "https://x/clan.png", "intHomeScore": "2",
           "intAwayScore": "1", "strVenue": "Altrincham Ice Dome", "strCountry": "England", "strStatus": "FT", "strPostponed": "no"}
HOME_NS = {"idEvent": "2537330", "strEvent": "Glasgow Clan vs Guildford Flames", "strSport": "Ice Hockey", "strLeague": "UK Elite Ice Hockey League",
           "strTimestamp": "2026-10-11T15:00:00", "dateEvent": "2026-10-11", "strTime": "15:00:00", "idHomeTeam": "136520",
           "strHomeTeam": "Glasgow Clan", "strHomeTeamBadge": "https://x/clan.png", "idAwayTeam": "136530", "strAwayTeam": "Guildford Flames",
           "strAwayTeamBadge": "https://x/flames.png", "intHomeScore": None, "intAwayScore": None, "strVenue": "Braehead Arena",
           "strCountry": "Scotland", "strStatus": "NS", "strPostponed": "no"}
NEXT_AWAY = {"idEvent": "2537340", "strEvent": "Fife Flyers vs Glasgow Clan", "strSport": "Ice Hockey", "strLeague": "UK Elite Ice Hockey League",
             "strTimestamp": "2026-10-18T18:00:00", "dateEvent": "2026-10-18", "strTime": "18:00:00", "idHomeTeam": "136519",
             "strHomeTeam": "Fife Flyers", "idAwayTeam": "136520", "strAwayTeam": "Glasgow Clan", "strVenue": "Fife Ice Arena",
             "strCountry": "Scotland", "strStatus": "NS", "strPostponed": "no"}


class ParseTests(unittest.TestCase):
    def test_event_fields(self):
        e = model.Event.parse(AWAY_FT)
        self.assertEqual(e.start, T("2026-09-23T18:30:00"))
        self.assertTrue(e.time_known)
        self.assertEqual((e.home_score, e.away_score), (2, 1))
        self.assertEqual(e.venue, "Altrincham Ice Dome")
        self.assertTrue(e.finished(T("2026-09-23T21:00:00")))
        self.assertEqual(e.expected_end, T("2026-09-23T21:20:00"))

    def test_event_without_time(self):
        e = model.Event.parse({"idEvent": "1", "dateEvent": "2026-11-14", "strSport": "Soccer"})
        self.assertFalse(e.time_known)
        self.assertEqual(e.start, T("2026-11-14T12:00:00"))

    def test_unfinished_and_cancelled(self):
        e = model.Event.parse(HOME_NS)
        self.assertFalse(e.finished(T("2026-10-11T16:00:00")))
        e.home_score, e.away_score = 3, 2
        self.assertFalse(e.finished(T("2026-10-11T17:00:00")), "scores alone are not a result until well after the end")
        self.assertTrue(e.finished(T("2026-10-11T19:00:00")))
        p = model.Event.parse(dict(HOME_NS, strPostponed="yes"))
        self.assertTrue(p.cancelled)

    def test_team_and_abbreviations(self):
        t = model.Team.parse(CLAN)
        self.assertEqual((t.id, t.sport, t.city), ("136520", "Ice Hockey", "Glasgow"))
        self.assertEqual(t.abbr, "GC")
        city = model.Team.parse({"idTeam": "133613", "strTeam": "Manchester City", "strTeamShort": "MCI", "strSport": "Soccer"})
        self.assertEqual(city.abbr, model.abbreviation("Manchester City"), "our side and the opponent's side must agree")
        self.assertEqual(model.abbreviation("Liverpool"), "LIV")
        self.assertEqual(model.abbreviation("Seattle Sounders FC"), "SS")
        self.assertEqual(model.abbreviation("St Johnstone"), "SJ")
        self.assertEqual(model.prefix_for_sport("Soccer"), "football")
        self.assertEqual(model.prefix_for_sport("Field Hockey"), "field_hockey")

    def test_old_memory_seeds_the_lists(self):
        old = {"tracked": model.Event.parse(HOME_NS).to_dict(), "last": model.Event.parse(AWAY_FT).to_dict(), "seeded": True}
        mem = model.Memory.from_dict(old)
        self.assertEqual([e.id for e in mem.upcoming], ["2537330"])
        self.assertEqual([e.id for e in mem.recent], ["2523079"])
        self.assertIsNotNone(mem.recent[0].finished_at)

    def test_round_trip(self):
        mem = model.Memory(tracked=model.Event.parse(HOME_NS), last=model.Event.parse(AWAY_FT), checked_next=T("2026-10-11T10:00:00"), seeded=True)
        mem.last.finished_at = T("2026-09-23T21:20:00")
        mem.upcoming, mem.recent = [mem.tracked], [mem.last]
        back = model.Memory.from_dict(mem.to_dict())
        self.assertEqual(back.to_dict(), mem.to_dict())
        self.assertEqual(back.last.finished_at, T("2026-09-23T21:20:00"))
        self.assertEqual(model.Team.from_dict(model.Team.parse(CLAN).to_dict()), model.Team.parse(CLAN))


class HighlightsTests(unittest.TestCase):
    """A finished game is asked for its video until TheSportsDB has one; the card gets it on the result."""

    def setUp(self):
        self.team = model.Team.parse(CLAN)
        self.mem = model.Memory(seeded=True)
        game = model.Event.parse(AWAY_FT)
        game.finished_at = T("2026-09-23T21:00:00")
        self.mem.recent, self.mem.last = [game], game

    def test_asked_until_found(self):
        now = T("2026-09-24T08:00:00")
        self.assertEqual([e.id for e in model.highlights_due(self.mem, now)], ["2523079"])
        self.mem.highlights["2523079"] = {"url": "", "checked": now.isoformat()}
        self.assertEqual(model.highlights_due(self.mem, now + timedelta(hours=1)), [])
        self.assertEqual(len(model.highlights_due(self.mem, now + timedelta(hours=2))), 1)
        self.mem.highlights["2523079"] = {"url": "https://www.youtube.com/watch?v=abc", "checked": now.isoformat()}
        self.assertEqual(model.highlights_due(self.mem, now + timedelta(hours=5)), [])
        self.assertEqual(model.highlights_due(model.Memory(recent=self.mem.recent), T("2026-09-27T20:00:00")), [])

    def test_on_the_result(self):
        self.mem.highlights["2523079"] = {"url": "https://www.youtube.com/watch?v=abc", "checked": "2026-09-24T08:00:00+00:00"}
        _, attrs = model.present(self.team, self.mem, T("2026-09-24T09:00:00"), 24, 6)
        self.assertEqual(attrs["results"][0]["video"], "https://www.youtube.com/watch?v=abc")
        self.assertEqual(attrs["video"], "https://www.youtube.com/watch?v=abc")
        back = model.Memory.from_dict(self.mem.to_dict())
        self.assertEqual(back.highlights, self.mem.highlights)

    def test_only_web_links(self):
        self.assertIsNone(model.video_url("javascript:alert(1)"))
        self.assertIsNone(model.video_url(""))
        self.assertIsNone(model.video_url(None))
        self.assertEqual(model.video_url(" https://youtu.be/x "), "https://youtu.be/x")
        game = model.Event.parse(dict(AWAY_FT, strVideo="https://www.youtube.com/watch?v=first"))
        self.assertEqual(model.game_video(game, {}), "https://www.youtube.com/watch?v=first")
        self.assertEqual(model.highlights_due(model.Memory(recent=[game]), T("2026-09-24T08:00:00")), [])


class LifecycleTests(unittest.TestCase):
    """A Glasgow Clan week: a home game on Sunday, then an away game the next Sunday."""

    def setUp(self):
        self.team = model.Team.parse(CLAN)
        self.mem = model.Memory()

    def show(self, now):
        return model.present(self.team, self.mem, now, 24, 6)

    def test_first_run_then_a_game(self):
        now = T("2026-10-11T10:00:00")
        self.assertTrue(model.needs_next(self.mem, now))
        model.absorb_next(self.mem, [model.Event.parse(HOME_NS)], now)
        model.absorb_last(self.mem, [model.Event.parse(AWAY_FT)], now)
        state, a = self.show(now)
        self.assertEqual(state, "PRE")
        self.assertEqual(a["kickoff_in"], "Today 15:00")
        self.assertEqual((a["team_homeaway"], a["opponent_name"], a["location"]), ("home", "Guildford Flames", "Braehead Arena, Scotland"))
        self.assertEqual([r["name"] for r in a["results"]], ["Manchester Storm vs Glasgow Clan"])
        self.assertNotIn("next_game", a)
        self.assertNotIn("last_update", a, "no time stamp that changes on every refresh")
        self.assertEqual(a["date"], "2026-10-11T15:00:00+00:00")
        # kick-off: in play, no score on the free key
        now = T("2026-10-11T15:05:00")
        self.assertFalse(model.needs_next(self.mem, now))
        self.assertTrue(model.needs_lookup(self.mem, now))
        model.absorb_lookup(self.mem, model.Event.parse(HOME_NS), now)
        state, a = self.show(now)
        self.assertEqual((state, a["clock"], a["team_score"]), ("IN", "In play", None))
        # the clock says it is over, TheSportsDB has not posted the score
        now = T("2026-10-11T18:30:00")
        state, a = self.show(now)
        self.assertEqual((state, a["clock"]), ("POST", "Awaiting result"))
        game = a["fixtures"][0]
        self.assertEqual((game["live"], game["awaiting"], game["finished"]), (False, True, False), "over by the clock, no result")
        # the result lands
        now = T("2026-10-11T19:00:00")
        model.absorb_lookup(self.mem, model.Event.parse(dict(HOME_NS, strStatus="FT", intHomeScore="4", intAwayScore="2")), now)
        self.assertIsNone(self.mem.tracked)
        self.assertEqual(self.mem.last.finished_at, T("2026-10-11T17:50:00"), "capped at the expected end")
        state, a = self.show(now)
        self.assertEqual((state, a["clock"], a["team_score"], a["opponent_score"], a["team_winner"], a["opponent_winner"]),
                         ("POST", "FT", 4, 2, True, False))
        # the next fixture is read; the game just played is not it
        self.assertTrue(model.needs_next(self.mem, now))
        model.absorb_next(self.mem, [model.Event.parse(dict(HOME_NS, strStatus="FT")), model.Event.parse(NEXT_AWAY)], now)
        self.assertEqual(self.mem.tracked.id, "2537340")
        state, a = self.show(now)
        self.assertEqual(state, "POST", "the result stays for 24 hours")
        self.assertEqual([f["name"] for f in a["fixtures"]], ["Fife Flyers vs Glasgow Clan"])
        # the lists for the card: both results newest first, the one coming fixture
        self.assertEqual([r["name"] for r in a["results"]], ["Glasgow Clan vs Guildford Flames", "Manchester Storm vs Glasgow Clan"])
        self.assertEqual([f["name"] for f in a["fixtures"]], ["Fife Flyers vs Glasgow Clan"])
        self.assertEqual((a["results"][0]["finished"], a["results"][0]["home_score"], a["results"][0]["date"], a["results"][0]["time_known"]),
                         (True, 4, "2026-10-11T15:00:00+00:00", True))
        for key in ("time", "day", "when", "status"):
            self.assertNotIn(key, a["results"][0], "the card formats the time itself, in the viewer's zone")
        self.assertEqual((a["fixtures"][0]["finished"], a["fixtures"][0]["live"], a["fixtures"][0]["home_badge"]), (False, False, None))
        # a day later the next fixture takes over
        now = T("2026-10-12T18:00:00")
        state, a = self.show(now)
        self.assertEqual((state, a["team_homeaway"], a["kickoff_in"]), ("PRE", "away", "Sun 18 Oct 18:00"))
        self.assertEqual(a["results"][0]["home_score"], 4)

    def test_next_fixture_takes_over_before_kick_off(self):
        now = T("2026-10-11T19:00:00")
        last = model.Event.parse(dict(HOME_NS, strStatus="FT", intHomeScore="1", intAwayScore="1"))
        last.finished_at = T("2026-10-11T18:00:00")
        self.mem.last = last
        self.mem.tracked = model.Event.parse(dict(NEXT_AWAY, strTimestamp="2026-10-12T14:00:00"))
        self.assertEqual(self.show(T("2026-10-12T07:00:00"))[0], "POST")
        state, a = self.show(T("2026-10-12T09:00:00"))
        self.assertEqual(state, "PRE", "six hours before kick-off the fixture shows")
        self.assertEqual(a["kickoff_in"], "Today 14:00")
        self.assertEqual(model.next_transition(self.mem, now, 24, 6), T("2026-10-12T08:00:00"))

    def test_old_result_is_dated_and_nothing_is_not_found(self):
        self.assertEqual(self.show(T("2026-10-11T10:00:00"))[0], "NOT_FOUND")
        last = model.Event.parse(AWAY_FT)
        last.finished_at = T("2026-09-23T21:20:00")
        self.mem.last = last
        state, a = self.show(T("2026-10-11T10:00:00"))
        self.assertEqual((state, a["clock"], a["team_homeaway"], a["team_winner"]), ("POST", "FT 23 Sep", "away", False))

    def test_postponed_and_lost_fixtures(self):
        now = T("2026-10-11T10:00:00")
        model.absorb_next(self.mem, [model.Event.parse(dict(HOME_NS, strPostponed="yes")), model.Event.parse(NEXT_AWAY)], now)
        self.assertEqual(self.mem.tracked.id, "2537340")
        self.mem.tracked = model.Event.parse(HOME_NS)
        now = T("2026-10-11T16:00:00")
        model.absorb_lookup(self.mem, None, now)
        self.assertIsNotNone(self.mem.tracked, "a failed read keeps the fixture")
        model.absorb_lookup(self.mem, None, T("2026-10-13T16:00:00"))
        self.assertIsNone(self.mem.tracked, "a day after its end a lost fixture is dropped")

    def test_kickoff_text(self):
        today = T("2026-10-11T09:00:00")
        self.assertEqual(model.kickoff_text(T("2026-10-11T15:00:00"), today), "Today 15:00")
        self.assertEqual(model.kickoff_text(T("2026-10-12T19:30:00"), today), "Tomorrow 19:30")
        self.assertEqual(model.kickoff_text(T("2026-11-14T19:45:00"), today), "Sat 14 Nov 19:45")
        self.assertEqual(model.kickoff_text(T("2026-11-14T12:00:00"), today, time_known=False), "Sat 14 Nov")

    def test_local_time_in_attributes(self):
        oslo = lambda d: d.astimezone(timezone(timedelta(hours=2)))  # noqa: E731
        self.mem.tracked = model.Event.parse(HOME_NS)
        state, a = model.present(self.team, self.mem, T("2026-10-11T09:00:00"), 24, 6, oslo)
        self.assertEqual(a["kickoff_in"], "Today 17:00")
        self.assertEqual(a["date"], "2026-10-11T15:00:00+00:00", "the date stays UTC for the card")


if __name__ == "__main__":
    unittest.main()


class Trimmed(unittest.TestCase):
    """What the card does not draw is not sent: scorers only for recent games."""

    def test_goals_only_on_recent_results(self):
        team = model.Team.parse(CLAN)
        mem = model.Memory(seeded=True)
        game = model.Event.parse(AWAY_FT)                      # 23 Sep
        game.finished_at = T("2026-09-23T21:00:00")
        mem.recent, mem.last = [game], game
        mem.scorers[game.id] = {"goals": [{"time": "12'", "side": "home", "player": "A", "assist": "", "note": ""}], "complete": True}
        _, fresh = model.present(team, mem, T("2026-09-24T09:00:00"), 24, 6)
        _, old = model.present(team, mem, T("2026-09-30T09:00:00"), 24, 6)
        self.assertEqual(len(fresh["results"][0]["goals"]), 1)
        self.assertEqual(old["results"][0]["goals"], [], "older than SCORERS_DAYS: the score stays, the scorers go")
        self.assertEqual(old["results"][0]["home_score"], 2)



class NoResultTests(unittest.TestCase):
    """A game TheSportsDB never posts a result for (not entered, or not played) must not hold the team for good."""

    SUNDAY = dict(HOME_NS, idEvent="2537331", strEvent="Glasgow Clan vs Fife Flyers", strTimestamp="2026-10-12T16:00:00",
                  dateEvent="2026-10-12", strTime="16:00:00")

    def setUp(self):
        self.team = model.Team.parse(CLAN)
        self.mem = model.Memory(seeded=True)
        self.asked: list[datetime] = []
        model.absorb_next(self.mem, [model.Event.parse(HOME_NS)], T("2026-10-11T10:00:00"))

    def poll(self, start, end, answer=lambda event_id, now: HOME_NS, coming=lambda now: [NEXT_AWAY]):
        """The coordinator's updates every ten minutes from start to end, as it calls the model."""
        now = T(start)
        while now <= T(end):
            if model.needs_lookup(self.mem, now) and self.mem.tracked is not None:
                self.asked.append(now)
                raw = answer(self.mem.tracked.id, now)
                model.absorb_lookup(self.mem, model.Event.parse(raw) if raw else None, now)
            if model.needs_next(self.mem, now):
                model.absorb_next(self.mem, [model.Event.parse(r) for r in coming(now)], now)
            now += timedelta(minutes=10)
        return model.present(self.team, self.mem, T(end), 24, 6)

    def assert_moved_on(self, state, attrs):
        self.assertEqual(self.mem.tracked.id, NEXT_AWAY["idEvent"])
        self.assertEqual(state, "PRE")
        self.assertEqual([f["event_id"] for f in attrs["fixtures"]], [NEXT_AWAY["idEvent"]])
        self.assertFalse(any(f["awaiting"] for f in attrs["fixtures"]), "the card would show an awaited game whatever its date")
        self.assertLess(max(self.asked), T("2026-10-12T18:10:00"), "not asked for again a day after its expected end")

    def test_two_days_of_not_started(self):
        self.assert_moved_on(*self.poll("2026-10-11T15:00:00", "2026-10-13T15:00:00"))

    def test_the_api_still_lists_it_as_coming(self):
        self.assert_moved_on(*self.poll("2026-10-11T15:00:00", "2026-10-13T15:00:00", coming=lambda now: [HOME_NS, NEXT_AWAY]))

    def test_a_game_the_api_lost_leaves_the_fixtures_too(self):
        self.assert_moved_on(*self.poll("2026-10-11T15:00:00", "2026-10-13T15:00:00", answer=lambda i, now: None))

    def test_stuck_in_storage_it_is_let_go_at_the_first_read(self):
        self.mem = model.Memory.from_dict(self.mem.to_dict())
        self.assert_moved_on(*self.poll("2026-10-12T18:00:00", "2026-10-12T18:00:00"))
        self.assertEqual(len(self.asked), 1)

    def test_the_next_fixture_is_listed_while_the_result_is_awaited(self):
        state, attrs = self.poll("2026-10-11T15:00:00", "2026-10-11T19:00:00")
        self.assertEqual((state, attrs["clock"]), ("POST", "Awaiting result"))
        self.assertEqual([f["event_id"] for f in attrs["fixtures"]], [HOME_NS["idEvent"], NEXT_AWAY["idEvent"]])

    def test_a_result_within_the_day_still_arrives(self):
        final = dict(HOME_NS, strStatus="FT", intHomeScore="4", intAwayScore="2")
        answer = lambda i, now: final if now >= T("2026-10-12T12:00:00") else HOME_NS  # noqa: E731
        _, attrs = self.poll("2026-10-11T15:00:00", "2026-10-12T13:00:00", answer=answer)
        self.assertEqual((attrs["results"][0]["event_id"], attrs["results"][0]["home_score"]), (HOME_NS["idEvent"], 4))

    def test_a_game_moved_to_a_later_date_is_kept(self):
        moved = dict(HOME_NS, strTimestamp="2026-11-01T15:00:00", dateEvent="2026-11-01")
        self.poll("2026-10-11T15:00:00", "2026-10-13T15:00:00", answer=lambda i, now: moved, coming=lambda now: [moved])
        self.assertEqual((self.mem.tracked.id, self.mem.tracked.start), (HOME_NS["idEvent"], T("2026-11-01T15:00:00")))

    def test_the_next_days_game_is_not_lost_behind_it(self):
        """Saturday and Sunday games: the second is under way when the first is let go, and the API, giving only what is
        still to come, no longer lists it."""
        def coming(now):
            return [self.SUNDAY] if now < T("2026-10-12T16:00:00") else [NEXT_AWAY]

        final = dict(self.SUNDAY, strStatus="FT", intHomeScore="3", intAwayScore="1")

        def answer(event_id, now):
            if event_id == HOME_NS["idEvent"]:
                return HOME_NS
            return final if now >= T("2026-10-12T19:00:00") else self.SUNDAY

        _, attrs = self.poll("2026-10-11T15:00:00", "2026-10-12T17:30:00", answer=answer, coming=coming)
        self.assertIn(self.SUNDAY["idEvent"], [f["event_id"] for f in attrs["fixtures"]])
        _, attrs = self.poll("2026-10-12T17:40:00", "2026-10-12T20:00:00", answer=answer, coming=coming)
        self.assertEqual([(r["event_id"], r["home_score"]) for r in attrs["results"]], [(self.SUNDAY["idEvent"], 3)])
        self.assertEqual(self.mem.tracked.id, NEXT_AWAY["idEvent"])

    def _saturday_settled_with_sunday_under_way(self, saturday_then):
        """Sunday's game is under way, listed behind Saturday's, when Saturday's is settled (at 16:30) as given."""
        def coming(now):
            return [self.SUNDAY] if now < T("2026-10-12T16:00:00") else [NEXT_AWAY]

        final = dict(self.SUNDAY, strStatus="FT", intHomeScore="3", intAwayScore="1")

        def answer(event_id, now):
            if event_id == HOME_NS["idEvent"]:
                return saturday_then if now >= T("2026-10-12T16:30:00") else HOME_NS
            return final if now >= T("2026-10-12T19:00:00") else self.SUNDAY

        return self.poll("2026-10-11T15:00:00", "2026-10-12T20:00:00", answer=answer, coming=coming)[1]

    def test_a_late_result_does_not_lose_the_game_listed_behind_it(self):
        final = dict(HOME_NS, strStatus="FT", intHomeScore="4", intAwayScore="2")
        attrs = self._saturday_settled_with_sunday_under_way(final)
        self.assertEqual([(r["event_id"], r["home_score"]) for r in attrs["results"]],
                         [(self.SUNDAY["idEvent"], 3), (HOME_NS["idEvent"], 4)])
        self.assertEqual(self.mem.tracked.id, NEXT_AWAY["idEvent"])

    def test_nor_does_hearing_late_that_the_first_was_off(self):
        attrs = self._saturday_settled_with_sunday_under_way(dict(HOME_NS, strPostponed="yes"))
        self.assertEqual([(r["event_id"], r["home_score"]) for r in attrs["results"]], [(self.SUNDAY["idEvent"], 3)])
        self.assertEqual(self.mem.tracked.id, NEXT_AWAY["idEvent"])

    def test_one_listed_behind_and_then_called_off_goes_from_the_list(self):
        def coming(now):
            return [self.SUNDAY] if now < T("2026-10-12T16:00:00") else [dict(self.SUNDAY, strPostponed="yes"), NEXT_AWAY]

        _, attrs = self.poll("2026-10-11T15:00:00", "2026-10-12T17:30:00", coming=coming)
        self.assertEqual([f["event_id"] for f in attrs["fixtures"]], [HOME_NS["idEvent"], NEXT_AWAY["idEvent"]])


class LongGameTests(unittest.TestCase):
    """A cricket match can run for days, and stays unfinished at TheSportsDB until it is over."""

    MATCH = dict(HOME_NS, idEvent="900", strSport="Cricket", strTimestamp="2026-10-01T10:00:00", dateEvent="2026-10-01",
                 strTime="10:00:00", strStatus="Day 1")
    FINAL = dict(MATCH, strStatus="FT", intHomeScore="300", intAwayScore="250")
    setUp = NoResultTests.setUp
    poll = NoResultTests.poll

    def play(self, posted, until):
        self.mem = model.Memory(seeded=True)
        model.absorb_next(self.mem, [model.Event.parse(self.MATCH)], T("2026-09-30T10:00:00"))
        answer = lambda i, now: self.FINAL if posted and now >= T(posted) else self.MATCH  # noqa: E731
        coming = lambda now: [self.MATCH] if now < T("2026-10-01T10:00:00") else []  # noqa: E731
        return self.poll("2026-10-01T09:00:00", until, answer=answer, coming=coming)[1]

    def test_the_result_arrives_however_long_the_format(self):
        for what, posted in (("four days", "2026-10-04T17:00:00"), ("five days, posted the next day", "2026-10-06T12:00:00"),
                             ("six with a reserve day, posted the next day", "2026-10-07T17:00:00")):
            with self.subTest(what):
                attrs = self.play(posted, "2026-10-08T08:00:00")
                self.assertEqual([(r["event_id"], r["home_score"]) for r in attrs["results"]], [("900", 300)])

    def test_one_never_posted_is_still_let_go(self):
        attrs = self.play(None, "2026-10-09T10:00:00")
        self.assertIsNone(self.mem.tracked)
        self.assertEqual((attrs["fixtures"], attrs["results"]), ([], []))
        self.assertLess(max(self.asked), T("2026-10-08T10:20:00"), "a day after the sixth day")
        self.assertGreater(max(self.asked), T("2026-10-08T09:40:00"))
