# Dungeon and raid decision regressions

From the repository root on Linux with Python 3.9+ and a C++20 g++ (GCC 13 or later recommended), run

```sh
python3 tests/playerbot/run.py
```

The six fixtures compile selected production code and run against controlled observations and queue outcomes. They use temporary directories. No database, game files, network access or live realm is needed. Each script can be run separately. To keep tests meaningful when moving or extracting functions, update the source boundaries and check the generated fixture still exercises the production decision.

When overlaid on the core pinned in `macos/UPSTREAM`, configure with `BUILD_TESTING=ON` and `BUILD_PLAYERBOT_V2=ON`. On Linux with Python and g++ installed, the same fixtures are registered with CTest. The normal tests target also includes native Catch2 tests for healer reservations and interrupt selection.

```sh
cmake --build build --target tests
ctest --test-dir build -L playerbot-decision --output-on-failure
ctest --test-dir build --output-on-failure
```

| Fixture | What a passing check establishes |
|---|---|
| dungeon | Held marks stay held across fallback choices. A stopped run stays off for this visit. Resume retains progress. Visible boss fields follow scanning. Pull guards and melee crowd-control checks reject unsafe candidates. |
| healing | Timing reads see writes from other callbacks. Competing healers coordinate instant heals. Different aura lifetimes and emergency tank exceptions survive cleanup. |
| interrupts | Mandatory BRD Heal beats Fireball. Explicit raid ordering survives. Feasible separate casts get primaries before backups. An assigned backup observes its own window. |
| majordomo | Raid planning, scripted holds, dispatch and final attack checks agree when skull is absent, removed, legal or shielded. |
| naxx | Sapphiron tries reachable alternative cover within the probe limit. Gothik accounts for humans already on each side. |
| purge | A ready candidate can replace an unavailable purger. Retry timing, concurrent attempts and rejected submissions are exercised. |

## Realm validation

Run equivalent pulls on a disposable test realm with matched gear, group composition, starting resources and server settings. Record the plan, selected ability, queue result, actual effect and deaths by mechanic. Do not infer live success from an issued command.

- Compare human-led and bot-led Deadmines. Stop, pause and release the moon. Check sheep breaks by source and confirm a hidden boss never starts a pull.
- In BRD, overlap Heal and Fireball. Reverse the timer order, limit one kicker's range and force the primary to move. Count completed mandatory casts and duplicate interrupts per opportunity.
- In Molten Core, change or remove the Majordomo skull during shielding. Record hits and pet swings. Exercise Dark Mending during a movement order. Compare incoming healing, overheal, dispel delays, healer mana and deaths.
- At Gothik, confirm actual living arrivals on both sides. At Sapphiron, obstruct the nearest route. Record who was already safe, who moved before breath and who had no usable path.
- Pair Onyxia completion and survival scenarios. Count deaths and avoidable damage alongside kills, and report late and missed responses separately from successful response times.
