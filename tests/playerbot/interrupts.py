#!/usr/bin/env python3
"""Run with python3 tests/playerbot/interrupts.py and a C++20 g++.

Compile the coordinator's actual PlanInterrupts, BRD advice, raid rules and
Classic interrupt picker. Snapshot and server services are fixtures: grouped
mages and rogues, 5 yard melee and 30 yard ranged spell data, 1x pacing.
This checks one decision, not spell execution or a live instance.
"""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


base = Path(__file__).resolve().parents[2] / "src/modules/PlayerbotV2"


def section(filename, start, stop):
    """Use named boundaries so unrelated edits do not shift the test."""
    text = (base / filename).read_text(encoding="utf-8-sig")
    first = text.index(start)
    line = text.count("\n", 0, first) + 1
    body = text[first:text.index(stop, first)]
    return f'#line {line} "{filename}"\n{body}\n#line 1 "interrupts.cpp"\n'


ap = "Combat/Apl/ApInterrupt.h"
co = "Bot/Dungeon/PveGroupCoordinator"
snap = "Bot/BotSnapshot.h"
view = "Bot/BotSnapshotView.cpp"
cpp = ''.join(f'#include "{p.relative_to(base).as_posix()}"\n'
              for p in sorted((base / "Bot/Raid").glob("RaidEncounter*.cpp")))
