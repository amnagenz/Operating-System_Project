#!/usr/bin/env bash
# check_alerts.sh - run one alert check and write any alerts to logs/resource_manager.log.
# This is the job that cron runs. You can also run it by hand:
#   bash scripts/check_alerts.sh

cd "$(dirname "$0")/.." || exit 1
python3 -m modules.limits_alerts --check
