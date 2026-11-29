"""Constants for TheSportsDB Tracker. Nothing here imports Home Assistant, so the model and its tests stay pure."""

DOMAIN = "sportsdb_tracker"
NAME = "TheSportsDB Tracker"
ATTRIBUTION = "Data provided by TheSportsDB.com"

# TheSportsDB v1 API: https://www.thesportsdb.com/api/v1/json/<key>/<call>.php
API_BASE = "https://www.thesportsdb.com/api/v1/json"
DEFAULT_API_KEY = "123"                  # the public free key: 30 requests a minute
FREE_MIN_INTERVAL = 2.2                  # seconds between requests on the free key (about 27 a minute)
PREMIUM_MIN_INTERVAL = 0.7               # a premium key allows 100 a minute

CONF_API_KEY = "api_key"
CONF_TEAM_ID = "team_id"
CONF_TEAM_NAME = "team_name"
CONF_SPORT = "sport"
CONF_LEAGUE = "league"
CONF_PREFIX = "prefix"                   # the sensor's entity id prefix, e.g. football -> sensor.football_<team>
CONF_RESULTS_HOURS = "results_hours"     # how long a full-time result stays on the sensor
CONF_PRE_HOURS = "pre_hours"             # switch from the result to the next fixture this long before kick-off
DEFAULT_RESULTS_HOURS = 24
DEFAULT_PRE_HOURS = 6

STORAGE_VERSION = 1

# TV channels for each fixture (tv.py): the UK guide from epgshare01, Norway's from Allente, and TheSportsDB's broadcasters
GUIDE_UK_URL = "https://epgshare01.online/epgshare01/epg_ripper_UK1.xml.gz"
ALLENTE_URL = "https://www.allente.no/api/epg/refetch-epg-data?Start={day}"
ALLENTE_DAYS = 5                         # Allente lists about five days ahead
GUIDE_REFRESH_HOURS = 6                  # the guides are rebuilt daily; a few reads a day catch the new days early
GUIDE_RETRY_MINUTES = 30                 # after a failed download
TV_DAYS_AHEAD = 14                       # fixtures this close get their channels looked up
SPORTSDB_TV_HOURS = 12                   # TheSportsDB's broadcasters for a game are asked again after this long

# Today on TV (today.py): the sports whose games of the day are checked against the guides, and how long they are kept
TODAY_SPORTS = ["Soccer", "Ice Hockey", "American Football", "Basketball", "Rugby", "Handball"]
TODAY_CACHE_HOURS = 2

# Who scored (scorers.py): ESPN first, TheSportsDB's timeline for football games ESPN does not cover
SCORERS_DAYS = 3                         # finished games this recent get their scorers looked up
SCORERS_RECHECK_MINUTES = 20             # a game whose goals are not final yet is asked again after this long

# Highlights: TheSportsDB adds a game's video (strVideo, mostly YouTube) some hours after it ends, for most top leagues
HIGHLIGHTS_DAYS = 3                      # finished games this recent are asked for their highlights until they have them
HIGHLIGHTS_RECHECK_HOURS = 2             # a game without highlights yet is asked again after this long

# Channels a game gets when the guides and TheSportsDB find none for that country. Mark, 18 Oct 2026: "by default have
# all Norwegian ice hockey and football elite games on TV2" (TV 2 holds both; most Eliteserien games are on TV 2 Play
# only, so no guide lists them). Matched by TheSportsDB league id, or by the league's name if an event has no id; a row
# with a team_id is a team's usual channel instead, for every game it plays, or only its home games (side: home), and
# only_if_none adds it only when no channel at all was found for the game (a club's own stream of the untelevised ones).
DEFAULT_TV = [
    {"league_id": "4358", "league": "Norwegian Eliteserien", "country": "NO", "channel": "TV 2"},
    {"league_id": "4926", "league": "Norwegian Fjordkraft-ligaen", "country": "NO", "channel": "TV 2"},
    # Mark, 18 Oct 2026: "All UK Basketball is on DAZN in UK and Norway" (Super League Basketball, men's and women's)
    {"league_id": "4431", "league": "British Super League Basketball", "country": "UK", "channel": "DAZN"},
    {"league_id": "4431", "league": "British Super League Basketball", "country": "NO", "channel": "DAZN"},
    # Mark, 18 Oct 2026: "Galedonia Gladiators woman games are on youtube https://www.youtube.com/@superleaguebasketballw"
    {"league_id": "5127", "league": "British Super League Basketball Women", "country": "UK", "channel": "YouTube (SLB)"},
    {"league_id": "5127", "league": "British Super League Basketball Women", "country": "NO", "channel": "YouTube (SLB)"},
    # Mark, 18 Oct 2026: "Valencia are on EurosBasket TV" (EuroLeague TV, the EuroLeague's own service), Liga ACB and EuroLeague
    {"team_id": "135097", "team": "Valencia Basket", "country": "UK", "channel": "EuroLeague TV"},
    {"team_id": "135097", "team": "Valencia Basket", "country": "NO", "channel": "EuroLeague TV"},
    # Mark, 18 Oct 2026: "if Glasgow Clan are playing at home its on Clan TV and if St Johnstone are not on TV its on
    # StJohnstone TV"; later that day: "Glasgow still need to appear in the sports list if they are away from home", so
    # every Glasgow Clan game, home or away, shows Clan TV
    {"team_id": "136520", "team": "Glasgow Clan", "country": "UK", "channel": "Clan TV"},
    {"team_id": "136520", "team": "Glasgow Clan", "country": "NO", "channel": "Clan TV"},
    {"team_id": "133639", "team": "St Johnstone", "only_if_none": True, "country": "UK", "channel": "St Johnstone TV"},
    {"team_id": "133639", "team": "St Johnstone", "only_if_none": True, "country": "NO", "channel": "St Johnstone TV"},
]

