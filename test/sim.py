#!/usr/bin/env python3
"""sim.py: stand-in for the sharded stack, so the dashboard and alerts can be tried with no q running.
  python3 sim.py serve            serve made-up /metrics pages on the stack's own ports, in obs.q's format
  python3 sim.py backfill OUT T0  write the 26-minute scenario as OpenMetrics, for promtool tsdb create-blocks-from
The numbers are invented. The names, labels, types and layout are obs.q's.
Scenario (a trading day lasts 234 s at 100x): 480-600 s a slow subscriber on TP0; 950-1165 s WDB1's flush fails."""
import sys, time, math, random, threading, http.server
LE=["0.00001","0.000025","0.00005","0.0001","0.00025","0.0005","0.001","0.0025","0.005","0.01","0.025","0.05","0.1","0.25","0.5","1","2.5","5","10"]
B=[float(x) for x in LE]; DAY=234; CAP=400e6
PROCS={"TP0":(5010,"tp","0"),"RDB0":(5011,"rdb","0"),"WDB0":(5013,"wdb","0"),"IDB0":(5015,"idb","0"),
 "TP1":(5020,"tp","1"),"RDB1":(5021,"rdb","1"),"WDB1":(5023,"wdb","1"),"IDB1":(5025,"idb","1"),
 "HDB":(5012,"hdb","shared"),"GW":(5030,"gw","shared"),"FEED":(5041,"feed","shared")}
class H:
  def __init__(s): s.c=[0]*(len(B)+1); s.s=0.0
  def add(s,med,sig,n,k=60):
    for _ in range(k):
      v=med*math.exp(random.gauss(0,sig)); i=next((j for j,b in enumerate(B) if v<=b),len(B)); s.c[i]+=n//k; s.s+=v*(n//k)
