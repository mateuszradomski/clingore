"""random_joins.py ORACLE BINARY SEED COUNT: random rules whose bodies join atoms through equations, nested terms, differences and
intervals, on facts with numbers, large numbers, constants and terms. All answers have to be the same. ORACLE may be an earlier
build ("clingore run"): where equations contradict each other or wrap around, clingo itself infers other bounds."""
import random,subprocess,sys,json,os
from concurrent.futures import ThreadPoolExecutor
ORACLE,BINARY=[a.split() for a in sys.argv[1:3]]; S,N=int(sys.argv[3]),int(sys.argv[4])
SMALL=[0,1,1,2,2,3,4]; ODD=['a','b','-a','2147483647','-2147483648','"s"','f(1)','(1,2)','#inf']
def value(R,d=0):
    k=R.random()
    if k<.62 or d>2: return str(R.choice(SMALL))
    if k<.7: return R.choice(ODD)
    if k<.85: return '(%s,%s)'%(value(R,d+1),value(R,d+1))
    return '%s(%s)'%(R.choice('fg'),value(R,d+1))
def pattern(R,V,d=0):
    k=R.random()
    if k<.6 or d>1: return R.choice(V)
    if k<.7: return value(R,1)
    if k<.88: return '(%s,%s)'%(pattern(R,V,d+1),pattern(R,V,d+1))
    if k<.94: return '%s(%s)'%(R.choice('fg'),pattern(R,V,d+1))
    return '%s%s%d'%(R.choice(V),R.choice('+-'),R.choice([1,2,2147483647]))
def total(R,V):
    k=R.random()
    if k<.5: return '%s%s%s'%(R.choice(V),R.choice('+-'),R.choice(V))
    if k<.6: return '%s-%s+%s'%tuple(R.choice(V) for _ in '123')
    if k<.7: return '%s-(%s-%s)'%tuple(R.choice(V) for _ in '123')
    if k<.8: return '-%s'%R.choice(V)
    if k<.9: return '%s-%d'%(R.choice(V),R.choice(SMALL))
    return R.choice(['|%s|','2*%s','%s/2','%s'])%R.choice(V)
def goals(R,V,n):
    G=[]
    for _ in range(n):
        k=R.random()
        if k<.55: p,a=R.choice([('p',2),('q',3),('s',1),('c',2)]); G.append('%s(%s)'%(p,','.join(pattern(R,V) for _ in range(a))))
        elif k<.68: G.append('%s=%s'%(R.choice(V),pattern(R,V)))
        elif k<.84: G.append('%s=%s'%(R.choice(V+[total(R,V)]),total(R,V)))
        elif k<.9: G.append('%s=%d..%d'%(R.choice(V),R.randint(-1,2),R.randint(1,5)))
        elif k<.95: G.append('%s%s%s'%(R.choice(V),R.choice(['<','!=','<=']),R.choice(V)))
        else: G.append('not p(%s,%s)'%(R.choice(V),R.choice(V)))
    return G
def rule(R,i):
    V=list('XYZWU')[:R.randint(2,5)]; g=goals(R,V,R.randint(2,5)); bound=[v for v in V if any(v in x for x in g)] or ['1']
    k=R.random()
    if k<.75: return 'r%d(%s) :- %s.'%(i,','.join(bound),', '.join(g))
    if k<.9: return 'r%d(N) :- N = #count { %s : %s }.'%(i,','.join(bound),', '.join(g))
    return 't%d(%s) :- s(X), %s : %s.'%(i,'X',R.choice(['p(X,Y)','s(Y)']),', '.join(g+['p(Y,_)']))
def make(R):
    F=[]
    for p,a,n in (('p',2,R.randint(3,25)),('q',3,R.randint(3,30)),('s',1,R.randint(2,8))):
        F+=['%s(%s).'%(p,','.join(value(R) for _ in range(a))) for _ in range(n)]
    F.append('1 { c(X,Y) : p(X,Y) } 1.' if R.random()<.2 else 'c(X,Y) :- p(X,Y), X != Y.')
    if R.random()<.3: F.append('p(X,Y) :- %s, p(X,Z), p(Z,Y).'%R.choice(['s(X)','q(X,Y,Z)','s(Y)']))
    return F,[rule(R,i) for i in range(12)]
def run(command,program):
    try: o=subprocess.run(command+['0','--outf=2'],input=program,capture_output=True,text=True,timeout=5)
    except subprocess.TimeoutExpired: return 'timeout'
    if o.returncode not in (10,20,30): return 'error'
    return sorted(sorted(w.get('Value',[])) for w in json.loads(o.stdout)['Call'][0].get('Witnesses',[]))
def one(i):
    R=random.Random(S*1000003+i); F,rules=make(R); kept=[]; same=errors=0
    # One unsafe rule would hide all others, so each is asked for alone, and then those that work together.
    for r in rules:
        text='\n'.join(F+[r]); a=run(ORACLE,text)
        if a=='error':
            errors+=1
            if 'clingore' in ORACLE[0] and run(BINARY,text)!='error': return i,text,0,errors
        elif a=='timeout': pass
        else: kept.append(r)
    text='\n'.join(F+kept); a=run(ORACLE,text); b=run(BINARY,text)
    if a!=b:
        for r in kept:
            if run(ORACLE,'\n'.join(F+[r]))!=run(BINARY,'\n'.join(F+[r])): return i,'\n'.join(F+[r]),0,errors
        return i,text,0,errors
    return i,None,len(kept),errors
good=unsafe=0; bad=[]
with ThreadPoolExecutor(4) as pool:
    for i,text,kept,errors in pool.map(one,range(N)):
        good+=kept; unsafe+=errors
        if text: bad.append(i); print('--- differs, program',i,'\n'+text) if len(bad)<4 else None
print('%d rules the same, %d refused, %d programs differ'%(good,unsafe,len(bad)))
