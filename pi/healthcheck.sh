#!/usr/bin/env bash
# Riley's full health check: every part of the Pi, stressed and then verified. PASS / FAIL for each.
#   bash ~/robotFriend/pi/healthcheck.sh          (about 20 minutes; add "quick" for about 3)
#
# LESSON: why "stress, then verify". A fault that only shows up when the Pi is working hard (her
# faulty memory did exactly that) passes any test run on a quiet Pi. So each check here makes the
# Pi busy AND checks the answers came out right: memory patterns read back, files copied byte for
# byte, sums worked out twice. Run it on a new Pi before trusting it, and whenever something odd
# happens. Riley is stopped while it runs (so nothing else uses the memory), then started again.
set -uo pipefail
QUICK=$([ "${1:-}" = "quick" ] && echo 1 || echo 0)
PASS=0; FAIL=0; WARN=0
pass() { echo "  PASS  $*"; PASS=$((PASS + 1)); }
fail() { echo "  FAIL  $*"; FAIL=$((FAIL + 1)); }
warn() { echo "  WARN  $*"; WARN=$((WARN + 1)); }
need() { command -v "$1" >/dev/null || sudo apt-get install -y -qq "$2" >/dev/null; }
throttle() { vcgencmd get_throttled | cut -d= -f2; }
# LESSON: get_throttled is a set of yes/no flags packed into one number, not one "problem" code.
# Each flag has a bit: bit 0 = the voltage is low now, bit 16 = it has been low since start-up.
# Bit 3 = too hot now, bit 19 = got too hot since start-up (the Pi 4 slows itself at 80 C).
# Bits 1, 2, 17, 18 mean "slowed down", which low voltage OR heat can cause. So we read each flag.
# e.g. 0x80000 is only bit 19: it got hot, the power was fine.
low_volts() { [ $(( $1 & 0x10001 )) != 0 ]; }       # low voltage, now or since start-up
too_hot()   { [ $(( $1 & 0x80008 )) != 0 ]; }       # hit the soft temperature limit
check_power() {                                     # $1 = the reading, $2 = when ("since start-up", "under load")
    if low_volts "$1"; then
        fail "power dipped $2 ($1): the supply or its wiring (see LEARN.md, power)"
    else
        pass "no power problems $2 ($1)"
    fi
    too_hot "$1" && warn "got too hot $2 ($1): $(vcgencmd measure_temp | cut -d= -f2). Fit a heatsink or fan"
    return 0
}

echo "== Riley health check ($([ $QUICK = 1 ] && echo quick || echo full)) =="
need memtester memtester; need stress-ng stress-ng; need debsums debsums
sudo systemctl stop bolt-body 2>/dev/null; trap 'sudo systemctl start bolt-body 2>/dev/null' EXIT
before=$(throttle)

echo "-- Power and temperature"
check_power "$before" "since start-up"
echo "     $(vcgencmd measure_temp), $(vcgencmd measure_volts core)"

echo "-- Memory (memtester: writes patterns and reads them back)"
avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
size=$(( avail * 75 / 100 )); [ $QUICK = 1 ] && size=$(( size / 4 ))
loops=$([ $QUICK = 1 ] && echo 1 || echo 2)
if sudo memtester "${size}M" "$loops" > /tmp/memtester.log 2>&1 && ! grep -q FAILURE /tmp/memtester.log; then
    pass "memory: ${size} MB, $loops pass(es), no errors"
else
    fail "memory: $(grep -c FAILURE /tmp/memtester.log) errors in ${size} MB (the Pi's memory is faulty: see /tmp/memtester.log)"
fi

echo "-- The chip and memory under full load (stress-ng, checking its own answers)"
secs=$([ $QUICK = 1 ] && echo 30 || echo 300)
# stress-ng tags its own problems "fail:" or "error:" and ends with a "failed: N" count. Searching for
# the bare word "fail" matched "failed: 0" on every good run, so we read those exact markers instead.
if stress-ng --cpu 4 --vm 2 --vm-bytes 25% --verify --timeout "${secs}s" --metrics-brief > /tmp/stress.log 2>&1 \
        && ! grep -qE "^stress-ng: (fail|error):|failed: [1-9]|corrupt" /tmp/stress.log; then
    pass "all 4 cores and memory busy for ${secs} s, every answer checked"
