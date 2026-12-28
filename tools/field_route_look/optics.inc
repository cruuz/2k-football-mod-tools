static float max(float a,float b){return a>b?a:b;}
static float clamp(float f,float a,float b){return min(b,max(a,f));}
// 2ADB0 returns the active camera. +F0 is the viewport composite,
// row-vector convention. Transform into 1706x960 display pixels.
typedef struct { float x,y,z,w; } Row;
static inline Row *camera(void){
 Row *m=(Row*)(R(0xa6afb4)+0xf0);
 return R(0xa6afb4) && absf(m[2].w)+absf(m[0].w)>.01f ? m : 0;
}
static AUX V project(Row *m,V p,float y,float *depth){
 float w=p.x*m[0].w+y*m[1].w+p.z*m[2].w+m[3].w;
 *depth=max(100,w);
 return (V){(p.x*m[0].x+y*m[1].x+p.z*m[2].x+m[3].x)*2.36944444f/ *depth,
            (p.x*m[0].y+y*m[1].y+p.z*m[2].y+m[3].y)*2/ *depth};
}
static __attribute__((noinline)) V derivative(Row *m,V screen,float w,V u){
 float dw=m[0].w*u.x+m[2].w*u.z;
 return (V){((m[0].x*u.x+m[2].x*u.z)*2.36944444f-screen.x*dw)/w,
            ((m[0].y*u.x+m[2].y*u.z)*2-screen.z*dw)/w};
}
// Player and official matrices, with an extra flag for button slots.
static __attribute__((noinline)) int actor(Row *m, int i, V *q,float *w){
 Pen *man=(Pen*)(0xc62fd0+i*192);
 if(man->w!=1)return 0;
 *q=project(m,point(man),95,w);
 return (i<22 && i%11>=6 && (i>=11)==(R(0xe60280)==0xe5fc60))?2:1;
}
// The art keeps the call screen's proportions IN THE PICTURE. One point
// is a call screen unit, sized by the camera. Returns the ground vector of
// one point to the side of a line that runs along u, and optionally the
// ground vector of one point forward. This inverts the flat camera, so a
// chevron keeps its angle going up, sideways or across.
static AUX V unit3(Row *m,V p,V u,V *along){
 if(!m){if(along)*along=scale(u,1.9f);return scale(normal(u),1.9f);}
 float w;
 V screen=project(m,p,Y,&w),v=normal(u);
 V a=derivative(m,screen,w,u),b=derivative(m,screen,w,v);
 float l=max(.001f,len(a)),full=__builtin_sqrtf(dot(a,a)+dot(b,b));
 float k=.67f+1.2f*min(1.2f,full);
 V t=scale(a,1/l);
 if(along)*along=scale(u,k/l);
 // Seen exactly edge on there is no width to keep. Limit the stretch.
 float across=dot(normal(t),b);
 k/=across<0?min(across,-.12f*full):max(across,.12f*full);
 return scale(sub(v,scale(u,dot(b,t)/l)),k);
}
