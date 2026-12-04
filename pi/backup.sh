#!/usr/bin/env bash
# Riley's nightly Pi backup: the files that only exist on the Pi, onto the USB stick.
#   bash ~/robotFriend/pi/backup.sh          (the timer runs it every night; see LEARN.md)
#
# LESSON: what's worth backing up. Her code is on GitHub and her brain's data is on the mini PC
# (backup.sh there). Only three things live ONLY on the Pi: bolt.env (her settings, with passwords),
# ~/.config/riley (the faces she's been taught, and the echo setting) and the brain's public certificate.
# Each night's copy is one small file, readable by you only; the last 14 are kept.
set -euo pipefail
STICK=/mnt/riley-backup
HOME_DIR="${RILEY_HOME:-/home/thatlukeguy}"
KEEP=14

if ! mountpoint -q "$STICK"; then
    echo "Backup skipped: the USB stick isn't mounted at $STICK."
    exit 1
fi
umask 077
name="$STICK/riley-pi-$(date +%Y-%m-%d).tgz"
files=()
for f in robotFriend/pi/bolt.env robotFriend/pi/bolt-ca.crt .config/riley; do
    [ -e "$HOME_DIR/$f" ] && files+=("$f")
done
tar czf "$name.part" -C "$HOME_DIR" "${files[@]}"
mv "$name.part" "$name"                       # only a finished file gets the real name
chmod 600 "$name"
ls -1t "$STICK"/riley-pi-*.tgz | tail -n +$((KEEP + 1)) | xargs -r rm --
sync                                          # really on the stick before we say so
echo "Backed up ${files[*]} to $name"
