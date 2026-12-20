/ obs.q: serve /metrics in Prometheus text format from every process of the sharded stack.
/   q obs.q -push                 / from a shell: load it into each listening process, then exit
/   \l /Users/you/Code/tick-watch/obs.q      / or into one process, by ABSOLUTE path
/ Then: curl -s localhost:5010/metrics
/ It wraps the update function, .z.pg and .z.ph (and the timer on the WDB and feed, and end of day), and each wrapper
/ runs the original. Counters are kept as totals and never reset; Prometheus takes the differences.
/ Nothing is stored per message, so memory stays flat and a scrape costs the same at any rate.
/ Undo with .obs.stop[]. If beat.q or perf.q was loaded first, stop this one first.

/ ── -push: load this file into the running stack, then exit ─────────────────────────────────
if[`push in key .Q.opt .z.x;
  f:{$["/"=first x; x; (first system"pwd"),"/",x]} string .z.f;
  ld:{[f;p] h:@[hopen;(`$"::",string p;1000);{0Ni}];
    if[null h; -1"obs: nothing on ",string[p],", skipped"; :()];
    r:@[h;"\\l ",f;{"failed: ",x}]; hclose h;
    -1"obs: loaded on ",string[p],$[10h=type r;" (",r,")";""]};
  ld[f] each 5010 5020 5011 5021 5013 5023 5015 5025 5012 5030 5041;   / TPs RDBs WDBs IDBs HDB GW FEED
  exit 0];

/ ── which process is this? The gateway first: it also has .rdb, .idb and .hdb namespaces ─────
.obs.role:$[`gw in key `; `gw; `replay in key `; `feed; `upd in key `.u; `tp; `wdb in key `; `wdb;
  `rdb in key `; `rdb; `idb in key `; `idb; `hdb in key `; `hdb; `other];
.obs.data:`bbo`trade;                                  / market data tables; metrics is the blueprint's own
.obs.epoch:1970.01.01D00:00:00.000000000;

/ ── counters, created once so that a reload keeps the totals ────────────────────────────────
/ histogram bounds as text (the le label) and in ns; one extra slot for +Inf
.obs.lt:("0.00001";"0.000025";"0.00005";"0.0001";"0.00025";"0.0005";"0.001";"0.0025";"0.005";
  "0.01";"0.025";"0.05";"0.1";"0.25";"0.5";"1";"2.5";"5";"10";"+Inf");
