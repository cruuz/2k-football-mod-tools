/* MyCareer native adapters. EXPERIMENTAL / UNWITNESSED.
 * Mutable bytes use the named 4096-byte base and 4096-byte M3 allocations.
 * Functions marked FC use the retail ECX/EDX fastcall convention.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define FC __attribute__((fastcall))
#define NI __attribute__((noinline))
#define W(p,n) (*(u32 *)((u8 *)(p)+(n)))
#define B(p,n) (((u8 *)(p))[n])
#define G(n) (*(u32 *)(n))
extern u8 state[4096];
extern u8 m3[4096];
#define M(n) W(m3,n)
extern const u8 m3_menu_template[],m3_menu_bytes[];
extern u8 settings_rows[];
extern const u16 m3_supersim_off_text[],m3_supersim_skip_text[],m3_supersim_fast_text[];
extern const u16 m3_star_off_text[],m3_star_on_text[],m3_settings_note[];
extern const u16 m3_stat_on_text[],m3_stat_off_text[];
extern const u16 m3_fpf_off_text[],m3_fpf_on_text[];
extern const u16 m3_call_every_text[],m3_call_position_text[],m3_call_coach_text[];
extern const u16 * const m3_prospect_labels[];
extern u8 entry_rows[];
extern const u16 m3_ff_format[],m3_ff_wait_text[];
extern const u8 m3_settings_menu[];
extern u32 primary(void);
extern void resolve_team(void), settle(void);
extern void rebind(void);
#define S(n) W(state,n)
#define STAGED (state+1280)
#define ROOT ((u8 *)G(0xB72918))
/* +2696 Supersim (0 skip, 1 off, 2 fast), +2700 star disabled, +2704 FPF.
 * The retail word E5FFE4 remains authoritative; only load reapplies it. */
static NI void settings_labels(void) {
    W(settings_rows,4)=(u32)(G(0xE5FFE4)?m3_fpf_on_text:m3_fpf_off_text);
    W(settings_rows,52+4)=(u32)(S(2696)==2?m3_supersim_fast_text:
                              S(2696)?m3_supersim_off_text:m3_supersim_skip_text);
    W(settings_rows,104+4)=(u32)(S(2700)?m3_star_off_text:m3_star_on_text);
    W(settings_rows,156+4)=(u32)(S(2712)?m3_stat_off_text:m3_stat_on_text);
    W(settings_rows,208+4)=(u32)(S(2736)==2?m3_call_coach_text:
                               S(2736)?m3_call_position_text:m3_call_every_text);
    W(entry_rows,208+4)=(u32)m3_prospect_labels[S(2744)];
}
/* b780 mc1: "MyPlayer star: On" (S(2700) 0) sets +0x53 bit 0; Off leaves the bit to the game, so MyPlayer earns or
 * loses stardom like anyone else (star_career's preseason evaluation). Turning the setting Off clears it once. */
static NI void player_star(u8 *p) {
    __asm__ volatile("cmpb $0,%1\n\tjne 1f\n\torb $1,0x53(%0)\n1:" : : "r"(p), "m"(S(2700)) : "cc", "memory");
}
extern const u8 menu_template[];
extern const u8 text_template[], text_bytes[], text2_template[], text2_bytes[];
extern u16 text2_base[];
static NI void unpack_menu(const u8 *p,u8 *dst) {
    const u8 *q; u32 i;
    while((i=*p++)) {
        q=p;
        if(i&128) { i=(i&127)+3; q=dst-*(const u16 *)p; p+=2; }
        else p+=i;
        while(i--) *dst++=*q++;
    }
}
static NI void init_menus(void) {
    u32 i;
    for(i=0;i<(u32)text_bytes;i++) ((u16 *)(state+1408))[i]=text_template[i];
    for(i=0;i<(u32)text2_bytes;i++) text2_base[i]=text2_template[i];
    unpack_menu(menu_template,state+200);
    unpack_menu(m3_menu_template,m3+256);
    settings_labels();
}
static NI void move_bytes(u8 *out,const u8 *in,u32 n) { while(n--) *out++=*in++; }
static NI void zero(u8 *out,u32 n) { while(n--) *out++=0; }
static NI u32 fnv(const u8 *p,u32 n) {
    u32 v=0x811c9dc5; while(n--) v=(v^*p++)*0x1000193; return v;
}
u32 inline_active(void);
u32 FC inline_valid(const u8 *b,u32 arena) {
    u32 i,token=0;
    if(W(b,0)!=0x4c50434d || W(b,4)!=0x31303030 || W(b,8)!=0x800001 ||
       W(b,12)!=fnv(b+16,112) || W(b,32)>=4096 || B(b,36)<2 || B(b,36)>6 ||
       B(b,37)>=8 || B(b,38)>=2 || B(b,39)>=17 ||
       (W(b,40)>=32 && W(b,40)!=0xffffffff) ||
       W(b,60)&~0x0ffff000U || W(b,64)>1000000 || W(b,84)>1000000 ||
       W(b,68)>0x7f92b1 || B(b,72)>2 || B(b,73) ||
       (B(b,74)>=32 && B(b,74)!=255) || B(b,75) || W(b,76)>0x7f92b1 ||
       (!B(b,72) && (B(b,74)!=255 || W(b,76))) ||
       B(b,80)>1 || B(b,81)>1 || (B(b,82)&128) || (B(b,82)&96)==96 ||
       (B(b,82)&10)==10 || B(b,83)>4) return 0;
    for(i=16;i<32;i++) token|=b[i];
    for(i=44;i<56;i+=4) if(W(b,i)<0x70 || W(b,i)>=arena) return 0;
    for(i=88;i<128;i++) if(b[i]) return 0;
    return token!=0;
}
static const u8 save_words[]={7,0,14,21,22,23,25,30,16,17,47,48,0,49};
void FC inline_encode(u8 *b) {
    u32 i;
    zero(b,128);
    W(b,0)=0x4c50434d; W(b,4)=0x31303030; W(b,8)=0x800001;
    move_bytes(b+16,state+40,16);
    for(i=0;i<14;i++) if(save_words[i]) W(b,32+4*i)=S(4*save_words[i]);
    B(b,36)=S(24); B(b,37)=S(32); B(b,38)=S(36); B(b,39)=state[149];
    W(b,60)&=0x0ffff000;
    B(b,80)=S(180); B(b,81)=S(184);
    S(2704)=G(0xE5FFE4)!=0;
    B(b,82)=S(2704)|(S(2696)==2?8:S(2696)<<1)|(S(2700)<<2)|(S(2712)<<4)|(S(2736)<<5);
    B(b,83)=S(2744);
    W(b,12)=fnv(b+16,112);
}
void inline_decode(void) {
    u8 *b=STAGED; u32 i;
    zero(state,200);
    S(2696)=b[82]&8?2:(b[82]>>1)&1; S(2700)=(b[82]>>2)&1; S(2704)=b[82]&1;
    S(2712)=(b[82]>>4)&1; S(2708)=S(2716)=S(2732)=0;
    S(2736)=(b[82]>>5)&3; S(2740)=0; S(2744)=b[83];
    zero(m3,256); zero(m3+3600,496); init_menus();
    S(4)=0x31303030; S(8)=1280;
    move_bytes(state+40,b+16,16);
    for(i=0;i<14;i++) if(save_words[i]) S(4*save_words[i])=W(b,32+4*i);
    /* b778 mc6: the saved stage byte (2..6) is not trusted. resolve_team
     * below derives 2..5 from the record's flags and club membership, so a
     * career saved as lost (6) by the old play-by-play cue check is judged
     * again on its record; a real identity loss still fails primary. */
    S(24)=3; S(32)=B(b,37); S(36)=B(b,38); state[149]=B(b,39);
    S(96)=W(b,44); S(112)=W(b,48); S(116)=W(b,52);
    S(180)=B(b,80); S(184)=B(b,81);
    /* Enable only after the whole native deserialization has completed. */
    S(0)=0x4251434d; S(2580)=2;
    if(!primary()) { S(24)=6; S(2576)=7; }
    else { G(0xE5FFE4)=S(2704); player_star((u8 *)primary()); resolve_team(); }
}
static NI u32 relative(const u8 *root,u32 arena,u32 field,u32 n) {
    u32 at=field+W(root,field)-1;
    return W(root,field) && at>=0x70 && at<arena && n<=arena-at?at:0;
}
/* b780 j23: size is native + 0 or 128 (the career block) + an exact franchise footer: the extension body (98,288 B),
 * the Player Progress footer (34,320 B) or both (nfl2k5_franchise_extension.FOOTER_SIZES). The career block is present
 * exactly when bit 7 of (rest + 16) is set (rest = 0 / 34,320 / 98,288 / 132,608 give 0, the same plus 128 give 128:
 * pinned by nfl2k5_franchise_extension's tests); the compare is exact. */
static NI u32 admit_one(u32 size,u32 native) {   /* 0 refused, else 1 + the career block's size (0 or 128) */
    u32 rest=size-native, career=(rest+16)&128;
    rest-=career;
    return !rest || rest==34320 || rest==98288 || rest==132608 ? career+1 : 0;
}
/* Called ONLY after native signed read success, before any deserializer.
 * The complete metadata length is checked before following any file pointer.
 * +2660 is pending footer, +2664 records the SOURCE ROST extent for load.
 */
