/ alerts.q: receive Alertmanager's webhook in q and keep every alert in a table.
/   cd ~/Code/tick-watch && q alerts.q -p 5050
alerts:([] time:`timestamp$(); status:`symbol$(); alert:`symbol$(); severity:`symbol$(); proc:`symbol$(); shard:`symbol$(); summary:());
.al.s:{[d;k] $[k in key d; d k; ""]};                   / a label or annotation, or "" if it has none
.al.add:{[a] l:a`labels; `alerts insert (.z.p; `$a`status; `$.al.s[l;`alertname]; `$.al.s[l;`severity];
    `$.al.s[l;`proc]; `$.al.s[l;`shard]; enlist .al.s[a`annotations;`summary]);
  -1 string[.z.p]," ",a[`status]," ",.al.s[l;`alertname]," ",.al.s[l;`proc]," ",.al.s[a`annotations;`summary];};
/ x 0 is the request text; the JSON starts at the first brace
.z.pp:{[x] b:.j.k (x[0]?"{")_x 0; .al.add each b`alerts; .h.hy[`json;"{}"]};
/ still firing: the last status of each alert and process
firing:{select from (select last time,last status,last summary by alert,proc,shard from alerts) where status=`firing};
-1"alerts: listening on ",string system"p";
