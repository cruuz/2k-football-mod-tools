/* The player creator (12/22): position, archetype, level, look, done.
 * Two screens on top of the game's own MyPlayer editor, which stays open below them with its preview player loaded:
 * home_build (position, archetype, level) and home_look (his looks beside the live preview). They edit the same new
 * record the native editor edits ([0xCB8B14]), so CUSTOMIZE simply uncovers that editor, B from the first screen is the
 * native way out (the MyCareer menu under it, which puts the record back) and START ends in the native completion.
 * All tables are built by nfl2k5_my_career_home; ratings come from tools/mycareer_home/archetypes.py. */
typedef signed char s8;
extern u8 entry_menu[];
#define P ((u8 *)G(0xCB8B14))
#define CALLA(a,x) ({ u32 ax_=(u32)(x); __asm__ volatile("call %c1" : "+a"(ax_) : "i"(a) : "ecx", "edx", "memory", "cc", "st", "st(1)", "st(2)", "st(3)", "st(4)", "st(5)", "st(6)", "st(7)"); ax_; })
#define CALLSI(a,x) __asm__ volatile("call %c0" : : "i"(a), "S"(x) : "eax", "ecx", "edx", "memory", "cc", "st", "st(1)", "st(2)", "st(3)", "st(4)", "st(5)", "st(6)", "st(7)")
#define YELLOW 0xffd8d800
#define WHITE 0xffe0e0e0
#define GREY 0xff889090
#define GREEN 0xff58d058
#define RED 0xffe87060
#define STRIP 0xf00a1430
#define CELL 0xf0001818
#define FOCUS 0xf0586060
#define X0 40
#define X1 606
#define TOP 117
#define LINE 29
#define SHOWN 8

struct build_pos { u8 code,first,count,jersey; u32 counted; u8 key[8],low[27],high[27],pad[2]; };
struct build_type { s8 shape[27]; u8 weight,height,pad; u16 text; };
extern const struct build_pos home_build_pos[];       /* ends with code 255 */
extern const struct build_type home_build_type[];
extern const char home_build_text[];                  /* name, comp, comp */
extern const u8 home_build_fields[27];                /* record offsets: the 26 native rating rows, power run style */
extern const u16 home_faces[];                        /* one look word per face (nfl2k5_rookie_faces.look_table) */
extern const u32 home_face_span[2];                   /* first portrait number, count (0 = this build has no face bank) */
/* What this disc draws beyond the released looks: {hook address, its retail byte} of the new hair, headbands and do-rags
 * (record +9), and of the one-arm sleeves (record +14). Address 0: no such module in this build. */
extern const u32 home_gear[2];
extern u8 home_build[], home_look[];
struct creator { u32 step,at[3],tab,row,bare,face,filter[4],faces; float yaw; u32 head,key,wait,slot,job[2][11],edit; };
extern struct creator home_creator;
extern u8 home_face_worn[];
#define C (&home_creator)

static const char level_text[]=
 "LATE ROUND\0" "A backup who has to earn every snap.\0"
 "MID-ROUND PICK\0" "Good enough to fight for a job in his first camp.\0"
 "FIRST ROUNDER\0" "He can start in his first season.\0"
 "GENERATIONAL\0" "A star from the first day, with clear weaknesses.\0"
 "CUSTOMIZE\0" "Set every rating yourself, starting from this player.\0";
static const u8 level_goal[4]={61,67,74,80}, level_tier[4]={4,3,1,1};

/* the n-th string of a zero separated list */
static NI const char *nth(const char *s,u32 n) { while(n--) { while(*s) s++; s++; } return s; }
static NI void small(const char *s,int x,int y,u32 font,u32 tint) { u16 b[96]; ascii(b,s); text_left(b,x,y,font,tint); }
static NI void middle(const char *s,int y) { u16 b[96]; ascii(b,s); text(b,(X0+X1)/2,(float)y,3,WHITE); }
/* A native label in capitals, as every word on these screens. */
static NI u16 *capitals(u16 *o,const u16 *s) {
    u32 n=0; while(s && *s && n++<40) { u16 c=*s++; *o++=c>='a' && c<='z'?(u16)(c-32):c; } *o=0; return o;
}
static NI u32 roll(u32 n) { return ((u32 (*)(void))0x48bc0)()%n; }
static NI u32 rate(void) { return CALL2(0x246d90,P,0); }

/* ---- archetypes ----------------------------------------------------------- */
/* An opaque panel under everything a screen draws: the menu below it must not shine through. */
static NI void panel(int x1,int y1) { box(X0-4,82,x1+4,y1,0xff0a1224); }
static NI const struct build_pos *build_pos(void) { return &home_build_pos[C->at[0]]; }
static NI const struct build_type *build_type(void) { return &home_build_type[build_pos()->first+C->at[1]]; }
/* The archetype at this level: the position's line through its real players plus the type's shape, then the counted
 * ratings together, and last one by one, until the game's own overall says exactly the level's number. */