u32 FC inline_stage(const u8 *file,u32 size) {
    u32 base,growth,arena,pool,p,i,ref,declared;
    const u8 *b,*r;
    S(2660)=0; S(2664)=0;
    /* b778 fa6: a capacity arena writes larger saves (beta-78's 0xB0000: 847,020, 847,148 with the MyCareer
     * footer). b778-pg3: the Player Progress footer (34,320 B) follows the MyCareer footer when
     * both are present. The native size follows the ROST wrapper the save itself declares: retail,
     * 0x92000, beta-78's 0xB0000, or this build's own arena ([0xB72808], b779 ag1), never a larger one. */
    declared=W(file,0x2e4);
    if(declared!=0x91020 && declared!=0x92020 && declared!=0xb0020 && declared!=G(0xB72808)+0x20) return 0;
    /* b780 j23: the native size, then 0 or the 128-byte career block, then any franchise footer (admit_one: the exact
     * family, so a native save with any other tail still refuses). growth = declared - 0x91020, so the declared
     * wrapper always equals 0x91020 + growth. */
    base=declared+0x1ec8c;
    if(!(i=admit_one(size,base))) return 0;
    size=base+i-1;
    growth=base-720044; arena=0x91000+growth;
    if(W(file,0x30c)!=0x54534f52 || W(file,0x310)!=(growth!=0) ||
       W(file,0x314)!=13 || B(file,0x91320+growth)!=2 || G(0xB72808)<arena) return 0;
    S(2664)=0x91040+growth;
    if(base==size) return S(2580)==0;
    b=file+base; r=file+0x320;
    if(!inline_valid(b,arena) || W(r,0)>4096 || W(b,32)>=W(r,0) ||
       !(pool=relative(r,arena,4,84*W(r,0)))) return 0;
    p=pool+84*W(b,32);
    /* b778 mc6: +4 is the play-by-play cue the native jersey assigner
     * rewrites (see primary); only the portrait half +6 is identity. */
    if(B(r,p+0x35)!=B(b,39) || *(u16 *)(r+p+6)!=*(u16 *)(b+58) ||
       (W(r,p+0x18)&0x0ffff000)!=W(b,60)) return 0;
    for(i=0;i<3;i++) {
        ref=relative(r,arena,p+(i?12+i*4:0),i?2:8);
        if(!ref || ref!=W(b,44+i*4)) return 0;
    }
    move_bytes(STAGED,b,128); S(2660)=1; return 1;
}
/* Metadata admission is independent of the currently loaded career. */
u32 FC inline_admit(u32 size) {
    /* b779 ag1: this build's native size follows its arena (720,044 + arena - 0x91000: 724,140 for 0x92000);
     * a larger capacity build also admits beta-78's 0xB0000 saves (847,020 / 847,148), which load and migrate.
     * b780 j23: each with any franchise footer (the same family as nfl2k5_franchise_extension.admitted_sizes). */
    u32 max=G(0xB72808), base=720044+max-0x91000;
    if(max>0xB0000 && admit_one(size,847020)) return 1;
    return admit_one(size,720044) || admit_one(size,base);
}






/* Consumer-only play-call eligibility. The field unit and identity are
 * revalidated by the bounded binder, independently of menu/navigation club
 * ownership. PAT choice belongs to the signed player's match side even
 * when the kicker replaces him. Other absent/special units use CPU calls.
 * b81 (a running back's career: the try after a touchdown was not Supersimmed;
 * he had to pick the kick and watch it at normal speed: "Am I on the field
 * for this?"): only a quarterback, who calls his club's plays, picks kick or
 * two points, and only the choice itself (phase 11) waits for him. The coach
 * calls the try for everybody else and under "Coach calls the plays", and
 * Supersim runs it unless MyPlayer is on the field. */
u32 mode_unit_present(void) {
    if(!inline_active()) return 0;
    rebind();
    return S(24)==3?S(2568):0;
}
static NI u32 mode_pat_choice(void) {
    u8 *p=(u8 *)S(2564),*id; u32 off,side;
    if(G(0xE602B4)!=3 || G(0xE602B8)!=11 || state[149] || S(2736)==2 || S(24)!=3 || !(id=(u8 *)primary())) return 0;
    side=(u32)p>=0xb321a0;
    off=(u32)p-(side?0xb321a0:0xb30c4c);
    /* mode_match_copy proved the whole identity when it staged this copy. */
    if(off>=65*84 || off%84 || W(p,20)!=W(id,20) || p[53]!=id[53]) return 0;
    side=side?0xe5fc60:0xe5fc20;
    return G(0xE60280)==side?side:0;
}
u32 FC mode_human(u8 *t) {
    u8 *p; u32 mask;
    if(!inline_active()) return t?W(t,0x30):0;
    /* This changes play selection only. The binder still owns MyPlayer's
     * controller, pre-snap commands and the play. ILB is native code 11,
     * including the one-pool LB label. */
    if(S(2736)==2 || (S(2736)==1 &&
       !((state[149]==0 && (u32)t==G(0xE60280)) ||
         (state[149]==11 && (u32)t==G(0xE60284))))) return 0;
    /* The native screen can rebuild personnel. Retain this already proved
     * hand-back side until its new call is accepted; body input stays with
     * the binder. This transient latch is never a save preference. */
    if(t && S(2740)==(u32)t && G(0xE602B4)==4) return 1;
    p=(u8 *)mode_unit_present();
    if(mode_pat_choice()==(u32)t && t) return 1;
    if(!p || S(2708) || W(p,0x38)!=(u32)t || G(0xE602B4)!=4) return 0;
    /* Keep beta 68's position eligibility for the zero/default policy. */
    mask=(u32)t==G(0xE60280)?0x389:((u32)t==G(0xE60284)?0x18c70:0);
    return (mask>>state[149])&1;
}

/* Owned entry and native CAP bridge. Menu/row bytes are immutable templates.
 * +2672 manager; +2676 uncommitted record; +2680 creation state (1 editing,
 * 2 choosing a team, 3 completion unwind); +2684 selected team.
 * +3312..3467 contains the original CAP slot, its two 34-byte name cells,
 * and the unused free-agent tail word. Strings at +1408 are restored after
 * the creation-only club row overlay is popped; its title stays in RX.
 */

#define CALL2(a,x,y) ({ u32 cx_=(u32)(x),dx_=(u32)(y),ax_; \
 __asm__ volatile("call %c3" : "=a"(ax_), "+c"(cx_), "+d"(dx_) : "i"(a) \
 : "memory", "cc", "st", "st(1)", "st(2)", "st(3)", "st(4)", "st(5)", "st(6)", "st(7)"); ax_; })
#define CALL1(a,x) ({ u32 cx_=(u32)(x),ax_; __asm__ volatile("call %c2" : "=a"(ax_), "+c"(cx_) : "i"(a) : "edx", "memory", "cc", "st", "st(1)", "st(2)", "st(3)", "st(4)", "st(5)", "st(6)", "st(7)"); ax_; })
#define CALL0(a) ({ u32 ax_; __asm__ volatile("call %c1" : "=a"(ax_) : "i"(a) : "ecx", "edx", "memory", "cc", "st", "st(1)", "st(2)", "st(3)", "st(4)", "st(5)", "st(6)", "st(7)"); ax_; })

/* +2732 is transient cancellation, never the saved +2696 preference.
 * 1 waits for this live play to end; 2 waits for the next native snap.
 * Call only for a CPU unit. A human receiver's B is gameplay input. */
static NI u32 mode_cancelled(void) {
    u32 live=G(0xE602B8)==14,b=CALL2(0x70a10,S(32),0),c=S(2732);
    if(S(2696)==1) return ~b&0x100;            /* Supersim Off: only his own A skips */
    if(b&0x200) {
        if(!c) c=2-live;
        S(2716)=0;
    }
    else if(c==1 && !live) c=2;
    else if(c==2 && live) c=0;
    return S(2732)=c;
}

/* Stage 1: repeat the native presentation-skip request. Stage 2 uses the
 * same guarded path during accelerated updates. +2696 stores 0 skip,
 * 1 off, 2 fast (the new-career default). Off: his own A does it, because on the bench no controller has a man and a
 * scene that waits for A would stand (the end of a tied game: 300 seconds).
 * The Settings footer preserves it on cold load. No simulation
 * delta, football clock, camera phase or native completion flag is written.
 * A2120 retains its replay/readiness/period guards and cleanup. */
static NI u32 mode_skip_ready(void) {
    if(G(0xA83A18)!=3 || G(0xA83A14) ||
       !G(0xE60268) || !S(2564) || !inline_active()) return 0;
    if(mode_unit_present() || S(24)!=3 || mode_pat_choice()) return 0;
    return !mode_cancelled();
}
void mode_skip_tick(void) {
    u32 phase=G(0xB616C0);
    /* This replaces 64D27's native no-op 89F40, before the normal update.
     * Never dismiss challenge decisions, tosses or arbitrary modal menus. */
    if((phase==20 || phase==23 || phase==24 || phase==25 || phase==27) &&
       mode_skip_ready()) CALL0(0xa2120);
}
u32 FC mode_skip_buttons(u32 port,u32 bank) {
    u32 buttons=CALL2(0x70a10,port,bank);
    /* Only the two automatic-replay screen consumers. Do not synthesize
     * controller input for gameplay, play calling, pause or modal dialogs. */
    if(port==S(32) && !bank && G(0xB616C0)==20 && mode_skip_ready()) buttons|=0x100;
    return buttons;
}

/* Stage 2 candidate. Main-frame event 6 is the complete native outer update;
 * hardware polling and render events remain outside this bounded loop.
 * +2708 waits for a settled appearance, +2716 gates audio/ticker. Both are
 * transient and cleared on load. Personnel membership still comes from the
 * native binder, including substitutions, K and P. */