.obs.bn:10000 25000 50000 100000 250000 500000 1000000 2500000 5000000 10000000 25000000 50000000 100000000 250000000 500000000 1000000000 2500000000 5000000000 10000000000;
.obs.z0:(count .obs.lt)#0j;
if[not `m in key `.obs;
  .obs.m:.obs.r:.obs.d:(`symbol$())!`long$();          / messages, rows, dropped rows, by table
  .obs.seen:(`symbol$())!`timestamp$();                / last update, by table
  .obs.sent:(`symbol$())!`timespan$();                 / send time of the batch about to arrive, by table
  .obs.err:.obs.qerr:.obs.serr:.obs.eod:0j;            / update, query and scrape errors; days ended
  .obs.uc:.obs.qc:.obs.z0; .obs.us:.obs.qs:0j;         / update and query time: bucket counts, total ns
  .obs.lc:.obs.data!(.obs.z0;.obs.z0); .obs.ls:.obs.data!0 0j;   / transit lag, by table
  .obs.fn:.obs.fw:.obs.fd:0j; .obs.ft:0Np;             / WDB flushes: count, rows, last ns, last success
  .obs.ed:0j];                                         / last end-of-day, ns

/ ── wrappers ────────────────────────────────────────────────────────────────────────────────
/ rows in one update: a table (subscriber), a list of columns, or one row of atoms (TP)
.obs.rc:{$[98h=type x; count x; 0>type first x; 1; count first x]};
/ the feed sends a batch_sent metric just ahead of each batch, on the same handle: remember its time
.obs.learn:{[x] {[tm;m;g] if[(m=`batch_sent) and `table in key g; .obs.sent[g`table]:tm]}'[x`time;x`metric;x`tags];};
/ the batch is in: how long since the feed stamped it? Once per batch_sent, so a sampled feed stays right
.obs.lag:{[t;e] if[t in key .obs.sent;
  v:("j"$"n"$e)-"j"$.obs.sent t; .obs.sent:(enlist t)_.obs.sent;
  if[v>=0; .obs.lc[t;.obs.bn binr v]+:1; .obs.ls[t]+:v]];};
.obs.upd:{[t;x]
  n:.obs.rc x; k:(.obs.role=`rdb) and t in .obs.data; c0:$[k; count get t; 0];
  s:.z.p; r:.[.obs.orig;(t;x);{.obs.err+:1; 'x}]; e:.z.p; v:"j"$e-s;
  .obs.m[t]:1+0^.obs.m t; .obs.r[t]:n+0^.obs.r t; .obs.seen[t]:e;
  .obs.uc[.obs.bn binr v]+:1; .obs.us+:v;
  if[k; dr:n-(count get t)-c0; if[dr>0; .obs.d[t]:dr+0^.obs.d t]];      / the RDB's soft cap drops whole batches
  if[.obs.role in `rdb`wdb; $[t=`metrics; .obs.learn x; t in .obs.data; .obs.lag[t;e]; ::]];
  r};
/ synchronous queries: time them, count the errors, answer as before
.obs.pgw:{s:.z.p; r:@[.obs.pg;x;{.obs.qerr+:1; 'x}]; v:"j"$.z.p-s; .obs.qc[.obs.bn binr v]+:1; .obs.qs+:v; r};
/ WDB timer: an error in the flush leaves .obs.ft where it was, and the age of .obs.ft is what we alert on
.obs.held:{t!{count get x} each t:.obs.data inter tables`.};
.obs.tsw:{i0:.wdb.i; h0:sum 0,value .obs.held[]; s:.z.p; .obs.prevts x; .obs.ft:.z.p;
  if[.wdb.i>i0; .obs.fn+:1; .obs.fw+:h0-sum 0,value .obs.held[]; .obs.fd:"j"$.obs.ft-s];};
/ the feed's timer: how long one tick takes to build and publish. Over the timer's period, it falls behind
.obs.tsf:{s:.z.p; r:.obs.prevts x; v:"j"$.z.p-s; .obs.uc[.obs.bn binr v]+:1; .obs.us+:v; r};
/ end of day: count it and time it
.obs.eodw:{s:.z.p; r:.obs.eod0 x; .obs.eod+:1; .obs.ed:"j"$.z.p-s; r};

/ ── text format ─────────────────────────────────────────────────────────────────────────────
/ numbers go out as longs, or as seconds built from a long of ns. string of a float keeps only \P digits (7
/ by default), so a byte count of 1234567890 would go out as 1.234568e+09.
.obs.j:{$[null x; "NaN"; string "j"$x]};
.obs.sec:{$[null x; "NaN"; x<0; "-",.obs.sec neg x; string[x div 1000000000],".",(neg 9)#"000000000",string x mod 1000000000]};
.obs.unix:{.obs.sec "j"$x-.obs.epoch};
.obs.tl:{"{table=\"",string[x],"\"}"};
/ one metric: name, type, help, label strings, value strings
.obs.g:{[nm;typ;hlp;labs;vls] ("# HELP ",nm," ",hlp;"# TYPE ",nm," ",typ),nm,/:labs,'" ",/:vls};
.obs.one:{[nm;typ;hlp;v] .obs.g[nm;typ;hlp;enlist"";enlist v]};
/ the same, one line per table, from a dictionary; nothing at all if it is empty
.obs.byt:{[nm;typ;hlp;f;d] $[count d; .obs.g[nm;typ;hlp;.obs.tl each key d;f each value d]; ()]};
/ one histogram series: l is "" or "table=\"bbo\","; c the bucket counts, s the total ns
.obs.h1:{[nm;l;c;s] b:$[count l; "{",(-1_l),"}"; ""]; cu:string sums c;
  ((nm,"_bucket{",l,"le=\""),/:.obs.lt,'"\"} ",/:cu),(nm,"_sum",b," ",.obs.sec s;nm,"_count",b," ",last cu)};
.obs.hh:{[nm;hlp] ("# HELP ",nm," ",hlp;"# TYPE ",nm," histogram")};

/ ── what each process reports ───────────────────────────────────────────────────────────────
/ every process. The memory_ and kdb_ names are kx-prom's, so panels built for it keep working
.obs.sProc:{w:.Q.w[]; q:"j"$sum each value .z.W;
  raze (.obs.one["memory_usage_bytes";"gauge";"memory allocated";.obs.j w`used];
    .obs.one["memory_heap_bytes";"gauge";"memory available in the heap";.obs.j w`heap];
    .obs.one["memory_heap_peak_bytes";"gauge";"maximum heap size so far";.obs.j w`peak];
    .obs.one["memory_mapped_bytes";"gauge";"mapped memory";.obs.j w`mmap];
    .obs.one["kdb_syms_total";"gauge";"number of symbols";.obs.j w`syms];
    .obs.one["kdb_handles_total";"gauge";"number of open handles";.obs.j count .z.W];
    .obs.one["tick_outq_bytes";"gauge";"bytes waiting in all output queues";.obs.j sum 0,q];
    .obs.one["tick_outq_max_bytes";"gauge";"bytes waiting in the longest output queue";.obs.j max 0,q];
    .obs.one["tick_scrape_errors_total";"counter";"sections of this page that failed";.obs.j .obs.serr])};
/ processes with an update function: TP, RDB, WDB
.obs.sUpd:{$[null .obs.ufn; ();
  raze (.obs.byt["tick_messages_total";"counter";"updates received";.obs.j;.obs.m];
    .obs.byt["tick_rows_total";"counter";"rows received";.obs.j;.obs.r];
    .obs.byt["tick_last_update_timestamp_seconds";"gauge";"when the last update arrived";.obs.unix;.obs.seen];
    .obs.one["tick_update_errors_total";"counter";"updates that signalled an error";.obs.j .obs.err];
    .obs.hh["tick_update_seconds";"time spent in the update function"];
    .obs.h1["tick_update_seconds";"";.obs.uc;.obs.us])]};
.obs.sQry:{raze (.obs.one["tick_query_errors_total";"counter";"synchronous queries that failed";.obs.j .obs.qerr];
    .obs.hh["tick_query_seconds";"time spent in synchronous queries"];
    .obs.h1["tick_query_seconds";"";.obs.qc;.obs.qs])};
.obs.sLag:{.obs.hh["tick_transit_seconds";"feed stamp to rows in memory"],
  raze {.obs.h1["tick_transit_seconds";"table=\"",string[x],"\",";.obs.lc x;.obs.ls x]} each .obs.data};
.obs.sHeld:{.obs.byt["tick_held_rows";"gauge";"rows in memory";.obs.j;.obs.held[]]};
.obs.sTp:{raze (.obs.byt["tick_tp_subscribers";"gauge";"subscribers per table";.obs.j;count each .u.w];
    .obs.one["tick_tp_log_messages";"gauge";"messages in today's log (.u.i)";.obs.j .u.i];
    .obs.one["tick_tp_log_bytes";"gauge";"size of today's log";.obs.j @[hcount;.u.L;0]];
    .obs.one["tick_tp_date_days";"gauge";"the TP's date, in days since 1970";.obs.j .u.d-1970.01.01];
    .obs.one["tick_eod_total";"counter";"days ended since load";.obs.j .obs.eod])};
.obs.sRdb:{raze (.obs.one["tick_rdb_cap_bytes";"gauge";"soft memory cap (-maxmb)";.obs.j .met.maxBytes];
    .obs.byt["tick_rows_dropped_total";"counter";"rows dropped at the soft memory cap";.obs.j;.obs.data!0^.obs.d .obs.data])};
.obs.sWdb:{raze (.obs.one["tick_wdb_flushes_total";"counter";"flushes that had data";.obs.j .obs.fn];
    .obs.one["tick_wdb_rows_written_total";"counter";"rows written to today/";.obs.j .obs.fw];
    .obs.one["tick_wdb_flush_seconds";"gauge";"duration of the last flush";.obs.sec .obs.fd];
    .obs.one["tick_wdb_last_flush_timestamp_seconds";"gauge";"when the flush timer last succeeded";.obs.unix .obs.ft];
    .obs.one["tick_wdb_partitions";"gauge";"int-partitions written today";.obs.j .wdb.i];
    .obs.one["tick_eod_total";"counter";"days ended since load";.obs.j .obs.eod];
    .obs.one["tick_eod_seconds";"gauge";"duration of the last end of day";.obs.sec .obs.ed])};
.obs.sIdb:{.obs.one["tick_idb_partitions";"gauge";"int-partitions loaded";.obs.j count .idb.loaded]};
.obs.sHdb:{raze (.obs.one["tick_hdb_eod_waiting";"gauge";"shards that reported end of day while others have not";.obs.j .hdb.eodCount];
    .obs.one["tick_hdb_dates";"gauge";"dates served";.obs.j count distinct @[get;`.Q.pv;()]])};
/ the feed's own scheduler slip: how far behind its timetable it is
.obs.sFeed:{raze (.obs.one["tick_feed_slip_seconds";"gauge";"how far the feed is behind its timetable";
      .obs.sec "j"$.z.p-.replay.wallStart+"n"$"j"$.replay.idx*.replay.sub*.replay.tickNs];
    .obs.one["tick_feed_batches_total";"counter";"batches published";.obs.j .replay.batchId];
    .obs.hh["tick_feed_tick_seconds";"time to build and publish one feed tick"];
    .obs.h1["tick_feed_tick_seconds";"";.obs.uc;.obs.us])};
/ bytes the feed is holding for each TP; a section of its own, since a one-TP feed has no .tp.h0
.obs.sFeedQ:{.obs.g["tick_feed_queue_bytes";"gauge";"bytes the feed is holding for each TP";
  ("{tp=\"TP0\"}";"{tp=\"TP1\"}");{.obs.j sum 0,"j"$.z.W x} each .tp`h0`h1]};
.obs.sects:(`tp`rdb`wdb`idb`hdb`gw`feed`other!(
  `sUpd`sTp; `sUpd`sQry`sLag`sHeld`sRdb; `sUpd`sLag`sHeld`sWdb; `sQry`sHeld`sIdb; `sQry`sHdb; enlist`sQry; `sFeed`sFeedQ; `sUpd`sQry)) .obs.role;
/ each section is trapped: one failure is counted and left out, and the rest of the page still goes out
.obs.page:{"\n" sv (raze {@[get ` sv `.obs,x;::;{.obs.serr+:1; ()}]} each `sProc,.obs.sects),enlist ""};
.obs.phw:{$["metrics"~first "?" vs x 0; .h.hy[`txt;.obs.page[]]; .obs.ph x]};

/ ── install, once ───────────────────────────────────────────────────────────────────────────
.obs.ufn:$[.obs.role=`tp; `.u.upd; .obs.role in `rdb`wdb; `upd; `];
.obs.efn:$[.obs.role=`tp; `.u.endofday; .obs.role=`wdb; `.u.end; `];
/ the installed function only looks up the wrapper by name, so loading obs.q again picks up new code
if[not `ph in key `.obs;
  if[not null .obs.ufn; .obs.orig:get .obs.ufn; .obs.ufn set {[t;x] .obs.upd[t;x]}];
  if[not null .obs.efn; .obs.eod0:get .obs.efn; .obs.efn set {.obs.eodw x}];
  if[.obs.role in `wdb`feed; .obs.prevts:get `.z.ts; .z.ts:$[.obs.role=`wdb; {.obs.tsw x}; {.obs.tsf x}]];
  .obs.pg:@[get;`.z.pg;{value}]; .z.pg:{.obs.pgw x};
  .obs.ph:@[get;`.z.ph;{{.h.hn["404 Not Found";`txt;"not found"]}}]; .z.ph:{.obs.phw x}];
.obs.stop:{
  if[not null .obs.ufn; .obs.ufn set .obs.orig];
  if[not null .obs.efn; .obs.efn set .obs.eod0];
  if[.obs.role in `wdb`feed; .z.ts:.obs.prevts];
  .z.pg:.obs.pg; .z.ph:.obs.ph;
  delete ph from `.obs;                                / lets a later load install again
  -1"obs: stopped";};
-1"obs: ",string[.obs.role]," on ",string[system"p"],", serving /metrics";
