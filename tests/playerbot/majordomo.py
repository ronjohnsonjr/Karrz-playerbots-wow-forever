#!/usr/bin/env python3
"""Run with Python 3 and g++ (C++20). Exercise planning through attack emission.
The recording queue and spell helpers are doubles. No server or hits are simulated.
"""
from raid_test import run, source

MOCK = r"""
#include <cassert>
#include <iostream>
#include <mutex>
#include "RaidBrainInternal.h"
#include "RaidFightScript.h"
#define TC_LOG_INFO(...) ((void)0)

struct Group {
    ObjectGuid skull, cross;
    ObjectGuid GetTargetIcon(int n) const { return n == 7 ? skull : n == 6 ? cross : ObjectGuid{}; }
};
enum class CreatureClassifications { Elite, Obsolete };
struct World { bool getBoolConfig(int) { return false; } }; inline World world, *sWorld = &world;
constexpr int CONFIG_MC_CORE_HOUNDS_LINKED=0, CLASS_HUNTER=3;
namespace Shields { constexpr int kMagicReflection=1, kDamageShield=2; }
using Creature = Unit;
using Pet = Unit;
struct Unit {
    ObjectGuid guid;
    unsigned entry=0;
    Unit* victim=nullptr;
    float threat=0;
    unsigned shield=0;
    ObjectGuid GetGUID() const { return guid; }
    unsigned GetEntry() const { return entry; }
    const char* GetName() const { return "Flamewaker Elite"; }
    Unit* GetVictim() const { return victim; }
    bool IsAlive() const { return true; }
    bool IsInEvadeMode() const { return false; }
    bool IsFlying() const { return false; }
    bool IsPlayer() const { return !entry; }
    bool HasAura(unsigned id) const { return id==shield; }
    int GetHealth() const { return 100; }
    float GetHealthPct() const { return 100; }
    bool isWorldBoss() const { return false; }
    auto GetCreatureClassification() const { return CreatureClassifications::Elite; }
    Creature* ToCreature() { return entry ? this : nullptr; }
    Player* ToPlayer();
    bool CanHaveThreatList() const { return true; }
    Unit& GetThreatManager() { return *this; }
    float GetThreat(Unit* u) const { return u->threat; }
};
struct Player : Unit {
    Group* group;
    Group* GetGroup() { return group; }
    int GetClass() { return 4; }
    float GetDistance(Unit*) { return 3; }
    Pet* GetPet() { return nullptr; }
};
inline Player* Unit::ToPlayer() { return IsPlayer() ? static_cast<Player*>(this) : nullptr; }
namespace Playerbot::Raid::detail { inline bool Controlled(Unit*) { return false; } }
namespace Playerbot {
using uint8 = uint8_t;
using uint32 = uint32_t;
constexpr uint8 SPELL_SCHOOL_MASK_NORMAL=1;
namespace GameTime { inline uint32 GetGameTimeMS() { return 10000; } }
struct NearbyUnit { ObjectGuid guid; bool unit_in_combat; int victim_kind; };
struct PveOrder {
    struct SchoolHint { uint8 avoid_mask=0; } hint;
    SchoolHint const* school_hint_for(ObjectGuid) const { return &hint; }
};
struct BotSnapshot {
    RaidOrder raid_order;
    PveOrder pve_order;
    ObjectGuid guid;
    uint32 published_at_ms=10000;
    struct { std::vector<NearbyUnit> nearby_enemies; } combat;
    struct { uint8 wand_school_mask=0; } consumables;
};
struct BotAI {
    enum class ActionKind { PetRecall };
    uint64_t recall=0;
    bool action_recently_tried(ActionKind, uint64_t key, uint32) const { return key==recall; }
    void note_action_retry(ActionKind, uint64_t key, uint32) { recall=key; }
    void clear_action_retry(ActionKind, uint64_t key) { if (key==recall) recall=0; }
    struct RaidSchoolState {
        ObjectGuid hold_target, pet_hold_target;
        uint8 hold_mask=0, pet_hold_mask=0;
    } school;
    RaidSchoolState& raid_school() { return school; }
    bool start_attack_recently_refused(...) { return false; }
    const char* rule="none";
    bool holding_position(unsigned) { return false; }
    void set_last_rule_fired(const char* name) { rule=name; }
};
struct BotSnapshotView {
    RaidOrder raid_order;
    ObjectGuid current, casting;
    ObjectGuid pet, pet_target;
    uint8 react=2;
    bool has_pet() const { return !pet.IsEmpty(); }
    ObjectGuid pet_guid() const { return pet; }
    ObjectGuid pet_victim() const { return pet_target; }
    uint8 pet_react() const { return react; }
    const auto& raw() const { return *this; }
    ObjectGuid victim() const { return current; }
    unsigned published_at_ms() const { return 10000; }
    bool is_alive() const { return true; }
    bool is_casting() const { return !casting.IsEmpty(); }
    ObjectGuid current_cast_target() const { return casting; }
    bool is_moving() const { return false; }
    int map_id() const { return 409; }
};
struct StartAttackIntent { ObjectGuid target; uint8 avoid; };
struct PetAttackIntent { ObjectGuid target; };
struct BotIntentEmitter {
    BotSnapshot const* school_snap_=nullptr;
    BotAI* ai_=nullptr;
    ObjectGuid attack, pet;
    bool stop=false, cancel=false, moved=false, casted=false;
    bool passive=false, follow=false, reject_follow=false;
    bool pet_set_react_state(uint8 state) { assert(state==0); return passive=true; }
    bool pet_set_command_state(uint8 cmd) { assert(cmd==1); return follow=!reject_follow; }
    bool start_attack(ObjectGuid);
    bool pet_attack(ObjectGuid);
    bool emit(StartAttackIntent i) { attack=i.target; return true; }
    bool emit(PetAttackIntent i) { pet=i.target; return true; }
    uint8 pet_hold_mask(ObjectGuid) { return 0; }
    bool hold_pet(ObjectGuid, uint8) { return false; }
    void stop_attack() { stop=true; }
    void cancel_aura(...) {} void enter_area_trigger(...) {} void use_game_object(...) {}
    void pet_cast(...) {} void cancel_cast() { cancel=true; } void stop_movement() {}
    bool move_to(...) { return moved=true; } bool move_already_emitted(...) { return false; }
    bool cast(...) { return casted=true; }
};
namespace Classic {
    enum class RaidSupportKind { Decurse };
    inline bool IsCurseDispelSpell(unsigned) { return false; }
    inline void NoteRaidSupport(...) {}
}
}
"""

