#!/usr/bin/env python3
"""Run with Python 3 and g++ (C++20). Test production movement decisions.
Use a flat floor, open gate, reachable Gothik anchors, and scripted path responses.
"""
from raid_test import run, source

MOCK = r"""
#include "RaidBrainInternal.h"
#include <cassert>
#include <iostream>
#include <list>

constexpr int GO_STATE_ACTIVE=1;
constexpr float INVALID_HEIGHT=-1000;
struct Position {
    float x=0, y=0;
    float GetPositionX() const { return x; }
    float GetPositionY() const { return y; }
    float GetPositionZ() const { return 0; }
};
struct Creature { bool IsInCombat() { return false; } } gothik;
struct GameObject : Position {
    bool spawned=true;
    bool isSpawned() const { return spawned; }
    Creature* FindNearestCreature(...) { return &gothik; }
    int GetGoState() { return GO_STATE_ACTIVE; }
} gate;
struct Unit : Position {
    std::list<GameObject*> objects;
    uint32_t GetEntry() const { return 15989; }
    bool IsHovering() const { return true; }
    void GetGameObjectListWithEntryInGrid(std::list<GameObject*>& out, uint32_t, float) { out=objects; }
};
struct Player : Position {
    ObjectGuid guid;
    bool frozen=false;
    bool HasAura(uint32_t) const { return frozen; }
    ObjectGuid GetGUID() const { return guid; }
    float GetExactDist2d(GameObject*) const { return std::hypot(x,y); }
    unsigned GetInstanceId() { return 1; }
    Player* GetMap() { return this; }
    int GetPhaseShift() { return 0; }
    float GetHeight(...) { return 0; }
};

namespace Playerbot::Raid::detail {
int probes=0;
enum Route { Open, FarOnly, SideOnly, Blocked } route;
bool Usable(Player*, float x, float y, float, float& z, bool urgent, bool) {
    assert(urgent);
    ++probes;
    z=0;
    return route==Open || (route==FarOnly && x>20) || (route==SideOnly && y>0);
}
float Dist2D(float x,float y,float a,float b) { return std::hypot(x-a,y-b); }
bool Casting(Unit*,uint32_t id) { return id==28524; }
bool Clearest(Player*, std::vector<Player*> const&, float, RaidOrder&, char const*,
              std::vector<Circle> const&, bool) { return false; }
GameObject* GothikGate(Player*) { return &gate; }
bool GothAnchor(Player*,GameObject*,bool live,Position& out) {
    out={0,live ? -18.f : 18.f};
    return true;
}
"""

MAIN = r"""
} // namespace Playerbot::Raid::detail
using namespace Playerbot;
using namespace Playerbot::Raid::detail;

void breath() {
    Unit boss;
    GameObject near{{10,0}}, far{{30,0}}, gone{{6,0},false};
    Player bot;
    bot.x=5;
    Member self{&bot,true};
    Plan plan;
    plan.enemies={&boss};
    auto check=[&](Route mode, std::list<GameObject*> blocks, bool handled, bool move, int count) {
        route=mode;
        probes=0;
        boss.objects=blocks;
        RaidOrder out;
        bool result=SapphironMove(plan,self,1000,out);
        assert(result==handled && out.move==move && probes==count);
        return out;
    };
    auto cover=check(FarOnly,{&gone,&far,&near},true,true,2);
    assert(cover.move_x==33 && cover.move_y==0 && cover.hold_melee);
    assert(check(Open,{&far,&near},true,true,1).move_x==13);
    assert(check(SideOnly,{&near},true,true,2).move_y>0);
    assert(!check(Blocked,{&near,&far},false,false,5).hold_melee);
    check(Open,{&gone},false,false,0);
    self.ranged=true;
    assert(!check(Open,{&near},true,true,1).hold_melee);
    self.ranged=false;
    bot.x=13;
    GameObject closer{{14,0}};
    assert(check(Open,{&closer,&near},true,false,0).hold_melee);
    bot.x=5;
    bot.frozen=true;
    check(Open,{&near,&far},true,false,0);
    std::cout << "Sapphiron: nearest, alternative, offset, budget, despawn, ranged, cover and freeze passed\n";
}

void split(int count,int liveHumans,int deadHumans) {
    Plan plan;
    std::vector<Player> roster(count);
    int humans=liveHumans+deadHumans;
    for (int i=0; i<count; ++i) {
        roster[i].guid.id=i+1;
        roster[i].y=i<liveHumans ? -5.f : 5.f;
        int j=i-humans;
        plan.members.push_back({&roster[i],j>=0,j==0||j==1,j==2||j==3});
    }
    std::unordered_map<uint64_t,RaidOrder> orders;
    std::ostringstream dump;
    NaxxPrePullGothik(plan,orders,dump);
    if (count<20) {
        assert(orders.empty());
        return;
    }
    int live=liveHumans, tanks=0, healers=0;
    for (Member const& m : plan.members) {
        auto it=orders.find(m.p->guid.id);
        if (!m.bot) {
            assert(it==orders.end());
            continue;
        }
        assert(it!=orders.end() && it->second.active && it->second.prepull && it->second.move);
        if (LiveSide(&gate,it->second.move_y)) {
            ++live;
            tanks+=m.tank;
            healers+=m.healer;
        }
    }
    // The closest possible split is constrained by humans who cannot be moved.
    int low=std::clamp(count/2,liveHumans,count-deadHumans);
    int high=std::clamp((count+1)/2,liveHumans,count-deadHumans);
    assert(live>=low && live<=high);
    if (count==20 && humans==2)
        assert(live==10 && tanks==1 && healers==1);
}

int main() {
    breath();
    split(19,2,0);
    int cases=0;
    for (int n : {20,21,40})
        for (int live=0; live<=n; ++live)
            for (int dead=0; dead<=n-live; ++dead) {
                split(n,live,dead);
                ++cases;
            }
    std::cout << "Gothik: 19-player gate and " << cases << " human distributions passed\n";
}
"""


def main():
    path = "RaidMechanics_Naxx.cpp"
    code = MOCK + source("RaidBrain.cpp", "bool SetMove(")
    code += source(path, "constexpr uint32_t kSapphiron", "bool Casting(")
    code += source(path, "bool SapphironMove(")
    code += source(path, "constexpr uint32_t kGothik", "GameObject* GothikGate(")
    code += source(path, "bool LiveSide(", "bool GothAnchor(")
    code += source(path, "void NaxxPrePullGothik(")
    run(code + MAIN)


if __name__ == "__main__":
    main()
