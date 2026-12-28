/* MyPlayer's line during a game ("F. Last WR: 0 REC  0 YDS  0 TD") in the look of the last play card.
 * mode_hud (tools/mycareer_mode/runtime.c) decides when the line stands there and writes its words; home_line only draws
 * them: a black glass strip with a thin light rim, flush with the right edge of the ESPN NFL mark, the name and the numbers
 * in white, the rest smaller and grey, all in the scorebug's font (font 7).
 * It answers 0 when the disc has no last play card in the new look or no widescreen, and mode_hud draws its old line.
 * Plate, rim and letters follow tools/nfl2k5_caption_look.s, the colours nfl2k5_last_play_look.py. Coordinates are pixels
 * of the 1706 x 960 picture; the matrix turns them into HUD units (640 x 448). Everything lies on the stack. */
#define LINE_PIXEL 0.4666667f                    /* 448/960 */
#define LINE_RIGHT 1619                         /* the L of the ESPN NFL mark ends here */
#define LINE_TOP 64                             /* the mark ends at 56 */
#define LINE_HEIGHT 40
#define LINE_PAD 13
#define LINE_WHITE 0xfffdfdfd
#define LINE_GREY 0xffced3da
typedef struct { float m[16]; } matrix __attribute__((aligned(16)));

/* The game's own text routine that knows the signs of the buttons (home.S). */
extern void FC home_signs(u32 *context,u16 *word);

static NI void line_place(matrix *m,float sx,float sy,int x,int y) {
    u32 i;
    for(i=0;i<16;i++) m->m[i]=0;
    m->m[0]=sx; m->m[5]=sy; m->m[10]=m->m[15]=1;
    m->m[12]=320+((float)x-853.3333f)*LINE_PIXEL; m->m[13]=(float)y*LINE_PIXEL;
}
/* A plain rectangle, c0 at the top, c1 at the bottom. */
static NI void line_box(int x0,int y0,int x1,int y1,u32 c0,u32 c1) {
    u8 material[128] __attribute__((aligned(16)));
    matrix m; vec4 v; u32 i;
    line_place(&m,LINE_PIXEL,LINE_PIXEL,x0,y0);
    CALL1(0x306a0,material);
    ((void (FC *)(u32,u32,u32,const u8 *,const matrix *))0x2d2a0)(0,0,6,material,&m);
    v.z=20; v.w=1;
    for(i=0;i<4;i++) {
        CALL1(0x2cbe0,i&2?c1:c0);
        ((void (SC *)(float,float))0x2cb90)(0,0);
        v.x=i&1?x1-x0:0; v.y=i&2?y1-y0:0;
        CALL1(0x2ca70,&v);
    }
    ((void (*)(void))0x2ca00)();
}
/* The n letters at s as capitals, from x to the right on the strip's base line. Returns where they end. */
/* part: of 200 parts of the font's own size. kind: 0 only measures, 1 white, 2 the sign of a button (x is its middle), 3 grey. */
static NI int line_put(const u16 *s,u32 n,int x,int y,int part,u32 kind) {
    u32 room[32] __attribute__((aligned(16))),*context=room;
    matrix m; u16 word[256]; u32 i; int w; float size=part*.005f,wide=size*.78f;
    for(i=0;i<n && i<255;i++) word[i]=s[i]>='a' && s[i]<='z'?s[i]-32:s[i];
    word[i]=0;
    w=(int)(width(word,7)*size*(.78f/LINE_PIXEL))+1;
    if(kind==2) { w=0; wide=size; }              /* the letters are narrow, the button is round */
    if(kind) {
        line_place(&m,wide,size,x+w/2,y);
        __asm__("":"+r"(context));                /* in a register: shorter */
        CALL1(0x46920,context);
        context[0]=FONT(7);
        context[9]=0x41e00000;                   /* 28: the sign of a button is as high as this says, letters do not ask */
        context[5]=0xc1d80000;                   /* -27: the capitals stand on y 0 */
        context[6]=0x41a00000;                   /* z 20 */
        context[8]=kind==3?LINE_GREY:LINE_WHITE;
        context[24]=(u32)&m; context[25]=3;      /* centred */
        ((void (FC *)(u32 *,u16 *))(kind==2?home_signs:(void (FC *)(u32 *,u16 *))0x47420))(context,word);
    }
    return x+w;
}
static NI int line_word(const u16 *s,u32 n,int x,u32 grey,u32 draw) {
    return line_put(s,n,x,LINE_TOP+LINE_HEIGHT/2+8,grey?56:75,!draw?0:grey?3:1);    /* capitals of 12 and of 16 pixels */
}
/* Every word after its kind: the name, the position, then numbers and what they count. */
static NI int line_words(const u16 *s,int x,u32 draw) {
    u32 end=0,place=0,n;
    while(s[end] && s[end]!=':') { if(s[end]==' ') place=end; end++; }
    x=line_word(s,place,x,0,draw);
    x=line_word(s+place+1,end-place-1,x+7,1,draw);
    s+=end; if(*s) s++;
    while(*s==' ') s++;
    if(!*s) return x;
    if(draw) line_box(x+12,LINE_TOP+3,x+14,LINE_TOP+LINE_HEIGHT-3,0xffabadb4,0xff5a5c62);
    x+=26;
    for(;;) {
        for(n=0;s[n] && s[n]!=' ';n++);
        x=line_word(s,n,x,s[0]>'9',draw);
        s+=n;
        if(!*s) return x;
        for(n=0;*s==' ';s++) n++;                 /* the words never end in a space (mode_hud's formats) */
        x+=n>1?18:6;
    }
}
/* The black glass with its light rim. */
static NI void line_glass(int x0,int y0,int x1,int y1) {
    line_box(x0,y0,x1,y1,0xff060608,0xff060608);
    line_box(x0+1,y0+1,x1-1,y1-1,0xffcaccd2,0xff585a5e);
    line_box(x0+3,y0+3,x1-3,y1-3,0xff1e1e22,0xff010102);
}
/* Supersim's bar, as wide as the scorebug and right above it: SUPERSIM 8X, the last play's sentence, the B button.
 * The sentence takes one line or two. One too long for two lines gets smaller letters until it fits: it is never cut. */