static NI void build_apply(void) {
    const struct build_pos *q=build_pos(); const struct build_type *t; u8 *p=P; u32 i,k; int goal,add,step=1;
    if(p[0x35]!=q->code) {
        p[0x35]=q->code; p[0x4b]=q->code==1?99:q->code==2?1:49;  /* the kicking style every real kicker, punter, other man has */
        W(p,0x20)=(W(p,0x20)&~0x3f8U)|((u32)q->jersey<<3);
    }
    if(C->at[1]>=q->count) return;
    t=build_type(); goal=level_goal[C->at[2]&3];
    p[0x2a]=t->weight; p[0x2b]=t->height;
    for(add=0,i=0;i<80;i++) {
        for(k=0;k<27;k++) {
            int v=(q->low[k]*(80-goal)+q->high[k]*(goal-61)+9)/19-20+t->shape[k]+(q->counted>>k&1?add:0);
            p[home_build_fields[k]]=(u8)(v<5?5:v>97?97:v);
        }
        k=rate();
        if((int)k==goal || (i && ((int)k<goal)!=(step>0))) break;
        step=(int)k<goal?1:-1; add+=step;
    }
    for(i=0;i<540;i++) {
        u8 *v=p+home_build_fields[i%27],old=*v; int now=(int)rate();
        if(now==goal) break;
        if(!(q->counted>>(i%27)&1) || old<6 || old>96) continue;
        *v=(u8)(old+(now<goal?1:-1)); k=rate();
        if(now<goal?(int)k>goal:(int)k<goal) *v=old;
    }
    G(0xCB8820)=1;
}

/* ---- looks ----------------------------------------------------------------- */
#define NEW_HAIR 0x80                                  /* needs pieces(), home_gear */
#define NEW_ARMS 0x40
struct look_row { u8 kind,off,shift,mask; const char *label,*list; u32 site; u8 was; };
enum { END, NATIVE, FIELD, HAIR, BAND, RAG, SHELL };
#define N(k) {NATIVE,0,0,0,0,(const char *)(0x5624a0+0xb0*(k)),0,0}
static const char on_off[]="NO\0YES\0", arm_list[]="AS SLEEVES\0FULL SLEEVE\0FOREARM\0UPPER ARM\0",
 cloth_list[]="WHITE OR TEAM\0WHITE\0BLACK\0TEAM\0WHITE OR BLACK\0",
 band_list[]="NONE\0BLACK\0WHITE\0", shell_list[]="STANDARD\0REVOLUTION\0SPEEDFLEX\0",
 hair_list[]="SHORT OR NONE\0DREADS\0LONG LOCS\0SHORT TWISTS\0BRAIDS\0AFRO PUFF\0BUN\0LONG LOCS, LIGHT ENDS\0"
  "LONG, BLACK\0LONG, BROWN\0LONG, BLOND\0MULLET, BROWN\0MULLET, BLOND\0"
  "MEDIUM LOCS\0SHOULDER LOCS\0SHOULDER LOCS, LIGHT ENDS\0STANDING TWISTS\0WIDE AFRO\0SHORT AFRO\0HIGH CURLS, BLACK\0"
  "HIGH CURLS, BROWN\0SWEPT BACK, BROWN\0SWEPT BACK, BLOND\0LOOSE CURLS, BROWN\0LOOSE CURLS, DARK\0RINGLETS, BLACK\0LONG WAVY, BLOND\0LONG WAVY, BROWN\0LONG STRAIGHT, RED\0";
/* List order -> hair number of +13 (1 stands for the retail Dreads bit) and, times 256, the number of +9: PIECE_STYLES
 * and record_values of nfl2k5_hair_styles. +13 then holds the older style that a disc without the pieces draws. */
static const u16 hair_value[]={0,1,2,3,7,6,8,11,12,5,4,9,10,
 0x103,0xc02,0xd0b,0x303,0x206,0x906,0xa03,0x703,0xb09,0x60a,0xe09,0xf09,0x1003,14,0x80e,15};
#define HAIR_RETAIL 2
#define HAIR_MODELS 13
/* Places of the list X RANDOM passes over: older models that hang from under a helmet and look wrong on the bare head
 * (AFRO PUFF, LONG LOCS LIGHT ENDS, LONG BROWN and BLOND, MULLET BROWN and BLOND). LEFT and RIGHT keep them. */
#define HAIR_BY_HAND 0x1ea0
#define DORAG 4                                        /* the do-rag's number in +9; +13 then says 13, no hair model */
/* The headbands every club has (the ones with a logo exist for some clubs only, and his club is not known yet). */
static const u8 band_value[]={0,5,6};
static const struct look_row look_rows[]={
 /* NAME */ N(3),N(4),N(6),N(8),N(9),N(7),{END},
 /* FACE without a face bank */ N(12),N(17),{END},
 /* HAIR */ {HAIR,0,0,0,"HAIR",hair_list,0,0},{BAND|NEW_HAIR,9,5,7,"HEADBAND, HELMET OFF",band_list,0,0},
            {RAG|NEW_HAIR,9,0,31,"DO-RAG, HELMET OFF",on_off,0,0},{END},
 /* HELMET */ {SHELL,0,0,0,"HELMET",shell_list,0,0},{FIELD,0x53,5,1,"GUARDIAN CAP",on_off,0x8f02e,0x8b},N(15),N(16),N(18),N(19),{END},
 /* ARMS */ N(26),{FIELD|NEW_ARMS,14,0,3,"LEFT ARM",arm_list,0,0},{FIELD|NEW_ARMS,14,2,3,"RIGHT ARM",arm_list,0,0},
            {FIELD|NEW_ARMS,14,4,7,"SLEEVE COLOR",cloth_list,0,0},N(24),N(25),{END},
 /* HANDS */ N(20),N(21),N(22),N(23),{END},
 /* LEGS */ N(27),N(28),{END},
 /* BODY */ N(13),N(11),N(10),N(29),N(30),{END},
};
static const char tab_text[]="NAME\0FACE\0HAIR\0HELMET\0ARMS\0HANDS\0LEGS\0BODY\0";
#define TABS 8
#define FACE_TAB 1
static const u8 tab_camera[TABS]={0,3,3,3,1,1,5,0};
#define TILES 5