static NI u32 mode_ff_settled(void) {
    u8 *p=(u8 *)G(0xE60268),*task; u32 n=128,count=0,i;
    if(G(0xE602B8)!=13 ||
       !(G(0xE602AC)>0 && G(0xE602AC)<=0x42700000)) return 0;
    while(p && n--) {
        if(!W(p,0x48)) {
            task=(u8 *)W(p,0x20);
            if(!task || W(task,0x3e4)!=13 ||
               !CALL1(0x1ff940,p)) return 0;
            /* Readiness alone remains true while a CPU snap is queued.
             * Event 28 and the post-request QB task must both be absent. */
            for(i=0;i<8;i++) if(W(task,0x320+24*i) &&
                                 W(task,0x334+24*i)==28) return 0;
            if(W(task,0x310) && G(W(task,0x310))==0x2d2ad0) return 0;
            count++;
        }
        p=(u8 *)W(p,0x30);
    }
    return !p && count==22;
}
u32 mode_ff_hold_snap(void) {
    /* Both native CPU snap decision entries stop before event 28 is posted.
     * This also covers a two-minute/no-huddle immediate-snap decision on
     * the very frame the personnel becomes ready. No task is rewritten.
     * b780 n2: never into the last 3 s of the play clock (0x40400000), so a
     * pre-snap that does not settle can no longer stop the game. */
    return S(2716) && S(2708) && G(0xE602B8)==13 &&
           (int)W((u8 *)G(0xE60294),16)>0x40400000 ? mode_unit_present() : 0;
}
/* Everything about the moment itself: may this frame run faster at all? */
static NI u32 FC mode_ff_moment(u32 manager) {
    u32 depth,phase=G(0xE602B8);
    /* Installed modal guards: initial/OT toss, challenge, tips and every
     * non-game manager descriptor run at 1x with native prompts intact.
     * b82 LIST 1616: 1x while the game waits for a scene (E602C8 is the
     * event it sends when the scene or 100.2 game seconds are over: quarter
     * over, timeout, two-minute warning), and until the first play of a
     * period is called (the clock still holds the whole length, E602B0).
     * At 8x that limit was over before a scene still loading from the disc,
     * and the scene's own event then fell into the next play. */
    if(S(2696)!=2 || !inline_active() || G(0xA83A18)!=3 ||
       (G(0xA83A14)|G(0xBB6CB4)|G(0xE602C8)) || !S(2564) || !G(0xE60268) ||
       (depth=W((u8 *)manager,0x100))>=32 ||
       W((u8 *)manager,8*depth)!=0x4e7ec0 ||
       !G(0xE602B4) || G(0xB616C0)==26 || phase<11 || phase>20 ||
       (phase==11 && W((u8 *)G(0xE6028C),16)==G(0xE602B0))) return 0;
    return CALL2(0x709b0,S(32),0);
}
/* Stable ECX ABI is also used by the bounded cadence probe. */
u32 FC mode_ff_ready(u32 manager) {
    u32 body,phase=G(0xE602B8);
    if(!mode_ff_moment(manager)) return 0;
    body=mode_unit_present();
    if(S(24)!=3) return 0;
    if(S(2740)) {
        /* Accepting a call precedes native personnel replacement. Keep the
         * hand-back through that replacement: clearing on bit 8 alone lets
         * a transient absent body rearm wait and steal the human's snap. */
        if(phase>=14 || ((W((u8 *)W((u8 *)S(2740),12),36)&8) && mode_ff_settled())) S(2740)=0;
        return 0;
    }
    if(mode_pat_choice()) {
        /* Let A11F0 keep the native PAT play-call screen. The saved choice
         * survives; absent CPU units automatically rearm after this phase. */
        S(2708)=0;
        return 0;
    }
    if(body) {
        if(!S(2708)) return 0;
        if(mode_ff_settled()) {
            u32 play_clock=G(0xE60294);
            S(2708)=0;
            S(2728)=1;
            W((u8 *)play_clock,16)=G(0xE602AC);
            CALL1(0xaf510,play_clock);
            rebind();
            /* A11F0 selected the formation while this unit was absent.
             * Its call-complete bit survives personnel becoming present.
             * Only at the guarded, unsnapped hand-back invalidate this
             * side's selection and enter the same native screen as A143A.
             * Coach policy keeps the selected call and live player control. */
            body=W((u8 *)body,0x38);
            /* b780 n2: never at a punt or field goal (play kind E602BC 6 or
             * 3). The kicking team's call and roles are already set up: the
             * play-call camera (state 6) cancels their kick meter (BAFA0 ->
             * BACF0 clears B72694) and the loop below retires their arrival
             * bits, but only this side re-selects. On the released disc the
             * CPU punter then never snapped. MyPlayer plays the CPU's call
             * with his own controller instead.
             * b82: and his own kick meter. The computer's ran on behind the held
             * snap and was done (B72710 = 8), so the ball was gone at once with
             * the computer's power. Back at its start (2) it runs again, and for
             * MyPlayer from the front: 2ED020 names his controller, BAFA0 restarts. */
            if(G(0xE602BC)==6 || G(0xE602BC)==3) G(0xB72710)=2;
            else if(mode_human((u8 *)body)) {
                S(2740)=body;
                /* The completed CPU call leaves every offensive actor's
                 * "arrived at line" bit set. Native reselection only clears
                 * a prefix of the actor list, so the remaining old bits can
                 * satisfy 1FEB20 while their new streamed clips still run.
                 * Retire that readiness before entering a new play call. */
                for(u8 *p=(u8 *)G(0xE60268);p;p=(u8 *)W(p,0x30))
                    if(!W(p,0x48) && W(p,0x38)==G(0xE60280))
                        W((u8 *)W(p,0x10),0x8c)&=~0x01000000U;
                W((u8 *)W((u8 *)body,12),36)&=~8U;
                CALL0(0xacb90);
                CALL0(0x9fbe0);
            }
            return 0;
        }
        /* Unexpected mid-play membership never gives away a snap. Keep
         * normal speed until the native next pre-snap appearance settles. */
        return phase<14;
    }
    S(2708)=1;
    return !mode_cancelled();
}
u32 FC mode_ff_frame(u32 manager,u32 unused,u32 delta) {
    u32 i=8,on,result; (void)unused;
    S(2728)=0;
    S(2716)=on=mode_ff_ready(manager);
    if((result=S(2728))) goto out;
    for(;;) {
        result=((u32 (FC *)(u32,u32,u32))0x6e6a0)(manager,0,delta);
        if(!on) break;
        S(2716)=on=mode_ff_ready(manager);
        if(!on || !--i) break;
        CALL1(0x48b50,0xE5FCA0);
    }
out:
    S(2728)=0;
    return result;
}
void mode_ff_audio(void) {
    u32 i,gain=G(0xA70830);
    /* Retire native voices even while muted. Invalidate cached SetVolume
     * values in both device-buffer banks so entering/leaving mute is heard. */
    if(S(2716) || S(2724)) for(i=0;i<64;i++) {
        G(0xA70A90+i*0x68)=0xbf800000;
        G(0xA72490+i*0x68)=0xbf800000;
    }
    S(2724)=S(2716);
    if(S(2716)) G(0xA70830)=0;
    CALL0(0x3dbc0);
    G(0xA70830)=gain;
}

#define N0(a) ((u32 (*)(void))(a))
#define N1(a) ((u32 (FC *)(u32))(a))
#define N2(a) ((u32 (FC *)(u32,u32))(a))
extern const u8 entry_menu[], apartment[], team_menu[], practice_menu[], club_menu[];
extern const u8 m3_progress_menu[],m3_prep_menu[],m3_draft_menu[],m3_upgrade_menu[];
extern const u16 m3_progress_note[],m3_prep_note[],m3_draft_note[],m3_unsigned_text[];
extern const u16 m3_calendar_format[],m3_pick_format[],m3_row_format[];
void FC m3_boot_tick(u32 manager);
void FC m3_draft_tick(u32 manager);
void FC mode_create(u32 manager);
void FC m3_draw_upgrade(u32 manager);
u32 FC m3_creation_route(u32 manager);
extern const u16 watch_text[], fixture_text[];
u32 mode_next_fixture(void);
extern const u16 draft_notice[], refusal_notice[];
extern void mode_handler(void);
extern void FC native_new_player(u32 manager,u8 *p);
extern void FC mode_autosave(u32 manager,u32 descriptor);
static NI u32 owner(u32 manager) { return manager && S(2672)==manager && W((u8 *)manager,0x100)<32; }
static NI void notice(u32 manager,const u16 *text) { CALL2(0x14e520,manager,(u32)text); }
static NI u8 *team(u32 index) {
    return ROOT && index<32 && W(ROOT,0x18)>=32?(u8 *)(W(ROOT,0x1c)+500*index):0;
}
static NI u32 player_bounds(u8 *p) {
    u32 off=(u32)p-W(ROOT,4);
    return p && W(ROOT,0)<=4096 && !(off%84) && off/84<W(ROOT,0);
}
/* Version 2 is owned only by the installed arena bridge. The ordinary
 * Practice Squad ps_limit rejects it; the grown bridge validates ordinal,
 * metadata, overflow indices and the block CRC before returning capacity.
 * Return 0 absent, 1 active, 2 reserve, or -1 invalid/duplicate ownership.
 * b779 rc1: the 0xB0000 capacity arena (v0.7) writes the same version 2 with
 * its block 0x400 before the arena end (0xAFC00), like the 0x92000 schema
 * (0x91C00). Only 0x92000 was accepted, so every free record read as
 * league-wide invalid and MyCareer refused "Roster is full." on any boot.
 * The installed bridge's ps_limit answers 0 unless [0xB72808] is its own
 * arena size and its block at size-0x400 is sealed, so the overflow row is
 * read at that block for either schema. The four nops keep this function at
 * its released 150 bytes, so no later MyCareer label moves. */
u32 FC mode_grown_member(u8 *t,u32 player) {
    u32 i,p,id,found=0;
    const u16 *overflow;
    __asm__ volatile("nop\n\tnop\n\tnop\n\tnop");
    if(B((u8 *)0xc3ee0,0)!=0xe9 || !CALL1(0x3ee10c,(u32)t)) return -1;
    overflow=(const u16 *)(ROOT+G(0xB72808)-0x3e0+10*(((u32)t-W(ROOT,0x1c))/500));
    for(i=0;i<70;i++) {
        if(i<65) p=W(t,4*i);
        else { id=overflow[i-65]; p=id==0xffff?0:W(ROOT,4)+84*id; }
        if(p==player) {
            if(found) return -1;
            found=1+(i>=t[0x11c]);
        }
    }
    return found;
}
/* The arena owner stages player copies without calling C3C60. Bind after
 * the shared staging call, using the copied creation identity and bounded
 * native arrays, never a name/position guess or a source slot ordinal. */
void mode_match_copy(void) {
    u8 *p=(u8 *)primary(),*t,*q; u32 side,i,found=0;
    S(2564)=S(2568)=0;
    if(!p) return;
    for(side=0;side<2;side++) {
        t=(u8 *)(0xb30864+500*side); q=(u8 *)(0xb30c4c+5460*side);
        if(t[0x11c]>65) return;
        for(i=0;i<t[0x11c];i++,q+=84) {
            if(W(t,4*i)!=(u32)q) return;
            if(W(q,0)==W(p,0) && W(q,4)==W(p,4) &&
               W(q,16)==W(p,16) && W(q,20)==W(p,20) &&
               !((W(q,24)^W(p,24))&0x0ffff000) && q[0x35]==p[0x35]) {
                if(found) return;
                found=(u32)q;
            }
        }
    }
    S(2564)=found;
}
static NI void rollback(void) {
    u8 *p=(u8 *)S(2676);
    if(p && ROOT && player_bounds(p)) {
        if(S(2680)==2) {
            CALL2(0x2425c0,(u32)ROOT+0x38,(u32)p);
            W((u8 *)W(ROOT,0x3c),4*W(ROOT,0x38))=S(3464);
        }
        move_bytes(p,state+3312,84);
        move_bytes((u8 *)W(p,16),state+3396,68);
    }
    S(2676)=S(2680)=0;
    G(0xCB8B14)=G(0xCB8B98)=G(0xCB8BA0)=G(0xCB8BA4)=0;
}
void FC mode_entry(u32 manager) {
    if(!manager || W((u8 *)manager,0x100)>=30 || S(2672)) return;
    S(0)=0; S(2580)=1; S(2672)=manager; S(2684)=S(2744)=0; zero(m3,4096);
    init_menus();
    CALL2(0x6e390,manager,(u32)entry_menu);
}
void FC mode_draft(u32 manager) {
    if(!owner(manager) || S(2676) || inline_active()) return;
    /* Cancelling CAP preserves the already generated class for a retry. */
    if(M(0)==2 && G(0xE576A4)==4 && G(0xE576B8)==1) { mode_create(manager); return; }
    if(M(0)) return;
    if(!CALL1(0x148ab0,manager)) return;
    CALL0(0x148c60); G(0xE6011C)=0; G(0xE60120)=0;
    CALL0(0x10ea10); CALL0(0x13ee10);
    M(0)=1; M(4)=0;
    CALL2(0x6e390,manager,(u32)m3_progress_menu);
}
void FC mode_undrafted(u32 manager) {
    if(M(0)) notice(manager,draft_notice);
    else mode_create(manager);
}
void FC mode_load(u32 manager) {
    if(owner(manager)) CALL2(0x6e390,manager,0x508df0);
}
/* mc2 (D01): native BFF50 returns only the FIRST free record; when that one
 * was contradictory, creation refused with "Roster is full." although other
 * free records were clean. Take the first free record (same flag test as
 * BFF50) that passes every check below, in the same order as BFF50. */
