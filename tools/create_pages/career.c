// The MyCareer creator (home_build: position, archetype, level; home_look: his looks) in the new pages. Its input, ratings,
// faces and saves stay the released code: this file only reads the creator's state, with the creator's own functions, and draws.
#include "../mycareer_home/home.c"
#include "view.h"
extern void create_page(u32 *menu, const View *v);
extern void page_end(void);
extern void create_room(void);
extern const Text rating_names[];
extern Text position_in_full(U code);                         // native.c: the menus' own list of position words
extern void prompt(u32 slot, const u16 *words);
extern u8 career_loaded[];
extern u32 FC career_handler(u32 manager, u32 event);        // creator_handler of the installed MyCareer

#define ROOM 26
typedef struct { u16 name[17][ROOM], value[17][ROOM], note[17][60], sub[90], hint[70], body[24], other_name[ROOM]; Line line[17]; Rate rate[8]; const u16 *other[7], *like[7]; } Words;
static u16 *say(u16 *o, const char *s) { return ascii(o, s); }
static const u16 *const steps[] = {(const u16 *)L"POSITION", (const u16 *)L"ARCHETYPE", (const u16 *)L"LEVEL", (const u16 *)L"LOOK"};
static const u16 *const tab_names[] = {(const u16 *)L"NAME", (const u16 *)L"FACE", (const u16 *)L"HAIR", (const u16 *)L"HELMET",
                                       (const u16 *)L"ARMS", (const u16 *)L"HANDS", (const u16 *)L"LEGS", (const u16 *)L"BODY"};
static u16 *position_name(u16 *o, u32 k) { return capitals(o,(const u16 *)position_in_full(home_build_pos[k].code)); }
static const char *const level_notes[]={"A BACKUP WHO HAS TO EARN EVERY SNAP","GOOD ENOUGH TO FIGHT FOR A JOB","HE CAN START IN HIS FIRST SEASON",
    "A STAR FROM THE FIRST DAY","SET EVERY RATING YOURSELF"};

