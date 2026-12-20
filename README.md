# Watched Ticks, Measured Lag

### Observability & Alerting in q/KDB+

*Companion to [Part Three: Sharded Ticks, Segmented History — The Machine](https://rohanshiloh.github.io/tickerplant.ai/)*

Prometheus, Alertmanager and Grafana on the two-shard tickerplant. Every process loads one file, `obs.q`, and serves `/metrics` on its own port. The paper is `index.html`.

    # 1. start the sharded stack (runbook steps 03 to 05), then in the FEED tab:  \p 5041
    # 2. load the exporter into every process
    cd ~/Code/tick-watch && q obs.q -push
    # 3. start the monitoring: docker, or native after  brew install prometheus grafana  (Homebrew has no Alertmanager)
    cd ~/Code/tick-watch && ./obs.sh docker
    # 4. receive alerts in q
    cd ~/Code/tick-watch && q alerts.q -p 5050

Grafana: http://localhost:3000. Stop the monitoring with `./obs.sh stop`, and undo `obs.q` in a process with `.obs.stop[]`.

## What has been checked

- **On the live stack, KDB-X 5.0 on a 14-core Apple Silicon MacBook:** all 11 processes scraped, the dashboard in Grafana 13.3.3, and `ProcessDown` and `SlowSubscriber` firing, reaching `alerts.q` or Grafana, and clearing.
- **Self-test:** all 19 checks in `obstest.q` pass. The wrapper costs 1,980 ns per update.
- **Without q:** every dashboard query and all 11 alert rules (`test/rules_test.yml`), against the stand-in `test/sim.py`.
- **Not run yet:** Labs A and D, and the other nine alerts on the live stack.

To try the dashboard with no q running: `python3 test/sim.py serve`.

## Licences

kx-prom (where the metric names and endpoint come from), Prometheus and Alertmanager are Apache 2.0. Grafana is AGPLv3. The q runtime is proprietary.

---

rohanshiloh@outlook.com · [github.com/rohanshiloh/tick-watch](https://github.com/rohanshiloh/tick-watch)
