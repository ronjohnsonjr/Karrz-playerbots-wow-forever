#!/usr/bin/env python3
"""Exercise real dungeon selectors with synthetic views and a recording emitter.

Requires Python 3 and a C++20 g++. Run from any directory. Starts inside the
eligible, coordinated pre-pull branch. The mock Polymorph is always ready.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

base = Path(__file__).resolve().parents[2] / "src/modules/PlayerbotV2"
idle = "Bot/States/State_Idle.cpp"
builder = "Bot/BotSnapshotBuilder.cpp"


def read(path):
    return (base / path).read_text(encoding="utf-8-sig")


def section(path, start, end, after=""):
    source = read(path)
    i = source.index(start, source.index(after))
    line = source.count("\n", 0, i) + 1
    return f'#line {line} "{path}"\n' + source[i:source.index(end, i)] + '\n#line 1 "dungeon.cpp"\n'


# The real builder must copy from the populated scan. The isolated selector
# below cannot by itself detect a move back above the scan.
assert read(builder).index('snap->combat.nearby_enemies.push_back(u);') < read(builder).index('snap->dungeon_exec.current_boss_guid')
assert read("Bot/BotCommandParser.cpp").count("ai->command_dungeon_run(BotAI::DungeonRunMode::Off,") == 2
code = r"""
#include <atomic>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <mutex>
#include <unordered_map>
#include <vector>
#include "Bot/CcPick.h"

using namespace Playerbot;
using int32=int32_t; using uint8=uint8_t; using uint32=uint32_t; using uint64=uint64_t;
#define TC_LOG_INFO(...) ((void)0)
struct ObjectGuid {
    uint64 v=0;
    static const ObjectGuid Empty;
    uint64 GetCounter()const{return v;}
    bool IsEmpty()const{return !v;}
    bool operator==(ObjectGuid const&)const=default;
};
const ObjectGuid ObjectGuid::Empty{};
enum class Role {Tank,Dps};
enum class ThreatVictim {Tank};
enum class AoeHazardKind {None,CrowdControlled,NotTanked};

