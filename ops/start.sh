#!/bin/bash
set -eu
cd "$HOME/apps/onlynaiwas"
umask 077
systemctl --user start onlynaiwas-db
systemctl --user enable onlynaiwas-api onlynaiwas-web
systemctl --user restart onlynaiwas-api onlynaiwas-web
for i in {1..24}; do
 sleep 1
 if curl --noproxy '*' -fsS http://100.124.27.124:8080/api/health; then exit 0; fi
done
exit 1
