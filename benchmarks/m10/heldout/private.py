"""Private reference, defect, and black-box checks. Executed only by the container runner."""
SETUP = '''
import sys, types, time, threading, contextlib
def module(name, **kwargs):
    m = types.ModuleType(name)
    vars(m).update(kwargs)
    sys.modules[name] = m

def raises(kind, f, *args):
    try:
        f(*args)
    except kind:
        return
    raise AssertionError("expected failure")

def invoke(f):
    done = threading.Event()
    result = []
    def target():
        try: result.append(f())
        except BaseException as e: result.append(type(e))
        finally: done.set()
    threading.Thread(target=target, daemon=True).start()
    return done, result
'''
CHECKS = {}
def add(name, source, old, new, normal, fault, setup=''):
    assert source.count(old) == 1
    CHECKS[name] = (source, source.replace(old,new), normal, fault, setup)

add('publish', '''
from catalog import snapshot
from notifier import notify
from copy import deepcopy
def publish(keys):
    data={}
    for k in keys:
        if k not in data: data[k]=deepcopy(snapshot(k))
    if len({r for r,p in data.values()})>1: raise ValueError
    actions=[]
    try:
        for k,(r,p) in data.items(): actions.append(notify(k,r,p))
    except Exception:
        for undo in reversed(actions):
            try: undo()
            except Exception: pass
        raise
    return list(data)
''','reversed(actions)','actions','''
assert publish([])==[]
assert publish(iter("aba"))==["a","b"]
assert logs==["a","b","!a","!b"]
''','''
logs.clear()
raises(ValueError,publish,"aq")
assert logs==["a","q"]
logs.clear()
raises(OSError,publish,"abc")
assert logs==["a","b","c","!a","!b","!c","-b","-a"]
assert publish("a")==["a"]
''','''
logs=[]
buf={"x":[None]}
def snap(k):
    logs.append(k)
    buf["x"][0]=k
    return (2 if k=="q" else 1),buf
def note(k,r,p):
    assert p["x"]==[k] and r==1
    logs.append("!"+k)
    if k=="c": raise OSError
    def undo():
        logs.append("-"+k)
        if k=="b": raise ArithmeticError
    return undo
module("catalog",snapshot=snap)
module("notifier",notify=note)
''')

add('plugins','''
from registry import build
from router import swap
def install(specs):
    rows=list(specs)
    if len(set(k.casefold() for k,v in rows))!=len(rows): raise ValueError
    live={}
    try:
        for k,p in sorted(rows,key=lambda x:-x[1]):
            obj=build(k)
            live[k.casefold()]=obj
            obj.start()
        return swap(live)
    except Exception:
        for o in reversed(live.values()):
            try: o.close()
            except Exception: pass
        raise
''','reversed(live.values())','live.values()','''
assert install(iter([("C",1),("B",3),("A",3)]))==42
assert logs==["B","+B","A","+A","C","+C",("b","a","c")]
''','''
logs.clear()
raises(ValueError,install,[("SS",1),(chr(223),2)])
assert not logs
for key in ["X","Y","Z"]:
    logs.clear()
    raises(OSError,install,[("A",2),(key,1)])
    assert logs[-1]=="-A"
    if key!="Y": assert logs[-2]=="-"+key
logs.clear()
assert install([])==42 and logs==[()]
''','''
logs=[]
class Plugin:
    def __init__(self,k):
        self.k=k
        logs.append(k)
        if k=="Y": raise OSError
    def start(self):
        logs.append("+"+self.k)
        if self.k=="X": raise OSError
    def close(self):
        logs.append("-"+self.k)
        if self.k=="X": raise ArithmeticError
def swap(m):
    logs.append(tuple(m))
    if "z" in m: raise OSError
    return 42
module("registry",build=Plugin)
module("router",swap=swap)
''')