struct NearbyUnit {
    ObjectGuid guid{1729},victim{};
    uint32 entry=1729;
    int hp=100, max_hp=100;
    bool in_los=true, is_cc_locked=false, unit_in_combat=false, is_dungeon_boss=false, is_boss_rank=false;
    int casting_spell_id=0, cast_remaining=0;
    bool is_interruptible=false, untargetable=false, is_player=false, is_pacified=false, has_threat_list=false;
    int victim_kind=0;
    float x=3,y=0,z=0;
};
struct Snapshot {
    struct {
        bool marks_released=false,active=true;
        ObjectGuid kill_focus, reserved;
        bool cc_reserved_mob(ObjectGuid id)const{return reserved==id;}
    } pve_order;
    struct {std::vector<NearbyUnit> nearby_enemies,attackers;} combat;
    struct {bool is_in_raid=false;} instance_ctx;
    struct {uint32 instance_id=7;} position;
    struct {Role my_role=Role::Dps;} group;
    struct {
        ObjectGuid current_boss_guid;
        uint32 current_boss_entry=0;
        int current_boss_hp=0,current_boss_max_hp=0,current_boss_casting_spell=0,current_boss_cast_remaining=0;
        bool current_boss_casting_interruptible=false;
    } dungeon_exec;
    ObjectGuid guid{42};
};
struct BotSnapshotView : Snapshot {
    bool inside=true,bg=false;
    ObjectGuid guid()const{return Snapshot::guid;}
    Snapshot const& raw()const{return *this;}
    uint32 stamp=50000;
    uint32 published_at_ms() const {return stamp;}
    ObjectGuid current_boss_guid()const{return dungeon_exec.current_boss_guid;}
    NearbyUnit const* hostile_unit(ObjectGuid id)const{
        for (auto const& u:combat.nearby_enemies) if(u.guid==id)return &u;
        return nullptr;
    }
    bool can_hearth()const{return true;}
    bool in_combat()const{return false;}
    bool is_in_dungeon()const{return inside;}
    uint32 map_id()const{return 36;}
    bool in_battleground()const{return bg;}
    ObjectGuid group_tank()const{return {34};}
    void position(float& a,float& b,float& c)const{a=b=c=0;}
    auto const& attackers()const{return combat.attackers;}
    auto const& nearby_enemies()const{return combat.nearby_enemies;}
};
struct GroupSnapshotView {
    bool grouped=true;
    bool exists()const{return grouped;}
    ObjectGuid raid_mark(uint8 n)const{return {n==4 ? 1729u : 0u};}
    ObjectGuid skull_target()const{return {};}
};
struct BotAI {
    std::unordered_map<uint64,uint32> action_retry_until_ms_;
""" + section('Bot/BotAI.h','enum class ActionKind : uint8','// Raid buffs this bot cast itself') + r"""
    enum class OwnerCommand{Engage,None};
    bool is_manual_mode(uint32)const{return false;}
    OwnerCommand owner_command()const{return OwnerCommand::None;}
    ObjectGuid owner_target()const{return {};}
    ObjectGuid focus_target()const{return {};}
    void set_last_rule_fired(const char*){}
""" + section('Bot/BotAI.h','enum class DungeonRunMode','// The autopilot (DungeonDispatch:') + r"""
    std::atomic<DungeonRunMode> dungeon_run_mode_{DungeonRunMode::Off};
    std::mutex dungeon_visit_mutex_;
    uint64 dungeon_auto_visit_=0;
    uint32 dungeon_command_ms_=0;
    bool stay=false, recent=false;
    bool holding_position(uint32)const{return stay;}
    bool engage_shielded(ObjectGuid,uint32)const{return recent;}
    std::atomic<uint8> dungeon_waypoint_index_{0};
};
namespace MarkGate {bool Enabled(){return true;}
""" + section("Bot/MarkGate.h","inline char const* SymbolName","} // namespace") + r"""
}
""" + section(idle,'static bool DungeonTargetAllowed(', '// Throttled [step_hold]') + r"""
struct Emitter {
    bool accept=false;
    int portals=0, hearths=0;
    bool use_game_object(ObjectGuid){++portals;return accept;}
    bool hearth(){++hearths;return accept;}
    void move_to(float,float,float,bool){assert(false);}
    ObjectGuid target;
    bool cast(uint32 sp,ObjectGuid t){assert(sp==118);target=t;return true;}
};
bool leave(BotSnapshotView const& s,BotAI& ai,Emitter& emit,bool portal,uint32 now_ms) {
    uint32 const here=s.map_id();
    struct Portal {ObjectGuid guid{100}; float x=0,y=0,z=0;} p;
    Portal const* close_portal=portal ? &p : nullptr;
    Portal const* far_portal=nullptr;
    float bx=0,by=0,far_d2=0;
""" + section(idle,'uint64 const exit_key =','// No portal in range, no hearth ready.') + r"""
    return false;
}
bool cc(BotSnapshotView const& s,GroupSnapshotView const& g,BotAI& ai,Emitter& emit) {
    struct {std::vector<uint32> cc_priority_entries{1729,4418};} advice;
    const bool tank_fighting=false;
    auto hold_spell_for=[](NearbyUnit const&){return 118u;};
    uint32 cc=0;
    ObjectGuid pick;
""" + section(idle,'ObjectGuid const moon = g.raid_mark(/*moon*/ 4);','\n            }\n        }','if (cc_cohered && !focus_kill_zone') + r"""
    return false;
}
void rearm(BotSnapshotView const& s,GroupSnapshotView const& g,BotAI& ai){
""" + section(idle,'ai.update_dungeon_visit(', '// ---- BG auto-activate') + r"""
}
void derive(Snapshot* snap){
""" + section(builder,'// Closest IsDungeonBoss enemy', '// ---- Nearby friends') + r"""
}
bool ThreatDisciplineApplies(BotSnapshotView const&){return true;}
bool TankNotSecured(BotSnapshotView const&,NearbyUnit const&){return true;}
#define RaidLogDue(...) false
""" + section("Bot/ThreatDiscipline.h","inline bool MeleeAoeSafe","// Around the bot's victim") + r"""
int main(){
    BotSnapshotView s;
    GroupSnapshotView g;
    BotAI ai;
    Emitter emit;
    s.combat.nearby_enemies.emplace_back();
    assert(!cc(s,g,ai,emit) && emit.target.IsEmpty());
    auto other=NearbyUnit{};
    other.guid={4418};other.entry=4418;
    s.combat.nearby_enemies.push_back(other);
    assert(cc(s,g,ai,emit) && emit.target.v==4418);
    s.pve_order.marks_released=true;
    assert(cc(s,g,ai,emit) && emit.target.v==1729);
    s.pve_order.marks_released=false;
    s.combat.nearby_enemies[0].unit_in_combat=true;
    assert(cc(s,g,ai,emit) && emit.target.v==1729);
    std::cout<<"PASS held moon, eligible alternative, release and defense\n";

    using M=BotAI::DungeonRunMode;
    rearm(s,g,ai);
    assert(ai.dungeon_run_mode()==M::Active);
    ai.dungeon_waypoint_index_=7;
    ai.set_dungeon_run_mode(M::Paused);
    rearm(s,g,ai);
    assert(ai.dungeon_run_mode()==M::Paused);
    ai.set_dungeon_run_mode(M::Active);
    assert(ai.dungeon_waypoint_index_==7);
    ai.command_dungeon_run(M::Off,36,7,s.stamp++);
    rearm(s,g,ai);g.grouped=false;rearm(s,g,ai);g.grouped=true;rearm(s,g,ai);
    assert(ai.dungeon_run_mode()==M::Off && ai.dungeon_waypoint_index_==7);
    s.Snapshot::position.instance_id=8;
    rearm(s,g,ai);
    assert(ai.dungeon_run_mode()==M::Active && ai.dungeon_waypoint_index_==0);
    s.inside=false;rearm(s,g,ai);assert(ai.dungeon_run_mode()==M::Off);
    ai.command_dungeon_run(M::Off,36,8,s.stamp+2);
    rearm(s,g,ai); // a late outdoors snapshot cannot erase early Stop
    s.stamp+=3;s.inside=true;rearm(s,g,ai);
    assert(ai.dungeon_run_mode()==M::Off);
    ai.set_dungeon_run_mode(M::Active);rearm(s,g,ai);
    assert(ai.dungeon_run_mode()==M::Active);
    std::cout<<"PASS visit, pause, resume, stop, transient group loss, transfer, exit, early stop, explicit run\n";

    for(bool portal : {true,false}) {
        Emitter e;
        ++s.Snapshot::position.instance_id;
        rearm(s,g,ai);
        assert(!leave(s,ai,e,portal,1000));
        assert(ai.dungeon_run_mode()==M::Active);
        e.accept=true;
        assert(leave(s,ai,e,portal,1001));
        assert(leave(s,ai,e,portal,16000));
        assert((portal ? e.portals : e.hearths)==2);
        assert(leave(s,ai,e,portal,16001));
        assert((portal ? e.portals : e.hearths)==3);
        assert(ai.dungeon_run_mode()==M::Active);
        s.inside=false;rearm(s,g,ai);assert(ai.dungeon_run_mode()==M::Off);
        s.inside=true;
    }
    std::cout<<"PASS portal and hearth rejection, delayed transfer, retry and observed exit\n";
    Snapshot snapshot;
    NearbyUnit boss; boss.is_dungeon_boss=true;boss.entry=644;boss.guid={644};
    boss.casting_spell_id=1234;boss.cast_remaining=950;boss.is_interruptible=true;
    auto dead=boss;dead.hp=0;dead.entry=99;
    auto farther=boss;farther.entry=100;
    snapshot.combat.nearby_enemies={other,dead,boss,farther};
    derive(&snapshot);
    auto const& info=snapshot.dungeon_exec;
    assert(info.current_boss_entry==644 && info.current_boss_casting_spell==1234 &&
           info.current_boss_casting_interruptible && info.current_boss_cast_remaining==950);
    snapshot={};derive(&snapshot);assert(info.current_boss_guid.IsEmpty());
    std::cout<<"PASS closest living boss, casting fields, empty scan\n";

    s.dungeon_exec.current_boss_guid={1729};
    auto& mob=s.combat.nearby_enemies[0];
    mob.unit_in_combat=false;
    assert(DungeonBossHeld(s,g,ai,mob.guid));
    assert(!DungeonBossHeld(s,g,ai,other.guid));
    assert(!CanOpenDungeonBoss(s,g,ai,{998}));
    assert(!CanOpenDungeonBoss(s,g,ai,mob.guid)); // unreleased moon
    s.pve_order.marks_released=true;
    assert(CanOpenDungeonBoss(s,g,ai,mob.guid));
    for(bool* block:{&ai.stay,&ai.recent,&mob.untargetable,&mob.is_pacified,&mob.is_cc_locked}){
        *block=true;assert(!CanOpenDungeonBoss(s,g,ai,mob.guid));*block=false;
    }
    s.combat.attackers.push_back(mob);
    assert(!DungeonBossHeld(s,g,ai,mob.guid));
    mob.in_los=false;assert(!CanOpenDungeonBoss(s,g,ai,mob.guid));mob.in_los=true;
    s.pve_order.reserved=mob.guid;assert(!CanOpenDungeonBoss(s,g,ai,mob.guid));
    assert(DungeonBossHeld(s,g,ai,mob.guid));
    s.pve_order.reserved={};mob.unit_in_combat=true;
    s.combat.attackers.clear();
    std::cout<<"PASS boss release, Stay, lockout, sight, CC and target flags\n";
    mob.is_cc_locked=true;
    for(bool raid:{false,true})for(bool tank:{false,true}){
        assert(!MeleeAoeSafe(s,raid,6,tank,"Cleave"));
        assert(!MeleeAoeSafe(s,raid,8,tank,"Whirlwind"));
    }
    mob.is_cc_locked=false;
    s.pve_order.reserved=mob.guid;
    assert(!MeleeAoeSafe(s,false,6,false,"Cleave"));
    mob.x=7;
    assert(MeleeAoeSafe(s,false,6,false,"Cleave"));
    assert(!MeleeAoeSafe(s,false,8,false,"Whirlwind"));
    s.bg=true;assert(MeleeAoeSafe(s,false,8,false,"Whirlwind"));s.bg=false;
    s.inside=false;assert(MeleeAoeSafe(s,false,8,false,"Whirlwind"));s.inside=true;
    mob.has_threat_list=true;s.pve_order.reserved={};
    assert(MeleeAoeSafe(s,false,8,false,"Whirlwind"));
    assert(!MeleeAoeSafe(s,true,8,false,"Whirlwind"));
    std::cout<<"PASS melee area protection, range, role and threat controls\n";
}
"""
with TemporaryDirectory() as directory:
    src=Path(directory)/"dungeon.cpp"
    src.write_text(code,encoding="utf-8")
    exe=src.with_suffix("")
    subprocess.run(["g++","-std=c++20","-O2","-I",str(base),str(src),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
