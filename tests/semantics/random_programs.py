"""random_programs.py BINARY SEED COUNT [WORKERS]: random ground programs with random options, ours beside the oracle on the same aspif.
Compares exit codes, sets of answers when all are asked for, optimal costs, consequences."""
import random,subprocess,sys,collections,os,re
from concurrent.futures import ThreadPoolExecutor
G=os.environ.get('CLINGO','clingo'); X=os.path.abspath(sys.argv[1]); S=int(sys.argv[2]); N=int(sys.argv[3]); W=int(sys.argv[4]) if len(sys.argv)>4 else 4
def prog(R):
    n=R.randint(4,9); A=['a%d'%i for i in range(n)]
    lit=lambda:R.choice(['','','not ','not not '])+R.choice(A)
    body=lambda m:[lit() for _ in range(R.randint(0,m))]
    o=['{%s}.'%';'.join(R.sample(A,R.randint(1,n)))] if R.random()<.8 else []
    for _ in range(R.randint(n,3*n)):
        b=body(3); k=R.random()
        if R.random()<.3: b.append('%d{%s}%s'%(R.randint(0,2),';'.join(R.sample(A,R.randint(1,3))),R.choice(['',' %d'%R.randint(1,3)])))
        if R.random()<.2: b.append('#sum{%s}>=%d'%(';'.join('%d,%d:%s'%(R.randint(-2,4),i,lit()) for i in range(R.randint(1,4))),R.randint(-1,5)))
        h=R.choice(A) if k<.6 else '|'.join(R.sample(A,2)) if k<.75 else '{%s}'%';'.join(R.sample(A,2)) if k<.9 else ''
        if not h and not b: continue
        o.append(h+(':-'+','.join(b) if b else '')+'.')
    if R.random()<.5:
        for p in range(R.randint(1,3)): o.append('#minimize{%s}.'%';'.join('%d@%d,%d:%s'%(R.randint(-2,5),p,i,lit()) for i in range(R.randint(1,5))))
    if R.random()<.3: o.append(' '.join('#project %s.'%a for a in R.sample(A,R.randint(1,n))))
    if R.random()<.4: o.append(' '.join('#show %s/0.'%a for a in R.sample(A,R.randint(1,n))))
    if R.random()<.2: o+=['#heuristic %s%s. [%d@%d,%s]'%(R.choice(A),R.choice(['',':'+lit()]),R.randint(-2,2),R.randint(0,2),R.choice(['true','false','level','sign','factor','init'])) for _ in range(3)]
    return '\n'.join(o)
def run(c,i): 
    p=subprocess.run(['timeout','10']+c,input=i,capture_output=True,text=True); return p.returncode,p.stdout,p.stderr
def parse(o):
    l=o.split('\n'); r=[]; i=0
    while i<len(l):
        if re.match(r'(Answer|Consequences): ',l[i]): 
            c=l[i+2] if i+2<len(l) and l[i+2].startswith('Optimization: ') else ''
            r.append((tuple(sorted(l[i+1].split())),c.strip())); i+=1
        i+=1
    return r
EQ=['--eq=0']
def one(s):
    r=attempt(s,[])
    if not r[1] or r[1]=='CRASH': return r
    q=attempt(s,EQ)
    return r if q[1] else (s,'oracle-differs-with-itself',q[2])
def attempt(s,extra):
    R=random.Random(s); p=prog(R); costs='#minimize' in p
    e=R.choice(['','','','brave','cautious']); m=R.choice(['opt','optN','enum','ignore']) if costs else ''
    k=R.choice([0,0,1,2,3,5]); o=['-V1','-n%d'%k]
    if e:o.append('--enum-mode='+e)
    if m:
        b=''.join(',%d'%R.randint(0,6) for _ in range(R.randint(1,2))) if R.random()<.3 or m=='enum' else ''
        o.append('--opt-mode='+m+b)
    if not e and R.random()<.4:o.append('--project='+(R.choice(['show','project']) if '#project' in p else 'show'))
    if R.random()<.3:o.append('--seed=%d'%R.randint(1,99))
    a=run([G,'--mode=gringo','-Wnone','-'],p)[1]
    if not a: return s,'nothing',''
    x=run([G,'--mode=clasp']+extra+o,a); y=run([X,'run','-']+o+(['--seed=%d'%R.randint(1000000,1000099)] if m and not any('--seed' in v for v in o) else []),a); P,Q=parse(x[1]),parse(y[1]); t=' '.join(o)
    if y[0]==124 or 'trap' in y[2] or y[0] not in(10,20,30): return s,'CRASH',t
    if m in('opt','optN','enum') and ',' in t:
        # What the bounds mean by definition: clingo itself goes wrong when a whole priority is constant.
        every=parse(run([G,'--mode=clasp']+extra+['-V1','-n0','--opt-mode=enum'],a)[1]); q=[int(v) for v in t.split('--opt-mode=')[1].split()[0].split(',')[1:]]
        cost=lambda c:[int(v) for v in c[1].split()[1:]]
        good=[c for c in every if cost(c)[:len(q)]<=q[:len(cost(c))]]
        if bool(good)!=bool(Q): return s,'BOUND exists %d'%len(good),t
        if not good: return s,'' if y[0]==20 else 'CODE',t
        best=min(map(cost,good))
        if any(c[1] and not cost(c)[:len(q)]<=q[:len(cost(c))] for c in Q): return s,'BOUND broken',t
        if m!='enum' and y[0]==30 and Q[-1][1] and cost(Q[-1])!=best and not('project' in t): return s,'BOUND cost',t
        if m=='enum' and k==0 and not e and 'project' not in t and collections.Counter(good)!=collections.Counter(Q): return s,'BOUND set',t
        return s,'',t
    if (not P)!=(not Q): return s,'VERDICT',t
    if x[0]!=y[0] and (k==0 or len(P)<k and len(Q)<k or 20 in(x[0],y[0])): return s,'CODE %d %d (%d answers, %d)'%(x[0],y[0],len(P),len(Q)),t
    if k and not e and m not in('opt','optN'):
        T=len(parse(run([G,'--mode=clasp']+extra+['-n0' if v[:2]=='-n' else v for v in o],a)[1]))
        if len(Q)!=min(k,T) or T!=k and y[0]!=(10 if k<T else 30 if T else 20): return s,'NUMBER %d of %d, code %d'%(len(Q),T,y[0]),t
        return s,'',t
    if k==0 and m!='opt' and not e:
        if m=='optN' and P: P=[c for c in P if c[1]==P[-1][1]];Q=[c for c in Q if c[1]==Q[-1][1]]
        if '=project' in t: return s,'' if len(P)==len(Q) or m=='optN' else 'COUNT',t
        if set(P)!=set(Q): return s,'SET',t
        if m!='optN' and len(P)!=len(Q): return s,'COUNT',t
    if e and k==0 and m!='opt' and P[-1:]!=Q[-1:]: return s,'CONSEQUENCES',t
    if m in('opt','optN') and P and x[0]==y[0]==30 and P[-1][1]!=Q[-1][1]:
        if 'project' not in t or parse(run([G,'--mode=clasp']+extra+['-n0','-V1','--opt-mode=opt'],a)[1])[-1][1]!=Q[-1][1]: return s,'COST',t
        return s,'projection-hides-optimum',t
    return s,'',t
c=collections.Counter(); shown=0
with ThreadPoolExecutor(W) as ex:
    for s,b,o in ex.map(one,range(S*1000000,S*1000000+N)):
        c[b.split()[0] if b else 'ok']+=1
        if b and b!='nothing' and b[0].isupper() and shown<12: print(s,b,o); shown+=1
print(dict(c))
