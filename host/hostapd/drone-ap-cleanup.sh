#!/bin/bash
# The Pi access point keeps the old entry of a restarted receiver and refuses it (reason=2).
# Receivers send a heartbeat every 5 s, so a silent station is gone: forget it.
while true; do
    iw dev wlan0 station dump |
        awk '/^Station/ {mac = $2} /inactive time/ {if ($3 > 20000) print mac}' |
        while read -r mac; do
            echo "removing silent station $mac"
            iw dev wlan0 station del "$mac"
        done
    sleep 5
done