MAIN = r"""
using namespace Playerbot;
using namespace Playerbot::Raid;
using namespace Playerbot::Raid::detail;

int main() {
    RaidRules rules;
    RegisterMoltenCore(rules);
    Group group{};
    Player tank{{{1},0,nullptr,10000},&group}, dps{{{2}},&group};
    Unit elite{{101},11664,&tank};
    tank.victim=&elite;
    Plan plan{409,1,&rules,{{&tank,false,true},{&dps,true}},&tank,{&elite}};
    std::ostringstream dump;
    BotAI ai;

    auto decide = [&](unsigned now, bool skull) {
        group.skull=skull ? elite.guid : ObjectGuid{};
        std::unordered_map<uint64_t,RaidOrder> orders;
        RaidOrder& o=orders[2];
        o.active=true;
        PublishTargets(plan,orders,group.skull);
        if (elite.victim && !elite.shield)
            assert(o.fallback_target==elite.guid);
        PublishThreatHolds(plan,orders,now);
        assert(o.hold_target.IsEmpty());  // tank already has a safe lead
        ApplyFightScript(plan,orders,now,dump);
        return o;
    };
    auto dispatch = [&](RaidOrder const& order, ObjectGuid victim={}, ObjectGuid casting={}) {
        BotSnapshot snap{order};
        BotIntentEmitter emit{&snap,&ai};
        bool handled=DispatchRaidOrder(ai,{order,victim,casting},emit);
        assert(handled);  // a wait must prevent generic combat from picking another target
        emit.school_snap_=nullptr;
        return emit;
    };
    RaidOrder wait=decide(1000,false);
    assert(std::find(wait.forbidden_targets.begin(),wait.forbidden_targets.end(),elite.guid)!=wait.forbidden_targets.end());
    assert(dispatch(wait).attack.IsEmpty());
    assert(wait.script_owns && wait.script_focus.IsEmpty() && wait.fallback_target.IsEmpty());
    assert(dispatch(decide(8999,true)).attack.IsEmpty());
    assert(dispatch(decide(9000,true)).attack==elite.guid);
    group.cross=elite.guid;
    wait=decide(9300,false);  // removing skull with the cross still set
    assert(wait.fallback_target.IsEmpty() && dispatch(wait).attack.IsEmpty());
    auto stop=dispatch(wait,elite.guid,elite.guid);
    assert(stop.stop && !stop.cancel && stop.attack.IsEmpty());  // a cast on an enemy may be a purge
    assert(!dispatch(wait,elite.guid,tank.guid).cancel);
    assert(dispatch(decide(9600,false)).attack.IsEmpty());
    wait.move=true;
    auto moving=dispatch(wait,elite.guid);
    assert(moving.stop && moving.moved);
    wait.move=false;
    wait.cast_kind=RaidOrder::CastKind::Dispel;
    wait.cast_spell=123;
    assert(dispatch(wait).casted);
    wait.cast_kind=RaidOrder::CastKind::Purge;
    wait.cast_target=elite.guid;
    assert(dispatch(wait).casted);
    elite.shield=Shields::kDamageShield;
    assert(dispatch(decide(9900,true)).attack.IsEmpty());
    elite.shield=0;
    assert(dispatch(decide(10200,true)).attack==elite.guid);
    elite.victim=nullptr;
    assert(!decide(10500,false).script_owns);
    elite.victim=&tank;
    std::cout << "Majordomo: no skull, opening wait, cross, stop, jobs, shield and release passed\n";

    // A late exclusion must win over every target path, including an idle off-tank and a tank swap.
    RaidOrder o;
    o.active=true;
    o.forbidden_targets={{101},{102}};
    o.fallback_target={101};
    o.tank_fallback_target={102};
    o.attack_target={101};
    BotIntentEmitter idle;
    DispatchRaidOrder(ai,{o},idle);
    assert(idle.attack.IsEmpty());
    auto drop=dispatch(o,{102});
    assert(drop.stop && drop.attack.IsEmpty());
    o.tank_fallback_target={103};
    assert(dispatch(o).attack.id==103 && dispatch(o,{102}).attack.id==103);
    o.fallback_target={103};
    assert(dispatch(o,{101}).attack.id==103);

    // A forbidden coordinator focus (e.g. across Gothik's gate) must not displace a legal local target.
    Unit local{{103},11664,&tank};
    plan.enemies.push_back(&local);
    plan.members.front().bot=true;
    plan.mainTank=nullptr;
    std::unordered_map<uint64_t,RaidOrder> orders;
    for (auto id : {1,2})
        orders[id].forbidden_targets.push_back(elite.guid);
    PublishTargets(plan,orders,elite.guid);
    assert(orders[1].tank_fallback_target==local.guid && orders[2].fallback_target==local.guid);
    std::cout << "Raid targets: forbidden focus, DPS, tank, swap and soak passed\n";

    // Other callers can issue attack requests without going through raid dispatch.
    BotSnapshot snap;
    auto& raid=snap.raid_order;
    auto attacks=[&](ObjectGuid target, bool player, bool pet) {
        BotIntentEmitter emit{&snap,&ai};
        assert(emit.start_attack(target)==player && emit.pet_attack(target)==pet);
        assert(emit.attack==(player ? target : ObjectGuid{}));
        assert(emit.pet==(pet ? target : ObjectGuid{}));
    };
    raid.forbidden_targets={elite.guid};
    attacks(elite.guid,true,true);   // inactive
    raid.active=true;
    attacks(elite.guid,false,false);
    attacks(local.guid,true,true);
    raid.hold_target=local.guid;
    attacks(local.guid,false,false);
    attacks({104},true,true);         // ordinary holds are per enemy
    raid.hold_target={};
    raid.charm_attack=elite.guid;
    attacks(elite.guid,false,true);  // explicit command to a possessed creature
    assert(dispatch(raid).pet==elite.guid);
    raid.charm_attack={};
    raid.cast_kind=RaidOrder::CastKind::Taunt;
    raid.cast_spell=355;
    raid.cast_target=elite.guid;
    assert(dispatch(raid).casted);
    raid.script_owns=true;
    attacks(local.guid,false,false); // waiting for a skull
    raid.script_focus=local.guid;
    raid.hold_target=local.guid;
    attacks(local.guid,false,false); // opening wait
    raid.hold_target={};
    attacks(local.guid,true,true);
    attacks({104},false,false);      // off-script target
    raid.reset();
    attacks(elite.guid,true,true);
    std::cout << "Attack emitter: player, pet, utility, possession, waits and reset passed\n";

    // Pet on the old skull, owner target already cleared. A stale snapshot must not
    // repeatedly recall the pet, but an enqueue failure must allow a retry.
    raid=wait;
    auto recall=[&](ObjectGuid petVictim, bool reject=false, uint8 react=2) {
        BotIntentEmitter emit{&snap,&ai};
        emit.reject_follow=reject;
        DispatchRaidOrder(ai,{raid,{},{},{9},petVictim,react},emit);
        return emit;
    };
    auto refused=recall(elite.guid,true);
    assert(refused.passive && !refused.follow);
    auto recalled=recall(elite.guid);
    assert(recalled.passive && recalled.follow && recalled.casted);
    auto stale=recall(elite.guid);
    assert(!stale.passive && !stale.follow && stale.casted);
    assert(!recall({}).follow);
    raid.move=true;
    auto alreadyPassive=recall(elite.guid,false,0);
    assert(!alreadyPassive.passive && alreadyPassive.follow && alreadyPassive.moved);
    assert(!recall({}).follow);
    raid.move=false;
    raid.charm_attack=elite.guid;
    auto controlled=recall(elite.guid);
    assert(!controlled.passive && !controlled.follow && controlled.pet==elite.guid);
    raid.reset();
    raid.active=true;
    assert(!recall(elite.guid).follow);
    raid.forbidden_targets={elite.guid};
    assert(recall(elite.guid).follow);
    assert(!recall(local.guid).follow);
    std::cout << "Pet recall: retry, stale view, movement, purge, charm and release passed\n";
}
"""