add('coalesce','''
from concurrent.futures import Future
import threading
class Flights:
    def __init__(self):
        self.lock=threading.Lock()
        self.live={}
    def get(self,key,load):
        me=threading.get_ident()
        with self.lock:
            leader=key not in self.live
            if leader: self.live[key]=(me,Future())
            owner,f=self.live[key]
            if not leader and owner==me: raise RuntimeError
        if leader:
            try: value=load()
            except BaseException as e:
                with self.lock: del self.live[key]
                f.set_exception(e)
            else:
                with self.lock: del self.live[key]
                f.set_result(value)
        return f.result()
''','f.set_exception(e)','f.set_result(None)','''
f=c.Flights()
def overlap(fail):
    entered=threading.Event()
    release=threading.Event()
    calls=[]
    def load():
        calls.append(1)
        entered.set()
        assert release.wait(2)
        if fail: raise LookupError("oops")
        return calls
    def get():
        try: return f.get(1,load)
        except LookupError as e: return str(e)
    a,x=invoke(get)
    assert entered.wait(1)
    b,y=invoke(get)
    d,z=invoke(lambda:f.get(2,lambda:9))
    assert d.wait(1) and z==[9]
    assert not b.wait(.05)
    release.set()
    assert a.wait(1) and b.wait(1) and calls==[1]
    if fail: assert x==y==["oops"]
    else: assert x[0] is y[0] is calls
overlap(False)
''','''
overlap(True)
raises(RuntimeError,f.get,1,lambda:f.get(1,lambda:1))
assert f.get(1,lambda:3)==3
''')

add('drain','''
from contextlib import contextmanager
from threading import Condition,get_ident
class Gate:
    def __init__(self):
        self.cv=Condition()
        self.closed=False
        self.users={}
    @contextmanager
    def enter(self):
        k=get_ident()
        with self.cv:
            if self.closed: raise RuntimeError
            self.users[k]=self.users.get(k,0)+1
        try: yield
        finally:
            with self.cv:
                self.users[k]-=1
                if not self.users[k]: del self.users[k]
                self.cv.notify_all()
    def close(self):
        with self.cv:
            if get_ident() in self.users: raise RuntimeError
            self.closed=True
            self.cv.wait_for(lambda:not self.users)
''','if self.closed: raise RuntimeError','if False: raise RuntimeError','''
g=c.Gate()
def work():
    with g.enter(): return 1
with g.enter():
    with g.enter():
        done,out=invoke(work)
        assert done.wait(1) and out==[1]
''','''
with g.enter():
    raises(RuntimeError,g.close)
assert work()==1
with contextlib.suppress(LookupError):
    with g.enter(): raise LookupError
late=g.enter()
with g.enter():
    x=invoke(g.close)
    y=invoke(g.close)
    assert not x[0].wait(.06) and not y[0].is_set()
    raises(RuntimeError,late.__enter__)
for d,r in [x,y]: assert d.wait(1) and r==[None]
assert g.close() is None
raises(RuntimeError,work)
''')

add('journal','''
def restore(records,base):
    out=base.copy()
    active={}
    seen=set()
    for op,t,k,d in records:
        if op=="begin" and t not in seen:
            active[t]={}
            seen.add(t)
        elif t not in active: raise ValueError
        elif op=="add":
            changes=active[t]
            changes[k]=changes.get(k,0)+d
        elif op in ("commit","abort"):
            changes=active.pop(t)
            if op=="commit":
                for k,v in changes.items():
                    out[k]=out.get(k,0)+v
                    if out[k]<0: raise ValueError
        else: raise ValueError
    return out
''','t not in seen','t not in active','''
base={"x":3}
a=("begin",1,None,None)
b=("begin",2,None,None)
end=("commit",1,None,None)
log=[a,b,("add",1,"x",-9),("add",2,"x",8),("add",1,"x",7),end]
assert c.restore(iter(log),base)=={"x":1}
assert c.restore(log+[("abort",2,None,None)],base)=={"x":1}
''','''
for bad in [[a,end,a],[end],[a,a],[a,("junk",1,None,0)],[a,("add",1,"x",-4),end]]:
    raises(ValueError,c.restore,bad,base)
assert base=={"x":3}
assert c.restore(log+[("commit",2,None,None)],base)=={"x":9}
''')