/* 1 clean, 0 skip this record, -1 refuse: an invalid grown/foreign team
 * block is league-wide, so no other record is tried. */
static NI u32 slot_clean(u8 *p) {
    u8 *t; u32 i,j,n,first;
    if(p[0x28]==0xee) return 0;
    first=W(p,16)-(u32)ROOT;
    if(first<0x70 || first+68>G(0xB72808) || W(p,20)!=W(p,16)+34) return 0;
    /* Reject contradictory free/owned slots before the native initializer. */
    for(i=0;i<W(ROOT,0x18);i++) {
        t=(u8 *)(W(ROOT,0x1c)+i*500);
        if(t[0x19b]==2) {
            if((j=mode_grown_member(t,(u32)p))) return j==(u32)-1?j:0;
        } else {
            if(t[0x19b]>1) return -1;
            for(j=0;j<65;j++) if(W(t,j*4)==(u32)p) return 0;
        }
    }
    for(i=0;i<W(ROOT,0x38);i++) if(W((u8 *)W(ROOT,0x3c),4*i)==(u32)p) return 0;
    n=W(ROOT,0); t=(u8 *)W(ROOT,4);
    for(i=0;i<n;i++,t+=84) if(t!=p && (W(t,16)==W(p,16) || W(t,20)==W(p,20))) return 0;
    return 1;
}
void FC mode_create(u32 manager) {
    u8 *p; u32 i,r;
    if(!owner(manager) || S(2676)) return;
    if(!ROOT || W(ROOT,0x38)>=2500 || W(ROOT,0x18)>128 || W(ROOT,0)>4096) goto refuse;
    for(i=0,p=(u8 *)W(ROOT,4);i<W(ROOT,0);i++,p+=84)
        if((p[8]&5)==1 && (r=slot_clean(p))) {
            if(r==1) goto found;
            break;
        }
    goto refuse;
found:
    move_bytes(state+3312,p,84); move_bytes(state+3396,(u8 *)W(p,16),68);
    S(3464)=W((u8 *)W(ROOT,0x3c),4*W(ROOT,0x38));
    S(2676)=(u32)p; S(2680)=1;
    native_new_player(manager,p);
    /* A rookie's birth year. The native default is January 1, 1979 (0xC0A80).
     * The first season is the season owner's own immediate (0x247AC7: 2004
     * retail, 2026); the draft path creates in the next one (M(0)==2 only at
     * season index 1). The undrafted path creates before Sign initializes the
     * Franchise, so the live index is stale there. MyPlayer is born 22 years
     * earlier, in the 1900-based form the Create Player row steps (104=2004). */
    if(G(0xCB8B14)==(u32)p)
        W(p,24)=(W(p,24)&~0x0fe00000U)|(((G(0x247ac7)+(M(0)==2)-1922)&127)<<21);
    /* b81 (12/22): with Career Home on the disc its player creator opens on top of that editor, at the fixed
     * second entry of its handler (CREATOR_ENTRY in nfl2k5_my_career_home). */
    if(W(apartment,8)!=(u32)mode_handler) ((void (FC *)(u32))(W(apartment,8)+5))(manager);
    return;
refuse: notice(manager,refusal_notice);
}
u32 FC mode_created(u32 manager) {
    u8 *p=(u8 *)S(2676); u32 i,count=0;
    if(!owner(manager) || S(2680)!=1 || (u32)p!=G(0xCB8B14) || !p || !(p[8]&4)) return 0;
    for(i=0;i<W(ROOT,0x38);i++) if(W((u8 *)W(ROOT,0x3c),4*i)==(u32)p) count++;
    if(count!=1) return 0;
    if(S(2744)) {
        extern const u8 m3_fields[];
        const u8 goals[]={74,70,64,59};
        u32 goal=goals[S(2744)-1],score,after,k; u8 *v,old;
        /* Native unboosted overall, one-point bounded skill sweeps. Style
         * bytes and identity are untouched; exact goals stop the loop. */
        for(k=0;k<2500;k++) {
            score=CALL2(0x246d90,p,0);
            if(score==goal) break;
            v=p+m3_fields[k%25]; old=*v;
            if((score<goal && old>=100) || (score>goal && !old)) continue;
            *v=old+(score<goal?1:-1);
            after=CALL2(0x246d90,p,0);
            if((score<goal && after>goal) || (score>goal && after<goal)) *v=old;
        }
        if(CALL2(0x246d90,p,0)!=goal) {
            extern const u16 m3_prospect_error[];
            rollback(); notice(manager,m3_prospect_error); return 2;
        }
    }
    p[0x53]|=1; S(2680)=3; return 1;
}
u32 mode_cap_ratings(void) {
    u8 *p=(u8 *)S(2676);
    /* Retail has 51 templates, including OL/DT/DE. Let the native writer
     * use all of them, including the pools owner's EDGE rows. Only an
     * invalid position needs the bounds guard. */
    if(S(2680)!=1 || !p || (u32)p!=G(0xCB8B14) || p[0x35]<17) return 0;
    G(0xCB8B98)=0; return 1;
}
/* mc2: the controller that drives the MyCareer menus owns MyPlayer. The
 * native menu input loop (F3970) records each input's port in its context
 * (+0x594). Zero (port 1) was assumed, so a pad in another port had no
 * control in Practice or in games (Noah, 2026-10-16: PAUSED - CONTROLLER
 * PORT 2). Only a connected port 1..4 is accepted; it is saved as before. */
static NI void claim_port(u32 manager) {
    u32 port=W((u8 *)W((u8 *)manager,0x10c),0x594);
    if(port<4 && CALL2(0x709b0,port,0)) S(32)=port;
}
void FC mode_quit(u32 manager);
void FC mode_event(u32 manager,u32 event) {
    u32 top;
    if(!owner(manager)) return;
    top=W((u8 *)manager,8*W((u8 *)manager,0x100));
    /* mc2: B (native event 10, descriptor flag 0x10) on the entry screen
     * and the Apartment is Quit to main menu, with the native confirmation
     * once a league exists. +0xA84 cancels the native pop either way. */
    if(event==10 && (top==(u32)apartment || top==(u32)entry_menu)) {
        W((u8 *)W((u8 *)manager,0x10c),0xa84)=1;
        mode_quit(manager);
        return;
    }
    if(event==3 && top!=(u32)club_menu) init_menus();
    if(event==3 && top==(u32)entry_menu && (S(2680)==1 || S(2680)==2)) rollback();
    if(event==3 && top==(u32)apartment) { resolve_team(); settle(); }
    if(event==6 && top==(u32)apartment) mode_autosave(manager,top);
}
void FC mode_frame(u32 manager) {
    u32 top=W((u8 *)manager,8*W((u8 *)manager,0x100));
    /* Save and Quit are handled before another league operation. A new
     * descriptor gets a visible frame before its first expensive update. */
    CALL2(0xf3e90,manager,6);
    if(!owner(manager) || top!=W((u8 *)manager,8*W((u8 *)manager,0x100))) return;
    if(top==(u32)m3_progress_menu) m3_boot_tick(manager);
    if(top==(u32)m3_draft_menu) m3_draft_tick(manager);
}
void FC mode_team_confirm(u32 manager) {
    u32 row=W((u8 *)manager,8*W((u8 *)manager,0x100)+4);
    if(owner(manager) && S(2680)==2 && row<32) {
        S(2684)=row;
        CALL1(0x6e400,manager);
    }
}
void FC mode_team_open(u32 manager) {
    u32 i; u8 *r=state+432;
    if(!owner(manager) || S(2680)!=2) return;
    /* Creation-only overlay. CAP rollback is outside the bounded binder list.
     * Resume restores the parent templates before native reconstruction. */
    zero(r,33*52);
    for(i=0;i<32;i++,r+=52) {
        W(r,0)=9; W(r,4)=W(team(i),0x104); W(r,40)=(u32)mode_team_confirm;
    }
    W(r,0)=3;
    CALL2(0x6e390,manager,(u32)club_menu);
    W((u8 *)manager,8*W((u8 *)manager,0x100)+4)=S(2684);
}

/* Retail text context, font binding, opaque tint, alignment and draw path.
 * Unlike the animated list handler this does not need a named SCNE sheet. */