/* The last hair number this disc draws with its own models (nfl2k5_hair_styles): 0 without the hair pieces. The dreads block
 * jumps to the hair styles' cave, whose first instruction jumps on to the pieces' code; "cmp eax, last" is its sixth. */
static NI u32 pieces(void) {
    const u8 *a=(const u8 *)0x8f5b9;
    if(*a!=0xe9) return 0;
    a+=5+(int)W(a,1);
    if(*a!=0xe9) return 0;
    a+=5+(int)W(a,1);
    return a[12]==0x83 && a[13]==0xf8?a[14]:0;
}
static NI u32 usable(const struct look_row *r) {
    return !((r->kind&NEW_HAIR) && !pieces()) && !((r->kind&NEW_ARMS) && *(const u8 *)home_gear[0]==home_gear[1])
        && !(r->site && *(const u8 *)r->site==r->was);
}
/* the n-th usable row of the open tab */
static NI const struct look_row *look_row(u32 n) {
    const struct look_row *r=look_rows; u32 t=C->tab;
    while(t) if(!(r++)->kind) t--;
    for(;r->kind;r++) if(usable(r) && !n--) return r;
    return 0;
}
static NI u32 options(const char *s) { u32 n=0; while(*s) { s=nth(s,1); n++; } return n; }
static NI u32 hair_drawn(u32 i) {
    u32 v=hair_value[i],n=v>>8?(v>>8)+15:v;
    return i<HAIR_RETAIL || (*(const u8 *)0x8f5b9==0xe9 && (i<HAIR_MODELS || n<=pieces()));
}
static NI void hair_take(u32 v) {
    u8 *p=P; p[13]&=0xf0; p[0x18]&=0xfe;
    if(pieces()) p[9]=(u8)((p[9]&0xe0)|v>>8);
    if(v==1) p[0x18]|=1; else p[13]|=(u8)v;
}
static NI u32 hair_now(void) {
    u8 *p=P; u32 i,v=p[13]&15;
    if(pieces()) v|=(u32)(p[9]&31)<<8;
    if(!v) v=p[0x18]&1;
    for(i=0;i<sizeof hair_value/2;i++) if(hair_value[i]==v) return i;
    return 0;
}
/* The helmet: +12 bit 6 is the game's modern helmet. With the SpeedFlex on the disc (nfl2k5_helmet_types) that draws the
 * SpeedFlex, and type 1 in +15 bits 5 to 7 keeps the older one. */
static NI u32 flex(void) { return *(const u8 *)0x8f062==0xe9; }
static NI u32 shell_now(void) { u8 *p=P; return !(p[12]&0x40)?0:flex() && !(p[15]>>5)?2:1; }
static NI u32 row_value(const struct look_row *r) {
    u32 k=r->kind&15,v=P[r->off]>>r->shift&r->mask;
    return k==HAIR?hair_now():k==SHELL?shell_now():k==RAG?v==DORAG:k==BAND?(v==5?1:v==6?2:0):v;
}
/* His number later in the career ("can't change your number later"): the game's own row steps through 0 to 99 and 00
 * without a look at the club. Here it goes past the numbers of everybody who belongs to his club, the same men as in
 * club_numbers (tools/modern_numbers/numbers.c): active list and practice squad behind it, the squad's overflow rows at
 * the end of the roster arena, injured reserve. Reads only. */
