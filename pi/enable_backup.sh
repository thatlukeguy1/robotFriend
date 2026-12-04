#!/usr/bin/env bash
# Turns on Riley's nightly backup (pi/backup.sh) at 3:17 every night. Run once:
#   bash ~/robotFriend/pi/enable_backup.sh
set -euo pipefail
PI_DIR="$(cd "$(dirname "$0")" && pwd)"
sudo tee /etc/systemd/system/riley-backup.service > /dev/null <<UNIT
[Unit]
Description=Riley's nightly Pi backup to the USB stick
RequiresMountsFor=/mnt/riley-backup

[Service]
Type=oneshot
User=$USER
Environment=RILEY_HOME=$HOME
ExecStart=/usr/bin/env bash $PI_DIR/backup.sh
UNIT
sudo tee /etc/systemd/system/riley-backup.timer > /dev/null <<UNIT
[Unit]
Description=Riley's nightly Pi backup

[Timer]
OnCalendar=*-*-* 03:17
Persistent=true

[Install]
WantedBy=timers.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable --now riley-backup.timer
echo "Nightly backup on. Next run:"
systemctl list-timers riley-backup.timer --no-pager | head -2
