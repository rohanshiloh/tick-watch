/ obstest.q: check obs.q with no stack running. It fakes just enough of an RDB, loads obs.q, sends
/ three updates and reads the page back.   cd ~/Code/tick-watch && q obstest.q
.rdb.purge:{};                                          / makes obs.q take this process for an RDB
.met.maxBytes:3000000000j;
trade:([] time:`timespan$(); sym:`symbol$(); price:`real$());
bbo:([] time:`timespan$(); sym:`symbol$(); bid:`real$());
metrics:([] time:`timespan$(); sym:`symbol$(); metric:`symbol$(); val:`long$(); tags:());
cap:0b;                                                 / 1b: drop market data, as the RDB does at its cap
upd:{[t;x] if[cap and t in `bbo`trade; :()]; t insert x;};
\l obs.q
now:{"n"$.z.p};
mt:{[t] ([] time:enlist now[]-0D00:00:00.002; sym:enlist`feed; metric:enlist`batch_sent; val:enlist 3; tags:enlist `batchId`table!(1;t))};
tr:([] time:3#now[]; sym:`A`B`C; price:1 2 3e);
upd[`metrics;mt`trade]; upd[`trade;tr];                 / a stamped batch
upd[`trade;tr];                                         / a batch with no stamp
cap:1b; upd[`trade;tr]; cap:0b;                         / a dropped batch
r:@[.z.pg;"1+`a";{`err}]; q2:.z.pg"1+1";                / one failed query, one good one
pg:.z.ph("metrics";()!()); ln:"\n" vs pg;
has:{any ln like x};
res:([] check:`symbol$(); ok:`boolean$());
t1:{[n;b] `res insert (n;1b~b);};
t1[`role;.obs.role=`rdb];
t1[`http200;pg like "HTTP/1.1 200*"];
t1[`rows;has "tick_rows_total{table=\"trade\"} 9"];
t1[`messages;has "tick_messages_total{table=\"trade\"} 3"];
t1[`dropped;has "tick_rows_dropped_total{table=\"trade\"} 3"];
t1[`held;has "tick_held_rows{table=\"trade\"} 6"];
t1[`lagOnce;has "tick_transit_seconds_count{table=\"trade\"} 1"];
t1[`lagNone;has "tick_transit_seconds_count{table=\"bbo\"} 0"];
t1[`lagAtLeast2ms;2000000<=.obs.ls`trade];
t1[`updates;has "tick_update_seconds_count 4"];
t1[`queryErr;has "tick_query_errors_total 1"];
t1[`queries;(q2=2) and has "tick_query_seconds_count 1"];
t1[`exactLongs;"1234567890"~.obs.j 1234567890];
t1[`seconds;("1.000000005";"-0.500000000";"NaN")~.obs.sec each 1000000005 -500000000 0N];
t1[`noErrors;has "tick_scrape_errors_total 0"];
.obs.stop[]; upd[`trade;tr];
t1[`stopped;3=.obs.m`trade];
/ the feed's sections, called directly on a made-up feed
.replay.wallStart:.z.p; .replay.idx:0; .replay.sub:1; .replay.tickNs:1e7; .replay.batchId:7; .tp.h0:.tp.h1:0Ni;
.obs.uc:.obs.z0; .obs.us:0j; .obs.prevts:{}; .obs.tsf[::]; ln2:.obs.sFeed[],.obs.sFeedQ[];
t1[`feedBatches;any ln2 like "tick_feed_batches_total 7"];
t1[`feedTick;any ln2 like "tick_feed_tick_seconds_count 1"];
t1[`feedQueue;any ln2 like "tick_feed_queue_bytes{tp=\"TP1\"} 0"];
show res;
-1 $[all res`ok; "obstest: all ",string[count res]," passed"; "obstest: FAILED ",", " sv string exec check from res where not ok];
/ what the wrapper costs: ns per update, with nothing inside it
.obs.orig:{[t;x]}; .obs.role:`tp; x1:(3#now[];`A`B`C;1 2 3e);
c:{system"t:100000 ",x}; -1 "wrapper: ",string[10*c[".obs.upd[`trade;x1]"]-c[".obs.orig[`trade;x1]"]]," ns per update";
`:obspage.txt 0: ln;                                    / the page, for: promtool check metrics < body
\\