#define JERSEY_ROW (0x5624a0+0xb0*6)
static NI u32 worn(void) {
    u8 *p=P,*t=(u8 *)S(2588),*root=(u8 *)G(0xB72918),*more=root+G(0xB72808)-0x400,*q; u32 i,n,all;
    if(!t) return 0;
    n=t[0x11c]; if(t[0x1f3]==0xa5) n+=t[0x1f2];
    if(n>70) n=70;
    all=n+CALL1(0x246e50,t);
    for(i=0;i<all && i<n+64;i++) {
        if(i>=n) q=(u8 *)CALL2(0x246ec0,t,i-n);
        else if(i<65) q=(u8 *)W(t,4*i);
        else {
            u32 k=*(u16 *)(more+32+10*((u32)(t-(u8 *)W(root,0x1c))/500)+2*(i-65));
            if(W(more,0)!=0x52354b32 || W(more,4)!=0x325653 || k>=W(root,0)) continue;
            q=(u8 *)W(root,4)+84*k;
        }
        if(q && q!=p && !((W(q,0x20)^W(p,0x20))&0x3f8)) return 1;
    }
    return 0;
}
static NI void row_step(const struct look_row *r,u32 manager,int way) {
    u8 *p=P; u32 k=r->kind&15,n,v;
    if(k==NATIVE) {
        n=C->edit && r->list==(const char *)JERSEY_ROW?101:1;
        do ((void (FC *)(u32))W(r->list,way>0?0x20:0x38))(manager); while(--n && worn());
        G(0xCB8820)=1; return;
    }
    n=options(r->list)-(k==SHELL && !flex()); v=row_value(r);
    do v=(v+n+(u32)way)%n; while(k==HAIR && !hair_drawn(v));
    if(k==HAIR) hair_take(hair_value[v]);
    else if(k==SHELL) { p[12]=(u8)((p[12]&~0x40)|(v?0x40:0)); if(flex()) p[15]=(u8)((p[15]&31)|(v==1)<<5); }
    else if(k==RAG) { hair_take(v?DORAG<<8|13:0); if(v) p[9]&=0x1f; }   /* a headband does not go with a do-rag */
    else {
        if(k==BAND) { v=band_value[v]; if(v && (p[9]&31)==DORAG) hair_take(0); }
        p[r->off]=(u8)((p[r->off]&~(u32)(r->mask<<r->shift))|v<<r->shift);
    }
    G(0xCB8820)=1;
}

/* ---- faces ----------------------------------------------------------------- */
/* look words: bits 0-2 skin, 3-4 build, 5-7 beard, 8-11 hair, 12-13 age, 14-15 hair colour */
static const u8 filter_shift[4]={0,5,8,12}, filter_mask[4]={7,7,15,3}, filter_count[4]={6,7,15,3};
static const char filter_name[]="SKIN\0BEARD\0HAIR\0AGE\0",
 skin_text[]="ANY\0" "1\0" "2\0" "3\0" "4\0" "5\0" "6\0",
 beard_text[]="ANY\0NONE\0STUBBLE\0MUSTACHE\0GOATEE\0SHORT\0FULL\0LONG\0",
 look_text[]="ANY\0BALD\0BUZZ CUT\0SHORT\0MEDIUM\0LONG\0CURLY TOP\0HIGH TOP\0AFRO\0TWISTS\0CORNROWS\0BOX BRAIDS\0LOCS\0TIED UP\0MULLET\0THINNING\0",
 age_text[]="ANY\0" "21-22\0" "23-24\0" "25+\0";
static const char *const filter_text[4]={skin_text,beard_text,look_text,age_text};
/* the hair model nearest to the face's own hair, by look word hair */
static const u8 look_hair[16]={0,0,0,0,12,0,0,6,3,7,7,2,8,9,0,0};
/* the same with the hair pieces on the disc: black or unknown, blond, brown */
static const u16 look_piece[16][3]={{0},{0},{0},{0,0x60a,0xb09},{12,14,0x80e},{0xa03,0x703,0x703},{0},{0x906,0x906,0x906},
 {0x303,0x303,0x303},{7,7,7},{7,7,7},{2,0xd0b,11},{8,8,8},{9,10,9},{0},{0}};
static NI u32 bank(void) { return *(const u8 *)0xe67ea==0xe9?home_face_span[1]:0; }
/* The number of faces that pass the filters, or (n below that) the place in the bank of the n-th one. */
static NI u32 faces(u32 n) {
    u32 i,f,seen=0,all=bank();
    for(i=0;i<all;i++) {
        if(home_face_worn[i>>3]>>(i&7)&1) continue;
        for(f=0;f<4;f++) if(C->filter[f] && (home_faces[i]>>filter_shift[f]&filter_mask[f])!=C->filter[f]-1) break;
        if(f<4) continue;
        if(seen++==n) return i;
    }
    return n==~0U?seen:~0U;
}
/* Faces of living players are not offered twice. */
static NI void faces_open(void) {
    u32 i,n=bank(),v; u8 *q=(u8 *)W(G(0xB72918),4);
    for(i=0;i<(n+7)>>3;i++) home_face_worn[i]=0;
    for(i=W(G(0xB72918),0);i--;q+=84) {
        v=(u32)*(u16 *)(q+6)-home_face_span[0];
        if(q!=P && !(q[8]&1) && v<n) home_face_worn[v>>3]|=(u8)(1<<(v&7));
    }
    C->faces=faces(~0U);
}
static NI void face_take(void) {
    u8 *p=P; u32 i=faces(C->face),w,h;
    if(i==~0U) return;
    w=home_faces[i]; h=look_hair[w>>8&15];
    *(u16 *)(p+6)=(u16)(home_face_span[0]+i);
    W(p,0x18)=(W(p,0x18)&~0x381U)|(w&7)<<7;
    if(pieces()) h=look_piece[w>>8&15][w>>14<3?w>>14:0];
    else if(*(const u8 *)0x8f5b9!=0xe9) h=0;
    else if(w>>14==1 || w>>14==2) h=h==12?w>>14==1?4:5:h==9 && w>>14==1?10:h==2?11:h;
    hair_take(h);
    G(0xCB8820)=1;
}