static NI void text(const u16 *s,u32 selected,float x,float y,u32 font) {
    ((void (FC *)(const u16 *,u32,float,float,float,float,u32,u32,u32,u32))0x6bc30)
        (s,0,x,y,20,240,0,0,G(0xa90ecc+4*font),selected?0xffffff00:0xffffffff);
}
static NI void ticker_play(u16 *s) {
    u32 line=0,n,cut; u16 saved;
    while(*s && line<4) {
        n=0; while(s[n] && n<48) n++;
        cut=n;
        if(s[n]) { while(cut && s[cut]!=32) cut--; if(!cut) cut=n; }
        saved=s[cut]; s[cut]=0;
        /* Retail glyph widths, not a guessed average character width. */
        while(cut>1 && CALL2(0x49410,G(0xa90ecc),s)>540) {
            s[cut]=saved; saved=s[--cut]; s[cut]=0;
        }
        text(s,0,320,314+22*line,0);
        s[cut]=saved; s+=cut; while(*s==32) s++;
        line++;
    }
}
static NI const u16 *footer(void) {
    u32 slot=mode_next_fixture(),args[3];
    const u8 *p=(const u8 *)(0xE57C40+8*slot);
    /* No line for a playoff game whose other club nobody knows yet: it is stored as number 0, the 49ers. */
    if(slot>=374 || *(const u16 *)(0xE57954+2*slot)!=0x101) return watch_text;
    args[0]=W((u8 *)G(0xE5786C+4*p[2]),0x104);
    args[1]=W((u8 *)G(0xE5786C+4*p[1]),0x104); args[2]=(u32)watch_text;
    ((void (FC *)(u8 *,u32,const u16 *,u32 *))0x49f00)(state+3468,314,fixture_text,args);
    return (const u16 *)(state+3468);
}
void FC mode_draw(u32 manager) {
    const u8 *d=(const u8 *)W((u8 *)manager,8*W((u8 *)manager,0x100));
    /* Native navigation owns every title, row and selected-row highlight.
     * This pass supplies only the two extra pieces of career information. */
    if(d==apartment) text(footer(),0,320,432,0);
    if(d==team_menu) text((const u16 *)W(team(S(2684)),0x104),0,320,380,1);
    if(d==m3_prep_menu) text(m3_prep_note,0,320,404,0);
    if(d==m3_settings_menu) text(m3_settings_note,0,320,404,0);
    if(d==m3_draft_menu) {
        u32 args[2]={G(0xE3C0A8)+1,G(0xE3C0A4)+1};
        ((void (FC *)(u8 *,u32,const u16 *,u32 *))0x49f00)(m3+3400,100,m3_pick_format,args);
        text((const u16 *)(m3+3400),0,320,380,0);
        text(m3_draft_note,0,320,432,0);
    }
    if(d==m3_upgrade_menu) m3_draw_upgrade(manager);
    if(d==apartment) {
        u32 slot=mode_next_fixture(),args[6];
        const u8 *p=(const u8 *)(0xE57C40+8*slot);
        if(slot<374) {
            args[0]=slot/17+1; args[1]=p[3]; args[2]=p[4];
            args[3]=2000+(u32)p[5]; args[4]=p[6]; args[5]=p[7];
            ((void (FC *)(u8 *,u32,const u16 *,u32 *))0x49f00)(m3+3400,100,m3_calendar_format,args);
            text((const u16 *)(m3+3400),0,320,404,0);
        }
    }
}

void mode_visuals(void) {
    u8 *p=(u8 *)mode_unit_present(),*t=0; u32 old=0;
    if(p) { t=(u8 *)W(p,0x38); old=W(t,0x30); W(t,0x30)=1; }
    /* This flag is scoped to the unchanged native renderer. CPU selection,
     * control transfer and teammate AI never observe the temporary value. */
    CALL0(0x75d90);
    if(t) W(t,0x30)=old;
}
/* Career Home's fourth entry (home_line, tools/mycareer_home/line.c) draws both in the look of the last play card: MyPlayer's
 * line (no header), and Supersim's sentence with its header. It answers 0 without the new look, and without Career Home the
 * apartment page stays on mode_handler: then the plain words below. */
static NI u32 drawn_new(const u16 *s,const u16 *header) {
    u32 i=W(apartment,8);
    return i==(u32)mode_handler?0:((u32 (FC *)(const u16 *,const u16 *))(i+15))(s,header);
}
/* Supersim ticker. It is drawn from the presentation tail (74879), with the
 * MyPlayer stat line, never inside the in-match render (11A8F5): text drawn
 * there takes the field camera, and Noah's 2026-09-23 recording showed the
 * ticker rotated 180 degrees at the top of the screen. */
static NI void mode_ticker(void) {
    if(S(2716) && G(0xE6028C) && G(0xE5FC28) && G(0xE5FC68)) {
        u16 header[128],last[512],*s=(u16 *)m3_ff_wait_text; u32 seconds,args[5];
        float clock=*(float *)(G(0xE6028C)+16);
        seconds=clock>0 && clock<3600?(u32)(clock+.999f):0;
        /* b81 I15: the native scorebug reads away-home (left to right), so the supersim overlay does too:
         * the old home-away pair printed "0 - 6" beside a scorebug showing "DEN 6 ATL 0". */
        args[0]=G(G(0xE5FC68)); args[1]=G(G(0xE5FC28));
        args[2]=G(0xE602C4); args[3]=seconds/60; args[4]=seconds%60;
        ((void (FC *)(u16 *,u32,const u16 *,u32 *))0x49f00)
            (header,sizeof(header),m3_ff_format,args);
        /* Same last-play formatter as the native visual simulator. The
         * event counter is monotonic; its formatter owns ring indexing. */
        if(G(0xE53804) && G(0xE53804)<0x80000000U) {
            CALL2(0x150620,last,G(0xE53804)-1); s=last;
        }
        if(drawn_new(s,header)) return;
        text(header,1,320,290,0);
        ticker_play(s);                          /* the wait line is one line of it */
    }
}
u32 mode_result(void) {
    u32 result=G(0xA83A18);
    /* Only the engine's completed-game signal may consume a career fixture.
     * Initial/running state 3 must never turn an abandoned match into stats. */
    return inline_active() && result!=2?0:result;
}

static NI u32 on_stack(u32 manager,const u8 *descriptor) {
    u32 i,n=W((u8 *)manager,0x100);
    if(n>=32) return 0;
    for(i=0;i<=n;i++) if(W((u8 *)manager,8*i)==(u32)descriptor) return 1;
    return 0;
}
static NI u32 hub(u32 manager) { return owner(manager) && inline_active() && on_stack(manager,apartment); }
void FC mode_settings_open(u32 manager) {
    if(hub(manager)) CALL2(0x6e390,manager,(u32)m3_settings_menu);
}
void FC mode_settings_toggle(u32 manager) {
    u32 row; u8 *p;
    if(hub(manager) && W((u8 *)manager,8*W((u8 *)manager,0x100))==(u32)m3_settings_menu) {
        row=W((u8 *)manager,8*W((u8 *)manager,0x100)+4);
        if(row==0) CALL0(0x147e60); /* Retail Franchise Settings toggle. */
        if(row==1) { S(2696)=S(2696)==2?1:S(2696)==1?0:2; S(2708)=S(2716)=S(2732)=0; }
        if(row==2 && (p=(u8 *)primary())) { S(2700)=!S(2700); p[0x53]&=0xfe; player_star(p); }
        if(row==3) S(2712)=!S(2712);
        if(row==4) S(2736)=(S(2736)+1)%3;
        settings_labels();
        /* Native row construction caches each label pointer. Refresh that
         * cache while retaining the selected row; native scrolling resumes. */
        CALL1(0x14ff80,manager);
    }
}
void FC mode_prospect_toggle(u32 manager) {
    if(owner(manager) && !S(2676) && !inline_active()) {
        S(2744)=(S(2744)+1)%5; settings_labels();
        CALL1(0x14ff80,manager);
    }
}
u32 mode_prospect_rank(void) {
    u8 *p=(u8 *)primary(),*t=team(S(56)); u32 n=0,i,tier=S(2744);
    for(i=0;i<t[0x11c];i++) if(B((u8 *)W(t,4*i),53)==p[53]) n++;
    /* Never behind men who are not there: with one other punter on the club he was P3, and P2 a week later. */
    /* A digit for each level: 0 starts him, a WR or CB begins 2nd, 3rd or 4th (from 0), the others 1st or 2nd, level 4 last. */
    i=(p[53]==3 || p[53]==4?0x74320:0x72210)>>4*tier&15;
    if(i>=n && n) i=n-1;
    return i;
}
extern void start_player(void);
void FC mode_start(u32 manager) {
    u32 tier=S(2744);
    if(hub(manager)) { S(2744)=0; start_player(); S(2744)=tier; }
}
static NI void capture(u8 *p) {
    u32 i;
    zero(state,200); S(2696)=2;
    S(2708)=S(2716)=S(2732)=S(2736)=S(2740)=S(2700)=S(2704)=S(2712)=G(0xE5FFE4)=0;
    p[0x53]|=1; S(4)=0x31303030; S(8)=1280;  /* player_star(p) with the new career's star setting On (S(2700) 0) */
    S(24)=3; S(28)=((u32)p-W(ROOT,4))/84; S(56)=S(2684);
    /* Native RNG supplies a new per-career token. It is data, never identity
     * selected by name, a pre-generated player, or an executable recipe. */
    for(i=40;i<56;i+=4) S(i)=CALL1(0x48b50,0xE5FCA0);
    S(40)|=1;
    S(84)=W(p,0)-(u32)ROOT; S(88)=W(p,16)-(u32)ROOT; S(92)=W(p,20)-(u32)ROOT;
    S(100)=W(p,4); S(120)=W(p,24); state[149]=p[0x35];
    state[190]=255; S(0)=0x4251434d; S(2580)=2;
    S(2676)=S(2680)=0; resolve_team();
}
extern const u16 m3_sign_text[],m3_sign_cut_text[];
static NI u32 m3_sign_limit(u8 *t) {
    if(B((u8 *)0xc3ee0,0)==0xe9) {
        /* The complete Practice Squad installation is validated offline.
         * Its stable ps_limit entry also dispatches arena-grown reserves. */
        return CALL1(0x3ee10c,(u32)t);
    }
    if(t[0x11c]>65 || t[0x19b] || t[0x1f2] || t[0x1f3] ||
       (t[0x11c]<65 && W(t,4*t[0x11c]))) return 0;
    return 65; /* Retail C3EE6: cmp al,0x41. */
}
void FC mode_sign(u32 manager) {
    u32 continuing=inline_active() && S(24)==4;
    u8 *p=continuing?(u8 *)primary():(u8 *)S(2676),*t=team(S(2684)); u32 i,count=0,limit,old;
    u8 saved[84];
    if(!owner(manager) || S(2680)!=2 || !t || !p || !player_bounds(p) || p[0x35]>=17) return;
    limit=m3_sign_limit(t);
    if(!limit) { notice(manager,refusal_notice); return; }
    for(i=0;i<W(ROOT,0x38);i++) if(W((u8 *)W(ROOT,0x3c),4*i)==(u32)p) count++;
    if(count!=1 || !(p[8]&4)) { notice(manager,refusal_notice); return; }
    if(continuing) {
        if(!CALL2(0x14e540,manager,(u32)(t[0x11c]>=limit?m3_sign_cut_text:m3_sign_text))) return;
    } else if(!CALL1(0x148ab0,manager)) return;
    if(!continuing) {
        CALL0(0x148c60);
        G(0xE6011C)=0; /* Native Weekly Preparation off in player career. */
        CALL0(0x10ea10);
        CALL0(0x13ee10);
    }
    /* Initialization changes season capacity. Ask the installed append's
     * limit again, then make room with the same native cut policy on either
     * entry path. A failed cut or append never captures this free agent. */
    limit=m3_sign_limit(t);
    if(!limit) { notice(manager,refusal_notice); return; }
    while(t[0x11c]>=limit) {
        old=t[0x11c]; CALL2(0x2bf9a0,(u32)t,limit-1);
        limit=m3_sign_limit(t);
        if(!limit || t[0x11c]>=old) { notice(manager,refusal_notice); return; }
    }
    move_bytes(saved,p,84);
    ((void (FC *)(u32,u32,u32,u32))0x3228a0)((u32)p,1,1,0);
    ((void (FC *)(u32,u32,u32))0x2bd260)((u32)p,(u32)t,1);
    if(!CALL2(0xc3ee0,(u32)t,(u32)p)) {
        move_bytes(p,saved,84); notice(manager,refusal_notice); return;
    }
    CALL2(0x2425c0,(u32)ROOT+0x38,(u32)p);
    CALL1(0x243790,(u32)t); CALL1(0xc3f00,(u32)t);
    CALL1(0x13ec90,(u32)t);
    if(continuing) { S(2680)=0; player_star(p); resolve_team(); }
    else capture(p);
    start_player();
    CALL1(0x13f1b0,manager);
}
/* ECX week, EDX game: is it MyPlayer's club's, and known? (tools/nfl2k5_my_career.S; the native question 0xC6D10 asks it too) */
extern u32 FC career_fixture(u32 week,u32 game);
/* Return the first playable career fixture, never a selected Schedule card.
 * Retail rows have 17 eight-byte entries; 0/1 are the unplayed states.
 * Advance intervening league weeks natively, then continue the same action
 * into C79F0. The first own fixture is never included in that CPU advance. */
