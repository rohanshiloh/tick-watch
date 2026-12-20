#!/usr/bin/env python3
"""mkdash.py: write grafana/dashboards/sharded-tickerplant.json. Edit it here, or in Grafana and export.
Rules of the page: one colour per process everywhere (shard 0 blues and teals, shard 1 roses and sand); series with the same unit
share a chart; a second unit goes on the right-hand axis; grey lines across every chart mark each end of day, and the Alerts switch at the top shades every alert."""
import json, os
DS={"type":"prometheus","uid":"${ds}"}; R="[$__rate_interval]"; MD='table=~"bbo|trade"'
C={"TP0":"#4F8CF7","RDB0":"#67D4EE","WDB0":"#45B5AA","IDB0":"#3A78C2","TP1":"#E58FA3","RDB1":"#F2D9A6","WDB1":"#F6BFCB","IDB1":"#C2607C",
   "HDB":"#8FA3BF","GW":"#C6D0DF","FEED":"#86DDB0"}      # each shard pair was tested for colour-blind separation
GOOD,WARN,BAD="#2A9D8F","#E5C15B","#E5637A"; CALM="#46556B"      # tiles stay slate until something needs a look
hq=lambda p,n,by,f="":f'histogram_quantile({p}, sum by ({by}) (rate({n}_bucket{{{f}}}{R})))'
panels=[]; pos={"y":0,"x":0,"h":0}
def put(w,h,**p):
  if pos["x"]+w>24: pos["y"]+=pos["h"]; pos["x"]=0
  p["gridPos"]={"x":pos["x"],"y":pos["y"],"w":w,"h":h}; pos["x"]+=w; pos["h"]=h; p["id"]=len(panels)+1; p.setdefault("datasource",DS); panels.append(p)
def row(t):
  pos["y"]+=pos["h"]; pos["x"]=0; panels.append({"id":len(panels)+1,"type":"row","title":t,"collapsed":False,"panels":[],"gridPos":{"x":0,"y":pos["y"],"w":24,"h":1}}); pos["y"]+=1; pos["h"]=0
def tgt(i,e,l="",**k): return {"refId":chr(65+i),"datasource":DS,"expr":e,"legendFormat":l,**k}
def steps(*s): return {"mode":"absolute","steps":[{"color":c,"value":v} for c,v in s]}
def ov(name,**props):            # override one series, by the name in the legend
  p=[{"id":"custom."+k,"value":v} for k,v in props.items() if k not in("color","unit","min","max","decimals")]
  p+=[{"id":k,"value":v} for k,v in props.items() if k in("unit","min","max","decimals")]
  if "color" in props: p.append({"id":"color","value":{"mode":"fixed","fixedColor":props["color"]}})
  return {"matcher":{"id":"byRegexp" if name.startswith("/") else "byName","options":name},"properties":p}
BAR=dict(drawStyle="bars",fillOpacity=75,lineWidth=0,gradientMode="opacity",stacking={"mode":"normal","group":"A"})
AREA=dict(drawStyle="line",fillOpacity=35,lineWidth=1,gradientMode="opacity",stacking={"mode":"normal","group":"A"})
LINE=dict(drawStyle="line",fillOpacity=0,lineWidth=2,stacking={"mode":"none"})
right=lambda label,**k:dict(axisPlacement="right",axisLabel=label,axisGridShow=False,**k)
def stat(t,d,e,u,th,w=3,**f):
  put(w,4,type="stat",title=t,description=d,targets=[tgt(0,e)],fieldConfig={"defaults":{"unit":u,"thresholds":th,"color":{"mode":"thresholds"},**f},"overrides":[]},
    options={"reduceOptions":{"calcs":["lastNotNull"],"fields":"","values":False},"colorMode":"background","graphMode":"area","justifyMode":"center","textMode":"value"})
