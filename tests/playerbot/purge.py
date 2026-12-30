#!/usr/bin/env python3
"""Compile and exercise the Classic Purge election and submission against snapshots.
Run python3 tests/playerbot/purge.py with g++ (C++20). Mock snapshots, kick
availability and queue outcomes isolate the rule from server spell execution.
"""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


root = Path(__file__).resolve().parents[2] / "src/modules/PlayerbotV2"
source = (root / "Combat/Apl/ApInterrupt.h").read_text(encoding="utf-8-sig")
start = source.index("namespace Purge {")
body = source[start:source.index("} // namespace Purge", start)] + "}\n"
setup = r"""
#include <algorithm>
#include <atomic>
#include <barrier>
#include <cassert>
#include <cstdint>
#include <iostream>
#include <mutex>
#include <thread>
#include <tuple>
#include <unordered_map>
#include <vector>

using uint32=uint32_t; using int32=int32_t; using uint64=uint64_t; using uint8=uint8_t;
constexpr int CLASS_SHAMAN=7, CLASS_PRIEST=5, POWER_MANA=0;
struct ObjectGuid {
    uint64 id=0;
    bool operator==(ObjectGuid const&) const=default;
    uint64 GetCounter() const {return id;}
    bool IsEmpty() const {return id==0;}
};
struct NearbyUnit {
    ObjectGuid guid{40};
    uint32 entry=1, magic_buff_spell=22;
    int hp=100, magic_buff_age_ms=2000;
    bool is_player=false, is_elite_or_rare=true, is_dungeon_boss=false, is_boss_rank=false;
    bool unit_in_combat=true, in_los=true, untargetable=false;
    float x=10,y=0,z=0;
};
bool EngagedWithGroup(NearbyUnit const&){return true;}
enum class Role{Dps,Healer};
struct GroupMemberSummary {
    ObjectGuid guid;
    bool online=true,is_alive=true,is_bot=true;
    int cls=CLASS_SHAMAN,level=60,max_hp=100,map_id=230,hp=100;
    Role role=Role::Dps;
    int hp_pct()const{return hp;}
};
struct GroupSnapshotView {
    std::vector<GroupMemberSummary> list;
    auto members()const{return &list;}
};
struct PveOrder {bool active=true; ObjectGuid interrupt_target;};
struct RaidOrder {
    enum class CastKind {None,Dispel,Purge};
    bool active=false,move=false,hold_rotation=false,hold_melee=false,charm_hold=false;
    uint32 charm_spell=0;
    CastKind cast_kind=CastKind::None;
    ObjectGuid charm_attack,use_object,cast_target;
    bool prepull=false,script_owns=false;
    ObjectGuid script_focus,hold_target,forbidden;
    bool forbids(ObjectGuid g) const {return !g.IsEmpty() && g==forbidden;}
};
struct BotSnapshotView {
    ObjectGuid id;
    ObjectGuid current{40};
    int mana=100,klass=CLASS_SHAMAN;
    uint32 now=20000,aura=0;
    bool known=true,ready=true,casting=false,controlled=false,healer=false;
    PveOrder pve_order{};
    RaidOrder raid_order{};
    struct {uint32 instance_id=7;} positionData;
    std::vector<NearbyUnit> enemies{NearbyUnit{}};
    auto guid()const{return id;}
    ObjectGuid victim()const{return current;}
    ObjectGuid group_guid()const{return {123};}
    int cls()const{return klass;}
    int map_id()const{return 230;}
    bool knows_spell(uint32)const{return known;}
    bool has_aura(uint32 spell)const{return aura==spell;}
    bool in_combat()const{return true;}
    bool in_battleground()const{return false;}
    bool is_casting()const{return casting;}
    bool is_alive()const{return true;}
    bool can_cast()const{return !controlled;}
    bool is_feared()const{return false;}
    bool is_confused()const{return false;}
    bool is_mounted()const{return false;}
    bool is_in_raid()const{return false;}
    bool is_in_instance()const{return true;}
    bool is_ready(uint32)const{return ready;}
    int max_power(int)const{return 100;}
    int power_pct(int)const{return mana;}
    auto published_at_ms()const{return now;}
    void position(float& x,float& y,float& z)const{x=y=z=0;}
    auto const& nearby_enemies()const{return enemies;}
    struct Raw {PveOrder const& pve_order; RaidOrder const& raid_order; decltype(positionData) const& position;};
    Raw raw()const{return {pve_order,raid_order,positionData};}
};
struct Peer : BotSnapshotView {decltype(positionData)& position=positionData;};
bool IsHealer(BotSnapshotView const& b){return b.healer;}
struct Ability {};
Ability ClassicAbility(BotSnapshotView const&){return {};}
bool Ready(BotSnapshotView const&,Ability){return true;}
struct Choice{bool unit=true;};
Choice Pick(BotSnapshotView const&,Ability){return {};}
namespace Services {
    struct Settings {bool behavior_purge_duty()const{return true;}};
    Settings Config(){return {};}
    struct Publisher {
        Peer const* first=nullptr;
        Peer const* latest(uint64 low)const{return low==1?first:nullptr;}
    };
    Publisher& Snapshots(){static Publisher p;return p;}
}
struct BotIntentEmitter {
    bool accept=true;
    std::atomic<int> count=0;
    bool cast(uint32,ObjectGuid){if(accept) ++count;return accept;}
};
struct ApPredicateContext {BotSnapshotView const& bot; GroupSnapshotView const& group;};
struct CreatureTemplate {std::string Name;};
struct ObjectMgr {CreatureTemplate const* GetCreatureTemplate(uint32)const{return nullptr;}} mgr,*sObjectMgr=&mgr;
bool RaidLogDue(uint64,uint32,uint32){return false;}
#define TC_LOG_INFO(...) ((void)0)
"""
checks = r"""
int main() {
    using namespace Purge;
    GroupSnapshotView group{{{{1}},{{2}}}};
    Peer a; a.id={1};
    BotSnapshotView b{{2}};
    Services::Snapshots().first=&a;
    ApPredicateContext ca{a,group}, cb{b,group};
    assert(Should(ca) && !Should(cb));
    auto handoff=[&]{assert(!Should(ca) && Should(cb));};
    a.mana=20; handoff(); a.mana=40;
    assert(Should(ca) && !Should(cb));
    a.ready=false; handoff(); a.ready=true;
    a.known=false; handoff(); a.known=true;
    a.casting=true; handoff(); a.casting=false;
    a.controlled=true; handoff(); a.controlled=false;
    a.aura=2645; handoff(); a.aura=0;
    a.enemies[0].in_los=false; handoff(); a.enemies[0].in_los=true;
    a.enemies[0].x=29; handoff(); a.enemies[0].x=10;
    a.enemies[0].guid={41}; assert(Should(ca) && Should(cb)); a.enemies[0].guid={40};
    a.position.instance_id=8; assert(Should(cb)); a.position.instance_id=7;
    a.now-=3000; assert(Should(cb)); a.now+=3000;
    Services::Snapshots().first=nullptr; assert(Should(cb)); Services::Snapshots().first=&a;
    a.klass=b.klass=group.list[0].cls=group.list[1].cls=CLASS_PRIEST;
    a.aura=15473; handoff(); a.aura=0;
    assert(Should(ca) && !Should(cb));
    a.klass=b.klass=group.list[0].cls=group.list[1].cls=CLASS_SHAMAN;
    a.healer=true; group.list[1].hp=44; handoff();
    group.list[1].hp=100; a.healer=false;
    a.raid_order.active=true; a.raid_order.move=true; handoff();
    auto& raid=a.raid_order;
    raid.move=false;
    raid.script_owns=true; handoff();
    raid.script_focus={41}; handoff();
    raid.script_focus={40}; raid.forbidden={40}; handoff();
    raid.forbidden={}; raid.hold_target={41}; handoff();
    raid.hold_target={}; assert(Should(ca) && !Should(cb));
    raid.script_owns=false; raid.hold_target={40}; handoff();
    a.current={}; handoff();
    a.current={41}; assert(Should(ca) && !Should(cb));
    a.current={40}; raid.hold_target={};
    raid.cast_kind=RaidOrder::CastKind::Purge;
    a.raid_order.cast_target={40}; assert(!Should(ca) && !Should(cb)); a.raid_order={};
    a.pve_order.interrupt_target={41}; handoff(); a.pve_order.interrupt_target={};
    std::cout<<"PASS Purge eligibility, range, form, visibility, emergency and competing orders.\n";

    BotIntentEmitter e;
    e.accept=false;
    Cast(ca,e);
    assert(!e.count && !Should(ca) && Should(cb));
    e.accept=true; Cast(cb,e);
    assert(e.count==1 && !Should(ca) && !Should(cb));
    for (uint32 dt : {1,1499,1500,2999,3000}) {
        a.now=b.now=20000+dt;
        assert(Should(ca)==(dt>=1500));
        group.list[0].online=false;
        assert(Should(cb)==(dt>=3000));
        group.list[0].online=true;
    }
    // A successful submission holds only this target and aura. A different
    // buff is eligible for the second bot even during the first bot's retry.
    a.now=b.now=30000;
    Cast(ca,e);
    assert(e.count==2 && !Should(cb));
    b.enemies[0].magic_buff_spell=23; assert(Should(cb)); b.enemies[0].magic_buff_spell=22;
    std::cout<<"PASS failed emission handoff and 1500/3000 ms boundaries.\n";

    // Simulate two workers whose peers have no published snapshots yet.
    Services::Snapshots().first=nullptr;
    a.now=b.now=UINT32_MAX-499;
    assert(Should(ca) && Should(cb));
    std::barrier start(2);
    std::thread worker([&]{start.arrive_and_wait(); Cast(ca,e);});
    start.arrive_and_wait(); Cast(cb,e); worker.join();
    assert(e.count==3);
    a.now=b.now=999;
    assert(!Should(ca) && !Should(cb));
    a.now=b.now=2500;
    assert(Should(ca) && Should(cb));
    std::cout<<"PASS concurrent election, one submission, and clock wrap.\n";
}
"""
with TemporaryDirectory() as directory:
    cpp = Path(directory) / "purge.cpp"
    exe = cpp.with_suffix("")
    cpp.write_text(setup + body + checks, encoding="utf-8")
    subprocess.run(["g++", "-std=c++20", "-pthread", str(cpp), "-o", str(exe)], cwd=directory, check=True)
    subprocess.run([str(exe)], cwd=directory, check=True)
