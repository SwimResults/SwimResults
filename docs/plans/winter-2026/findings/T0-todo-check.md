# T0: which open todos are still valid

State 2026-12-25, checked by reading the code on `develop`; nothing was run. "Solved" means the code does it, not that it
was tested on a device.

## Solved, can be closed

| Todo | Why |
|---|---|
| Android: lap metres and final time in live timing | `StartModel.kt:55`, `StartListEntry.kt` show the lap distance and the result |
| Android: mark favourites and own starts | `getAthleteColor` in `StartListEntry.kt` |
| iOS: starts missing without a registration time | The row is always shown, only the time is left out (`StartListEntryView.swift:144`) |
| Manager: save the COM settings | Loaded from the stored settings (`live-timing-omega.component.ts:113`) |
| Ranking rework | Done by the [multiple-ranks](../../multiple-ranks.md) plan |

## Still valid

| Todo | What the code does today | Effort |
|---|---|---|
| Only one import at a time | `ImportFile` starts a goroutine per request without any lock (`import_file_service.go:10`) | S |
| "Pause, es geht weiter um" wrong when the next part has no heats | The next heat is simply the next one with an estimate (`GetCurrentAndNextHeat`), so a part without heats is skipped | M |
| Half-finished event: places too good | The Lenex importer takes over every place, also while heats of the event are still missing (`addLenexRanks`) | M |
| Android: "Abgemeldet" as reason | Only `dns` has its own text (`StartScreen.kt:699`); `dnf` and `withdrawn` are missing, iOS has both | S |
| Year switch for a meeting series | Web has none. iOS and Android group their meeting list by year, but have no switch inside a meeting | M |
| Web: jump to the current event | The event list has no scrolling to an event | S |
| Web: date in the event list (day separation) | The list shows parts and times, no date | S |
| Show start times that aren't set | The web event list leaves the space empty | S |
| Web finish list ranks registration times | Needs a test with real data, the sorting uses result times only | S |
| iOS: results missing if the birth year is empty | Probably not an iOS problem: start-service rejects starts without a year on import, see [A2-5](A2.md) | S |
| Live timing sorts by metres wrongly | Not confirmed | S |
| Manager: move a result to another athlete | No such function | M |
| Manager: design overhaul | A redesign is marked as done on 2026-11-30. **Ask the owner what is left** | ? |

## Larger topics

Not judged here. The analysis tasks A2–A9 cover them and T1 ranks them.
