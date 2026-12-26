"""random_shows.py ORACLE BINARY SEED COUNT: random incremental programs whose #show terms come back in later steps. Compares
all answers, those projected to what is shown, and the last consequences of each call."""
import random,subprocess,sys,json,collections
from concurrent.futures import ThreadPoolExecutor
ORACLE,BINARY=sys.argv[1:3]; S,N=int(sys.argv[3]),int(sys.argv[4])
def make(R):
    n=R.randint(1,2); L=['#include <incmode>.','#const imin=%d.'%R.randint(3,4),'#const imax=%d.'%R.randint(3,5),'d(1..%d).'%n]
    L.append(R.choice(['{p(X) : d(X)}.','1{p(X) : d(X)}1.','{p(1)}. p(2) :- not p(1).'])); 
    T=['x','p(X)','f(X)','x','p(1)','(X,1)','f(1)']
    def cond(step):
        c=[]
        for _ in range(R.randint(0,2)):
            c.append(R.choice(['','','not ','not not '])+R.choice(['p(X)','p(1)']+(['q(X,t)','q(X,t-1)','q(1,t)','s(t)'] if step else ['e'])))
        return ', '.join(['d(X)']+c)
    def shows(step,k):
        for _ in range(k):
            t=''
            if step and R.random()<.4: t=', t%s%d'%(R.choice(['=','>','<','!=']),R.randint(1,3))
            L.append('#show %s : %s%s.'%(R.choice(T),cond(step),t))
    if R.random()<.4: L.append('#external e. [%s]'%R.choice(['true','false','free']))
    shows(False,R.randint(0,2)); L.append('#program step(t).')
    L.append(R.choice(['{q(X,t) : d(X)}.','{q(X,t)} 1 :- p(X).','q(X,t) :- d(X), not q(X,t-1), p(X).','{q(1,t)}. :- q(1,t), q(1,t-1).']))
    if R.random()<.5: L.append(R.choice(['s(t) :- q(X,t).','{s(t)} :- t=2.','s(t).','s(t) :- p(1), t>1.']))
    shows(True,R.randint(1,3))
    if R.random()<.5: L.append('#program check(t).'); shows(True,1); L.append(R.choice([':- query(t), q(1,t), p(1).','#show x : query(t).']))
    if R.random()<.6: L.append('#show %s.'%R.choice(['p/1','s/1','q/2','']))
    return '\n'.join(L)+'\n'
def ask(b,o,p):
    r=subprocess.run(['timeout','5']+b+['--outf=2']+o+['-'],input=p,capture_output=True,text=True)
    if r.returncode in(65,124): return r.returncode
    calls=json.loads(r.stdout)['Call']; w=[[tuple(sorted(a['Value'])) for a in c.get('Witnesses',[])] for c in calls]
    if '-e' in o: return [c[-1:] for c in w]
    return [sorted(c) for c in w]
def one(k):
    p=make(random.Random(S*1000003+k)); out=[]
    for o in(['0'],['0','--project=show'],['-e','brave','0'],['-e','cautious','0']):
        a=ask([ORACLE],o,p); b=ask([BINARY,'run'],o,p)
        if a==124: out.append((o,'skip'))
        else: out.append((o,'error' if a==65==b else 'same' if a==b else 'DIFF'))
    return p,out
n=collections.Counter(); shown=0
with ThreadPoolExecutor(4) as ex:
    for p,out in ex.map(one,range(N)):
        for o,r in out:
            n[' '.join(o)+' '+r]+=1
            if r=='DIFF' and shown<3: shown+=1; print('----',o); print(p)
print(dict(n))
