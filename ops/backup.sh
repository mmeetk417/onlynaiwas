#!/bin/bash
set -eu
cd "$HOME/apps/onlynaiwas"
systemctl --user stop onlynaiwas-api
trap 'systemctl --user start onlynaiwas-api' EXIT
nice -n 17 runtime/bin/python -m app.backup
