"""random_steps.py BINARY SEED COUNT [WORKERS]: random aspif in several steps, ours beside the oracle, step by step."""
import random,subprocess,sys,collections,os,re
from concurrent.futures import ThreadPoolExecutor
G=os.environ.get('CLINGO','clingo'); X=os.path.abspath(sys.argv[1]); S=int(sys.argv[2]); N=int(sys.argv[3]); W=int(sys.argv[4]) if len(sys.argv)>4 else 4
# A free or true external that a later rule about itself defines stays external for the oracle (x :- not x), so only false
# ones, as gringo writes them, are defined later.
def make(R):
    out=['asp 1 0 0 incremental']; free={}; known=[]; top=0; minimize=R.random()<.3
    for step in range(R.randint(2,4)):
        new=list(range(top+1,top+1+R.randint(2,5))); top=new[-1]; ext=set(a for a in new if R.random()<.25)
        define=[a for a in new if a not in ext]+[a for a in free if free[a]==2 and R.random()<.5]; free={a:v for a,v in free.items() if a not in define}; allv=known+new
        lits=lambda m:[R.choice([1,1,-1])*a for a in R.sample(allv,min(len(allv),R.randint(0,m)))]
        for _ in range(R.randint(2,9)):
            k=R.random(); h=R.sample(define,min(len(define),1 if k<.6 else 2)) if define and k<.92 else []
            t=1 if k>.7 and h else 0
            if R.random()<.25:
                b=lits(4); w=[R.randint(1,3) for _ in b]; body=[1,R.randint(0,5),len(b)]+[v for p in zip(b,w) for v in p]
            else: b=lits(3); body=[0,len(b)]+b
            if not h and not b: continue
            out.append(' '.join(map(str,[1,t,len(h)]+h+body)))
        for a in ext: free[a]=R.choice([0,1,2,2,2]); out.append('5 %d %d'%(a,free[a]))
        for a in list(free):
            if R.random()<.3 and a not in ext:
                v=R.randint(0,3); out.append('5 %d %d'%(a,v)); 
                free[a]=v
                if v==3: del free[a]
        for a in new: out.append('4 %d x%d 1 %d'%(len('x%d'%a),a,a))
        if minimize:
            b=lits(3); out.append(' '.join(map(str,[2,R.randint(0,1),len(b)]+[v for l in b for v in(l,R.randint(1,4))])))
        if R.random()<.4: b=lits(2); out.append(' '.join(map(str,[6,len(b)]+b)))
        out.append('0'); known+=new
    return '\n'.join(out)+'\n'
def run(c,i):
    p=subprocess.run(['timeout','10']+c+['-V1','-n0','-'],input=i,capture_output=True,text=True); r=[]
    for part in p.stdout.split('Solving...')[1:]:
        l=part.split('\n'); a=[(tuple(sorted(l[i+1].split())),l[i+2] if l[i+2].startswith('Opt') else '') for i in range(len(l)) if l[i].startswith('Answer: ')]
        c=[x[1] for x in a if x[1]]
        r.append(('cost',c[-1]) if c else sorted(a))
    return p.returncode,r,p.stderr[-200:]
def fits(x,y):
    # The oracle stops for good after a step without answers.
    n=len(x[1]); return x[1]==y[1][:n] and n>0 and (n==len(y[1]) or x[1][-1]==[])
def flat(a,k):
    o=['asp 1 0 0']; ext={}; defined=set(); parts=a.split('\n0\n')
    for i,p in enumerate(parts[:k+1]):
        for l in p.split('\n'):
            w=l.split()
            if not w or w[0]=='asp': continue
            if w[0]=='5': ext[w[1]]=w[2]
            elif w[0]=='6':
                if i==k: o+=['1 0 0 0 1 %d'%-int(v) for v in w[2:]]
            else: o.append(l)
            if w[0]=='1': defined|=set(w[3:3+int(w[2])])
    for e,v in ext.items():
        if e not in defined and v in '01': o.append('1 %d 1 %s 0 0'%(v=='0',e))
    return '\n'.join(o)+'\n0\n'