#define BAR_LEFT 414
#define BAR_RIGHT 1300
#define BAR_HIGH 60
#define BAR_WORDS (BAR_LEFT+128)
#define BAR_END (BAR_RIGHT-138)
#define BAR_ROOM (BAR_END-BAR_WORDS-6)          /* a gap before the button */
static NI void bar(const u16 *s,const u16 *header) {
    extern const u16 m3_ff_wait_text[];
    static const u16 name[]=u"SUPERSIM";
    u16 all[640]; u32 n=0,cut; int y=772,w,v,size=72;
    /* The league ticker lifts the scorebug; the messages on the field ride with it (tools/league_ticker/game_ticker.c), and so
     * does the bar. 0x14F5D0: those messages' new program, which owns the byte (half pixels). */
    if(G(0x14f5d0)==0xde8) y-=2**(const u8 *)0xbd7ff1;
    line_glass(BAR_LEFT,y,BAR_RIGHT,y+BAR_HIGH);
    line_box(BAR_LEFT+3,y+3,BAR_LEFT+112,y+BAR_HIGH-3,0xff2f8f46,0xff14532a);
    y+=25;
    line_put(name,8,BAR_LEFT+11,y,60,1);
    /* 0x4F65C8: the game's own sign for B, the red button. The header (m3_ff_format): score, quarter and clock, then "8x   B: Cancel". */
    for(;*header!='x';header++) all[n++]=*header;
    line_put(header-1,2,BAR_LEFT+39,y+24,84,1);
    line_put((const u16 *)G(0x4f65c8),8,BAR_END+19,y+12,68,2);
    line_put(header+7,6,BAR_END+40,y+12,68,1);
    /* Is the scorebug away (its two draw gates), the bar tells the score, the quarter and the clock too. */
    n=G(0xa95520) && G(0xa95524)?0:n-1;
    if(!*s) s=m3_ff_wait_text;                   /* never an empty bar */
    while((all[n]=*s++)) n++;
    /* One line, or two of about the same length: the first ends at the first space of the second half. */
    cut=n; w=line_put(all,n,0,0,200,0);
    if(w*size>BAR_ROOM*200) {
        for(cut=n/2;cut<n-1 && all[cut]!=' ';) cut++;
        w=line_put(all,cut,0,0,200,0); v=line_put(all+cut+1,n-cut-1,0,0,200,0);
        if(v>w) w=v;
        w=BAR_ROOM*200/w; if(w<size) size=w;
        line_put(all+cut+1,n-cut-1,BAR_WORDS,y+24,size,1);
        y-=12;
    }
    line_put(all,cut,BAR_WORDS,y+13,size,1);
}
u32 FC home_line(const u16 *s,const u16 *header) {
    u8 camera[0x2b0] __attribute__((aligned(16)));
    int x;
    /* 0x71CA1: the last play card's first jump. 0x10270: the 360.0 of the widescreen step's constants (nfl2k5_widescreen). */
    if(*(const u8 *)0x71ca1!=0xe9 || G(0x10270)!=0x43b40000 || !FONT(7)) return 0;
    /* The ESPN pop-ups (the pass chart stands up here) and the penalty card, which is one of them, have the picture to themselves.
     * Never ask the penalty card's own flag 0xBA7FF4: only the card's own end clears it, so a card that is closed early leaves it
     * set for the rest of the game (seen 12/26). */
    if(CALL1(0x8aa10,0)) return 1;
    /* The call screen (its two draw words, as the scorebug and the league ticker ask them) reaches down to the scorebug, right where
     * Supersim's bar stands: over a punt's three calls the bar hid the third (seen 12/27). The bar waits until the call is made. */
    if(header && G(0xb641b4) && G(0xb641b0)) return 1;
    CALL1(0x2ad80,camera);
    /* The widescreen step narrows this camera's clip to the layout's 640 units, which end at pixel 1538: the strip lost its right
     * end. Its own sign for "same layout, whole picture" (STAMP_PIXELS, as the ESPN NFL mark uses it) lifts that, for this strip only. */
    G(0xa8416c)=0x45444956;
    CALL1(0x2ac80,0xa83f20);
    G(0xa8416c)=0;
    if(header) bar(s,header);
    else {
        x=LINE_RIGHT-2*LINE_PAD-line_words(s,0,0);
        line_glass(x,LINE_TOP,LINE_RIGHT,LINE_TOP+LINE_HEIGHT);
        line_words(s,x+LINE_PAD,1);
    }
    CALL1(0x2ac80,camera);
    return 1;
}
