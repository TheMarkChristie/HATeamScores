# Changelog

## 0.8.5 (29 November 2026)

A code review found these. Each fix has a test that fails without it.

| What changed | Why |
|---|---|
| A game with no result 24 hours after its expected end is no longer waited for (cricket: seven days after its start, for multi-day matches). A game listed behind it is followed. | A result that was never posted left a team on "Awaiting result" for good, with no new fixtures, and asked TheSportsDB about 144 times a day for nothing. |
| A lookup that keeps failing no longer stops the next-fixture read. The game is only treated as lost when it is overdue and another read worked. | The same freeze could happen through a failing lookup, and an outage must not throw games away. |
| With saved fixtures, start-up reads nothing from TheSportsDB; the reads follow a few minutes later, also those started after the TV guides arrive. | When TheSportsDB was slow, Home Assistant's start, and with it every automation, could wait for minutes. |