def chart(t,d,w,h,unit,series,ovs,label="",side=False,log=False,interval=None,**f):
  cu={"drawStyle":"line","lineInterpolation":"smooth","lineWidth":2,"fillOpacity":0,"gradientMode":"none","showPoints":"never","spanNulls":15000,"axisLabel":label,"axisBorderShow":False,
    "barAlignment":0,"barWidthFactor":.8,"stacking":{"mode":"none","group":"A"},"scaleDistribution":{"type":"log","log":10} if log else {"type":"linear"}}
  p=dict(type="timeseries",title=t,description=d,targets=[tgt(i,e,l) for i,(e,l) in enumerate(series)],fieldConfig={"defaults":{"unit":unit,"custom":cu,**f},"overrides":ovs},
    options={"legend":{"displayMode":"table" if side else "list","placement":"right" if side else "bottom","showLegend":True,"calcs":["lastNotNull","max"] if side else []},"tooltip":{"mode":"multi","sort":"desc"}})
  if interval: p["interval"]=interval
  put(w,h,**p)

# ── the strip ────────────────────────────────────────────────────────────────
stat("Up","Out of 11. A process that is alive but busy for over 4 s also counts as down.",'sum(up{job="tick"})',"none",steps((BAD,None),(WARN,10),(CALM,11)))
stat("Rows in","Market data into both TPs, per second.",f'sum(rate(tick_rows_total{{role="tp",{MD}}}{R}))',"short",steps((CALM,None)),decimals=1)
stat("Lag p99","From the feed's stamp to rows in memory.",hq(.99,"tick_transit_seconds","le",'role="rdb"'),"s",steps((CALM,None),(WARN,.05),(BAD,.25)),decimals=1)
stat("TP queue","Bytes a TP is holding for its slowest subscriber.",'max(tick_outq_max_bytes{role="tp"})',"bytes",steps((CALM,None),(WARN,1e7),(BAD,5e7)),decimals=0)
stat("RDB cap","At 100% the RDB drops whole batches.",'max(memory_usage_bytes{role="rdb"} / (tick_rdb_cap_bytes > 0))',"percentunit",steps((CALM,None),(WARN,.6),(BAD,.8)),decimals=1)
stat("Flush age","The WDB's flush timer runs every 10 s.",'max(time() - tick_wdb_last_flush_timestamp_seconds)',"s",steps((CALM,None),(WARN,30),(BAD,60)),decimals=0)
stat("Feed late","Behind its own timetable. Up to one time bucket is normal.",'clamp_min(tick_feed_slip_seconds, 0)',"s",steps((CALM,None),(WARN,.25),(BAD,1)),decimals=0)
stat("Alerts","Details at the foot of the page.",'count(ALERTS{alertstate="firing"}) or vector(0)',"none",steps((CALM,None),(BAD,1)))

row("Throughput")
chart("Rows in, against lag","Bars: rows per second into the TPs, stacked. Lines, right axis: feed-to-RDB lag, p99. Lag that rises while the bars stay level isn't caused by load.",16,11,"short",
 [(f'sum by (proc, table) (rate(tick_rows_total{{role="tp",{MD}}}{R}))',"{{proc}} {{table}}"),(hq(.99,"tick_transit_seconds","proc, le",'role="rdb"'),"{{proc}} lag p99")],
 [ov("TP0 bbo",color=C["TP0"],**BAR),ov("TP0 trade",color="#A9C8FF",**BAR),ov("TP1 bbo",color=C["TP1"],**BAR),ov("TP1 trade",color="#F7D3DA",**BAR),
  ov("RDB0 lag p99",color=C["RDB0"],unit="s",min=0,**LINE,**right("lag")),ov("RDB1 lag p99",color=C["RDB1"],unit="s",min=0,**LINE,**right("lag"))],label="rows/s",interval="$detail",min=0)
