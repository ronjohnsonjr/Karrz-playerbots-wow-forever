#!/usr/bin/env python3
"""Run the Classic healers' real timing and cast helpers without a TrinityCore installation.

Run python3 tests/playerbot/healing.py from the checkout, or use its absolute path.
Requires Python 3 and a C++20 compiler. Supply CXX to override g++.
The snapshot, spell database, queue and server results are fakes. The header,
cast emitter, executor feedback and rotation helpers come from production.
"""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

APL = Path(__file__).resolve().parents[2] / 'src/modules/PlayerbotV2/Combat/Apl'


def between(source, start, end):
    a = source.index(start)
    return source[a:source.index(end, a + len(start))]


def fixture():
    bot = APL.parents[1] / 'Bot'
    intent = (bot / 'BotIntent.h').read_text(encoding='utf-8-sig')
    emitter = (bot / 'BotIntentEmitter.cpp').read_text(encoding='utf-8-sig')
    executor = (bot / 'BotIntentExecutor.cpp').read_text(encoding='utf-8-sig')
    return (FIXTURE
            .replace('// CAST_INTENT', between(intent, 'struct CastSpellIntent', '// Cast a spell on an Item'))
            .replace('// CAST_EMITTER', between(emitter, 'bool BotIntentEmitter::cast(', 'bool BotIntentEmitter::cast_rank('))
            .replace('// CAST_RESULT', between(executor, 'Result const r = api.cast_spell(', 'if (r == Result::Ok && bot_ai)')))


def helpers():
    heal = (APL / 'ApClassicHeal.h').read_text(encoding='utf-8-sig')
    priest = (APL / 'Apl_Classic_Priest.cpp').read_text(encoding='utf-8-sig')
    druid = (APL / 'Apl_Classic_Druid.cpp').read_text(encoding='utf-8-sig')
    return '\n'.join([
        between(heal, 'constexpr uint32 kCancelLockoutMs', ';') + ';',
        between(heal, 'struct HealTiming\n', '// Direct heal (SPELL_EFFECT_HEAL)'),
        between(heal, 'inline uint32 HotFamily(', '// A HoT on a raid member'),
        between(heal, 'constexpr uint32 kDispelRepeatMs', '// [raid_heal] spell / rank change'),
        between(heal, 'inline uint32 EmitInstantHealWhileMoving(', '} // namespace ClassicHeal'),
        between(priest, 'void DoShieldSelf(', 'bool ShouldWand('),
        between(priest, 'void DoShieldCritical(', '// Power Word: Shield on the tank'),
        between(priest, 'void DoShieldTank(', '// Renew on the tank'),
        between(priest, 'void DoRenewTank(', '// Inner Focus'),
        between(priest, 'void DoRenew(', '// Dispel Magic'),
        between(druid, 'void DoRejuvenation(', '// Innervate'),
    ])


