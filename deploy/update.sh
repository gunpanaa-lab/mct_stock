#!/usr/bin/env bash
# Pull the latest code from GitHub and restart the app.
# Run on the server: sudo /opt/mct_stock/deploy/update.sh
set -euo pipefail
cd /opt/mct_stock
sudo -u mct git pull --ff-only
sudo -u mct .venv/bin/pip install -q -r requirements.txt
sudo -u mct .venv/bin/python vision.py download   # photo recognition model, 88 MB, first time only
cp deploy/mct-stock.service /etc/systemd/system/mct-stock.service
systemctl daemon-reload
systemctl restart mct-stock
systemctl --no-pager --lines=5 status mct-stock