u32 mode_next_fixture(void) {
    u32 i;
    if(G(0xE576A4)-7<3)
        for(i=0;i<374;i++)
            if(*(const u8 *)(0xE57C40+8*i)<2 && career_fixture(i/17,i%17)) return i;
    return 374;
}
void FC mode_play(u32 manager) {
    u32 slot; u8 *me;
    extern const u16 advance_notice[];
    if(!hub(manager) || !(me=(u8 *)primary())) return;
    claim_port(manager);
    start_player();
    /* b780 mc1: "MyPlayer star: On" outlives star_career's preseason evaluation (0x24857A clears +0x53 bit 0 under an
     * 85 score): every game starts from the setting, as a load already does. */
    player_star(me);
    /* b780 mc1: no club (released, or his contract ran out: start_player's resolve_team leaves S(56) at -1 and the
     * career at 4) used to return here without a word, so every Career Home row did nothing and the career could
     * not go on. Open Choose team / Sign on top of Career Home, so B comes back here. A loaded free-agent career
     * opens Career Home too (mode_loaded), and this row then offers the same choice. */
    if(S(56)>=32) { S(2680)=2; CALL2(0x6e390,manager,(u32)team_menu); return; }
    slot=mode_next_fixture();
    if(slot<374 && slot/17<=G(0xE576B4)) {
        if(!((u32 (FC *)(u32,u32,u32))0xC79F0)(slot/17,slot%17,S(32))) {
            CALL2(0x6e390,manager,0x4F19E8);
            CALL2(0x6e390,manager,0x51B908);
        }
    } else {
        if(slot>=374) notice(manager,advance_notice);
        N1(G(0xE576B4)<G(0xE576B0)?0x247D40:0x2480B0)(manager);
        if(slot<374) mode_play(manager);
    }
}
void FC mode_sim_appearance(u32 manager) {
    u8 *p; u32 behind;
    if(!hub(manager) || !(p=(u8 *)primary())) return;
    behind=p[41]&0x1c;                           /* somebody stands before him at his position */
    S(2696)=2;
    settings_labels();
    mode_play(manager);
    /* Arm only after the native fixture route reached Team Select. This
     * includes MyPlayer's first appearance when his unit starts the game. */
    if(W((u8 *)manager,8*W((u8 *)manager,0x100))==0x51b908) {
        /* The weeks before his game begin with the game's own depth order, which can put the first man second: he is put
         * first again, as Play Next Game does (home_play_open), or a kicker or quarterback would wait for his snaps all
         * game. A second starter (WR, CB, line) keeps the place the order gives him: no room here for Career Home's rule. */
        if(!behind) mode_start(manager);
        S(2708)=1;
    }
}
/* mc2: Play next game row. A backup (non-zero in both native depth
 * chains of byte 41, as start_player writes them) is told before kickoff
 * and chooses: Yes starts MyPlayer (the Start MyPlayer row), No runs
 * Supersim to his snaps (the Sim to next appearance row), B stays home.
 * 14E440 returns the chosen button's value: 2 Yes, 3 No. */
extern const u16 m3_bench_text[];
void FC mode_play_row(u32 manager) {
    u8 *p; u32 answer;
    if(!hub(manager) || !(p=(u8 *)primary())) return;
    /* start_player (also run by mode_play) may re-rank him first. */
    if((p[41]&0x1c) && (p[41]&0xe0)) start_player();
    if(S(24)==3 && (p[41]&0x1c) && (p[41]&0xe0)) {
        answer=((u32 (FC *)(u32,const u16 *,u32,u32,u32,u32,u32,u32))0x14e440)
            (0xe3c040,m3_bench_text,0x504324,0,manager,1,-1,0);   /* the 1: B closes the window (0x14DBCE), the game answers -1 */
        if(answer==3) { mode_sim_appearance(manager); return; }
        if(answer!=2) return;
        mode_start(manager);
    }
    mode_play(manager);
}
void FC mode_practice(u32 manager) {
    if(hub(manager) && primary()) {
        claim_port(manager);
        start_player();
        CALL2(0x6e390,manager,(u32)practice_menu);
    }
}
void FC mode_practice_init(u32 manager) {
    u32 club=S(2588),other=(u32)team((S(56)+1)&31),swap; (void)manager;
    CALL0(0x148ad0);
    /* Free Practice starts with home offense. Keep the unique created
     * record on its position's side, instead of copying it to both teams. */
    if((0x18c70>>state[149])&1) { swap=club; club=other; other=swap; }
    if(club) { CALL1(0x77ae0,club); CALL1(0x77b20,other); G(0xE601D4)=1; CALL0(0xe33f0); }
}
void FC mode_card(u32 manager) {
    u32 p;
    if(owner(manager) && inline_active() && (p=primary())) {
        ((void (FC *)(u32,u32,u32))0x320e90)(manager,p,S(2588));
    }
}
void FC mode_save_menu(u32 manager) {
    if(owner(manager) && inline_active()) CALL2(0x6e390,manager,0x507ec8);
}
void FC mode_postgame(u32 manager) {
    /* Preserve the native postgame parent and its complete week processing.
     * It pops itself before committing; only then may Schedule return home. */
    S(2708)=S(2716)=S(2732)=S(2740)=0;
    CALL1(0xc74e0,manager);
    if(hub(manager) && W((u8 *)manager,8*W((u8 *)manager,0x100))==0x522828)
        CALL2(0x6e450,manager,(u32)apartment);
}
void FC mode_quit(u32 manager) {
    if(!owner(manager)) return;
    if(inline_active() || M(0)) {
        CALL1(0xc8190,manager);
        if(G(0xE576A0)==2) return; /* User cancelled the native exit dialog. */
    } else {
        rollback(); CALL2(0x6e450,manager,0x515660);
    }
    S(0)=S(2580)=S(2672)=S(2560)=S(2564)=S(2568)=M(0)=0;
    CALL1(0x69e60,0);   /* I27d: the menus follow the profile's club again */
}
/* I27d: the front end's menu team (0x69E70) answers the override word that 0x69E60 sets before it falls back to
 * the profile's favourite team, so the career menus drew the profile's club (Giants). Keep it on the career club. */
static NI void menu_team(void) {
    if(S(2588)) { CALL1(0x13ec90,S(2588)); CALL1(0x69e60,S(2588)); }
}
u32 FC mode_route(u32 manager,u32 target) {
    if(!owner(manager) || !inline_active()) return target;
    menu_team();
    if(target==0x522190) {
        if(on_stack(manager,entry_menu)) {
            CALL2(0x6e450,manager,(u32)entry_menu);
            CALL2(0x6e2e0,manager,(u32)apartment); return 0;
        }
        return (u32)apartment;
    }
    if(target==0x4e7ec0 && on_stack(manager,apartment)) CALL2(0x6e450,manager,(u32)apartment);
    return target;
}
u32 FC mode_return(u32 manager,u32 target) {
    if(hub(manager) && G(0xE5FF80)<=2 &&
       on_stack(manager,practice_menu) &&
       W((u8 *)manager,8*W((u8 *)manager,0x100))==0x5275f8) return (u32)apartment;
    return target;
}
u32 FC mode_loaded(u32 manager,u32 target) {
    if(inline_active()) {
        S(2672)=manager;
        M(0)=0;
        G(0xE60120)|=1; /* b82: careers saved while it stayed off get their next preseason; no row of a career sets it */
        menu_team();
        if(G(0xE576A4)==4 && S(24)==2) return (u32)m3_prep_menu;
        /* b780 mc1: only a rookie in his own draft resumes the draft screen, picked or not: draft prospects carry
         * years pro 1 (+0x25 bits 0-4) and every year rollover adds one, so a veteran has 2 or more. A veteran
         * saved on a later draft day was sent to the MyCareer draft screen and told "You were drafted by" again. */
        if(G(0xE576A4)==5) {
            u8 *me=(u8 *)primary();     /* 0 for a lost career (inline_decode): never read through it */
            if(me && (me[0x25]&0x1f)<2) return (u32)m3_draft_menu;
        }
        /* b780 mc1: a free-agent career (state 4) loads into Career Home, not into Choose team: the load replaced
         * its screen with the choice, and B there left MyCareer half open (the owner word held, so the MyCareer row
         * did nothing). Play next game opens the choice over Career Home. */
        return (u32)apartment;
    }
    return target;
}
void mode_load_error(void) {
    extern const u16 load_notice[];
    if(S(2672)) notice(S(2672),load_notice);
}

/* M3 draft entry. Native year/stage/round state is already serialized by
 * Franchise. The existing pointer-free career footer owns the prospect.
 * A zero-depth owned menu context is used only for native league processing;
 * the visible progress menu stays on the real manager's stack. No fabricated
 * standings, class generator, contract or pick is substituted. */