put(8,11,type="piechart",title="Who carries the rows",description="Share of rows over the last minute, by TP and table. Two equal halves would be a perfect split.",targets=[tgt(0,f'sum by (proc, table) (rate(tick_rows_total{{role="tp",{MD}}}[1m]))',"{{proc}} {{table}}",instant=True)],
 fieldConfig={"defaults":{"unit":"short","decimals":1},"overrides":[ov("TP0 bbo",color=C["TP0"]),ov("TP0 trade",color="#A9C8FF"),ov("TP1 bbo",color=C["TP1"]),ov("TP1 trade",color="#F7D3DA")]},
 options={"pieType":"donut","displayLabels":["percent"],"reduceOptions":{"calcs":["lastNotNull"],"fields":"","values":False},"legend":{"displayMode":"table","placement":"bottom","showLegend":True,"values":["value","percent"]},"tooltip":{"mode":"single"}})
chart("Feedhandler and messages","Bars: messages per second into each TP. Line, left axis: batches the feed sends. Line, right axis: how late the feed is.",12,10,"short",
 [('sum by (proc) (rate(tick_messages_total{role="tp"}'+R+'))',"{{proc}} messages"),(f'rate(tick_feed_batches_total{R})',"feed batches"),("clamp_min(tick_feed_slip_seconds, 0)","feed late by")],
 [ov("TP0 messages",color=C["TP0"],**BAR),ov("TP1 messages",color=C["TP1"],**BAR),ov("feed batches",color=C["FEED"],**LINE),ov("feed late by",color="#F4F4F5",unit="s",**LINE,**right("late by"))],label="per second",interval="$detail",min=0)
chart("Queries","Bars: synchronous queries per second, stacked by process. Line, right axis: slowest p99 among them.",12,10,"short",
 [(f'sum by (proc) (rate(tick_query_seconds_count{R}))',"{{proc}}"),(f'max({hq(.99,"tick_query_seconds","proc, le")} >= 0)',"slowest p99")],
 [*(ov(p,color=C[p],**BAR) for p in("RDB0","RDB1","IDB0","IDB1","HDB","GW")),ov("slowest p99",color="#F4F4F5",unit="s",min=0,**LINE,**right("p99"))],label="queries/s",interval="$detail",min=0)

row("Latency")
put(12,11,type="heatmap",title="Feed to RDB, every batch",description="The busiest band glows. A faint band high up is a spike that p99 can hide.",interval="$detail",targets=[tgt(0,f'sum by (le) (increase(tick_transit_seconds_bucket{{role="rdb"}}{R}))',"{{le}}",format="heatmap")],fieldConfig={"defaults":{"unit":"none"},"overrides":[]},
 options={"calculate":False,"color":{"mode":"scheme","scheme":"Viridis","steps":96,"exponent":.5,"fill":"dark-blue","reverse":False},"cellGap":0,"cellValues":{"unit":"short","decimals":0},"filterValues":{"le":1e-9},"yAxis":{"unit":"s","axisPlacement":"left"},"rowsFrame":{"layout":"auto"},"legend":{"show":True},"tooltip":{"mode":"single","yHistogram":True}})
worst=lambda n,role:"max("+hq(.99,n,"proc, le",f'role="{role}"')+")"
ST={"TP":"#E58FA3","RDB":"#4F8CF7","WDB":"#F2D9A6","FEED":"#2E7D73"}; DASH=dict(drawStyle="line",lineWidth=2,lineStyle={"fill":"dash","dash":[6,4]})
chart("Every stage on one scale, p99","The worse of the two shards, on a log scale. Solid: the whole path from the feed's stamp. Dashed: one stage of it. Whichever dashed line moves with the solid ones is to blame.",12,11,"s",
 [(worst("tick_transit_seconds","wdb"),"feed to WDB"),(worst("tick_transit_seconds","rdb"),"feed to RDB"),(hq(.99,"tick_feed_tick_seconds","le"),"feed tick"),(worst("tick_update_seconds","tp"),"TP update"),(worst("tick_update_seconds","rdb"),"RDB update"),(worst("tick_update_seconds","wdb"),"WDB update")],
 [ov("feed to WDB",color=ST["WDB"],**LINE),ov("feed to RDB",color=ST["RDB"],**LINE),ov("feed tick",color=ST["FEED"],**DASH),ov("TP update",color=ST["TP"],**DASH),ov("RDB update",color=ST["RDB"],**DASH),ov("WDB update",color=ST["WDB"],**DASH)],side=True,log=True)

