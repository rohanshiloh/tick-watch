# Watched Ticks, Measured Lag

### Observability & Alerting in q/KDB+

**Read the paper: [rohanshiloh.github.io/tick-watch](https://rohanshiloh.github.io/tick-watch/)**

*Companion to [Part Three: Sharded Ticks, Segmented History — The Machine](https://rohanshiloh.github.io/tickerplant.ai/)*

Prometheus, Alertmanager and Grafana on the two-shard tickerplant. Every process loads one file, `obs.q`, and serves `/metrics` on its own port. The paper's source is `index.html`.

    # 1. start the sharded stack (runbook steps 03 to 05), then in the FEED tab:  \p 5041
    # 2. load the exporter into every process
    cd ~/Code/tick-watch && q obs.q -push
    # 3. start the monitoring: docker, or native after  brew install prometheus grafana  (Homebrew has no Alertmanager)
    cd ~/Code/tick-watch && ./obs.sh docker
    # 4. receive alerts in q
    cd ~/Code/tick-watch && q alerts.q -p 5050

Targets: http://localhost:9090/targets. Dashboard: http://localhost:3000/d/sharded-tp/. Stop the monitoring with `./obs.sh stop`, and undo `obs.q` in a process with `.obs.stop[]`.

## Intraday liquidity

The [intraday liquidity engine](https://github.com/rohanshiloh/intraday-liquidity) serves its own `/metrics` on port 5062. Prometheus reads it every second under the job `liq`, and `prometheus/rules.yml` has three alerts for it: `LiquidityTrigger`, `LiquidityEmpty` and `LiquidityBelowBand`. The dashboard is http://localhost:3000/d/intraday-liquidity. With no engine running there are no series, so nothing fires.

## What has been checked

- **On the live stack, KDB-X 5.0 on a 14-core Apple Silicon MacBook:** all 11 processes scraped, the dashboard in Grafana 13.3.3, and `ProcessDown` and `SlowSubscriber` firing, reaching `alerts.q` or Grafana, and clearing.
- **Self-test:** all 19 checks in `obstest.q` pass. The wrapper costs 1,980 ns per update.
- **Without q:** every dashboard query and all 11 alert rules (`test/rules_test.yml`), against the stand-in `test/sim.py`.
- **Intraday liquidity, live:** the crash day at 120 times speed, scraped every second. The dashboard drew it in Grafana 13.3.3, and all three alerts fired and cleared. The rules also pass `promtool test rules`.
- **Not run yet:** Labs A and D, and the other nine alerts on the live stack.

To try the dashboard with no q running: `python3 test/sim.py serve`.