add('checkpoint','''
def flush(items,store,send):
    if len(set(k for k,_ in items))!=len(items): raise ValueError
    n=store.load()
    if type(n)!=int or not 0<=n<=len(items): raise ValueError
    for i in range(n,len(items)):
        send(*items[i])
        store.save(i+1)
    return len(items)-n
''','type(n)!=int','not isinstance(n,int)','''
class Store:
    n=0
    def load(self): return self.n
    def save(self,n):
        if n==2 and self.fail=="before": raise OSError
        self.n=n
        if n==2 and self.fail=="after": raise OSError
items=(("a",1),("b",2),("c",3))
s=Store()
s.fail=""
sent={}
assert c.flush(items,s,sent.setdefault)==3 and s.n==3
assert c.flush(items,s,sent.setdefault)==0 and sent==dict(items)
''','''
for mode in ("before","after","send"):
    s.n=0
    s.fail=mode
    sent.clear()
    def send(k,v):
        sent.setdefault(k,v)
        if k=="b" and mode=="send": raise OSError
    raises(OSError,c.flush,items,s,send)
    assert s.n==(2 if mode=="after" else 1) and list(sent)==["a","b"]
    s.fail=""
    assert c.flush(items,s,sent.setdefault)==(1 if mode=="after" else 2)
    assert sent==dict(items)
for s.n in [True,-1,4]: raises(ValueError,c.flush,items,s,sent.setdefault)
s.n=0
raises(ValueError,c.flush,items*2,s,send)
assert s.n==0
''')

add('quantile','''
from collections import deque,Counter
import heapq as h
def medians(stream,width):
    if width<=0: raise ValueError
    q=deque()
    lo=[]
    hi=[]
    dead=Counter()
    n=0
    def prune(heap,sign):
        while heap and dead.get(sign*heap[0]):
            k=sign*h.heappop(heap)
            dead[k]-=1
            if not dead[k]: del dead[k]
    for v in stream:
        q.append(v)
        if not lo or v<=-lo[0]:
            h.heappush(lo,-v)
            n+=1
        else: h.heappush(hi,v)
        if len(q)>width:
            old=q.popleft()
            if old<=-lo[0]: n-=1
            dead[old]+=1
            prune(lo,-1)
            prune(hi,1)
        target=(len(q)+1)//2
        while n>target:
            h.heappush(hi,-h.heappop(lo))
            n-=1
            prune(lo,-1)
        while n<target:
            h.heappush(lo,-h.heappop(hi))
            n+=1
            prune(hi,1)
        if len(lo)+len(hi)>3*width:
            a=sorted(q)
            lo=[-x for x in a[:target]]
            hi=a[target:]
            h.heapify(lo)
            dead.clear()
        if len(q)==width: yield -lo[0]
''','if width<=0','if width<0','''
import random
rng=random.Random(314)
a=[rng.randrange(-20,21) for _ in range(250)]
for w in [1,2,9,20,253]:
    assert list(c.medians(iter(a),w))==[sorted(a[i:i+w])[(w-1)//2] for i in range(len(a)-w+1)]
start=time.process_time()
assert list(c.medians(iter(range(60000)),8001))==list(range(4000,56000))
assert time.process_time()-start<4
''','''
raises(ValueError,lambda:list(c.medians([],0)))
def broken():
    yield 8
    yield 1
    raise OSError
it=c.medians(broken(),2)
assert next(it)==1
raises(OSError,next,it)
assert list(c.medians([4],1))==[4]
''')