static NI void build_view(u32 manager) {
    Words w; View v; u32 i,n=build_rows(); const struct build_pos *q=build_pos(); const struct build_type *t=0; u8 *p=P; u16 *o;
    for(i=0;i<sizeof v/4;i++) ((u32 *)&v)[i]=0;
    for(i=0;i<n && i<17;i++) {
        w.value[i][0]=w.note[i][0]=0;
        if(C->step==0) position_name(w.name[i],i);
        else if(C->step==1) {
            if(i<q->count) {
                const char *s=home_build_text+home_build_type[q->first+i].text;
                say(w.name[i],s); o=say(w.note[i],"LIKE "); o=say(o,nth(s,1)); o=say(o,", "); say(o,nth(s,2));
            } else { say(w.name[i],"CUSTOMIZE"); say(w.note[i],level_notes[4]); }
        } else {
            say(w.name[i],i>3?"CUSTOMIZE":nth(level_text,2*i)); say(w.note[i],level_notes[i]);
            if(i<4) number(w.value[i],level_goal[i]);
        }
        w.line[i].name=w.name[i]; w.line[i].value=w.value[i]; w.line[i].note=C->step?w.note[i]:0; w.line[i].off=0;
    }
    o=C->step?position_name(w.sub,C->at[0]):say(w.sub,"NEW PLAYER");
    if(C->at[1]<q->count) t=build_type();
    v.team=G(0xcb8b10); v.title=(Text)L"CREATE PLAYER"; v.sub=w.sub; v.tabs=steps; v.tab_count=4; v.tab=C->step;
    v.lines=w.line; v.count=n; v.cursor=C->at[C->step];
    if(C->step && t && !(C->step==2 && C->at[2]>3)) {
        o=number(w.body,t->height/12); *o++='-'; o=number(o,t->height%12); o=say(o,"   "); o=number(o,t->weight+150); say(o," LB");
        for(i=0;i<8;i++) {
            u32 k=q->key[i];
            w.rate[i].name=rating_names[k]; w.rate[i].value=(s8)p[home_build_fields[k]];
            w.rate[i].mark=t->shape[k]>=5?1:t->shape[k]<=-5?-1:0;
        }
        v.rates=w.rate; v.rate_count=8; v.overall=(int)rate(); v.body=w.body;
    }
    if(C->step==0) {
        for(i=0;i<q->count && i<7;i++) { const char *s=home_build_text+home_build_type[q->first+i].text; say(w.note[i],s); w.other[i]=w.note[i]; o=say(w.note[i+8],"LIKE "); o=say(o,nth(s,1)); o=say(o,", "); say(o,nth(s,2)); w.like[i]=w.note[i+8]; }
        v.others=w.other; v.other_notes=w.like; v.other_count=i; v.other_head=(Text)L"ARCHETYPES";
    }
    if(!C->step) { position_name(w.other_name,C->at[0]); v.held=w.other_name; }
    else if(t) { say(w.other_name,home_build_text+t->text); v.held=w.other_name; }
    v.hint=C->step==0?0:C->step==1?(Text)L"STRENGTHS IN RED":(Text)L"HOW GOOD HE IS IN HIS FIRST SEASON";
    create_page((u32 *)manager,&v);
}
static u32 small_face(u32 n) {
    u8 fake[8]; *(u16 *)(fake+6)=(u16)(home_face_span[0]+faces(n)); return CALL2(0xe7170,0xeace28,fake);
}
static NI void look_view(u32 manager) {
    Words w; View v; u32 i; const struct look_row *r; u8 *p=P; u16 *o=w.sub;
    for(i=0;i<sizeof v/4;i++) ((u32 *)&v)[i]=0;
    if(W(p,0x10)) { o=capitals(o,(const u16 *)W(p,0x10)); *o++=' '; }
    if(W(p,0x14)) o=capitals(o,(const u16 *)W(p,0x14));
    *o=0;
    v.held=position_in_full(p[0x35]);
    if(!tab_camera[C->tab]) {   /* where he stands whole; in the head views his shoulders cover that corner */ say(number(w.body,(int)rate())," OVR"); v.white=w.body; }
    v.team=G(0xcb8b10); v.title=(Text)L"PLAYER LOOK"; v.sub=w.sub; v.tabs=tab_names; v.tab_count=TABS; v.tab=C->tab; v.triggers=1; v.cursor=C->row;
    if(C->tab==FACE_TAB && bank()) {
        for(i=0;i<4;i++) {
            say(w.name[i],nth(filter_name,i)); say(w.value[i],nth(filter_text[i],C->filter[i]));
            w.line[i].name=w.name[i]; w.line[i].value=w.value[i];
        }
        v.filters=w.line; v.filter_count=4; v.filter_at=C->row; v.faces=C->faces; v.face=C->face; v.face_picture=small_face;
        o=number(w.hint,(int)C->faces); o=say(o,C->faces==1?" FACE":" FACES");
        if(C->head && !C->wait && C->head!=*(u16 *)(p+6)) say(o,", THIS ONE SHARES A HEAD IN THE GAME");
        v.hint=w.hint;
    } else {
        for(i=0;i<17 && (r=look_row(i));i++) {
            if((r->kind&15)==NATIVE) { capitals(w.name[i],(const u16 *)W(r->list,0x70)); capitals(w.value[i],((const u16 *(*)(void))W(r->list,8))()); }
            else { say(w.name[i],r->label); say(w.value[i],nth(r->list,row_value(r))); }
            w.line[i].name=w.name[i]; w.line[i].value=w.value[i]; w.line[i].note=0; w.line[i].off=0;
        }
        v.lines=w.line; v.count=i; v.choose=C->tab || C->row>1;
        if(!v.choose) v.hint=(Text)L"A OPENS THE KEYBOARD";
    }
    create_page((u32 *)manager,&v);
}
static void word(u32 slot, const void *s) { prompt(slot,s?(const u16 *)s:(const u16 *)L""); }
u32 FC create_career(u32 manager, u32 event) {
    u32 look=top(manager)==(u32)home_look;
    if(event==6 && look && room_state.typing) { room_state.typing=0; look_frame(manager); return 1; }      // his letters are the keyboard's
    if(event==7) {
        CALL1(0x14d310,event);
        if(look) look_view(manager); else build_view(manager);
        word(7,!look || (C->tab==FACE_TAB && C->row>3)?L"SELECT":C->tab==0 && C->row<2?L"TYPE":L"CHANGE"); word(10,L"BACK");
        word(1,look?L"RANDOM":0); word(8,look?C->bare?L"HELMET ON":L"HELMET OFF":0);
        word(12,look?L"PAGE":0); word(3,look?L"TURN":0); word(9,look?L"FINISH":0);
        page_end();
        CALL1(0xf2f70,manager);
        return 1;
    }
    if(event==6 && !look) {                                   // the man stands on these pages too, whole and turning slowly
        career_handler(manager,event);
        // B on the first page went back to MyCareer's menu just now, and that threw the unfinished man away (rollback): nobody to look at
        if(!P) return 1;
        C->yaw+=*(float *)(manager+0x104)*.35f; C->tab=0; look_frame(manager);
        return 1;
    }
    if(event==8) { create_room(); look_player(); return 1; }  // the old line of buttons is not drawn again
    return career_handler(manager,event);
}
// Both screens open on top of the game's own editor. As soon as that one is entered, their handler becomes ours; the disc
// itself keeps the released MyCareer bytes.
void create_career_hook(void) {
    if(!*(volatile u32 *)career_loaded) return;               // the section's count of users: 0 = MyCareer is not in memory
    if(*(u32 *)(home_look+8)==(u32)career_handler) *(u32 *)(home_look+8)=*(u32 *)(home_build+8)=(u32)create_career;
}
