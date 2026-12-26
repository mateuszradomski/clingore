"""The semantics that DESIGN.md states, by brute force, against a solver as a black box, on random ground programs.
Usage: stable_by_definition.py SEED COUNT all|body SHOWN_MAX SOLVER [OPTIONS ..], for example
    stable_by_definition.py 1 1000 all 3 oracle/clingo -Wnone
T is an answer when all rules hold at (T, T), and at no (H, T) with H a proper subset of T. `not` looks at T only."""
import random,subprocess,sys,itertools
SOLVER=sys.argv[5:]; A='abcd'
R=random.Random(int(sys.argv[1])); N=int(sys.argv[2]); mode=sys.argv[3]; SHOWN=int(sys.argv[4])
ops={'<':lambda x,y:x<y,'<=':lambda x,y:x<=y,'>':lambda x,y:x>y,'>=':lambda x,y:x>=y,'=':lambda x,y:x==y,'!=':lambda x,y:x!=y}
INF=10**9
def lit(): return ('not '*R.choice([0,0,0,1,1,2]) , R.choice(A))
def ltxt(l): return l[0]+l[1]
def lev(l,H,T): return l[1] in H if l[0]=='' else (l[1] not in T if l[0]=='not ' else l[1] in T)
def agg(neg=True):
    f=R.choice(['sum','count','min','max','sum+']); n=R.randint(1,4)
    es=[(R.randint(-2,3),R.randint(0,2),[lit() for _ in range(R.choice([0,1,1,1,2]))]) for _ in range(n)]
    return (R.choice(['','','','not ','not not ']) if neg else '',f,es,R.choice(list(ops)),R.randint(-2,4))
def atxt(g): return '%s#%s{%s}%s%d'%(g[0],g[1],';'.join('%d,%d:%s'%(w,t,','.join(map(ltxt,c))) for w,t,c in g[2]),g[3],g[4])
def aval(g,H,T):
    s={(w,t) for w,t,c in g[2] if all(lev(l,H,T) for l in c)}
    f=g[1]; ws=[w for w,_ in s]
    v=sum(ws) if f=='sum' else len(s) if f=='count' else min(ws,default=INF) if f=='min' else max(ws,default=-INF) if f=='max' else sum(w for w in ws if w>0)
    return ops[g[3]](v,g[4])
def aev(g,H,T):
    if g[0]=='not ': return not aval(g,T,T)
    if g[0]=='not not ': return aval(g,T,T)
    return aval(g,T,T) and aval(g,H,T)
def cond(): return ('C',lit(),[lit() for _ in range(R.choice([1,1,2]))])
def ctxt(c): return ltxt(c[1])+':'+','.join(map(ltxt,c[2]))
def cev1(c,H,T): return (not all(lev(l,H,T) for l in c[2])) or lev(c[1],H,T)
def cev(c,H,T): return cev1(c,H,T) and cev1(c,T,T)
def rule():
    k=R.random(); hk=R.choice(['n','n','n','c','','d'] + (['A','B'] if mode!='body' else []))
    if hk=='n': h=[('C',('',R.choice(A)),[])]
    elif hk=='': h=[]
    elif hk=='d': h=[('C',lit() if mode!='body' else ('',R.choice(A)),[lit()] if R.random()<.3 and mode!='body' else []) for _ in range(2)]
    elif hk=='c': h=[(('',R.choice(A)),[lit()] if R.random()<.2 else []) for _ in range(R.randint(1,3))]
    elif hk=='B': h=(R.randint(0,1),R.randint(1,2),[(('',R.choice(A)),[lit()] if R.random()<.3 else []) for _ in range(R.randint(1,3))])
    else: h=(R.choice(['sum','count','min','max']),[(R.randint(-1,2),R.randint(0,1),lit(),[lit()] if R.random()<.3 else []) for _ in range(R.randint(1,3))],R.choice(list(ops)),R.randint(-1,2))
    b=[]
    for _ in range(R.choice([0,1,1,2,2])):
        x=R.random()
        b.append(('L',lit()) if x<.5 else ('G',agg()) if x<.85 else cond())
    return hk,h,b
def htxt(k,h):
    j=lambda l,c: ltxt(l)+(':'+','.join(map(ltxt,c)) if c else '')
    if k in('n','d',''): return ';'.join(j(c[1],c[2]) for c in h) or '#false'
    if k=='c': return '{%s}'%';'.join(j(*e) for e in h)
    if k=='B': return '%d{%s}%d'%(h[0],';'.join(j(*e) for e in h[2]),h[1])
    return '#%s{%s}%s%d'%(h[0],';'.join('%d,%d:%s'%(w,t,j(l,c)) for w,t,l,c in h[1]),h[2],h[3])
def rtxt(r): return htxt(r[0],r[1])+':-'+';'.join(ltxt(b[1]) if b[0]=='L' else atxt(b[1]) if b[0]=='G' else ctxt(b) for b in r[2])+'.'
def bev(b,H,T): return lev(b[1],H,T) if b[0]=='L' else aev(b[1],H,T) if b[0]=='G' else cev(b,H,T)
def disj1(h,H,T): return any(all(lev(l,T,T) for l in c[2]) and lev(c[1],T,T) and (lev(c[1],H,T) or not all(lev(l,H,T) for l in c[2])) for c in h)
def choice(es,H,T): # cond -> (a or not a), at both
    f=lambda H:all((not all(lev(x,H,T) for x in c)) or lev(l,H,T) or not lev(l,T,T) for l,c in es)
    return f(H) and f(T)
def hev(k,h,H,T):
    if k in('n','d',''): return disj1(h,H,T)
    if k=='c': return choice(h,H,T)
    if k=='B':
        g=lambda H:h[0]<=len({l for l,c in h[2] if lev(l,H,T) and all(lev(x,H,T) for x in c)})<=h[1]
        return choice(h[2],H,T) and g(T)
    es=[(l,c) for _,_,l,c in h[1]]
    g=('',h[0],[(w,t,c+[l]) for w,t,l,c in h[1]],h[2],h[3])
    return choice(es,H,T) and aev(g,T,T)
def rev(r,H,T):
    f=lambda H:(not all(bev(b,H,T) for b in r[2])) or hev(r[0],r[1],H,T)
    return f(H) and f(T)
def subsets(s): return [frozenset(c) for n in range(len(s)+1) for c in itertools.combinations(sorted(s),n)]
def stable(P):
    out=set()
    for T in subsets(A):
        if all(rev(r,T,T) for r in P) and not any(H!=T and all(rev(r,H,T) for r in P) for H in subsets(T)): out.add(T)
    return out
bad=0
for i in range(N):
    P=[rule() for _ in range(R.randint(2,5))]; src='\n'.join(map(rtxt,P))
    r=subprocess.run(SOLVER+['0','-V0'],input=src,capture_output=True,text=True,timeout=20)
    if r.returncode not in(10,20,30): print('ERR',r.returncode,src,r.stderr); continue
    lines=r.stdout.split('\n'); got=[]
    for l in lines:
        if l in('SATISFIABLE','UNSATISFIABLE'): break
        got.append(frozenset(l.split()))
    if r.returncode==20: got=[]
    w=stable(P)
    if set(got)!=w or len(got)!=len(w):
        bad+=1
        if bad<=SHOWN: print(src,'\n solver',sorted(map(sorted,got)),'\n def   ',sorted(map(sorted,w)),'\n')
print('programs',N,'different',bad)
sys.exit(bad>0)