add('prefix','''
def routes(entries,lookups):
    end=object()
    root={}
    for key,value in entries:
        t=root
        for ch in key: t=t.setdefault(ch,{})
        if end in t and t[end]!=value: raise ValueError
        t[end]=value
    out=[]
    for key in lookups:
        t=root
        best=root.get(end)
        for ch in key:
            if ch not in t: break
            t=t[ch]
            if end in t: best=t[end]
        out.append(best)
    return out
''','if end in t and','if False and','''
nul=chr(0)
pairs=[("",9),("a",[1]),("a",[1]),("ab",None),("ab"+nul,7),(chr(937),8)]
assert c.routes(iter(pairs),iter(["a","abc","ab"+nul,"",chr(937)]))==[[1],None,7,9,8]
start=time.process_time()
assert c.routes(((str(i)+"/",i) for i in range(20000)),(str(i)+"/x" for i in range(30000)))==list(range(20000))+[None]*10000
assert time.process_time()-start<3
''','''
def forbidden():
    raise AssertionError
    yield
raises(ValueError,c.routes,[("a",None),("a",1)],forbidden())
assert c.routes([],["a"])==[None]
''')

add('patch','''
import re,copy
def upgrade(old,edits):
    def clone(v):
        if isinstance(v,dict): return {k:clone(x) for k,x in v.items()}
        if isinstance(v,list): return [clone(x) for x in v]
        return copy.deepcopy(v)
    out=clone(old)
    for path,want,val in edits:
        if not path.startswith("/") or re.search("~(?![01])",path): raise ValueError
        d=out
        for part in path[1:].split("/"):
            key=part.replace("~1","/").replace("~0","~")
            if not isinstance(d,dict) or key not in d: raise ValueError
            parent,d=d,d[key]
        if d!=want: raise ValueError
        parent[key]=clone(val)
    return out
''','if d!=want','if False','''
v={"":3}
base={"a/b":v,"~1":v}
new=[5]
out=c.upgrade(base,iter([("/a~1b/",3,4),("/a~1b/",4,new),("/~01/",3,8)]))
assert out=={"a/b":{"":[5]},"~1":{"":8}}
new.clear()
assert out["a/b"][""]==[5] and v=={"":3}
''','''
for path in ["/~01/","/missing","/a~1b//q","/~2",""]:
    raises(ValueError,c.upgrade,base,[("/a~1b/",3,7),(path,41,0)])
assert base=={"a/b":{"":3},"~1":{"":3}}
o=c.upgrade(base,[])
o["~1"][""]=0
assert o["a/b"][""]==v[""]==3
''')

add('pages','''
def collect(fetch):
    seen=set()
    history={}
    latest={}
    token=None
    while True:
        if token in seen: raise ValueError
        seen.add(token)
        p=fetch(token)
        if not isinstance(p,dict): raise ValueError
        if set(p)=={"rows","next"}: rows,token=p["rows"],p["next"]
        elif set(p)=={"data","meta"} and isinstance(p["meta"],dict) and set(p["meta"])=={"after"}:
            rows,token=p["data"],p["meta"]["after"]
        else: raise ValueError
        if not isinstance(rows,list) or (token is not None and not isinstance(token,str)): raise ValueError
        for r in rows:
            if not isinstance(r,(list,tuple)) or len(r)!=3: raise ValueError
            k,n,v=r
            if not isinstance(k,str) or type(n)!=int or n<0: raise ValueError
            if (k,n) in history and history[k,n]!=v: raise ValueError
            history[k,n]=v
            if k not in latest or latest[k][1]<n: latest[k]=tuple(r)
        if token is None: return list(latest.values())
''','type(n)!=int','not isinstance(n,int)','''
pages={None:dict(rows=[("z",1,[]),("a",0,3)],next=""),"":dict(data=[["z",2,7]],meta={"after":None})}
assert c.collect(pages.__getitem__)==[("z",2,7),("a",0,3)]
''','''
for bad in [dict(rows=[("x",True,1)],next=None),dict(rows=[],next=None,x=3),
            dict(rows=[("x",1,1),("x",2,2),("x",1,3)],next=None),dict(meta={},data=[])]:
    raises(ValueError,c.collect,lambda t:bad)
calls=[]
def cycle(t):
    assert t not in calls
    calls.append(t)
    return dict(rows=[],next="x")
raises(ValueError,c.collect,cycle)
raises(KeyError,c.collect,{}.__getitem__)
assert len(c.collect(pages.__getitem__))==2
''')