class Sim:
  def __init__(s,t0):
    random.seed(7); s.r2=random.Random(11); s.slip=.002; s.t0=t0; s.t=0; s.n={}; s.h={}; s.day=20440; s.logb=[0,0]; s.logm=[0,0]; s.rheld=[0,0]; s.iheld=[0,0]; s.q=[0.0,0.0]
    s.cep=0.0; s.ft=[t0,t0]; s.fd=[.04,.04]; s.parts=[0,0]; s.ed=[0,0]; s.dates=1; s.seen=[t0,t0]
  def inc(s,k,v): s.n[k]=s.n.get(k,0)+int(v)
  def hist(s,k): return s.h.setdefault(k,H())
  def step(s,dt=5):
    s.t+=dt; t=s.t; now=s.t0+t; eod=(t%DAY)<dt
    for i,share in enumerate((.55,.45)):
      w=1+.05*math.sin(t/37+i)+random.uniform(-.02,.02); rows=52500*share*w*dt; bbo,tr=int(rows*500/525),int(rows*25/525)
      S=str(i); stall=(i==1 and 950<=t<1165)
      for p in ("TP","RDB","WDB"):
        for tb,r,m in (("bbo",bbo,100*dt),("trade",tr,100*dt),("metrics",400*dt,400*dt)): s.inc((p+S,"rows",tb),r); s.inc((p+S,"msgs",tb),m)
        s.hist((p+S,"upd")).add(*{"TP":(90e-6,.45),"RDB":(60e-6,.5),"WDB":(55e-6,.5)}[p],600*dt)
      for tb in ("bbo","trade"):
        s.hist(("RDB"+S,"lag",tb)).add(420e-6,.6,100*dt); s.hist(("WDB"+S,"lag",tb)).add(1.4 if eod else 440e-6,.5 if eod else .65,100*dt)
      s.seen[i]=now; s.logb[i]+=(bbo*70+tr*66); s.logm[i]+=600*dt
      mem=70e6+s.rheld[i]*95; s.drop=False
      if mem>CAP: s.inc(("RDB"+S,"drop","bbo"),bbo); s.inc(("RDB"+S,"drop","trade"),tr)
      else: s.rheld[i]+=bbo+tr
      if not stall and t%10<dt:
        keep=int(52500*share*3); w=max(0,s.rheld[i]-keep); s.rheld[i]=min(s.rheld[i],keep); s.iheld[i]+=w
        s.inc(("WDB"+S,"fl"),1); s.inc(("WDB"+S,"fw"),w); s.parts[i]+=1; s.fd[i]=.03+w*2.2e-7*random.uniform(.8,1.3); s.ft[i]=now
      s.q[i]=random.choice([0,0,0,2e5]) + (6.5e6 if eod else 0)
      if eod: s.logb[i]=s.logm[i]=0; s.rheld[i]=s.iheld[i]=0; s.parts[i]=0; s.ed[i]=3.1+random.uniform(0,.8); s.inc(("eod",S),1); s.ft[i]=now
    if eod: s.day+=1; s.dates+=1
    s.cep=s.cep+1.75e6*dt if 480<=t<600 else 0
    for p,md in (("GW",6e-3),("RDB0",9e-4),("RDB1",9e-4),("IDB0",3e-3),("IDB1",3e-3),("HDB",8e-3)): s.hist((p,"qry")).add(md,.7,12*dt)
    s.inc("batches",200*dt); s.slip=s.r2.uniform(.001,.011)
    x=s.hist("ftick")                                   # own generator, so the other numbers don't move
    for _ in range(60):
      v=1.6e-3*math.exp(s.r2.gauss(0,.45)); i=next((j for j,b in enumerate(B) if v<=b),len(B)); x.c[i]+=100*dt//60; x.s+=v*(100*dt//60)
  def page(s,p):
    """[(family, type, help, [(suffix, labels, value)])] for one process"""
    port,role,S=PROCS[p]; i=int(S) if S in "01" else 0; o=[]; sec=lambda v:"%.9f"%v
    one=lambda n,ty,h,v,l="":o.append((n,ty,h,[("",l,v)]))
    tb=lambda n,ty,h,d:o.append((n,ty,h,[("",'table="%s"'%k,v) for k,v in d]))
    def hh(n,h,ls):
      r=[]
      for l,x in ls:
        c=0; pre=l+"," if l else ""
        for le,v in zip(LE+["+Inf"],x.c): c+=v; r.append(("_bucket",pre+'le="%s"'%le,c))
        r+= [("_sum",l,sec(x.s)),("_count",l,c)]
      o.append((n,"histogram",h,r))
    used={"tp":55e6,"rdb":70e6+s.rheld[i]*95,"wdb":65e6+s.rheld[i]*95,"idb":60e6+s.iheld[i]*95,"hdb":48e6,"gw":40e6,"feed":90e6}[role]
    q=s.q[i]+(s.cep if p=="TP0" else 0) if role=="tp" else 0
    one("memory_usage_bytes","gauge","memory allocated",int(used)); one("memory_heap_bytes","gauge","memory available in the heap",int(used*1.4)); one("memory_heap_peak_bytes","gauge","maximum heap size so far",int(used*1.6))
    one("memory_mapped_bytes","gauge","mapped memory",0); one("kdb_syms_total","gauge","number of symbols",2100); one("kdb_handles_total","gauge","number of open handles",4)
    one("tick_outq_bytes","gauge","bytes waiting in all output queues",int(q)); one("tick_outq_max_bytes","gauge","bytes waiting in the longest output queue",int(q)); one("tick_scrape_errors_total","counter","sections of this page that failed",0)
    T=("bbo","trade"); A=T+("metrics",)
    if role in("tp","rdb","wdb"):
      tb("tick_messages_total","counter","updates received",[(k,s.n.get((p,"msgs",k),0)) for k in A]); tb("tick_rows_total","counter","rows received",[(k,s.n.get((p,"rows",k),0)) for k in A])
      tb("tick_last_update_timestamp_seconds","gauge","when the last update arrived",[(k,sec(s.seen[i])) for k in A]); one("tick_update_errors_total","counter","updates that signalled an error",0)
      hh("tick_update_seconds","time spent in the update function",[("",s.hist((p,"upd")))])
    if role=="tp":
      tb("tick_tp_subscribers","gauge","subscribers per table",[("bbo",2),("metrics",2),("trade",3 if p=="TP0" and s.cep else 2)]); one("tick_tp_log_messages","gauge","messages in today's log (.u.i)",s.logm[i]); one("tick_tp_log_bytes","gauge","size of today's log",s.logb[i])
      one("tick_tp_date_days","gauge","the TP's date, in days since 1970",s.day); one("tick_eod_total","counter","days ended since load",s.n.get(("eod",S),0))
    if role in("rdb","idb","hdb","gw"):
      one("tick_query_errors_total","counter","synchronous queries that failed",0); hh("tick_query_seconds","time spent in synchronous queries",[("",s.hist((p,"qry")))])
    if role in("rdb","wdb"): hh("tick_transit_seconds","feed stamp to rows in memory",[('table="%s"'%k,s.hist((p,"lag",k))) for k in T])
    held={"rdb":s.rheld,"wdb":s.rheld,"idb":s.iheld}.get(role)
    if held: tb("tick_held_rows","gauge","rows in memory",[("bbo",held[i]*20//21),("trade",held[i]//21)])
    if role=="rdb": one("tick_rdb_cap_bytes","gauge","soft memory cap (-maxmb)",int(CAP)); tb("tick_rows_dropped_total","counter","rows dropped at the soft memory cap",[(k,s.n.get((p,"drop",k),0)) for k in T])
    if role=="wdb":
      one("tick_wdb_flushes_total","counter","flushes that had data",s.n.get((p,"fl"),0)); one("tick_wdb_rows_written_total","counter","rows written to today/",s.n.get((p,"fw"),0)); one("tick_wdb_flush_seconds","gauge","duration of the last flush",sec(s.fd[i]))
      one("tick_wdb_last_flush_timestamp_seconds","gauge","when the flush timer last succeeded",sec(s.ft[i])); one("tick_wdb_partitions","gauge","int-partitions written today",s.parts[i]); one("tick_eod_total","counter","days ended since load",s.n.get(("eod",S),0)); one("tick_eod_seconds","gauge","duration of the last end of day",sec(s.ed[i]))
    if role=="idb": one("tick_idb_partitions","gauge","int-partitions loaded",s.parts[i])
    if role=="hdb": one("tick_hdb_eod_waiting","gauge","shards that reported end of day while others have not",0); one("tick_hdb_dates","gauge","dates served",s.dates)
    if role=="feed": one("tick_feed_slip_seconds","gauge","how far the feed is behind its timetable",sec(s.slip)); one("tick_feed_batches_total","counter","batches published",s.n.get("batches",0)); hh("tick_feed_tick_seconds","time to build and publish one feed tick",[("",s.hist("ftick"))]); o.append(("tick_feed_queue_bytes","gauge","bytes the feed is holding for each TP",[("",'tp="TP%d"'%k,0) for k in (0,1)]))
    return o
  def text(s,p): return "".join("# HELP %s %s\n# TYPE %s %s\n"%(n,h,n,ty)+"".join("%s%s%s %s\n"%(n,sf,"{%s}"%l if l else "",v) for sf,l,v in r) for n,ty,h,r in s.page(p))
def serve():
  sim=Sim(time.time()); sim.step()
  class S(http.server.ThreadingHTTPServer): allow_reuse_address=True
  def mk(p):
    class R(http.server.BaseHTTPRequestHandler):
      def do_GET(r): b=sim.text(p).encode(); r.send_response(200); r.send_header("Content-Type","text/plain"); r.send_header("Content-Length",str(len(b))); r.end_headers(); r.wfile.write(b)   # as .h.hy[`txt]
      def log_message(*a): pass
    threading.Thread(target=S(("127.0.0.1",PROCS[p][0]),R).serve_forever,daemon=True).start()
  for p in PROCS: mk(p)
  print("sim: serving",len(PROCS),"processes",flush=True)
  while True: time.sleep(5); sim.step()
def backfill(out,t0):
  sim=Sim(t0); fam={}
  while sim.t<1560:
    sim.step(); ts=sim.t0+sim.t
    for p,(port,role,S) in PROCS.items():
      base='instance="localhost:%d",job="tick",proc="%s",role="%s",shard="%s"'%(port,p,role,S); merging=role=="wdb" and sim.t%DAY<5
      extra=[("up","gauge","",[("","",1)]),("scrape_duration_seconds","gauge","",[("","","%.4f"%(random.uniform(.002,.005)+(sim.ed[int(S)] if merging else 0)))])]
      for n,ty,h,r in sim.page(p)+extra:
        if ty=="counter" : n2=n[:-6]; r=[("_total",l,v) for _,l,v in r]
        else: n2=n
        f=fam.setdefault((n2,"gauge" if n2.endswith("_total") else ty),[])
        for sf,l,v in r: f.append(((sf,base+("," +l if l else "")),"%s%s{%s} %s %d"%(n2,sf,base+(","+l if l else ""),v,ts)))
  with open(out,"w") as w:
    for (n,ty),rows in fam.items():
      w.write("# TYPE %s %s\n"%(n,"unknown" if ty=="histogram" or n.endswith("_total") else ty))
      for _,x in sorted(rows,key=lambda a:a[0]): w.write(x+"\n")
    w.write("# EOF\n")
if __name__=="__main__":
  if sys.argv[1:2]==["serve"]: serve()
  elif sys.argv[1:2]==["backfill"]: backfill(sys.argv[2],int(sys.argv[3]))
  else: print(__doc__)