def rules_of(f):
    R=[]; C={}; names={}
    for l in f.split('\n')[1:]:
        w=l.split()
        if not w: continue
        if w[0]=='4': names[w[2]]=int(w[-1])
        if w[0]=='2': C.setdefault(-int(w[1]),[]).extend((int(w[i]),int(w[i+1])) for i in range(3,len(w),2))
        if w[0]!='1': continue
        v=list(map(int,w[1:])); h=v[2:2+v[1]]; b=v[2+v[1]:]
        R.append((v[0],h,[(x,1) for x in b[2:]],b[1]) if b[0]==0 else (v[0],h,list(zip(b[3::2],b[4::2])),b[1]))
    return R,C,names
def is_model(P,H,T):
    for t,h,b,m in P:
        if sum(w for p,x,w in b if (x&H if p else not x&T))<m: continue
        if t:
            if (h&T)&~H: return False
        elif not h&H: return False
    return True
def is_stable(R,T):
    "T: set of all true atoms. Only what T supports is kept, so that few rules are left for the loop over subsets."
    A=sorted(T); I={a:1<<i for i,a in enumerate(A)}; P=[]
    for t,h,b,m in R:
        fixed=sum(w for x,w in b if x<0 and -x not in T)
        P.append((t,sum({I[x] for x in h if x in I}),[(True,I[x],w) for x,w in b if x>0 and x in I],m-fixed))
    full=(1<<len(A))-1
    if not is_model(P,full,full): return False
    P=[p for p in P if p[3]<=sum(w for _,_,w in p[2])]; H=(full-1)&full
    while full:
        if is_model(P,H,full): return False
        if H==0: return True
        H=(H-1)&full
    return True
def sets(f,c):
    p=subprocess.run(['timeout','20']+c+['-V1','-n0','--opt-mode=ignore','-'],input=f,capture_output=True,text=True).stdout.split('\n')
    return {tuple(sorted(p[i+1].split())) for i in range(len(p)) if p[i].startswith('Answer: ')}
def explain(f,result):
    """'' if what the solver said of the step holds by definition: answers that only one of the two has are looked at one by one."""
    R,C,names=rules_of(f); ours=sets(f,[X,'run']); theirs=sets(f,[G,'--mode=clasp'])|sets(f,[G,'--mode=clasp','--eq=0'])
    atoms=lambda t:{names[n] for n in t}
    for t in ours-theirs:
        if not is_stable(R,atoms(t)): return 'not stable %s'%(t,)
    for t in theirs-ours:
        if is_stable(R,atoms(t)): return 'missing %s'%(t,)
    if result and result[0]=='cost':
        cost=lambda T:[sum(w for l,w in C[p] if (l>0)==(abs(l) in T)) for p in sorted(C)]
        best=min((cost(atoms(t)) for t in ours),default=None); said=list(map(int,result[1].split()[1:]))
        return '' if said==best else 'cost %s, not %s'%(said,best)
    return '' if {t for t,_ in result}==ours else 'the steps say %d answers, all at once %d'%(len(result),len(ours))
def crosses(a,k):
    "Whether atoms that different steps define depend on each other through positive bodies."
    E={}; step={}
    for i,p in enumerate(a.split('\n0\n')[:k+1]):
        for l in p.split('\n'):
            if l[:2]=='1 ':
                for _,h,b,_ in rules_of('x\n'+l)[0]:
                    for x in h: step[x]=i; E.setdefault(x,set()).update(y for y,_ in b if y>0)
    def reach(x):
        seen=set(); todo=[x]
        while todo:
            for y in E.get(todo.pop(),()):
                if y not in seen: seen.add(y); todo.append(y)
        return seen
    N={x:reach(x) for x in E}
    return any(y in N and x in N[y] and step[x]!=step[y] for x in N for y in N[x])
def one(s):
    a=make(random.Random(s)); y=run([X,'run'],a); x=run([G,'--mode=clasp'],a)
    if fits(x,y): return s,'ok',''
    for k in range(len(y[1])):
        f=flat(a,k)
        if y[1][k:k+1]==run([G,'--mode=clasp'],f)[1]: continue
        why=explain(f,y[1][k])
        if why: return s,'cycle-through-steps' if why[:3] in('the','cos') and crosses(a,k) else 'DIFFERENT',why
    return s,'ours-as-definition',''
if __name__=='__main__':
    c=collections.Counter(); shown=0; n=0
    with ThreadPoolExecutor(W) as ex:
        for s,b,o in ex.map(one,range(S*1000000,S*1000000+N)):
            c[b]+=1
            if b=='DIFFERENT' and shown<4: print(s,b,o[:1200]); shown+=1
    print(dict(c))