cpp += r"""
#include "Bot/Raid/KickRules.h"
#include "Bot/Dungeon/Scripts/BlackrockDepthsScript.cpp"
#include <array>
#include <cassert>
#include <chrono>
#include <functional>
#include <iostream>

namespace Playerbot {
using namespace std::chrono_literals;
using uint8=uint8_t; using uint32=uint32_t; using uint64=uint64_t; using int64=int64_t;
struct ObjectGuid {
    uint64 id=0;
    uint64 GetCounter() const {return id;}
    bool IsEmpty() const {return !id;}
    bool operator==(ObjectGuid const&) const = default;
};
"""
cpp += section(snap, "enum class ThreatVictim", "struct NearbyUnit")
cpp += r"""
struct NearbyUnit {
    ObjectGuid guid;
    uint32 casting_spell_id;
    std::chrono::milliseconds cast_remaining;
    float x, y=0, z=0, combat_reach=0;
    uint32 entry=0;
    int hp=100;
    bool is_player=false, is_casting=true, is_interruptible=true, untargetable=false, stun_immune=false;
    bool in_los=true;
    uint8 victim_kind=uint8(ThreatVictim::Tank);
};
struct PveOrder {
    bool active=true;
"""
cpp += section(snap, "uint8      interrupt_rank", "// Hunters: Tranquilizing")
cpp += r"""
};
struct BotSnapshot {
    ObjectGuid guid;
    PveOrder pve_order;
    struct {uint32 map_id=230; float x=0, y=0, z=0;} position;
    struct {std::vector<NearbyUnit> nearby_enemies, attackers;} combat;
    struct {bool in_battleground=false;} bg;
    struct {bool is_casting=false; std::chrono::milliseconds current_cast_remaining{};} cast;
    bool ready=true, rogue=false;
    ObjectGuid victim;
};
struct BotSnapshotView {
    BotSnapshot const* s_;
    explicit BotSnapshotView(BotSnapshot const& s): s_(&s) {}
    auto const& raw() const {return *s_;}
    auto const& attackers() const {return s_->combat.attackers;}
    auto const& nearby_enemies() const {return s_->combat.nearby_enemies;}
    bool in_battleground() const {return false;}
    bool is_alive() const {return true;}
    bool is_casting() const {return s_->cast.is_casting;}
    bool in_combat() const {return false;}
    NearbyUnit const* enemy_healer_to_interrupt(float) const {return nullptr;}
    NearbyUnit const* victim_info() const {
        for (auto const& u : nearby_enemies()) if (u.guid==victim()) return &u;
        return nullptr;
    }
    ObjectGuid victim() const {return s_->victim;}
    void position(float& x,float& y,float& z) const {x=s_->position.x; y=z=0;}
    uint32 resolve_rank(uint32 id) const {return id;}
    bool in_spell_range(uint32, NearbyUnit const& u, float slack=1.f) const;
    NearbyUnit const* interruptible_caster() const;
    bool interrupt_window_open(int64_t, uint8) const;
};
constexpr int DIFFICULTY_NONE=0, SPELL_RANGE_MELEE=1;
struct Range {int Flags;};
struct SpellInfo {
    Range const* RangeEntry;
    bool IsPositive() const {return false;}
    float GetMaxRange(bool) const {return 30.f;}
    int CalcCastTime() const {return 0;}
};
struct SpellMgr {
    SpellInfo const* GetSpellInfo(uint32 id, int) const {
        static Range melee{SPELL_RANGE_MELEE}, ranged{0};
        static SpellInfo kick{&melee}, counterspell{&ranged};
        return id==1766 ? &kick : &counterspell;
    }
} spellMgr, *sSpellMgr=&spellMgr;
"""
cpp += section(view, "bool BotSnapshotView::in_spell_range(", "float BotSnapshotView::spell_min_range(")
cpp += section(view, "NearbyUnit const* BotSnapshotView::interruptible_caster()", "const float cast_mult")
cpp += "const float cast_mult = 1.f;\n"
cpp += section(view, "const uint32 cap_jitter", "NearbyUnit const* BotSnapshotView::enemy_healer_to_interrupt")
cpp += "namespace Combat::Interrupt {\n"
cpp += section(ap, "constexpr uint32 PUMMEL", "inline bool HasShield")
cpp += r"""
Ability ClassicAbility(BotSnapshotView const& v) {
    return v.raw().rogue ? Ability{KICK,5.f,false,true} : Ability{COUNTERSPELL,30.f};
}
bool Ready(BotSnapshotView const& v, Ability const&) {return v.raw().ready;}
"""
cpp += section(ap, "inline bool Affects", "// Rule body for the Classic rotations")
cpp += r"""
} // namespace Combat::Interrupt
struct CreatureTemplate {std::string Name;};
struct ObjectMgr {
    CreatureTemplate const* GetCreatureTemplate(uint32) {return nullptr;}
} objectMgr, *sObjectMgr=&objectMgr;
template<class... Args> void TC_LOG_INFO(Args const&...) {}
bool IsVanillaRealm() {return true;}
struct IdleProbe {
    ObjectGuid sent;
    bool accept=true;
    uint32 last=0;
    uint32 last_interrupt_ms() const {return last;}
    void note_interrupt(uint32 ms) {last=ms;}
    void set_last_rule_fired(char const*) {}
    bool cast(uint32 spell, ObjectGuid target) {
        assert(spell==Combat::Interrupt::COUNTERSPELL);
        sent=target;
        return accept;
    }
    bool pet_cast(uint32,ObjectGuid) {assert(false);return false;}
};
bool DungeonTargetAllowed(BotSnapshotView const&, int, IdleProbe const&, NearbyUnit const*) {return true;}
bool idle(BotSnapshot const& b, IdleProbe& ai) {
    BotSnapshotView s(b);
    IdleProbe& emit=ai;
    int const g=0;
    uint32 const now_ms=1000;
"""
cpp += section("Bot/States/State_Idle.cpp", "bool const idle_kicker =", "// Rotation gate shared by the boss")
cpp += r"""
        assert(false); // no fallthrough into the legacy rotation
    }
    return false;
}
struct GroupMemberSummary {std::string name;};
struct PveGroupCoordinator {
    struct Member {
        uint64 guid_low;
        bool interrupter=true, alive=true, is_bot=true;
        GroupMemberSummary const* src=nullptr;
    };
    std::unordered_map<uint64, std::unordered_map<uint64, uint64>> kick_plan_logged_;
"""
cpp += section(co+".h", "void PlanInterrupts(", "void PlanTranq(") + "};\n"
cpp += section(co+".cpp", "void PveGroupCoordinator::PlanInterrupts(", "void PveGroupCoordinator::PlanFelhunters(")
cpp += r"""
void run() {
    namespace Kick = Combat::Interrupt;
    BotSnapshot prototype;
    auto const advice=MakeBlackrockDepthsScript()->get_advice(BotSnapshotView(prototype));
    auto simulate=[](std::vector<NearbyUnit> const& enemies, DungeonAdvice const& rules,
                     std::vector<float> const& positions, uint32 map=230, bool firstReady=true, bool firstBusy=false,
                     std::function<void(BotSnapshot&)> customizeFirst={}) {
        std::vector<BotSnapshot> bots(positions.size());
        std::vector<std::shared_ptr<BotSnapshot const>> snaps;
        std::vector<PveGroupCoordinator::Member> members;
        std::unordered_map<uint64,PveOrder> orders;
        for (size_t i=0;i<bots.size();++i) {
            auto& b=bots[i];
            b.guid.id=i+1; b.position.x=positions[i]; b.position.map_id=map;
            b.combat.nearby_enemies=enemies;
            b.ready=i>0 || firstReady;
            if (i==0 && firstBusy) b.cast={true,1000ms};
            if (i==0 && customizeFirst) customizeFirst(b);
            members.push_back({b.guid.id});
            orders[b.guid.id]={};
            snaps.push_back(std::make_shared<BotSnapshot>(b));
        }
        PveGroupCoordinator{}.PlanInterrupts(1,rules,members,snaps,orders);
        for (auto& b:bots) b.pve_order=orders.at(b.guid.id);
        return bots;
    };
    auto expect=[](BotSnapshot const& bot, NearbyUnit const& mob, uint8 rank=0) {
        auto const& o=bot.pve_order;
        assert(o.interrupt_target==mob.guid && o.interrupt_target_rank==rank);
        BotSnapshotView v(bot);
        auto pick=Kick::Pick(v,Kick::ClassicAbility(v));
        assert(pick.unit && pick.unit->guid==mob.guid && pick.rank==rank);
    };
    NearbyUnit fire{{12},9053,600ms,12.f}, heal{{11},15586,950ms,10.f};
    for (auto const& pair : {std::vector{fire,heal},std::vector{heal,fire}}) {
        auto one=simulate(pair,advice,{0});
        expect(one[0],heal);
        assert(one[0].pve_order.interrupt_claimed[1].IsEmpty());
        auto two=simulate(pair,advice,{0,-1});
        expect(two[0],heal);
        expect(two[1],fire);
        for (auto const& b:two) {
            auto const& claims=b.pve_order.interrupt_claimed;
            assert(claims[0]==heal.guid && claims[1]==fire.guid && claims[2].IsEmpty());
        }
    }
    std::cout << "PASS BRD in both orders: one mage picks Heal, two cover Heal and Fireball.\n";

    // Save the only Counterspell for a mandatory Heal outside the pacing
    // window, even though a shorter Fireball is eligible on every fallback.
    auto early=heal;
    early.cast_remaining=2500ms;
    auto waiting=simulate({fire,early},advice,{0})[0];
    waiting.combat.attackers={fire};
    waiting.victim=fire.guid;
    assert(waiting.pve_order.interrupt_target==heal.guid && waiting.pve_order.interrupt_target_rank==0);
    auto pick=[](BotSnapshot const& b) {
        BotSnapshotView v(b);
        return Kick::Pick(v,Kick::ClassicAbility(v));
    };
    assert(!pick(waiting).unit);
    IdleProbe probe;
    assert(!idle(waiting,probe) && probe.sent.IsEmpty());
    for (int reason=0;reason<5;++reason) {
        auto stale=waiting;
        auto& enemies=stale.combat.nearby_enemies;
        if (reason==0) enemies.pop_back();
        if (reason==1) enemies.back().x=60;
        if (reason==2) enemies.back().cast_remaining=349ms;
        if (reason==3) enemies.back().in_los=false;
        if (reason==4) enemies.back().is_casting=false;
        auto fallback=pick(stale);
        assert(fallback.unit && fallback.unit->guid==fire.guid);
    }
    waiting.combat.nearby_enemies.back().cast_remaining=950ms;
    expect(waiting,heal);
    probe.accept=false;
    assert(!idle(waiting,probe) && probe.sent==heal.guid && probe.last==0);
    probe.accept=true;
    assert(idle(waiting,probe) && probe.sent==heal.guid && probe.last==1000);
    assert(!idle(waiting,probe));
    std::cout << "PASS out-of-combat assignment, refusal, retry and throttle.\n";
    auto pair=simulate({early},advice,{-1,0});
    assert(!pick(pair[0]).unit && !pick(pair[1]).unit);
    for (auto& bot:pair) bot.combat.nearby_enemies.front().cast_remaining=950ms;
    expect(pair[1],heal);
    assert(!pick(pair[0]).unit);
    pair[0].combat.nearby_enemies.front().cast_remaining=800ms;
    expect(pair[0],heal,1);
    std::cout << "PASS primary holds at 2500 ms, kicks at 950 ms, backup waits until 800 ms, stale assignments release.\n";

    // The closer mage can reach both targets. The other can reach only Heal.
    auto split=simulate({fire,heal},advice,{0,-21});
    expect(split[0],fire);
    expect(split[1],heal);
    auto cd=simulate({fire,heal},advice,{0,-1},230,false);
    assert(cd[0].pve_order.interrupt_target.IsEmpty());
    expect(cd[1],heal);
    // A busy bot that only reaches Heal cannot free its ready teammate for Fireball.
    auto busy=simulate({fire,heal},advice,{-21,0},230,true,true);
    expect(busy[1],heal);
    assert(busy[0].pve_order.interrupt_target_rank==1);
    assert(busy[1].pve_order.interrupt_claimed[1].IsEmpty());
    auto late=heal;
    late.cast_remaining=349ms;
    expect(simulate({fire,late},advice,{0})[0],fire);
    expect(simulate({fire,heal},{},{0})[0],fire);
    std::cout << "PASS constrained reach, cooldown, busy fallback, 350 ms floor, generic urgency.\n";

    // The rogue has selected Heal's caster, but is still ten yards away.
    auto rogue=[&](BotSnapshot& b) {b.rogue=true; b.victim=heal.guid;};
    auto distant=simulate({heal,fire},advice,{0,-1},230,true,false,rogue);
    assert(distant[0].pve_order.interrupt_target.IsEmpty());
    expect(distant[1],heal);
    auto close=simulate({heal,fire},advice,{6,-1},230,true,false,rogue);
    expect(close[0],heal);
    expect(close[1],fire);
    for (int problem=0;problem<5;++problem) {
        // This mage is closer, but its own snapshot cannot support a kick.
        auto pair=simulate({heal},advice,{0,-1},230,true,false,[&](BotSnapshot& b) {
            auto& enemies=b.combat.nearby_enemies;
            if (problem==0) enemies[0].in_los=false;
            if (problem==1) enemies[0].is_interruptible=false;
            if (problem==2) enemies[0].is_casting=false;
            if (problem==3) enemies.clear();
            if (problem==4) enemies[0].cast_remaining=349ms;
        });
        assert(pair[0].pve_order.interrupt_target.IsEmpty());
        expect(pair[1],heal);
    }
    std::cout << "PASS personal visibility, spell reach and interruptibility.\n";

    // The attacker list has no LOS test and must not bypass nearby visibility.
    auto blocked=simulate({heal},advice,{0})[0];
    blocked.combat.attackers={heal};
    blocked.victim=heal.guid;
    blocked.combat.nearby_enemies[0].in_los=false;
    BotSnapshotView obstructed(blocked);
    assert(!Kick::Pick(obstructed,Kick::ClassicAbility(obstructed)).unit);

    // The census leader is farther away, so its per-target rank is backup.
    // At 801ms it must wait on all fallback paths. At 800ms it may kick.
    for (int path=0;path<3;++path) {
        auto cast=heal;
        cast.cast_remaining=801ms;
        auto pair=simulate({cast},advice,{-1,0},230,true,false,[&](BotSnapshot& b) {
            if (path==0) b.combat.attackers={cast};
            if (path==1) b.victim=cast.guid;
        });
        auto& backup=pair[0];
        assert(backup.pve_order.interrupt_rank==0 && backup.pve_order.interrupt_target_rank==1);
        BotSnapshotView v(backup);
        assert(!Kick::Pick(v,Kick::ClassicAbility(v)).unit);
        for (auto& u:backup.combat.attackers) u.cast_remaining=800ms;
        backup.combat.nearby_enemies[0].cast_remaining=800ms;
        expect(backup,cast,1);
    }
    std::cout << "PASS backup window through attacker, victim and nearby fallback paths.\n";

    heal.cast_remaining=700ms;
    auto extra=simulate({heal,fire},advice,{0,-1,-2});
    expect(extra[0],heal);
    expect(extra[1],fire);
    expect(extra[2],heal,1);
    auto mending=heal;
    mending.guid.id=13;
    mending.casting_spell_id=19775;
    mending.cast_remaining=1050ms;
    auto shock=fire;
    shock.casting_spell_id=20603;
    expect(simulate({heal,shock,mending},advice,{0},409)[0],mending);
    std::cout << "PASS spare backup and explicit Molten Core priority over mandatory advice.\n";
}
} // namespace Playerbot
int main() { Playerbot::run(); }
"""
with TemporaryDirectory() as directory:
    source = Path(directory) / "interrupts.cpp"
    source.write_text(cpp, encoding="utf-8")
    binary = Path(directory) / "interrupts"
    subprocess.run(["g++", "-std=c++20", "-I", str(base), str(source), "-o", str(binary)], cwd=directory, check=True)
    subprocess.run([str(binary)], cwd=directory, check=True)
