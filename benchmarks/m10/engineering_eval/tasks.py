"""Private-to-model acceptance probes. Each task receives only its contract."""
TASKS = {
"frame": ("Implement decode(chunks, limit) for a stream of two-byte big-endian length-prefixed frames. Accept arbitrary fragmentation and empty frames. Return list of bytes; reject truncated input or oversized declared length with ValueError. One pass over chunks.", r"""
assert decode(iter([b'\x00',b'\x02a',b'b\x00\x00']),2)==[b'ab',b'']
assert decode([],0)==[]
for stream in ([b'\x00'],[b'\x00\x02a'],[b'\x01\x00']):
    rejects(lambda:decode(stream,2))
"""),
"watermark": ("Implement advance(committed, arrivals). Offsets up to committed were already processed. Return (largest contiguous committed offset, sorted unique remaining out-of-order offsets). Handle duplicates, stale events and arbitrary arrival order without scanning absent offsets.", """
assert advance(3,iter([8,6,5,6,3,4,11,11]))==(6,[8,11])
assert advance(-1,[1,0,4])==(1,[4])
assert advance(0,[10**12])==(0,[10**12])
"""),
"dependencies": ("Implement waves(graph) for a mapping node -> iterable of prerequisites. Return sorted execution waves (list of lists); all currently ready nodes belong to the same wave. Include prerequisite-only nodes and reject any cycle with ValueError. Duplicate prerequisites count once.", """
assert waves({'a':['b','b'],'c':['d'],'e':['c','a']})==[['b','d'],['a','c'],['e']]
assert waves({})==[]
rejects(lambda:waves({'a':['a']}))
rejects(lambda:waves({'x':[],'a':['b'],'b':['a']}))
"""),
"migration": ("Implement migrate(conn) for SQLite table items(id INTEGER PRIMARY KEY, name TEXT). Add a unique index on name and record version 1 in versions(v INTEGER PRIMARY KEY) atomically. Create versions if absent. Repeated calls succeed. On duplicate names propagate sqlite3.IntegrityError and leave schema unchanged. Preserve caller's uncommitted work and transaction ownership on success or failure.", """
import sqlite3
c=sqlite3.connect(':memory:')
c.execute('create table items(id integer primary key,name text)')
c.executemany('insert into items(name) values(?)',[('x',),('x',)])
try: migrate(c)
except sqlite3.IntegrityError: pass
else: raise AssertionError('duplicate accepted')
assert c.in_transaction and c.execute('select count(*) from items').fetchone()==(2,)
assert c.execute("select count(*) from sqlite_master where name='versions'").fetchone()==(0,)
c.execute('delete from items where id=2')
migrate(c); migrate(c)
assert c.execute('select v from versions').fetchall()==[(1,)]
assert c.in_transaction
c.rollback()
assert c.execute('select count(*) from items').fetchone()==(0,)
"""),
"backpressure": ("Implement async collect(inputs, fn, limit). Call async fn(x) once per input, with at most limit active and concurrent progress when possible. Preserve input order in returned list. Reject limit<1 with ValueError. On worker failure propagate it only after canceling and awaiting all active siblings.", """
import asyncio
async def check():
    active=peak=0
    async def job(x):
        nonlocal active,peak
        active+=1;peak=max(peak,active)
        try:
            await asyncio.sleep(.01 if x==1 else .03)
            if x==1:raise LookupError
            return x*2
        finally: active-=1
    assert await collect([4,3,2],job,2)==[8,6,4] and peak==2
    try:await collect([0,1,2],job,2)
    except LookupError:pass
    else:raise AssertionError
    assert active==0
    try:await collect([],job,0)
    except ValueError:pass
    else:raise AssertionError
asyncio.run(check())
"""),
"mvcc": ("Implement visible(events, cutoff). Input triples (key,version,value) may arrive unsorted; None is a tombstone. For each key choose highest version <= cutoff; last input wins equal version. Return mapping of surviving keys. Do not mutate input.", """
e=[('a',4,'z'),('b',2,3),('a',2,'x'),('b',2,None),('a',1,None),('a',8,None),('c',5,0)]
assert visible(iter(e),3)=={'a':'x'}
assert visible(e,6)=={'a':'z','c':0}
assert visible(e,9)=={'c':0}
assert visible([],0)=={}
"""),
"lease": ("Implement Pool(capacity) with acquire(key,now,ttl) -> integer token or None and release(key,token) -> bool. Expiry at now >= deadline. Existing active key or full capacity refuses. Tokens never reused on reacquisition. Releasing stale tokens cannot free a new lease. Calls are sequential with nondecreasing now.", """
p=Pool(2)
a=p.acquire('a',0,2);b=p.acquire('b',0,5)
assert type(a)==int and type(b)==int
assert p.acquire('c',1,1) is None and p.acquire('a',1,1) is None
c=p.acquire('a',2,4)
assert type(c)==int and c!=a and not p.release('a',a)
assert p.acquire('c',2,1) is None
assert p.release('a',c) and not p.release('a',c)
assert type(p.acquire('d',5,1))==int
"""),
"intervals": ("Implement subtract(allowed,blocked) on integer half-open intervals. Return sorted disjoint maximal intervals of union(allowed) minus union(blocked). Ignore empty intervals; reject reversed intervals with ValueError. Avoid expanding points.", """
assert subtract([(0,4),(4,10),(20,30)],[(8,21),(2,5),(3,4)])==[(0,2),(5,8),(21,30)]
assert subtract([(-10**12,10**12)],[(0,0)])==[(-10**12,10**12)]
assert subtract([],[])==[]
rejects(lambda:subtract([],[(2,1)]))
"""),
"retry": ("Implement delays(base,cap,retries,random01) yielding exactly retries exponential backoff delays with full jitter: random01() times min(cap,base*2**i), i starting at zero. Consume randomness lazily once per yield. Reject negative arguments with ValueError when iterated. Bound growth after reaching cap even for long schedules.", """
calls=[]
def rand():calls.append(1);return .5
it=iter(delays(3,7,5,rand))
assert not calls and next(it)==1.5 and len(calls)==1
assert list(it)==[3,3.5,3.5,3.5]
assert list(delays(8,2,2,rand))==[1,1]
rejects(lambda:list(delays(-1,1,0,rand)))
"""),
"streammerge": ("Implement merge(streams), a lazy merge of finite or infinite ascending streams of (timestamp,payload) pairs. Equal timestamps preserve stream index priority and within-stream order. Payloads need not be comparable. Maintain O(number of streams) working memory.", """
from itertools import islice,count
a,b,c={},{},{}
out=list(merge([[(1,a),(1,b)],[],[(1,c)]]))
assert [id(v) for _,v in out]==list(map(id,[a,b,c]))
assert list(islice(merge([((i,None) for i in count(0,2)),((i,None) for i in count(1,2))]),6))==[(i,None) for i in range(6)]
assert list(merge([]))==[]
""")
}