row("Memory and Backpressure")
chart("Memory and queues","Stacked areas: memory by process. Lines: the longest output queue. A queue that climbs in a straight line is a slow subscriber.",16,11,"bytes",
 [('memory_usage_bytes{role=~"idb|rdb|wdb|tp"}',"{{proc}}"),('tick_outq_max_bytes{role=~"tp|feed"}',"{{proc}} queue")],
 [*(ov(p,color=C[p],**AREA) for p in("IDB0","IDB1","RDB0","RDB1","WDB0","WDB1","TP0","TP1")),ov("TP0 queue",color="#FFFFFF",**{**LINE,"lineWidth":3}),ov("TP1 queue",color="#FF5C7A",**{**LINE,"lineWidth":3}),ov("FEED queue",color=C["FEED"],**LINE)],side=True,min=0)
put(8,11,type="bargauge",title="How busy is each main thread",description="Share of the last minute spent in updates and queries. q does everything on this thread, so near 100% everyone waits.",
 targets=[tgt(0,'sort_desc(sum by (proc) (rate(tick_update_seconds_sum[1m]) or rate(tick_query_seconds_sum[1m]) or rate(tick_feed_tick_seconds_sum[1m])))',"{{proc}}",instant=True)],
 fieldConfig={"defaults":{"unit":"percentunit","decimals":1,"min":0,"max":.25,"thresholds":steps((GOOD,None),(WARN,.1),(BAD,.2)),"color":{"mode":"continuous-BlPu"}},"overrides":[]},
 options={"displayMode":"lcd","orientation":"horizontal","valueMode":"color","showUnfilled":True,"minVizHeight":14,"sizing":"auto","namePlacement":"left","reduceOptions":{"calcs":["lastNotNull"],"fields":"","values":False}})

row("The Day")
chart("Rows held, flushes and merges","Stacked areas: rows in memory; the IDB fills all day and empties at end of day. Lines, right axis, log scale: how long flushes and end-of-day merges take.",16,11,"short",
 [('sum by (proc) (tick_held_rows{role=~"idb|rdb"})',"{{proc}}"),("tick_wdb_flush_seconds","{{proc}} flush"),("tick_eod_seconds > 0","{{proc}} merge")],
 [*(ov(p,color=C[p],**AREA) for p in("IDB0","IDB1","RDB0","RDB1")),*(ov(f"{p} flush",color=C[p],unit="s",**LINE,**right("duration",scaleDistribution={"type":"log","log":10})) for p in("WDB0","WDB1")),
  *(ov(f"{p} merge",color=C[p],unit="s",drawStyle="line",lineWidth=1,lineStyle={"fill":"dash","dash":[8,6]},**right("duration",scaleDistribution={"type":"log","log":10})) for p in("WDB0","WDB1"))],label="rows")
put(8,11,type="state-timeline",title="Who was up",description="Red: no answer within 4 s. A WDB can miss one reading during its end-of-day merge.",interval="$detail",targets=[tgt(0,'up{job="tick"}',"{{proc}}")],
 fieldConfig={"defaults":{"custom":{"fillOpacity":80,"lineWidth":0},"mappings":[{"type":"value","options":{"1":{"text":"up","color":GOOD,"index":0},"0":{"text":"down","color":BAD,"index":1}}}],"thresholds":steps((BAD,None),(GOOD,1)),"color":{"mode":"fixed","fixedColor":"#64748B"}},"overrides":[]},
 options={"mergeValues":True,"showValue":"never","rowHeight":.8,"alignValue":"left","legend":{"displayMode":"list","placement":"bottom","showLegend":True},"tooltip":{"mode":"single"}})