def main():
    code = MOCK + '#include "RaidEncounterData_MC.cpp"\nnamespace Playerbot::Raid {\n'
    code += source("RaidEncounters.cpp", "float ThreatShareAfterDrop(RaidRules const&")
    code += source("RaidEncounters.cpp", "int PriorityFor(")
    code += "namespace detail {\n"
    for start in ("bool IsBoss(", "bool Matches(", "bool InPhase(", "Member* FindMember(", "void PublishTargets("):
        code += source("RaidBrain.cpp", start)
    code += source("RaidBrain.cpp", "std::unordered_map<uint64_t, uint32_t> g_holdSince", "void PublishThreatHolds(")
    code += source("RaidBrain.cpp", "void PublishThreatHolds(") + "} }\n"
    code += source("RaidCombat.cpp", "namespace Playerbot::Raid {", "} // namespace Playerbot::Raid") + "}\n"
    code += "namespace Playerbot {\n"
    code += source("../BotIntentEmitter.cpp", "bool BotIntentEmitter::start_attack(")
    code += source("../BotIntentEmitter.cpp", "bool BotIntentEmitter::pet_attack(") + "}\n"
    # Preserve distinct file-local fight clocks in the original translation units.
    script = source("RaidFightScript.cpp", "namespace Playerbot::Raid::detail {", "} // namespace Playerbot::Raid::detail")
    run(code + MAIN, MOCK + script + "}\n")


if __name__ == "__main__":
    main()