#define LEAGUE_MENU ((u32)(m3+3600))
/* The native league sims present their own frames (177990) and draw the
 * stack of the context they are given. LEAGUE_MENU was empty, so the prior
 * season was about 100 s of black with only the native sim ticker (Noah,
 * 2026-09-23). This draw-only entry has no rows and no hook table; the
 * native dispatcher calls +8 with ECX context and EDX event.
 * mc4 (Noah, 2026-10-18: "it goes black and then it pops up with the screen
 * behind it each week"): every week is one update frame of the real progress
 * menu, and the manager drew that menu natively between the league's own
 * (black) frames. While M(0)==1 the progress menu's handler (mode_handler in
 * runtime.S) now answers draw event 7 with this same function and draws no
 * native menu (event 8, the native caption, draws nothing). The progress note
 * the real menu used to carry at y=404 is gone with it: the native menu only
 * shows again after a failed prior season, where that line was misleading. */
extern const u16 m3_progress_text[];
void FC m3_sim_draw(u32 context,u32 event) {
    (void)context;
    if(event==7 && M(0)==1) {
        text(m3_progress_text,1,320,196,1);
        text(m3_progress_note,0,320,232,0);
    }
}
static const void *const m3_sim_screen[3]={0,0,(const void *)m3_sim_draw};
void FC m3_boot_tick(u32 manager) {
    u32 stage=G(0xE576A4),week=G(0xE576B4),year=G(0xE576B8);
    if(!owner(manager) || M(0)!=1) return;
    M(3600)=(u32)m3_sim_screen;
    if(stage==4 && year==1) {
        /* b82 (12/28, a drafted career never got to play its preseason): mode_draft turns the league's Preseason Games
         * off for this hidden season only. Off, the step into his first preseason (0x248670) plays it in one go. */
        G(0xE60120)|=1;
        M(0)=2;
        CALL2(0x6e450,manager,(u32)entry_menu);
        mode_create(manager);
        return;
    }
    if(++M(4)>40 || year>1 || stage<1 || stage>9) goto failed;
    if(stage>=7 && week<G(0xE576B0)) CALL1(0x247d40,LEAGUE_MENU);
    else {
        /* A person's club only for the season's turn: left on, the 49ers re-signed nobody in the off-season. */
        CALL2(0xc4d30,(u32)team(0),stage==9);
        CALL1(0x2480b0,LEAGUE_MENU);
    }
    if(stage==G(0xE576A4) && week==G(0xE576B4) && year==G(0xE576B8)) goto failed;
    return;
failed:
    M(0)=3; notice(manager,draft_notice);
}

static const u8 m3_quotas[17]={3,1,1,6,5,2,2,3,2,3,4,3,2,4,4,4,4};
/* Include CAP as a 381st prospect, then exchange it with a same-position
 * selected record if needed. Both records and their original name/history
 * pointers survive. No generated prospect is removed or rerated, and no
 * shared name string is overwritten. Selection exactly matches the Senior
 * Bowl data tier's index rotation with seed 1. */
u32 FC m3_place(u32 manager) {
    u8 *p=(u8 *)S(2676),*q,*chosen=0,tmp[84];
    u32 counts[17]={0},i,j,pos,total=0,n,offset,k,one_pool;
    if(!owner(manager) || M(0)!=2 || S(2680)!=2 || !p || !player_bounds(p) ||
       G(0xE576A4)!=4 || G(0xE576B8)!=1 || G(0xE576B4)!=0 ||
       G(0xE576B0)!=1 || p[0x35]>=17 || (p[8]&0x34)!=4) return 0;
    n=W(ROOT,0); pos=p[0x35];
    /* The native CAP must have exactly one FA reference before conversion. */
    k=0;
    for(i=0;i<W(ROOT,0x38);i++) if(W((u8 *)W(ROOT,0x3c),4*i)==(u32)p) k++;
    if(k!=1) return 0;
    counts[pos]=1;
    for(i=0,q=(u8 *)W(ROOT,4);i<n;i++,q+=84) if((q[8]&0x34)==0x14) {
        if(q[0x35]>=17) return 0;
        counts[q[0x35]]++; total++;
    }
    if(total<106 || total>=512) return 0;
    one_pool=counts[10]==0;
    for(i=0;i<17;i++) {
        k=m3_quotas[i];
        if(one_pool && i==10) k=0;
        if(one_pool && i==11) k+=m3_quotas[10];
        if(counts[i]<2*k) return 0;
    }
    offset=(1U^(pos*0x9e3779b9U))%counts[pos];
    for(i=0,j=0,q=(u8 *)W(ROOT,4);i<n;i++,q+=84)
        if(q[0x35]==pos && (q==p || (q[8]&0x34)==0x14) && j++==offset) { chosen=q; break; }
    if(!chosen) return 0;
    /* Scan membership before the two-record exchange, including all-star
     * aliases, reserve tails and the entire free-agent prefix. */
    for(i=0;i<W(ROOT,0x18);i++) {
        q=(u8 *)(W(ROOT,0x1c)+500*i);
        for(j=0;j<65;j++) if(W(q,j*4)==(u32)p || W(q,j*4)==(u32)chosen) return 0;
    }
    if(chosen!=p) for(i=0;i<W(ROOT,0x38);i++)
        if(W((u8 *)W(ROOT,0x3c),4*i)==(u32)chosen) return 0;
    CALL2(0x2425c0,(u32)ROOT+0x38,(u32)p);
    p[8]|=0x10;
    if(chosen!=p) {
        move_bytes(tmp,p,84); move_bytes(p,chosen,84); move_bytes(chosen,tmp,84);
    }
    capture(chosen); M(0)=0;
    return (u32)chosen;
}
u32 FC m3_creation_route(u32 manager) {
    S(2680)=2;
    if(M(0)==2) {
        if(m3_place(manager)) return (u32)m3_prep_menu;
        rollback(); notice(manager,draft_notice);
        return (u32)entry_menu;
    }
    return (u32)team_menu;
}
void FC m3_begin_draft(u32 manager) {
    if(!owner(manager) || !inline_active() || S(24)!=2 || !primary() || G(0xE576A4)!=4) return;
    CALL1(0x2480b0,LEAGUE_MENU);
    if(G(0xE576A4)==5) CALL2(0x6e2e0,manager,(u32)m3_draft_menu);
    else notice(manager,draft_notice);
}
/* nl1 (Noah, 2026-10-17: "a little pop-up, like 'You were drafted by the
 * Cowboys'"), b81 (a recorded draft, 2:17:15: the draft ran on past his pick): one native notice AT his pick, with
 * the club's full name (city +0x138 and nickname +0x104 of its team record), the round and the pick on the screen.
 * The notice keeps the text pointer for its modal loop, so the text lives in this frame, not in the buffers that
 * the draws rewrite. */
extern const u16 m3_drafted_format[];
static NI void FC drafted(u32 manager,u8 *t,u32 round,u32 pick) {
    u16 text[96]; u32 args[4];
    args[2]=round; args[3]=pick;
    if(!(args[0]=W(t,0x138)) || !(args[1]=W(t,0x104))) return;
    ((void (FC *)(u8 *,u32,const u16 *,u32 *))0x49f00)((u8 *)text,96,m3_drafted_format,args);
    notice(manager,text);
}
/* b780 b8 (HAIL ST. CLAIR 10/28: "drafted by teams like the giants and bears who have respectable QBs"): the draft
 * AI weighs a club's need only by head count and, in round 1, not at all (0x31DEA0 uses one fixed table per position
 * there), so a quarterback went to whichever club's turn came first. A club now takes MyPlayer only if he would win
 * a starting job there: fewer than m3_starters[position] of its players at his position have a native overall
 * (0x246D90, the number on the Player Card) of at least his own plus M3_PROSPECT_GROWTH plus M3_LEAD_PER_ROUND for every
 * round already gone. A prospect is judged as the player he will be in about three seasons (the game develops a
 * first-round pick about 12 points in four), and a club's patience grows as the draft goes on, so the clubs with the
 * weakest starters get first call and no prospect is shut out: on the released v0.8 league a 74 quarterback is open to the
 * 5 weakest-starter clubs in round 1, 10 by round 3 and all 32 by round 7. While a club has no need the draft AI's own
 * "already taken" flag (0x20) is held on his record for that one pick, so no native routine and no other prospect
 * changes. M(76) counts the vetoes (read by the emulator proof). Retail formation starters:
 * QB K P WR CB FS SS RB FB TE OLB ILB C G T DT DE. */
#define M3_PROSPECT_GROWTH 9
#define M3_LEAD_PER_ROUND 3
static const u8 m3_starters[17]={1,1,1,3,2,1,1,1,1,1,2,2,1,2,2,2,2};
static NI u32 FC club_needs(const u8 *t,const u8 *me) {
    u32 pos=me[0x35],mine,ahead=0,i,n=t[0x11c];
    const u8 *q;
    if(pos>=17 || !(mine=CALL2(0x246d90,(u32)me,0))) return 1;
    mine+=M3_PROSPECT_GROWTH+M3_LEAD_PER_ROUND*G(0xE3C0A8);
    if(n>65) n=65;
    for(i=0;i<n;i++) {
        q=(const u8 *)W(t,4*i);
        if(q && q!=me && q[0x35]==pos && CALL2(0x246d90,(u32)q,0)>=mine) ahead++;
    }
    return ahead<m3_starters[pos];
}
void FC m3_draft_tick(u32 manager) {
    u32 option;
    /* M(80): his notice is a modal loop that can run this screen's own frame again; no pick is made meanwhile. */
    if(M(80) || !owner(manager) || !inline_active() || !primary() || G(0xE576A4)!=5) return;
    option=G(0xE60134); G(0xE60134)=1;
    if(!CALL0(0x325d00)) {
        u8 *me=(u8 *)primary(),*t=(u8 *)CALL0(0x3254d0);
        u32 veto=0,round=G(0xE3C0A8)+1,pick=G(0xE3C0A4)+1,number=W(me,0x20),waiting=(me[8]&0x34)==0x14;
        if(waiting && !club_needs(t,me)) {
            me[8]|=0x20; veto=1; M(76)++;
        }
        CALL1(0x325b90,LEAGUE_MENU);
        if(veto) me[8]&=0xdf;
        CALL0(0x325a50);
        if(waiting && !(me[8]&0x10)) {
            G(0xE60134)=option;
            /* b81 ("Number 39. I thought I was double zero."): the draft numbers every rookie anew. He chose his:
             * ask the same routine again as a signing (keep), which leaves a free number alone. */
            W(me,0x20)^=(W(me,0x20)^number)&0x3f8;
            ((void (FC *)(u8 *,u8 *,u32))0x2bd260)(me,t,1);
            M(80)=1; drafted(manager,t,round,pick); M(80)=0;
            return; /* the draft and the league go on with the next frame */
        }
    }
    if(CALL0(0x325d00)) {
        CALL1(0x2480b0,LEAGUE_MENU); /* full native cleanup, logs and stage 6 */
        if(G(0xE576A4)==6) CALL1(0x2480b0,LEAGUE_MENU);
        resolve_team();
        if(S(24)==3) {
            CALL1(0x13ec90,S(2588)); start_player();
            CALL2(0x6e2e0,manager,(u32)apartment);
        } else if(S(24)==4) {
            S(2680)=2; S(2684)=0;
            CALL2(0x6e2e0,manager,(u32)team_menu);
            notice(manager,m3_unsigned_text);
        }
    }
    G(0xE60134)=option;
}