/* ---- the head without a helmet ------------------------------------------------- */
/* The game draws a bare head with h####, n#### and s#### of the player's own pf####.iff, or of the plain face of his skin
 * and build. Only the scenes load those files, so without one the head is white: these two take turns, the shown one
 * stays loaded until the next is ready. */
static const u16 head_name[2][8]={{'m','c','H','e','a','d','A',0},{'m','c','H','e','a','d','B',0}};
static NI u32 loads_done(void) { return ((u32 (*)(void))0x432c0)(); }
static NI u32 head_path(u16 *path,u32 id) {
    ((void (FC *)(u16 *,u32,const u16 *,u32 *))0x4a410)(path,32,(const u16 *)0xe793a8,&id);
    return CALL1(0xece80,path);
}
/* On every way out of the page, by name, whatever C says: the game's list of open files runs through C->job, so a file left
 * open there ended the game (a read at 0) as soon as this memory was cleared for the next visit. */
static NI void heads_close(void) {
    CALL1(0x432f0,head_name[0]); CALL1(0x432f0,head_name[1]);
    C->head=C->key=C->wait=0;
}
/* Once per frame: 1 when the bare head can be drawn. */
static NI u32 head_ready(void) {
    u8 *p=P; u16 path[32]; u32 id=*(u16 *)(p+6),key=id|(W(p,0x18)&0x380)<<16|1U<<31|(W(p,0x20)&0xe0000)>>1;
    if(!C->bare) return 0;
    if(C->key!=key && loads_done()) {
        if(!head_path(path,id)) { id=9001+100*(W(p,0x18)>>7&7)+(W(p,0x20)>>17&7); if(!head_path(path,id)) return 0; }
        C->key=key;
        if(id!=C->head) {
            C->slot^=1; CALL1(0x432f0,head_name[C->slot]);
            C->head=id; C->wait=1;
            ((u32 (FC *)(const u16 *,const u16 *,u32 *,u32,u32,u32))0x43f50)(head_name[C->slot],path,C->job[C->slot],
                ((u32 (*)(void))0x38fb0)(),0,0);
        }
    }
    if(C->wait && loads_done()) { C->wait=0; G(0xCB8820)=1; }
    return C->key==key && !C->wait;
}

/* ---- input ------------------------------------------------------------------ */
#define UP 0x1000000
#define DOWN 0x2000000
#define PREV 0x4000000
#define NEXT 0x8000000
static NI u32 pads(u32 manager) {
    u32 i,v=0;
    for(i=0;i<4;i++) if(CALL2(0x709b0,i,0)) v|=((u32 (FC *)(u32,u32,u32))0xf3780)(manager,i,0);
    return v;
}
static NI float stick(void) {
    u32 i; float v,best=0;
    for(i=0;i<4;i++) if(CALL2(0x709b0,i,0)) {
        v=((float (FC *)(u32,u32,u32))0x70af0)(i,0,10);
        if(v>.25f || v<-.25f) best=v;
    }
    return best;
}
static NI void tick(void) { CALL1(0x14d390,0xe91fe4); }
static NI u32 build_rows(void) {
    u32 n=0;
    if(C->step==0) { while(home_build_pos[n].code!=255) n++; return n; }
    return C->step==1?build_pos()->count+1U:5;
}
static NI void build_input(u32 manager) {
    u32 v=pads(manager),n=build_rows(),*at=&C->at[C->step];
    if(!(v&(UP|DOWN))) return;
    *at=(*at+(v&DOWN?1:n-1))%n; tick();
    if(C->step==0) C->at[1]=0;
    if(C->step!=2 || C->at[2]<4) build_apply();
}
static NI void look_tab(int way) {
    C->tab=(C->tab+TABS+(u32)way)%TABS; C->row=0; C->yaw=C->tab==2?2.4f:0; C->bare=C->tab==1 || C->tab==2; tick();
}
static NI void look_input(u32 manager) {
    u32 v=pads(manager),n,shuffle=0,i; const struct look_row *r;
    C->yaw+=stick()*.06f;
    for(i=0;i<4;i++) if(CALL2(0x70a10,i,0)&0x400) { ((void (FC *)(u32,u32,u32))0x70a50)(i,0,0x400); shuffle=1; }
    if(C->tab==FACE_TAB && bank()) {
        n=C->faces;
        if(shuffle && n) { C->face=roll(n); C->row=4; tick(); return; }
        if(!(v&(UP|DOWN|PREV|NEXT))) return;
        tick();
        if(C->row<4) {                                 /* the four filters */
            if(v&NEXT) C->row=(C->row+1)&3;
            else if(v&PREV) C->row=(C->row-1)&3;
            else if((v&DOWN) && n) C->row=4;
        } else if(v&NEXT) C->face=C->face+1<n?C->face+1:0;
        else if(v&PREV) C->face=C->face?C->face-1:n-1;
        else if(v&DOWN) C->face=C->face+TILES<n?C->face+TILES:n-1;
        else if(C->face>=TILES) C->face-=TILES; else C->row=0;
        return;
    }
    for(n=0;look_row(n);n++);
    if(!n) return;
    if(shuffle) {
        /* The do-rag takes the hair off, on and off again: at most one step for it, in one press of nine. A headband in
         * two presses of nine, from none. */
        for(i=C->tab?0:2;i<n;i++) {
            r=look_row(i); v=r->kind==HAIR?roll(sizeof hair_value/2-6)+1:roll(9);
            if(r->kind==(RAG|NEW_HAIR)) v>>=3;
            if(r->kind==(BAND|NEW_HAIR)) { P[9]&=0x1f; if(v>2) v=0; }
            while(v--) do row_step(r,manager,1); while(r->kind==HAIR && HAIR_BY_HAND>>hair_now()&1);
        }
        tick(); return;
    }
    if(v&(UP|DOWN)) { C->row=(C->row+(v&DOWN?1:n-1))%n; tick(); }
    else if((v&(PREV|NEXT)) && (r=look_row(C->row))) {
        /* the names open a keyboard: A only */
        if(C->tab || C->row>1) { row_step(r,manager,v&NEXT?1:-1); tick(); }
    }
}
/* MyCareer knows its player by these words of the record (primary and the load check compare them): a new face, name or
 * college on the page belongs to the same man, and without this the career ended with the next look at him. */
