// KickRules - the pure part of the PvE coordinator's kick election (PveGroupCoordinator::PlanInterrupts): which cast the ready kickers go on
// first, and which kicker goes first on it. No world access, so tests/game/ClassicRaidFightScript.cpp covers it.

#pragma once

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <vector>

namespace Playerbot::Raid::Kicks {

// One interruptible cast the election saw. order: its place on the map's interruptFirst list (RaidEncounters.h InterruptOrder), the
// not-listed value for every other cast.
struct Cast
{
    size_t   order;
    int64_t  remainingMs;
    uint64_t guid;
    bool     mandatory = false;
};

// Preserve explicit raid ordering (Dark Mending before Shadow Bolt). Among unlisted spells,
// dungeon advice takes precedence over time left. Equal priorities use time, then guid.
inline bool CastBefore(Cast const& a, Cast const& b)
{
    if (a.order != b.order) return a.order < b.order;
    if (a.mandatory != b.mandatory) return a.mandatory;
    if (a.remainingMs != b.remainingMs) return a.remainingMs < b.remainingMs;
    return a.guid < b.guid;
}

// One kicker in reach of a cast. busy: in the middle of its own cast (a mage's Frostbolt), so it cannot kick before that finishes.
struct Kicker
{
    bool     busy;
    float    dist;
    uint64_t low;
    size_t   index = 0;   // same bot index in every cast's candidate list
};

// The free kickers first (rank 0 kicks on sight, which a bot mid-cast cannot: Majordomo fights showed most kicks landed
// in the last 550 ms by the backups), then the nearest, then the lowest guid.
inline bool KickerBefore(Kicker const& a, Kicker const& b)
{
    if (a.busy != b.busy) return !a.busy;
    if (a.dist != b.dist) return a.dist < b.dist;
    return a.low < b.low;
}

struct Election
{
    std::vector<Kicker> candidates;
    std::optional<Kicker> primary;
    std::optional<Kicker> backup;
};

// Casts arrive in priority order. Give each one a primary before spending spare
// kicks on backups. A melee bot can take over a nearby mob to free the only
// ranged kicker for a distant mob, but never replace a free primary with a busy one.
inline void Assign(std::vector<Election>& casts, size_t kickerCount, size_t maxClaims)
{
    for (Election& cast : casts)
    {
        cast.primary.reset();
        cast.backup.reset();
    }
    std::vector<size_t> owner(kickerCount, SIZE_MAX);
    std::vector<size_t> seen(kickerCount, SIZE_MAX);
    size_t claimed = 0;
    for (size_t i = 0; i < casts.size() && claimed < maxClaims; ++i)
    {
        auto& candidates = casts[i].candidates;
        std::sort(candidates.begin(), candidates.end(), KickerBefore);

        // Try unused kickers first. Only move an earlier primary if its cast
        // keeps coverage. Each bot is visited once per search, and recursion
        // follows at most maxClaims - 1 existing assignments.
        auto match = [&](auto&& self, size_t cast, bool busy) -> bool
        {
            for (bool occupied : { false, true })
                for (Kicker const& k : casts[cast].candidates)
                {
                    size_t& previous = owner[k.index];
                    if (k.busy != busy || seen[k.index] == i || occupied != (previous != SIZE_MAX))
                        continue;
                    seen[k.index] = i;
                    if (occupied && !self(self, previous, busy))
                        continue;
                    casts[cast].primary = k;
                    previous = cast;
                    return true;
                }
            return false;
        };
        if (match(match, i, false) || match(match, i, true))
            ++claimed;
    }

    for (size_t i = 0; i < casts.size(); ++i)
        if (casts[i].primary)
            for (Kicker const& k : casts[i].candidates)
                if (owner[k.index] == SIZE_MAX)
                {
                    casts[i].backup = k;
                    owner[k.index] = i;
                    break;
                }
}

} // namespace Playerbot::Raid::Kicks