/* M3 purchases. A quote captures the identity, value, balance and manager;
 * cancel, stale confirmation and replay consume it before any write. */
extern const u8 m3_fields[25];
extern const u32 m3_capmask[25];
extern const u16 *const m3_rating_names[25];
extern const u16 m3_upgrade_format[],m3_confirm_text[],m3_unavailable_text[];
/* b81 I27c budget: cap = 99 at a specialist position, 75 for a specialist
 * field elsewhere, 90 for an ordinary attribute. Bit 31 marks a specialist. */
static u32 m3_cap(u32 i) {
    u32 m=m3_capmask[i];
    return m&0x80000000?((m>>state[149])&1?99:75):90;
}
static u32 m3_cost(u32 value) {
    return value<70?10:value<80?15:value<90?25:value<95?40:value<99?60:0;
}
static u32 m3_field_index(u32 field) {
    u32 i; for(i=0;i<25;i++) if(m3_fields[i]==field) return i;
    return 25;
}
u32 FC m3_upgrade_quote(u32 manager,u32 field) {
    u8 *p; u32 value,cost,i=m3_field_index(field);
    M(32)=0;
    if(!hub(manager) || S(24)!=3 || i>=25 || !(p=(u8 *)primary())) return 0;
    value=p[field]; cost=m3_cost(value);
    if(value>=m3_cap(i) || !cost || S(64)<cost) return 0;
    M(36)=field; M(40)=value; M(44)=S(64); M(48)=S(28);
    move_bytes(m3+52,state+40,16); M(68)=manager; M(32)=(u32)p;
    return cost;
}
u32 FC m3_upgrade_commit(u32 manager,u32 answer) {
    u8 *p=(u8 *)M(32); u32 field=M(36),value=M(40),cost=m3_cost(value),i=m3_field_index(field);
    M(32)=0;
    if(answer!=1 || manager!=M(68) || !hub(manager) || S(24)!=3 || !p ||
       primary()!=(u32)p || S(28)!=M(48) || i>=25 || value>=m3_cap(i) ||
       p[field]!=value || !cost || S(64)!=M(44) || S(64)<cost) return 0;
    for(i=0;i<16;i++) if(state[40+i]!=m3[52+i]) return 0;
    p[field]=(u8)(value+1); S(64)-=cost;
    return 1;
}
void FC m3_upgrade_open(u32 manager) {
    if(hub(manager) && primary()) { M(72)=0; M(32)=0; CALL2(0x6e390,manager,(u32)m3_upgrade_menu); }
}
void FC m3_upgrade_previous(u32 manager) { if(hub(manager)) { M(72)=(M(72)+24)%25; M(32)=0; } }
void FC m3_upgrade_next(u32 manager) { if(hub(manager)) { M(72)=(M(72)+1)%25; M(32)=0; } }
void FC m3_back(u32 manager) { if(hub(manager)) { M(32)=0; CALL1(0x6e400,manager); } }
void FC m3_upgrade_buy(u32 manager) {
    u32 answer;
    if(M(72)>=25 || !m3_upgrade_quote(manager,m3_fields[M(72)])) { notice(manager,m3_unavailable_text); return; }
    answer=CALL2(0x14e540,manager,(u32)m3_confirm_text);
    m3_upgrade_commit(manager,answer);
}
static NI u16 *hud_number(u16 *out,int value);
void FC m3_draw_upgrade(u32 manager) {
    u8 *p; u32 i,sel=M(72),args[5],v; u16 *row=(u16 *)(m3+3400),*o; const u16 *n;
    if(!hub(manager)||sel>=25||!(p=(u8 *)primary())) return;
    /* b81 I27c: the whole 25-attribute table
     * stays on screen beside the four menu rows, the current point highlighted;
     * the bottom line keeps cap, cost and balance for the selected row. */
    for(i=0;i<25;i++) {
        o=row; n=m3_rating_names[i];
        while(*n) *o++=*n++;
        *o++=' ';
        *hud_number(o,p[m3_fields[i]])=0;
        text(row,i==sel,520.0f,92.0f+11.0f*(float)i,0);
    }
    v=p[m3_fields[sel]];
    args[0]=(u32)m3_rating_names[sel]; args[1]=v; args[2]=m3_cap(sel);
    args[3]=v<args[2]?m3_cost(v):0; args[4]=S(64);
    ((void (FC *)(u16 *,u32,const u16 *,u32 *))0x49f00)(row,100,m3_upgrade_format,args);
    text(row,0,320,380,0);
}

/* One invocation at 74790's presentation tail (74879); no inner-tick hook.
 * player+2C is SEASON history. Live bank 0 uses [match+30], via C96B0 and
 * CB240's retail per-player getter. Do not display stale season counters.
 * Settings: state+2712 / save byte82 bit4 = Off; zero = On. Bit 3 is the
 * Supersim Fast forward choice and +2708 its transient settled-frame wait.
 * Buffer and native text context are stack-local; no mutable text is stored
 * in RX. */
static NI u16 *hud_ascii(u16 *out,const char *s) {
    while(*s) *out++=(u8)*s++;
    return out;
}
static NI u16 *hud_number(u16 *out,int value) {
    char digits[12]; u32 n=0,v;
    if(value<0) { *out++='-'; v=0U-(u32)value; } else v=value;
    do { digits[n++]='0'+v%10; v/=10; } while(v);
    while(n) *out++=digits[--n];
    return out;
}
static NI int hud_stat(u8 *p,u32 selector) {
    return (int)((float (FC *)(u8 *,u32,u32))0xCB240)(p,selector,0);
}
void mode_hud(void) {
    u8 *p,*id; u32 phase=G(0xB616C0),pos,i; u16 line[128],*out=line,*name;
    const char *format;
    mode_ticker();
    if(S(2712) || phase<8 || phase>19 || G(0xA83A18)!=3 || G(0xA83A14) ||
       CALL0(0x83940) || !G(0xE60268) || !inline_active() || S(24)!=3 || !(id=(u8 *)primary())) return;
    p=(u8 *)S(2564);
    /* The binder supplies a roster copy, NOT the entity or primary pool.
     * Bound both retail match pools and recheck immutable identity before
     * touching live stat pointers. Substitutions need not put MyPlayer on field. */
    i=(u32)p>=0xB321A0?(u32)p-0xB321A0:(u32)p-0xB30C4C;
    if(i>=65*84 || i%84 || W(p,4)!=W(id,4) || W(p,16)!=W(id,16) ||
       W(p,20)!=W(id,20) || ((W(p,24)^W(id,24))&0x0ffff000) || p[53]!=id[53] ||
       !W(p,48) || !G(W(p,48)) || G(0xB72A60)!=0xC96B0 || !G(0xA90ED8)) return;
    pos=p[53];
    /* Full names are bounded by their native 31-character pool contract. A
     * compact initial + last name keeps a QB's five counters in the corner. */
    name=(u16 *)W(id,16); if(*name) { *out++=*name; *out++='.'; *out++=' '; }
    name=(u16 *)W(id,20); for(i=0;i<12 && name[i];i++) *out++=name[i];
    *out++=' '; name=(u16 *)G(0x4F26D0+4*pos);
    for(i=0;i<4 && name[i];i++) *out++=name[i];
    *out++=':'; *out++=' ';
    /* Control bytes 1..6 introduce one native selector number. Signed yard
     * fields retain negative values. Sacks use selector47's half-sack units. */
    if(pos==0) format="CMP/ATT \1/\2  \3 YDS  \4 TD  \5 INT";
    else if(pos==7 || pos==8) format="\1 CAR  \2 YDS  \3 TD";
    else if(pos==3 || pos==9) format="\1 REC  \2 YDS  \3 TD";
    else if(pos==1) format="FG \1/\2  XP \3/\4";
    else if(pos==2) format="\1 PUNTS  \2 AVG";
    else if(pos>=12 && pos<=14) format=""; /* No invented OL counting stat. */
    else format="\1 TKL  \2 SACK  \3 INT";
    while(*format) {
        u32 code=(u8)*format++,selector=0; int value;
        if(code>6) { *out++=code; continue; }
        if(pos==0) selector=((const u8[]){4,35,76,64,22})[code-1];
        else if(pos==7 || pos==8) selector=((const u8[]){3,80,63})[code-1];
        else if(pos==3 || pos==9) selector=((const u8[]){46,79,62})[code-1];
        else if(pos==1) {
            if(code<3) {
                value=0; for(i=0;i<4;i++) value+=hud_stat(p,(code==1?173:169)+i);
                out=hud_number(out,value); continue;
            }
            selector=code==3?88:89;
        } else if(pos==2) selector=code==1?43:78;
        else selector=((const u8[]){50,47,23})[code-1];
        value=hud_stat(p,selector);
        if(pos==2 && code==2) {
            int count=hud_stat(p,43); value=count?value*10/count:0;
            out=hud_number(out,value/10); *out++='.'; *out++='0'+value%10;
        } else if(pos!=0 && pos!=7 && pos!=8 && pos!=3 && pos!=9 && pos!=1 && pos!=2 && code==2) {
            out=hud_number(out,value/2); if(value&1) out=hud_ascii(out,".5");
        } else out=hud_number(out,value);
    }
    *out=0;
    if(drawn_new(line,0)) return;
    /* 6BC30 builds the same retail text context used by native HUD text:
     * A90ED8 font4 (12-pixel glyphs), alignment words 3/2, white, z=20.
     * Native width measurement right-aligns the bounded line at x=620.
     * b81 I27a: y=38 sat on the top-right ESPN watermark (x 550..622, y 15..35); y=48 clears it. */
    i=((u32 (FC *)(u32,const u16 *))0x49410)(G(0xA90ED8),line);
    ((void (FC *)(const u16 *,u32,float,float,float,float,u32,u32,u32,u32))0x6bc30)
        (line,0,620-(float)i/2,48,20,240,0,0,G(0xA90ED8),0xffffffff);
}