FIXTURE = r"""
#include "HealAuraClaims.h"
#include <atomic>
#include <barrier>
#include <iostream>
#include <thread>
using namespace Playerbot::Combat::ClassicHeal;
using uint8 = std::uint8_t;
using uint32 = std::uint32_t;
using int32 = std::int32_t;
using uint64 = std::uint64_t;
constexpr uint32 RENEW = 139, POWER_WORD_SHIELD = 17, REJUVENATION = 774;
constexpr uint8 CLASS_PRIEST = 5, CLASS_DRUID = 11, CLASS_SHAMAN = 7, CLASS_PALADIN = 2;
constexpr int kAlmostFullPct = 90;
struct ObjectGuid {
    uint64 id = 0;
    static ObjectGuid const Empty;
    uint64 GetCounter() const { return id; }
    bool IsEmpty() const { return !id; }
    bool operator==(ObjectGuid const&) const = default;
};
ObjectGuid const ObjectGuid::Empty{};
struct TotemUpkeep {float x, y, z;};
struct GroupMemberSummary {
    ObjectGuid guid;
    uint8 subgroup;
    bool online, is_alive;
    uint32 map_id;
    float x, y, z;
    int hp_pct() const { return 100; }
};
struct BotSnapshotView {
    ObjectGuid who;
    uint32 now;
    uint8 type = CLASS_PRIEST;
    uint32 ready = RENEW;
    bool instance = true;
    ObjectGuid guid() const { return who; }
    uint32 published_at_ms() const { return now; }
    bool is_casting() const { return false; }
    uint32 map_id() const { return 409; }
    uint8 cls() const { return type; }
    bool knows_spell(uint32 sp) const { return sp == ready; }
    bool is_ready(uint32 sp) const { return sp == ready; }
    bool has_aura(uint32, ObjectGuid = {}) const { return false; }
    TotemUpkeep const* totem_from(uint32) const { return nullptr; }
    void position(float& x, float& y, float& z) const { x = y = z = 0; }
    int hp_pct() const { return 100; }
};
struct GroupSnapshotView {
    ObjectGuid patient;
    bool tank = false;
    std::vector<GroupMemberSummary> const* members() const { return nullptr; }
};
struct ApPredicateContext { BotSnapshotView const& bot; GroupSnapshotView const& group; };
// CAST_INTENT
namespace GameTime { uint32 GetGameTimeMS() { return 20000; } }
struct BotAI {
    bool mana_break_active(uint32) const { return false; }
    bool cast_recently_emitted(uint32, uint32) const { return false; }
    bool gcd_recently_started(uint32) const { return false; }
    void note_cast_emitted(uint32, uint32) {}
    void note_gcd_started(uint32, uint32) {}
};
bool HasCastTime(uint32) { return false; }
uint32 GcdLengthMs(uint32) { return 1500; }
struct BotIntentEmitter {
    BotAI* ai_ = nullptr;
    bool accepts = true;
    unsigned calls = 0;
    uint32 last = 0;
    CastSpellIntent queued{};
    bool cast(uint32, ObjectGuid);
    bool cast_with_aura_claim(uint32, ObjectGuid, uint64);
    bool school_blocked(uint32, ObjectGuid) const { return false; }
    void note_school_cast(uint32, ObjectGuid) {}
    bool emit(CastSpellIntent const& i) {
        ++calls;
        last = i.spell_id;
        if (accepts) queued = i;
        return accepts;
    }
};
// CAST_EMITTER
namespace Playerbot::Combat::ClassicHeal {
    unsigned direct_releases = 0;
    void ReleaseHealClaim(uint64, ObjectGuid, uint32) { ++direct_releases; }
}
namespace Combat = Playerbot::Combat;
struct Player {
    ObjectGuid guid;
    ObjectGuid GetGUID() const { return guid; }
};
enum class Result { Ok, ServerRefused, OutOfRange };
struct API {
    Player caster;
    Result result;
    uint32 fail;
    Player const* player() const { return &caster; }
    Result cast_spell(uint32, ObjectGuid, bool) const { return result; }
    uint32 last_cast_fail() const { return fail; }
};
void execute(CastSpellIntent const& i, ObjectGuid caster, Result result, uint32 fail = 0) {
    API api{{caster}, result, fail};
    // CAST_RESULT
}
struct Patient { ObjectGuid guid; bool tank; bool valid = true; int hp_pct = 40; };
Patient PatientFor(BotSnapshotView const&, GroupSnapshotView const& g, ObjectGuid t) { return {t,g.tank}; }
Patient PickPatient(BotSnapshotView const& s, GroupSnapshotView const& g, float = 40) { return PatientFor(s,g,g.patient); }
Patient LowestFriendOrSelf(ApPredicateContext const& ctx) { return PickPatient(ctx.bot,ctx.group); }
ObjectGuid TankToShield(ApPredicateContext const& ctx) { return ctx.group.patient; }
ObjectGuid TankToRenew(ApPredicateContext const& ctx) { return ctx.group.patient; }
bool MemberHasDebuff(GroupSnapshotView const&, ObjectGuid, uint32) { return false; }
int ManaPct(BotSnapshotView const&) { return 100; }
float Dist2(float,float,float,float,float,float) { return 0; }
bool RaidHealing(BotSnapshotView const& s) { return s.instance; }
bool claims_enabled = true;
bool HealClaimsOn() { return claims_enabled; }
namespace SpellFamily { uint32 Root(uint32 spell) { return spell == 6074 ? RENEW : spell; } }
namespace Classic {
    struct CastPick { uint32 spell; ObjectGuid target; uint64 key; };
    struct PickSkip { bool (*recent)(void const*,uint64); void const* ctx; };
    uint64 job = 101;
    CastPick PickDispel(BotSnapshotView const&, GroupSnapshotView const& g, PickSkip skip) {
        if (skip.recent(skip.ctx,job)) return {};
        return {527,g.patient,job};
    }
    enum class RaidSupportKind { Dispel, Decurse };
    void NoteRaidSupport(RaidSupportKind,uint32) {}
    bool IsCurseDispelSpell(uint32) { return false; }
}
namespace ClassicHeal {
"""