# the Team Scores card, served by the integration from its www folder and registered as a dashboard resource
URL_BASE = "/sportsdb_tracker"
CARD_FILE = "team-scores-card.js"

UPDATE_MINUTES_IDLE = 30                 # between checks of the next fixture
UPDATE_MINUTES_LIVE = 10                 # while a game is on, or its result is awaited
TEAM_CHECK_HOURS = 24                    # the team's details (name, badge, league) are read again after this long
STARTUP_FOLLOW_UP_MINUTES = 3            # the refresh at start-up skips channels, scorers, highlights and, with saved fixtures,
                                         # every TheSportsDB read; the next comes this soon (plus up to two minutes, spread out)
NEXT_CHECK_MINUTES = 30                  # re-read the next fixture this often (moved games, postponements)
LOOKUP_GRACE_HOURS = 24                  # give up on a fixture this long after its expected end with no result (or lost by the API)

# Mark's names for the sports, and the entity id prefixes the scoreboard card groups by
SPORT_LABEL = {"Soccer": "Football"}
SPORT_PREFIX = {
    "Soccer": "football",
    "Ice Hockey": "ice_hockey",
    "American Football": "american_football",
    "Basketball": "basketball",
}
SPORT_ICON = {
    "Soccer": "mdi:soccer",
    "Ice Hockey": "mdi:hockey-puck",
    "American Football": "mdi:football",
    "Basketball": "mdi:basketball",
    "Rugby": "mdi:rugby",
    "Baseball": "mdi:baseball",
    "Cricket": "mdi:cricket",
    "Australian Football": "mdi:football-australian",
    "Handball": "mdi:handball",
    "Volleyball": "mdi:volleyball",
    "Tennis": "mdi:tennis",
    "Golf": "mdi:golf",
}
DEFAULT_ICON = "mdi:scoreboard"

# Club streams with a schedule of their own, read for the games TheSportsDB does not list (streams.py): Clan TV
# streams Glasgow Clan's Challenge Cup games, which TheSportsDB does not have
STREAMS = [
    {"key": "clantv", "url": "https://www.glasgowclan.tv/api/gb/nowNextLaterApp", "channel": "Clan TV",
     "team_id": "136520", "team": "Glasgow Clan", "sport": "Ice Hockey"},
]

# How long a game runs, kick-off to final whistle, including the breaks (minutes): the sensor shows the game as
# in play for this long, then waits for TheSportsDB to post the result
GAME_MINUTES = {
    "Soccer": 120,
    "Ice Hockey": 170,
    "American Football": 210,
    "Basketball": 150,
    "Rugby": 120,
    "Baseball": 200,
    "Cricket": 480,
    "Australian Football": 150,
    "Handball": 110,
    "Volleyball": 130,
}
DEFAULT_GAME_MINUTES = 180
# Sports whose games can run for days: a result is given up on only LOOKUP_GRACE_HOURS after the longest format would have
# ended. TheSportsDB does not say a game's format; a Test match is five days of play, six with a reserve or rest day.
LONGEST_GAME_DAYS = {"Cricket": 6}
RESULT_WAIT_MINUTES = 30                 # after the expected end, "In play" becomes "Awaiting result"

# TheSportsDB status values of a finished game (seen: FT in every sport checked on 11 Oct 2026)
FINISHED_STATUSES = {"FT", "AET", "AOT", "AP", "PEN", "FT/OT", "FT/SO", "FT/PEN", "AWARDED", "FINISHED", "MATCH FINISHED", "FINAL", "F"}
CANCELLED_STATUSES = {"CANC", "CANCELLED", "CANCELED", "POSTP", "POSTP.", "POSTPONED", "ABD", "ABANDONED", "SUSP", "SUSPENDED", "WO", "WALKOVER"}

STATE_PRE = "PRE"
STATE_IN = "IN"
STATE_POST = "POST"
STATE_NOT_FOUND = "NOT_FOUND"