row("What Is Wrong")
chart("Rows lost, and errors","Bars: rows per second an RDB dropped at its memory cap. Lines: rows its TP sent that it hasn't received; scrapes aren't simultaneous, so small noise around zero is normal. Right axis: updates and queries that failed.",8,8,"short",
 [(f'sum by (shard) (rate(tick_rows_dropped_total{R}))',"shard {{shard}} dropped"),(f'sum by (shard) (rate(tick_rows_total{{role="tp",{MD}}}{R})) - sum by (shard) (rate(tick_rows_total{{role="rdb",{MD}}}{R}))',"shard {{shard}} not received"),(f'sum(rate(tick_update_errors_total{R})) + sum(rate(tick_query_errors_total{R}))',"errors")],
 [ov("shard 0 dropped",color="#E5637A",**BAR),ov("shard 1 dropped",color="#F5A3B3",**BAR),ov("shard 0 not received",color=C["RDB0"],**{**LINE,"lineWidth":1}),ov("shard 1 not received",color=C["RDB1"],**{**LINE,"lineWidth":1}),ov("errors",color="#FFFFFF",min=0,decimals=2,**LINE,**right("errors/s"))],axisSoft=None)
chart("TP logs on disk, today","Falls to zero at end of day, but the finished log stays on disk: at 100x the stack writes about 1.6 GB every 4 minutes.",8,8,"bytes",
 [("tick_tp_log_bytes","{{proc}}")],[ov("TP0",color=C["TP0"],**AREA),ov("TP1",color=C["TP1"],**AREA)],min=0)
put(8,8,type="state-timeline",title="Alerts, pending and firing",description="Amber while a rule waits out its hold time, red once it fires.",interval="$detail",
 targets=[tgt(0,'max by (alertname, proc) (2 * ALERTS{alertstate="firing"} or ALERTS{alertstate="pending"})',"{{alertname}} {{proc}}")],
 fieldConfig={"defaults":{"noValue":"Nothing pending or firing","custom":{"fillOpacity":85,"lineWidth":0},"mappings":[{"type":"value","options":{"1":{"text":"pending","color":WARN,"index":0},"2":{"text":"firing","color":BAD,"index":1}}}],"thresholds":steps((WARN,None),(BAD,2)),"color":{"mode":"fixed","fixedColor":"#64748B"}},"overrides":[]},
 options={"mergeValues":True,"showValue":"auto","rowHeight":.8,"alignValue":"left","legend":{"displayMode":"list","placement":"bottom","showLegend":False},"tooltip":{"mode":"single"}})
for p in panels:
  if p["type"]=="timeseries": p["fieldConfig"]["defaults"].pop("axisSoft",None)

note=lambda name,e,c,title,on=True:{"name":name,"enable":on,"hide":False,"datasource":DS,"expr":e,"iconColor":c,"step":"5s","titleFormat":title,"textFormat":"","useValueForTime":False}
dash={"uid":"sharded-tp","title":"Sharded Tickerplant","tags":["kdb","tick"],"timezone":"browser","schemaVersion":39,"version":4,"editable":True,"graphTooltip":1,"refresh":"5s","time":{"from":"now-15m","to":"now"},
 "templating":{"list":[
  {"name":"ds","label":"Data source","type":"datasource","query":"prometheus","current":{"text":"Prometheus","value":"prom"},"refresh":1,"multi":False,"includeAll":False,"options":[],"hide":0},
  {"name":"detail","label":"Detail","type":"custom","query":"5s,15s,1m","current":{"text":"15s","value":"15s","selected":True},"multi":False,"includeAll":False,"hide":0,
   "options":[{"text":v,"value":v,"selected":v=="15s"} for v in("5s","15s","1m")]}]},"annotations":{"list":[note("End of day",'changes(tick_eod_total{role="tp",shard="0"}[10s]) > 0',"rgba(148,163,184,0.5)","End of day"),note("Alerts",'ALERTS{alertstate="firing"}',BAD,"{{alertname}} {{proc}}",False)]},"panels":panels}
if __name__=="__main__":
  f=os.path.join(os.path.dirname(os.path.abspath(__file__)),"../grafana/dashboards/sharded-tickerplant.json")
  json.dump(dash,open(f,"w"),indent=1); print("wrote",os.path.normpath(f),len([p for p in panels if p["type"]!="row"]),"panels")