CHECKS = r"""
} // namespace ClassicHeal
using namespace ClassicHeal;
bool claimed_in_another_file(uint64 patient, uint32 now);
int main() {
    unsigned checks = 0, failures = 0;
    auto check = [&](bool ok, char const* label) {
        ++checks;
        if (!ok) { ++failures; std::cerr << "FAIL " << label << '\n'; }
    };
    constexpr uint32 t = 20000;
    BotSnapshotView a{{42},t}, b{{43},t};
    GroupSnapshotView group{{7}};
    ApPredicateContext ctx{a,group}, peer{b,group};
    BotIntentEmitter first, second;
    NoteHealCancel(a,group.patient);
    check(InCancelLockout(a,group.patient), "cancel immediately");
    check(!InCancelLockout(a,{8}), "unrelated patient");
    check(!InCancelLockout(b), "unrelated healer");
    a.now=t+1499; check(InCancelLockout(a), "cancel preheal hold at 1499 ms");
    a.now=t+1500; check(!InCancelLockout(a), "cancel expires at 1500 ms");

    a.now=t;
    first.accepts=false;
    DoAssignedDispel(ctx,first);
    check(ShouldAssignedDispel(ctx), "rejected dispel can retry");
    first.accepts=true;
    DoAssignedDispel(ctx,first);
    check(!ShouldAssignedDispel(ctx), "assigned dispel immediately suppressed");
    check(ShouldAssignedDispel(peer), "independent dispeller");
    Classic::job=102; a.now=t+2000;
    check(ShouldAssignedDispel(ctx), "independent job");
    DoAssignedDispel(ctx,first);
    Classic::job=101; a.now=t+7999;
    check(!ShouldAssignedDispel(ctx), "interleaving does not erase first timer");
    a.now=t+8000; check(ShouldAssignedDispel(ctx), "dispel expires at 8000 ms");
    check(DispelRecently(&a,102), "second timer is still active");

    a.now=t;
    DoRenew(ctx,first);
    check(HotClaimedByOther(b,group,{7},RENEW), "Renew visible");
    check(HotClaimedByOther(b,group,{7},6074), "rank shares family");
    check(HotClaimedByOther(b,group,{7},REJUVENATION), "HoT on non-tank blocks another family");
    check(!HotClaimedByOther(a,group,{7},RENEW), "caster refresh");
    check(!HotClaimedByOther(b,group,{8},RENEW), "different patient");
    check(claimed_in_another_file(7,t), "shared across translation units");
    DoRejuvenation(peer,second);
    check(second.calls==0, "stationary cast rechecks claim at enqueue");
    group.tank=true;
    check(!HotClaimedByOther(b,group,{7},REJUVENATION), "tank can stack HoT families");
    DoRejuvenation(peer,second);
    check(second.calls==1 && second.last==REJUVENATION, "tank gets other family");
    check(HotClaimedByOther(a,group,{7},REJUVENATION), "Rejuvenation recorded");
    b.now=t+10999; check(HotClaimedByOther(b,group,{7},RENEW), "HoT at 10999 ms");
    b.now=t+11000; check(!HotClaimedByOther(b,group,{7},RENEW), "HoT expires at 11000 ms");
    b.now=t;
    DoShieldCritical(ctx,first);
    check(ShieldClaimedByOther(b,{7}), "shield coexists with HoT");
    check(!ShieldClaimedByOther(a,{7}), "self claim ignored");
    check(!ShieldClaimedByOther(b,{8}), "unrelated shield");
    DoShieldTank(peer,second);
    check(second.calls==1, "tank shield rechecks after critical shield");
    DoShieldSelf(ctx,first);
    check(ShieldClaimedByOther(b,a.guid()), "self shield registered");
    // Keep a shield alive across a sweep triggered by another family.
    for (uint64 i=0; i<260; ++i) EmitHot(a,group,first,{100+i},RENEW);
    a.now=b.now=t+12000;
    EmitHot(a,group,first,{500},RENEW);
    check(ShieldClaimedByOther(b,{7}), "cleanup respects 15 second shield");
    b.now=t+14999; check(ShieldClaimedByOther(b,{7}), "shield at 14999 ms");
    b.now=t+15000; check(!ShieldClaimedByOther(b,{7}), "shield expires at 15000 ms");

    a.now=b.now=t+16000;
    group={{501}};
    first.accepts=false;
    check(!EmitShield(a,first,group.patient) && !ShieldClaimedByOther(b,group.patient), "rejected shield");
    check(!EmitHot(a,group,first,group.patient,RENEW) && !HotClaimedByOther(b,group,group.patient,RENEW), "rejected HoT");
    first.accepts=true;
    check(!EmitHot(a,group,first,{},RENEW), "empty tank target");
    a.ready=POWER_WORD_SHIELD;
    check(EmitInstantHealWhileMoving(a,group,first)==POWER_WORD_SHIELD && ShieldClaimedByOther(b,group.patient), "moving priest shield");
    b.ready=POWER_WORD_SHIELD;
    check(EmitInstantHealWhileMoving(b,group,second)==0, "moving priest honors shield");
    a.ready=RENEW;
    check(EmitInstantHealWhileMoving(a,group,first)==RENEW, "moving Renew");
    b.type=CLASS_DRUID; b.ready=REJUVENATION;
    check(EmitInstantHealWhileMoving(b,group,second)==0, "moving druid honors Renew");
    group.patient={502};
    check(EmitInstantHealWhileMoving(b,group,second)==REJUVENATION, "moving Rejuvenation");
    unsigned const before=first.calls;
    DoRenewTank(ctx,first);
    check(first.calls==before, "stationary healer honors moving cast");
    claims_enabled=false;
    check(EmitHot(a,group,first,group.patient,RENEW), "disabled claims bypass hold");
    check(!first.queued.heal_aura_claim, "ordinary cast carries no reservation");
    claims_enabled=true;
    a.instance=false;
    check(EmitHot(a,group,first,group.patient,RENEW), "outside instance");
    a.instance=true;

    // Both bots can pass an earlier rule on the same snapshot. Only the
    // winner is allowed to submit the cast, including across HoT families.
    group.patient={503};
    std::barrier gate(2);
    std::atomic<unsigned> wins=0;
    auto const tries=first.calls+second.calls;
    std::thread priest([&]{gate.arrive_and_wait(); if (EmitHot(a,group,first,group.patient,RENEW)) ++wins;});
    std::thread druid([&]{gate.arrive_and_wait(); if (EmitHot(b,group,second,group.patient,REJUVENATION)) ++wins;});
    priest.join(); druid.join();
    check(wins==1 && first.calls+second.calls==tries+1, "concurrent HoT election");
    group.patient={504};
    wins=0;
    std::thread shield1([&]{gate.arrive_and_wait(); if (EmitShield(a,first,group.patient)) ++wins;});
    std::thread shield2([&]{gate.arrive_and_wait(); if (EmitShield(b,second,group.patient)) ++wins;});
    shield1.join(); shield2.join();
    check(wins==1 && first.calls+second.calls==tries+2, "concurrent shield election");

    // A queued cast may be rejected on the world thread, after another
    // job on this patient or a refresh from the very same snapshot.
    BotAI ai;
    first.ai_=&ai;
    group.patient={510};
    DoRenew(ctx,first);
    auto renew=first.queued;
    check(renew.heal_aura_claim && renew.target==group.patient && !renew.exact_rank, "queued HoT reservation");
    DoShieldCritical(ctx,first);
    auto shield=first.queued;
    check(shield.heal_aura_claim && shield.heal_aura_claim!=renew.heal_aura_claim, "independent shield reservation");
    execute(renew,b.guid(),Result::ServerRefused);
    auto wrong=renew;
    wrong.target={511};
    execute(wrong,a.guid(),Result::ServerRefused);
    check(HotClaimedByOther(b,group,group.patient,RENEW), "unrelated caster or patient rejection");
    execute(renew,a.guid(),Result::OutOfRange);
    check(!HotClaimedByOther(b,group,group.patient,RENEW), "late API refusal releases HoT");
    check(ShieldClaimedByOther(b,group.patient), "HoT refusal keeps shield");
    DoShieldCritical(ctx,first);
    auto newer=first.queued;
    check(newer.heal_aura_claim!=shield.heal_aura_claim, "same snapshot has distinct reservation IDs");
    execute(shield,a.guid(),Result::ServerRefused,91);
    check(ShieldClaimedByOther(b,group.patient), "old refusal leaves successor");
    execute(newer,a.guid(),Result::Ok,91);
    check(!ShieldClaimedByOther(b,group.patient), "late core refusal releases shield");
    check(EmitShield(b,second,group.patient), "another healer can take over");
    execute(second.queued,b.guid(),Result::Ok);
    check(ShieldClaimedByOther(a,group.patient), "server acceptance keeps claim");
    EmitShield(b,second,group.patient);
    execute(second.queued,b.guid(),Result::ServerRefused,91);
    check(ShieldClaimedByOther(a,group.patient), "refused refresh preserves prior successful cast");
    check(direct_releases==0, "instant refusal cannot release a direct heal");
    execute({2061,group.patient},a.guid(),Result::ServerRefused,91);
    check(direct_releases==1, "ordinary direct heal feedback still runs");

    a.now=0xFFFFFFFFu-1000;
    EmitShield(a,first,{505});
    b.now=a.now+14999; check(ShieldClaimedByOther(b,{505}), "shield across clock wrap");
    b.now=a.now+15000; check(!ShieldClaimedByOther(b,{505}), "expiry across clock wrap");
    a.now=0; NoteHealCancel(a,{505});
    check(InCancelLockout(a,{505}), "cancel at clock rollover");
    std::cout<<"Classic healing: "<<checks-failures<<"/"<<checks<<" checks passed\n";
    return failures ? 1 : 0;
}
"""

PEER = r"""
#include "HealAuraClaims.h"
bool claimed_in_another_file(std::uint64_t patient, std::uint32_t now) {
    return Playerbot::Combat::ClassicHeal::AuraClaims().ClaimedByOther(43,patient,139,false,now);
}
"""


def main():
    with tempfile.TemporaryDirectory() as tmp:
        build = Path(tmp)
        (build / 'check.cpp').write_text(fixture() + helpers() + CHECKS, encoding='utf-8')
        (build / 'peer.cpp').write_text(PEER, encoding='utf-8')
        compiler = shlex.split(os.environ.get('CXX', 'g++'))
        exe = build / ('healing.exe' if os.name == 'nt' else 'healing')
        subprocess.run(compiler + ['-std=c++20', '-O2', '-Wall', '-Wextra', '-Wpedantic',
                                   '-pthread', '-I', str(APL), 'check.cpp', 'peer.cpp', '-o', str(exe)],
                       cwd=build, check=True)
        subprocess.run([str(exe)], cwd=build, check=True, timeout=15)


if __name__ == '__main__':
    main()
