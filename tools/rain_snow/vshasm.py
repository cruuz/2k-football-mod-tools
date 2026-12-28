"""Small NV2A vertex program assembler.  One line = one instruction; 'mac ; ilu' = a pair.  Operands: r0-r12, v0-v15, c0-c191, swizzle, '-'."""
import re,struct
MAC={n:i for i,n in enumerate('NOP MOV MUL ADD MAD DP3 DPH DP4 DST MIN MAX SLT SGE ARL'.split())}
ILU={n:i for i,n in enumerate('NOP MOV RCP RCC RSQ EXP LOG LIT'.split())}
OUT={'oPos':0,'oD0':3,'oD1':4,'oFog':5,'oPts':6,'oT0':9,'oT1':10}
SL={'MOV':'A','MUL':'AB','ADD':'AC','MAD':'ABC','DP3':'AB','DPH':'AB','DP4':'AB','MIN':'AB','MAX':'AB','SLT':'AB','SGE':'AB','ARL':'A'}
def opnd(s):
    s=s.strip(); neg=s[0]=='-'; s=s.lstrip('-'); n,_,q=s.partition('.')
    q=q or 'xyzw'; q=q+q[-1]*(4-len(q)); return neg,['xyzw'.index(c) for c in q],n[0],int(n[1:])
def dest(s):
    n,_,m=s.strip().partition('.'); m=m or 'xyzw'; return n,sum(8>>'xyzw'.index(c) for c in m)
def asm(text):
    out=[]; lines=[l.split('#')[0].strip() for l in text.splitlines()]; lines=[l for l in lines if l]
    for li,l in enumerate(lines):
        w=[0,0,0,0]
        def put(i,s,n,v): 
            assert 0<=v<1<<n,(l,v); w[i]|=v<<s
        parts=[p.strip() for p in l.split(';')]; res={}; cs=set(); vs=set(); src={}
        for k,p in enumerate(parts):
            op,rest=p.split(None,1); a=[x for x in rest.split(',')]; d=dest(a[0]); s=[opnd(x) for x in a[1:]]
            isilu=(k==1) or op in('RCP','RCC','RSQ','EXP','LOG','LIT') 
            slots='C' if isilu else SL[op]; assert len(slots)==len(s),l
            put(1,*( (25,3,ILU[op]) if isilu else (21,4,MAC[op]) ))
            for x,o in zip(slots,s):
                assert x not in src or src[x]==o,('slot clash',l); src[x]=o
                if o[2]=='c': cs.add(o[3])
                if o[2]=='v': vs.add(o[3])
            n,m=d
            if n in OUT:
                assert 'o' not in res,l; res['o']=1; put(3,12,4,m); put(3,11,1,1); put(3,3,8,OUT[n]); put(3,2,1,int(isilu))
            else:
                r=int(n[1:]); assert n[0]=='r' and r<12,l
                if isilu:
                    if len(parts)==2: assert r==1,('paired ILU writes r1',l)
                    else: put(3,20,4,r)
                    put(3,16,4,m)
                else: put(3,20,4,r); put(3,24,4,m)
        assert len(cs)<2 and len(vs)<2,('one c, one v',l)
        put(1,13,8,cs.pop() if cs else 0); put(1,9,4,vs.pop() if vs else 0)
        if 'o' not in res: put(3,11,1,1); put(3,3,8,0xff)
        for x,(i,b) in dict(A=(2,26),B=(2,11),C=(3,28)).items():
            if x not in src: put(i,b,2,2)
        N={'r':1,'v':2,'c':3}
        for x,(neg,q,t,r) in src.items():
            rr=r if t=='r' else 0
            if x=='A': put(1,8,1,neg); [put(1,b,2,c) for b,c in zip((6,4,2,0),q)]; put(2,28,4,rr); put(2,26,2,N[t])
            if x=='B': put(2,25,1,neg); [put(2,b,2,c) for b,c in zip((23,21,19,17),q)]; put(2,13,4,rr); put(2,11,2,N[t])
            if x=='C': put(2,10,1,neg); [put(2,b,2,c) for b,c in zip((8,6,4,2),q)]; put(2,0,2,rr>>2); put(3,30,2,rr&3); put(3,28,2,N[t])
        if li==len(lines)-1: put(3,0,1,1)
        out.append(tuple(w))
    return out
