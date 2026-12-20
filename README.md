# Watched Ticks, Measured Lag

### Observability & Alerting in q/KDB+

*Companion to [Part Three: Sharded Ticks, Segmented History — The Machine](https://rohanshiloh.github.io/tickerplant.ai/)*

Prometheus, Alertmanager and Grafana on the two-shard tickerplant. Every process loads one file, `obs.q`, and serves `/metrics` on its own port. The paper is `index.html`.

    # 1. start the sharded stack (runbook steps 03 to 05), then in the FEED tab:  \p 5041
    # 2. load the exporter into every process
    cd ~/Code/tick-watch && q obs.q -push
    # 3. start the monitoring: docker, or native after  brew install prometheus alertmanager grafana
    cd ~/Code/tick-watch && ./obs.sh docker
    # 4. receive alerts in q
    cd ~/Code/tick-watch && q alerts.q -p 5050

Grafana: http://localhost:3000. Stop the monitoring with `./obs.sh stop`, and undo `obs.q` in a process with `.obs.stop[]`.

## What has been checked

- **Passed on KDB-X 5.0:** all 19 checks in `obstest.q`. The wrapper cost 1,980 ns per update on a 14-core Apple Silicon MacBook.
- **Not run yet:** `obs.q` inside the live stack, `alerts.q`, the Docker setup, and the dashboard inside Grafana.
- **Checked without q:** all 11 targets scraped by Prometheus 3.17 from `test/sim.py`, a stand-in with invented numbers; every dashboard query; all 11 alert rules (`test/rules_test.yml`); one alert delivered through Alertmanager 0.35.1.

To try the dashboard with no q running: `python3 test/sim.py serve`.

## Licences

kx-prom (where the metric names and endpoint come from), Prometheus and Alertmanager are Apache 2.0. Grafana is AGPLv3. The q runtime is proprietary.

---

rohanshiloh@outlook.com · [github.com/rohanshiloh/tick-watch](https://github.com/rohanshiloh/tick-watch)