static NI void same_man(void) {
    u8 *p=P; u32 root=G(0xB72918);
    if(!C->edit) return;
    S(84)=W(p,0)-root; S(88)=W(p,16)-root; S(92)=W(p,20)-root; S(100)=W(p,4); S(120)=W(p,24);
}
/* The native completion; the level's number is already his overall, so the prospect goal must not move it again. */
static NI void finish(u32 manager) {
    u32 tier=level_tier[C->at[2]&3];
    heads_close();
    if(C->edit) { same_man(); CALL1(0x346c50,manager); return; }
    S(2744)=0; CALL1(0x346c50,manager);
    if(S(2680)>=2) S(2744)=tier;
}
static NI void customize(u32 manager,u32 blank) {
    G(0xCB8B98)=blank; G(0xCB8B9C)=P[0x35]; S(2744)=0; CALL1(0x6e400,manager);
}
static NI void accept(u32 manager,u32 look) {
    if(look) {
        if(C->tab==FACE_TAB && bank()) {
            if(C->row<4) {
                C->filter[C->row]=(C->filter[C->row]+1)%(filter_count[C->row]+1U); C->face=0; C->faces=faces(~0U);
            } else face_take();
        } else if(look_row(C->row)) row_step(look_row(C->row),manager,1);
        tick(); return;
    }
    tick();
    if(C->step==0) { C->step=1; build_apply(); }
    else if(C->step==1) {
        if(C->at[1]>=build_pos()->count) customize(manager,1);
        else { C->step=2; if(C->at[2]>3) C->at[2]=1; build_apply(); }
    } else if(C->at[2]>3) customize(manager,0);
    else { faces_open(); C->tab=C->row=0; C->yaw=0; C->bare=0; CALL2(0x6e390,manager,home_look); }
}

