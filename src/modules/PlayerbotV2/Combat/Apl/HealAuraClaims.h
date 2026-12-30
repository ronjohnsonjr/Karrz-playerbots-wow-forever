// One owner per patient and aura family across the Classic healer rotations.
// Protect the final check and enqueue together: several workers can pass the
// rotation's earlier, read-only check before any of them sends an intent.
#pragma once

#include "../../Bot/ClassicHealCover.h"
#include <algorithm>
#include <cstdint>
#include <mutex>
#include <unordered_map>
#include <vector>

namespace Playerbot::Combat::ClassicHeal {

constexpr std::uint32_t kHotClaimMs = 11000;   // Rejuvenation lasts 12 s, Renew 15 s
constexpr std::uint32_t kShieldFamily = 17;    // Power Word: Shield

class HealAuraClaims
{
    struct Entry
    {
        std::uint64_t caster;
        std::uint64_t id;
        std::uint32_t family;
        std::uint32_t start;

        bool Fresh(std::uint32_t now) const
        {
            // Presence, not a nonzero timestamp, distinguishes a cast at clock rollover.
            auto const lifetime = family == kShieldFamily ? kShieldClaimMs : kHotClaimMs;
            return std::int32_t(now - start) < std::int32_t(lifetime);
        }
    };

    std::mutex mu;
    std::unordered_map<std::uint64_t, std::vector<Entry>> patients;
    std::uint64_t next_id = 0;
    std::uint32_t last_sweep_ms = 0;

    bool ClaimedLocked(std::uint64_t caster, std::uint64_t patient, std::uint32_t family,
                       bool tank, std::uint32_t now) const
    {
        auto const it = patients.find(patient);
        if (it == patients.end()) return false;
        for (Entry const& claim : it->second)
        {
            // Own refreshes are governed by aura checks. Tanks can stack one
            // HoT per family. Shields never compete with a HoT.
            if (claim.caster == caster || !claim.Fresh(now)) continue;
            if (claim.family == family || (!tank && family != kShieldFamily && claim.family != kShieldFamily))
                return true;
        }
        return false;
    }

public:
    bool ClaimedByOther(std::uint64_t caster, std::uint64_t patient, std::uint32_t family,
                        bool tank, std::uint32_t now)
    {
        std::lock_guard<std::mutex> lock(mu);
        return ClaimedLocked(caster, patient, family, tank, now);
    }

    // enqueue only posts an intent and must not call back into this store.
    // A rejected enqueue leaves the patient available to the next healer.
    template <typename Enqueue>
    bool TryEmit(std::uint64_t caster, std::uint64_t patient, std::uint32_t family,
                 bool tank, std::uint32_t now, Enqueue&& enqueue)
    {
        std::lock_guard<std::mutex> lock(mu);
        if (ClaimedLocked(caster, patient, family, tank, now))
            return false;
        if (++next_id == 0) ++next_id;   // zero denotes an ordinary cast
        if (!enqueue(next_id))
            return false;
        // Sweep on either kind of cast, respecting the longer shield lifetime.
        // Reads always check the exact expiry, even between sweeps.
        if (now - last_sweep_ms >= 1000u)
        {
            last_sweep_ms = now;
            for (auto it = patients.begin(); it != patients.end();)
            {
                std::erase_if(it->second, [now](Entry const& e) { return !e.Fresh(now); });
                if (it->second.empty())
                    it = patients.erase(it);
                else
                    ++it;
            }
        }

        // A failed refresh must leave the original aura covered until its own expiry.
        patients[patient].push_back({ caster, next_id, family, now });
        return true;
    }

    // The executor can report failure after a newer cast, even on the same snapshot.
    void Release(std::uint64_t caster, std::uint64_t patient, std::uint64_t id)
    {
        std::lock_guard<std::mutex> lock(mu);
        auto it = patients.find(patient);
        if (it == patients.end()) return;
        std::erase_if(it->second, [=](Entry const& e) { return e.id == id && e.caster == caster; });
        if (it->second.empty()) patients.erase(it);
    }
};

// Outside the enqueue template so all lambdas and translation units share one lock and one book.
inline HealAuraClaims& AuraClaims()
{
    static HealAuraClaims book;
    return book;
}

} // namespace Playerbot::Combat::ClassicHeal
