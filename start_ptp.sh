#!/usr/bin/env bash
set -euo pipefail

IFACE="${1:-eno1}"

if (( EUID != 0 )); then
    exec sudo bash "$0" "$@"
fi

for cmd in ptp4l phc2sys ethtool ip pgrep; do
    command -v "$cmd" >/dev/null || {
        echo "Missing command: $cmd (install linuxptp and ethtool)" >&2
        exit 1
    }
done

ip link show dev "$IFACE" >/dev/null
CAPS=$(ethtool -T "$IFACE")
for cap in SOF_TIMESTAMPING_TX_HARDWARE SOF_TIMESTAMPING_RX_HARDWARE SOF_TIMESTAMPING_RAW_HARDWARE; do
    if ! grep -q "$cap" <<< "$CAPS"; then
        echo "Hardware timestamp capability missing: $cap on $IFACE" >&2
        exit 1
    fi
done
if ! grep -Eq 'PTP Hardware Clock: [0-9]+' <<< "$CAPS"; then
    echo "No PTP hardware clock found on $IFACE" >&2
    exit 1
fi
if pgrep -x ptp4l >/dev/null || pgrep -x phc2sys >/dev/null; then
    echo 'PTP processes already running. Stop the existing instance first.' >&2
    exit 1
fi

PTP_PID=''
PHC_PID=''
cleanup() {
    trap - EXIT INT TERM
    for pid in "$PTP_PID" "$PHC_PID"; do
        if [[ -n "$pid" ]]; then
            kill "$pid" 2>/dev/null || true
        fi
    done
    wait 2>/dev/null || true
    echo 'PTP processes stopped.'
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo "Starting PTP on $IFACE (Ubuntu -> PHC -> Livox). Ctrl+C to stop."
phc2sys -s CLOCK_REALTIME -c "$IFACE" -O 0 -m &
PHC_PID=$!
sleep 2
kill -0 "$PHC_PID"
ptp4l -i "$IFACE" -H -4 -E -m -l 6 &
PTP_PID=$!
# If either process exits, stop the other one as well.
wait -n "$PHC_PID" "$PTP_PID"
