#!/usr/bin/env bash
# obs.sh: start or stop Prometheus, Alertmanager and Grafana for the sharded stack.
#   ./obs.sh docker    in containers (needs Docker Desktop, or another Docker engine)
#   ./obs.sh native    as local processes (needs: brew install prometheus grafana)
#                      Homebrew has no Alertmanager: without one on your PATH, alerts show in Grafana but go nowhere
#   ./obs.sh stop      stop whichever is running; history is kept
# It never touches the q processes. Load the exporter into those with: q obs.q -push
set -eu
cd "$(dirname "$0")"; mkdir -p .run/log
render(){                                             # $1: where q is, $2: where Alertmanager is
  sed -e "s/AMHOST/$2/" -e "s/HOST:/$1:/" prometheus/prometheus.yml > .run/prometheus.yml
  cp prometheus/rules.yml .run/rules.yml
  sed -e "s/HOST:/$1:/" alertmanager/alertmanager.yml > .run/alertmanager.yml; }
stop_native(){ for n in prometheus alertmanager grafana; do
    if [ -f ".run/$n.pid" ]; then kill "$(cat ".run/$n.pid")" 2>/dev/null || true; rm -f ".run/$n.pid"; fi; done; }
bg(){ n=$1; shift; nohup "$@" > ".run/log/$n.log" 2>&1 & echo $! > ".run/$n.pid"; }
case "${1:-}" in
  docker) render host.docker.internal alertmanager; docker compose up -d; echo docker > .run/mode ;;
  native)
    render localhost localhost; stop_native; echo native > .run/mode
    bg prometheus prometheus --config.file=.run/prometheus.yml --storage.tsdb.path=.run/prom --web.listen-address=127.0.0.1:9090
    if command -v alertmanager >/dev/null; then
      bg alertmanager alertmanager --config.file=.run/alertmanager.yml --storage.path=.run/am --web.listen-address=127.0.0.1:9093 --cluster.listen-address=
    else echo "obs.sh: alertmanager not found, skipped: no alerts will be sent"; fi
    if command -v grafana >/dev/null; then
      export PROM_URL=http://localhost:9090 DASH_DIR="$PWD/grafana/dashboards" GF_PATHS_PROVISIONING="$PWD/grafana/provisioning" \
        GF_PATHS_DATA="$PWD/.run/grafana" GF_SERVER_HTTP_ADDR=127.0.0.1 GF_ANALYTICS_REPORTING_ENABLED=false
      bg grafana grafana server --homepath "${GRAFANA_HOME:-$(brew --prefix grafana)/share/grafana}"
    else echo "obs.sh: grafana not found, skipped"; fi ;;
  stop) stop_native      # ask Docker only if that is how it was started: a frozen Docker never answers
    if [ "$(cat .run/mode 2>/dev/null)" != native ] && command -v docker >/dev/null; then docker compose down; fi; rm -f .run/mode; exit 0 ;;
  *) sed -n '2,7p' "$0"; exit 2 ;;
esac
echo "Grafana http://localhost:3000   Prometheus http://localhost:9090/targets   Alertmanager http://localhost:9093"
