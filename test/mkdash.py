#!/usr/bin/env python3
"""mkdash.py: write grafana/dashboards/sharded-tickerplant.json. Edit PANELS here, or edit in Grafana and export."""
import json, os
L='proc=~"$proc"'
q=lambda p,n,b="proc",x="": f'histogram_quantile({p}, sum by ({b}, le) (rate({n}_bucket{{{L}{x}}}[$__rate_interval])))'
# (row, title, kind, unit, width, height, [(expr, legend)], description, options)
PANELS=[
("At a Glance",None),
("Processes up","stat","none",4,4,[('sum(up{job="tick"})',"")],"Out of 11. A process that is alive but busy for over 4 s also counts as down.",{"steps":[("red",None),("orange",10),("green",11)]}),
("Rows in per second","stat","short",4,4,[('sum(rate(tick_rows_total{role="tp",table=~"bbo|trade"}[$__rate_interval]))',"")],"Market data only, both shards.",{}),
("Transit lag, p99","stat","s",4,4,[('histogram_quantile(0.99, sum by (le) (rate(tick_transit_seconds_bucket{role="rdb"}[$__rate_interval])))',"")],"Feed stamp to rows in the RDB.",{"steps":[("green",None),("orange",.05),("red",.25)]}),
("Longest TP queue","stat","bytes",4,4,[('max(tick_outq_max_bytes{role="tp"})',"")],"Bytes a TP is holding for its slowest subscriber.",{"steps":[("green",None),("orange",1e7),("red",5e7)]}),
("RDB memory, % of cap","stat","percentunit",4,4,[('max(memory_usage_bytes{role="rdb"} / (tick_rdb_cap_bytes > 0))',"")],"At 100% the RDB drops whole batches.",{"steps":[("green",None),("orange",.6),("red",.8)]}),
("Since last WDB flush","stat","s",4,4,[('max(time() - tick_wdb_last_flush_timestamp_seconds)',"")],"The flush timer runs every 10 s.",{"steps":[("green",None),("orange",30),("red",60)]}),
("Feedhandler",None),
("Batches per second","timeseries","short",6,8,[('rate(tick_feed_batches_total[$__rate_interval])',"batches")],"A batch is one table's rows for one tick, before it is split between the TPs.",{}),
("Time to build and publish a tick","timeseries","s",6,8,[('histogram_quantile(0.5, sum by (le) (rate(tick_feed_tick_seconds_bucket[$__rate_interval])))',"p50"),('histogram_quantile(0.99, sum by (le) (rate(tick_feed_tick_seconds_bucket[$__rate_interval])))',"p99")],"If this passes the feed's timer period, the feed can't keep its timetable.",{"log":True}),
("How late the feed is running","timeseries","s",6,8,[('tick_feed_slip_seconds',"behind timetable")],"It wobbles by up to one time bucket. A steady climb means the feed is too slow for its speed setting.",{}),
("Feed's queue to each TP","timeseries","bytes",6,8,[('tick_feed_queue_bytes',"{{tp}}")],"Near zero when healthy. A climb means that TP isn't reading fast enough.",{}),
("Flow",None),
("Rows per second into each TP","timeseries","short",12,8,[(f'sum by (proc) (rate(tick_rows_total{{role="tp",table=~"bbo|trade",{L}}}[$__rate_interval]))',"{{proc}}")],"The gap between the lines is the shard skew.",{}),
("Rows lost between TP and RDB","timeseries","short",12,8,[('sum by (shard) (rate(tick_rows_total{role="tp",table=~"bbo|trade"}[$__rate_interval])) - sum by (shard) (rate(tick_rows_total{role="rdb",table=~"bbo|trade"}[$__rate_interval]))',"shard {{shard}} not received"),('sum by (shard) (rate(tick_rows_dropped_total[$__rate_interval]))',"shard {{shard}} dropped at cap")],"Rows per second. Scrapes are not simultaneous, so expect small noise around zero.",{}),
("Messages per second into each TP","timeseries","short",8,8,[(f'sum by (proc) (rate(tick_messages_total{{role="tp",{L}}}[$__rate_interval]))',"{{proc}}")],"Every table, the blueprint's own metrics included. A TP's cost follows messages more than rows.",{}),
("Rows per message","timeseries","short",8,8,[(f'sum by (proc, table) (rate(tick_rows_total{{role="tp",table=~"bbo|trade",{L}}}[$__rate_interval])) / sum by (proc, table) (rate(tick_messages_total{{role="tp",table=~"bbo|trade",{L}}}[$__rate_interval]))',"{{proc}} {{table}}")],"Batch size as the TP sees it. Bigger batches cost less per row.",{"log":True}),
("Shard 0's share of rows","timeseries","percentunit",8,8,[('sum(rate(tick_rows_total{role="tp",shard="0",table=~"bbo|trade"}[$__rate_interval])) / sum(rate(tick_rows_total{role="tp",table=~"bbo|trade"}[$__rate_interval]))',"shard 0")],"50% is a perfect split.",{"min":0,"max":1}),
("Latency",None),
("Transit lag, every batch","heatmap","s",12,8,[(f'sum by (le) (increase(tick_transit_seconds_bucket{{role="rdb",{L}}}[$__rate_interval]))',"{{le}}")],"Feed stamp to rows in the RDB. Darker means more batches. A faint band high up is a spike that p99 can hide.",{}),
("Transit lag by table, p99","timeseries","s",12,8,[('histogram_quantile(0.99, sum by (proc, table, le) (rate(tick_transit_seconds_bucket{role="rdb",'+L+'}[$__rate_interval])))',"{{proc}} {{table}}")],"bbo batches are about 20 times the size of trade batches.",{"log":True}),
("Transit lag, p50 and p99","timeseries","s",12,8,[(q(.5,"tick_transit_seconds",x=',role="rdb"'),"{{proc}} p50"),(q(.99,"tick_transit_seconds",x=',role="rdb"'),"{{proc}} p99")],"Feed stamp to rows in the RDB.",{"log":True}),
("Update service time, p99","timeseries","s",12,8,[(q(.99,"tick_update_seconds"),"{{proc}}")],"On a TP: publish plus log write. On an RDB or WDB: the insert.",{"log":True}),
("Time to answer a scrape","timeseries","s",12,8,[(f'scrape_duration_seconds{{job="tick",{L}}}',"{{proc}}")],"q answers on its main thread, so this is roughly how long anyone waits for that process.",{"log":True}),
("Busy share of the main thread","timeseries","percentunit",12,8,[(f'rate(tick_update_seconds_sum{{{L}}}[$__rate_interval])',"{{proc}} updates"),(f'rate(tick_query_seconds_sum{{{L}}}[$__rate_interval])',"{{proc}} queries")],"Seconds of work per second.",{}),
("Backpressure and Memory",None),
("Longest output queue","timeseries","bytes",12,8,[(f'tick_outq_max_bytes{{{L}}} > 0',"{{proc}}")],"A short spike at each end of day is the WDB merging. A steady climb is a slow subscriber.",{}),
("Memory in use","timeseries","bytes",12,8,[(f'memory_usage_bytes{{{L}}}',"{{proc}}"),('max(tick_rdb_cap_bytes)',"RDB cap")],"",{}),
("Rows held in memory","timeseries","short",12,8,[(f'sum by (proc) (tick_held_rows{{{L}}})',"{{proc}}")],"The RDB and WDB should be flat. The IDB grows through the day.",{}),
("Queries per second","timeseries","reqps",12,8,[(f'rate(tick_query_seconds_count{{{L}}}[$__rate_interval])',"{{proc}}")],"",{}),
("Disk and End of Day",None),
("TP log size","timeseries","bytes",8,8,[(f'tick_tp_log_bytes{{{L}}}',"{{proc}}")],"Falls to zero at each end of day.",{}),
("Last flush, duration","timeseries","s",8,8,[(f'tick_wdb_flush_seconds{{{L}}}',"{{proc}}")],"",{}),
("Last end of day, duration","timeseries","s",8,8,[(f'tick_eod_seconds{{{L}}}',"{{proc}}")],"The WDB's sort and merge. It does nothing else meanwhile.",{}),
("Firing alerts","table","none",24,6,[('ALERTS{alertstate="firing"}',"")],"",{}),
]
DS={"type":"prometheus","uid":"prom"}
def build():
  out=[]; y=x=0; h=0; i=0
  for p in PANELS:
    i+=1
    if p[1] is None:
      y+=h; x=h=0; out.append({"id":i,"type":"row","title":p[0],"collapsed":False,"gridPos":{"x":0,"y":y,"w":24,"h":1},"panels":[]}); y+=1; continue
    t,k,u,w,hh,ex,d,o=p
    if x+w>24: x=0; y+=h
    h=hh; fd={"unit":u}
    if "steps" in o: fd["thresholds"]={"mode":"absolute","steps":[{"color":c,"value":v} for c,v in o["steps"]]}
    if k=="timeseries": fd["custom"]={"lineWidth":1,"fillOpacity":0,"showPoints":"never","spanNulls":False,"scaleDistribution":{"type":"log","log":10} if o.get("log") else {"type":"linear"}}
    fd.update({m:o[m] for m in ("min","max") if m in o})
    opt={"stat":{"reduceOptions":{"calcs":["lastNotNull"],"fields":"","values":False},"colorMode":"value","graphMode":"area"},
      "timeseries":{"legend":{"displayMode":"list","placement":"bottom","showLegend":True},"tooltip":{"mode":"multi","sort":"desc"}},"table":{"showHeader":True},
      "heatmap":{"calculate":False,"color":{"mode":"scheme","scheme":"Blues","steps":64,"exponent":.5,"fill":"dark-blue","reverse":False},"cellGap":1,"filterValues":{"le":1e-9},"yAxis":{"unit":"s","axisPlacement":"left"},"rowsFrame":{"layout":"auto"},"legend":{"show":True},"tooltip":{"mode":"single","yHistogram":True}}}[k]
    out.append({"id":i,"type":k,"title":t,"description":d,"datasource":DS,"gridPos":{"x":x,"y":y,"w":w,"h":hh},"fieldConfig":{"defaults":fd,"overrides":[]},"options":opt,
      "targets":[{"refId":chr(65+j),"datasource":DS,"expr":e,"legendFormat":l,**({"instant":True,"format":"table"} if k=="table" else {"format":"heatmap"} if k=="heatmap" else {})} for j,(e,l) in enumerate(ex)]}); x+=w
  return {"uid":"sharded-tp","title":"Sharded Tickerplant","tags":["kdb","tick"],"timezone":"browser","schemaVersion":39,"version":1,"editable":True,"refresh":"5s","time":{"from":"now-15m","to":"now"},
    "templating":{"list":[{"name":"proc","label":"Process","type":"query","datasource":DS,"definition":'label_values(up{job="tick"}, proc)',"query":{"query":'label_values(up{job="tick"}, proc)',"refId":"v"},"refresh":2,"sort":1,"multi":True,"includeAll":True,"allValue":".*","current":{"text":"All","value":"$__all"}}]},"annotations":{"list":[]},"panels":out}
if __name__=="__main__":
  f=os.path.join(os.path.dirname(os.path.abspath(__file__)),"../grafana/dashboards/sharded-tickerplant.json")
  json.dump(build(),open(f,"w"),indent=1); print("wrote",os.path.normpath(f))