/* ---- drawing ----------------------------------------------------------------- */
static NI void list_line(int k,const u16 *s,int x1,u32 on,u32 tint) {
    int y=TOP+LINE*k;
    box(X0,y,x1,y+LINE-2,on?FOCUS:CELL);
    fit_left(s,X0+10,y+18,x1-X0-20,3,3,on?GREEN:tint);   /* one letter size for the whole list */
}
static NI void strip(int y,const u16 *s) { box(X0,y,X1,y+25,STRIP); fit_left(s,X0+12,y+17,X1-X0-24,0,3,YELLOW); }
static NI void tabs(const char *s,u32 n,u32 at,int gap) {
    u32 i; int x=X0+12; u16 b[24];
    box(X0,88,X1,113,STRIP);
    for(i=0;i<n;i++) { ascii(b,nth(s,i)); text_left(b,x,105,0,i==at?YELLOW:GREY); x+=(int)width(b,0)+gap; }
}
static NI void build_draw(void) {
    u16 b[128],*o; const struct build_pos *q=build_pos(); const struct build_type *t; u32 i,n=build_rows(),at=C->at[C->step],first; u8 *p=P;
    panel(X1,386);
    tabs("POSITION\0ARCHETYPE\0LEVEL\0",3,C->step,22);
    first=at<SHOWN?0:at-SHOWN+1;
    for(i=0;i<SHOWN && first+i<n;i++) {
        u32 k=first+i;
        if(C->step==0 && home_build_pos[k].code==7) ascii(b,"RUNNING BACK");
        else if(C->step==0) capitals(b,(const u16 *)G(0x555ae0+4*home_build_pos[k].code));
        else if(C->step==1) ascii(b,k<q->count?home_build_text+home_build_type[q->first+k].text:"CUSTOMIZE");
        else ascii(b,nth(level_text,2*k));
        list_line((int)i,b,232,k==at,k+1==n && C->step?GREY:WHITE);
    }
    if(C->step==0) {
        box(239,TOP,X1,TOP+25,STRIP); small("ARCHETYPES",251,TOP+17,0,YELLOW);
        for(i=0;i<q->count;i++) {
            box(239,TOP+30+23*(int)i,X1,TOP+51+23*(int)i,CELL);
            small(home_build_text+home_build_type[q->first+i].text,251,TOP+45+23*(int)i,3,WHITE);
        }
        middle("A: CHOOSE THIS POSITION   B: BACK",402); return;
    }
    if(C->at[1]>=q->count) {
        ascii(b,"Set every rating yourself, like in Create Player."); strip(357,b);
        middle("A: OPEN THE EDITOR   B: BACK",402); return;
    }
    t=build_type();
    box(239,TOP,X1,TOP+25,STRIP);
    o=number(b,t->height/12); *o++='\''; o=number(o,t->height%12); *o++='"'; *o++=' '; *o++=' ';
    o=number(o,t->weight+150); ascii(o," LBS"); text_left(b,251,TOP+17,0,YELLOW);
    o=ascii(b,"OVERALL "); number(o,(int)rate()); text_right(b,X1-12,TOP+17,0,YELLOW);
    for(i=0;i<8;i++) {
        int y=TOP+30+25*(int)i,v; u32 k=q->key[i],c;
        v=(s8)p[home_build_fields[k]]; c=t->shape[k]>=5?GREEN:t->shape[k]<=-5?RED:WHITE;
        box(239,y,X1,y+23,CELL); capitals(b,(const u16 *)G(0x5639f0+0xb0*k+0x70)); text_left(b,251,y+15,3,WHITE);
        box(432,y+9,558,y+14,0xff143038); box(432,y+9,432+126*v/100,y+14,c);
        number(b,v); text_right(b,X1-12,y+16,0,c);
    }
    if(C->step==1) {
        const char *s=home_build_text+t->text;
        o=ascii(b,"PLAYS LIKE: "); o=ascii(o,nth(s,1)); o=ascii(o,", "); ascii(o,nth(s,2));
    } else ascii(b,nth(level_text,2*C->at[2]+1));
    strip(357,b);
    middle(C->step==1?"A: CHOOSE THE LEVEL   B: BACK":C->at[2]>3?"A: OPEN THE EDITOR   B: BACK":"A: NEXT, HIS LOOKS   B: BACK",402);
}
static NI void face_draw(void) {
    u16 b[96],*o; u32 i,k,first,n=C->faces; u8 fake[8]; u32 tx;
    for(i=0;i<4;i++) {
        int x=X0+80*(int)i; u32 on=C->row==i;
        box(x,TOP,x+77,TOP+36,on?FOCUS:CELL);
        small(nth(filter_name,i),x+7,TOP+12,3,on?GREEN:GREY);
        ascii(b,nth(filter_text[i],C->filter[i])); fit_left(b,x+7,TOP+31,64,0,3,C->filter[i]?YELLOW:WHITE);
    }
    first=C->face/TILES; first=(first?first-1:0)*TILES;
    if(first && first+3*TILES>=n+TILES) first-=TILES;
    for(i=0;i<3*TILES && first+i<n;i++) {
        int x=X0+64*(int)(i%TILES),y=TOP+40+66*(int)(i/TILES);
        k=faces(first+i);
        box(x,y,x+61,y+63,CELL);
        *(u16 *)(fake+6)=(u16)(home_face_span[0]+k);
        if((tx=CALL2(0xe7170,0xeace28,fake))) quad(x+1,y+1,x+60,y+62,0xffffffff,0xffffffff,0xffffffff,0xffffffff,tx);
        if(C->row==4 && first+i==C->face) {
            box(x-1,y-1,x+62,y+1,YELLOW); box(x-1,y+62,x+62,y+64,YELLOW);
            box(x-1,y+1,x+1,y+62,YELLOW); box(x+60,y+1,x+62,y+62,YELLOW);
        }
    }
    o=number(b,(int)n); o=ascii(o,n==1?" FACE":" FACES");
    /* no head of his own on this disc: the game draws the plain one of his skin tone and build */
    if(C->head && !C->wait && C->head!=*(u16 *)(P+6)) ascii(o,"   HEAD IN THE GAME: SHARED");
    box(X0,361,357,386,STRIP); fit_left(b,X0+12,378,357-X0-24,0,3,YELLOW);
}
static NI void look_draw(void) {
    u16 b[96]; u32 i; const struct look_row *r;
    panel(357,395); tabs(tab_text,TABS,C->tab,11);
    if(C->tab==FACE_TAB && bank()) face_draw();
    else for(i=0;(r=look_row(i));i++) {
        int y=TOP+LINE*(int)i; u32 on=C->row==i;
        box(X0,y,357,y+LINE-2,on?FOCUS:CELL);
        if((r->kind&15)==NATIVE) capitals(b,(const u16 *)W(r->list,0x70)); else ascii(b,r->label);
        text_left(b,X0+10,y+18,3,on?GREEN:WHITE);
        if((r->kind&15)==NATIVE) capitals(b,((const u16 *(*)(void))W(r->list,8))());
        else ascii(b,nth(r->list,row_value(r)));
        text_right(b,347,y+18,3,on?GREEN:WHITE);
    }
    middle(C->tab==FACE_TAB && bank()?C->row<4?"A: CHANGE THE FILTER   DOWN: THE FACES":"A: TAKE THIS FACE   X: ANY FACE":
           C->tab?"LEFT, RIGHT: CHANGE   X: RANDOM":"A: TYPE THE NAME   LEFT, RIGHT: CHANGE",418);
    middle("L, R: PAGE   RIGHT STICK: TURN   Y: HELMET   START: DONE   B: BACK",434);
}
/* The live player: 0x343EE0 with the helmet bit of its own choice. */
static NI void look_player(void) {
    u8 room[0x2b8]; u8 *save=(u8 *)(((u32)room+15)&~15U); u32 d[6],who,bare=head_ready();
    if(G(0xCB8820) && (bare || !C->bare || !C->head)) { G(0xCB8820)=0; ((void (*)(void))0x91320)(); }
    d[0]=(u32)P; d[1]=d[2]=d[3]=0;
    d[4]=0x5003fff|G(0xCB8BB0)<<27|(bare || (C->bare && C->head && C->wait)?0x400000:0); d[5]=G(0xCB882C);
    if(!(who=CALL1(0x91800,d))) return;
    CALL1(0x2ad80,save); CALL1(0x2ac80,0xCB8860);
    CALLSI(0x343220,who);
    ((void (*)(void))0x913b0)(); ((void (*)(void))0x916f0)(); ((void (*)(void))0x1c3600)();
    CALL1(0x2ac80,save);
}
static NI void look_frame(u32 manager) {
    float *eye=(float *)0xCB8840,*to=(float *)0xCB8850,x,z,s,c;
    ((void (SC *)(u32))0x3431d0)(W(manager,0x104));
    *(float *)0xCB882C+=*(float *)(manager+0x104);
    CALLA(0x343330,tab_camera[C->tab]);
    if(*(float *)0xCB882C>=*(float *)(G(0xCB8828)+0x14)) G(0xCB882C)=0;
    __asm__("fsincos" : "=t"(c), "=u"(s) : "0"(C->yaw));
    x=eye[0]-to[0]; z=eye[2]-to[2];
    eye[0]=to[0]+x*c+z*s; eye[2]=to[2]+z*c-x*s;
    ((void (FC *)(u32,float *,float *))0x2bdf0)(0xCB8860,eye,to);
}

