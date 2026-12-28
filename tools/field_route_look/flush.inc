static PLAN int offense(Path *p, Chain *chain){
 int i=SLOT,n=p->n;
 Segment *s=p->seg;

 if(n && RUN){
  // Direct snaps can emit a mesh bar before the carry.
  if(HERO && (s->type==LINE || (n>1 && s[1].type==LINE))){
   int direct=s->type!=LINE;
   V origin=s->a;
   if(direct)s->a=s[1].a;
   int legs=lane(s,chain);
   if(direct && legs==3){
    // The short snap already points at the hole. One bend suffices.
    s->b=s[1].b;s[1]=s[2];n=2;
   }else if(direct && !legs)s->a=origin;
   else if(legs)n=legs;
   else if(!i)return 0; // kneel, no lane
  }else if(s->type==BLOCK){
   // A pull has consecutive connected legs before its bar. A
   // secondary stalk assignment starts after the first bar.
   if(n>1 && s[1].type==BLOCK){
    n--; // drop the cap
    for(int j=0;j<n;j++)s[j].type=STUB;
   }else{
    n=1;s->type=STUB;
    V v=sub(s->b,s->a);
    float l=min(len(v),YD);
    for(int j=0;j<i;j++)l=min(l,len(sub(s->a,frame.feet[j]))*.55f);
    if(l<12)return 0;
    s->b=add(s->a,scale(v,l/len(v)));
   }
  }
 }else if(n && s->type==LINE){
  if(!i)return 0; // QB drop, not a receiving assignment
  if(s[n-1].type==TIP)n--;
  if(n){
   if(chain->desc&15){
    Byte *b=chain->nodes+8*((chain->desc&15)-1);
    if(*b==18)n=assignment(s,n,b);
   }
   release(s,n);
   n=hook(s,n);
  }
 }
 return n;
}
// Native pre-snap walker visits physical slots 0..10. Keep only the
// featured pen list, never the chain pointer. Restore the final slot's
// material, index and highlight immediately after drawing it.
PLAN void flush(Path *p,Chain *chain){
 if(!camera() || !OFF || SLOT>=11 || R(0xbdfc18) || R(0xbdfc44)){
  if(p->n)render(p->seg,p->n);
  return;
 }
 if(!SLOT || SLOT!=frame.next || PLAY!=frame.play){
  frame.nh=frame.napex=frame.nt=frame.last.n=0;
  frame.play=PLAY;
 }
 frame.next=SLOT+1;
 frame.feet[SLOT]=point((Pen*)0xbdfc00);
 p->n=offense(p,chain);
 if(HERO && SLOT<10 && p->n && p->n<=22){
  frame.hero=SLOT;frame.color=COLOR;
  __builtin_memcpy(&frame.last,p,sizeof frame.last);
  return;
 }
 if(p->n)render(p->seg,p->n);
 if(SLOT!=10)return;
 if(frame.last.n){
  U c=COLOR,h=HERO;
  SLOT=frame.hero;HERO=1;COLOR=frame.color;
  render(frame.last.seg,frame.last.n);
  frame.last.n=0;
  SLOT=10;HERO=h;COLOR=c;
 }
 render(0,0);
}