else
    fail "load test found mistakes (see /tmp/stress.log)"
fi
during=$(throttle)
check_power "$during" "under load"
echo "     after load: $(vcgencmd measure_temp)"

echo "-- Storage: copies must come back byte for byte"
copies=$([ $QUICK = 1 ] && echo 3 || echo 10)
head -c 300M /dev/urandom > /tmp/hc.bin 2>/dev/null || head -c 300M /dev/urandom > ~/hc.bin
src=$( [ -f /tmp/hc.bin ] && echo /tmp/hc.bin || echo ~/hc.bin )
bad=0
for i in $(seq "$copies"); do
    cp "$src" ~/hc2.bin; sync; sudo sh -c 'echo 3 > /proc/sys/vm/drop_caches'
    n=$(cmp -l "$src" ~/hc2.bin | wc -l); bad=$((bad + n))
done
rm -f ~/hc2.bin
[ "$bad" = 0 ] && pass "SD card: $copies copies of 300 MB, all identical" || fail "SD card: $bad bytes came back wrong in $copies copies"
if mountpoint -q /mnt/riley-backup || lsblk -no MOUNTPOINT /dev/sda1 2>/dev/null | grep -q .; then
    dir=$(mountpoint -q /mnt/riley-backup && echo /mnt/riley-backup || lsblk -no MOUNTPOINT /dev/sda1 | head -1)
    sudo cp "$src" "$dir/hc.bin"; sync; sudo sh -c 'echo 3 > /proc/sys/vm/drop_caches'
    n=$(sudo cmp -l "$src" "$dir/hc.bin" | wc -l); sudo rm -f "$dir/hc.bin"
    [ "$n" = 0 ] && pass "USB stick: copy identical" || fail "USB stick: $n bytes came back wrong"
fi
rm -f "$src"
sudo debsums -s > /tmp/debsums.log 2>&1 && [ ! -s /tmp/debsums.log ] && pass "every system file matches its known-good fingerprint" \
    || fail "$(wc -l < /tmp/debsums.log) system files changed or damaged (see /tmp/debsums.log)"
git -C ~/robotFriend fsck > /tmp/gitfsck.log 2>&1 && ! grep -q error /tmp/gitfsck.log && pass "her code (git) is undamaged" \
    || fail "her code has damaged files (see /tmp/gitfsck.log): re-download it"
dmesg | grep -qiE "I/O error|mmc.*error|EXT4-fs error" && fail "the kernel logged storage errors (dmesg)" || pass "no storage errors in the kernel log"

echo "-- Her parts"
aplay -l 2>/dev/null | grep -q sndrpigooglevoi && pass "sound card (mic and amp)" || fail "sound card not found (check /boot/firmware/config.txt)"
found=0
for _ in 1 2 3; do                                  # i2cdetect lives in /usr/sbin; ask up to 3 times
    sudo /usr/sbin/i2cdetect -y 1 2>&1 | grep -qE "^40:[[:space:]]+40" && { found=1; break; }
    sleep 1
done
[ "$found" = 1 ] && pass "servo board answers on I2C (40)" || fail "servo board not found on I2C (wiring: pins 3, 5, 17, 25)"
ls /dev/spidev0.0 >/dev/null 2>&1 && pass "screen's SPI bus is on" || fail "SPI is off: sudo raspi-config nonint do_spi 0"
# the camera list can come out on either output stream, so read both
{ rpicam-hello --list-cameras 2>&1 || libcamera-hello --list-cameras 2>&1; } | grep -qE "^[0-9]+ : " \
    && pass "camera found" || fail "camera not found (ribbon cable?)"
ls /sys/class/pwm/pwmchip*/pwm0 >/dev/null 2>&1 && pass "screen dimming chip (PWM) is set up" || echo "  ----  dimming chip not in use (fine if her LED wire is on pin 16)"
ping -c1 -W3 "$(grep -oP 'BRAIN_URL=https?://\K[^:/]+' ~/robotFriend/pi/bolt.env 2>/dev/null || echo 192.168.4.58)" >/dev/null 2>&1 \
    && pass "the mini PC (her brain) answers on the network" || fail "can't reach the mini PC"

echo "== $PASS passed, $FAIL failed, $WARN warnings =="
[ "$FAIL" = 0 ] && echo "Everything checked out." || echo "Fix the FAILs above, starting with the first."