/* ---- the two screens ---------------------------------------------------------- */
/* Entered from mode_create, right after the native MyPlayer editor opened on the new record. */
void FC creator_open(u32 manager) {
    u32 i; static const u8 start[5]={1,2,1,1,0};
    heads_close();
    for(i=0;i<sizeof(struct creator)/4;i++) ((u32 *)C)[i]=0;
    C->at[2]=start[S(2744)%5];
    CALL2(0x6e390,manager,home_build);
    build_apply();
}
/* Career Home, Settings: the same look pages for the player he already is, on top of the game's own Edit Player
 * (0x346730: ECX manager, EDX the record). START and B both go back; the native completion closes that editor too. */
extern u32 primary(void);
void FC home_look_open(u32 manager) {
    u32 i,p=primary();
    if(S(24)!=3 || !p) return;
    resolve_team();                                        /* his club, for worn() */
    ((void (FC *)(u32,u32))0x346730)(manager,p);
    heads_close();
    for(i=0;i<sizeof(struct creator)/4;i++) ((u32 *)C)[i]=0;
    C->edit=1; faces_open(); C->tab=FACE_TAB; C->bare=1;
    CALL2(0x6e390,manager,home_look);
}
u32 FC creator_handler(u32 manager,u32 event) {
    u32 look=top(manager)==(u32)home_look;
    CALL1(0x14d310,event);
    if(event==3) { CALLSI(0xf3cd0,manager); CALLSI(0xf3d60,manager); }
    else if(event==4) {
        heads_close();
        CALL1(0x69e60,G(0xCB8B10)); ((void (*)(void))0x6b370)(); }
    else if(event==5) CALL1(0xf2d40,manager);
    else if(event==6) {
        if(look) { look_input(manager); same_man(); look_frame(manager); } else build_input(manager);
        CALLA(0xf3970,manager);
    } else if(event==7) {
        CALL1(0xf2810,manager); CALL1(0xf2f70,manager);
        if(look) look_draw(); else build_draw();
    } else if(event==8) {
        if(look) look_player();
        ((void (SC *)(u32))0xf26f0)(manager);
    } else if(event==10) {
        if(look && C->edit) { W(CALL1(0x6e2d0,manager),0xa84)=1; finish(manager); }
        if(!look) {
            W(CALL1(0x6e2d0,manager),0xa84)=1;
            if(C->step) { C->step--; tick(); } else CALL2(0x6e450,manager,entry_menu);
        }
    } else if(event==11) { if(look) finish(manager); }
    else if(event==12) accept(manager,look);
    else if(event==13) { if(look) { C->bare^=1; G(0xCB8820)=1; tick(); } }
    else if((event==14 || event==15) && look) look_tab(event==14?1:-1);
    return 1;
}
