#!/bin/sh

set -e

IPT="iptables -w"
IP6T="ip6tables -w"
IF=wlan0
CHAIN=DRONE-WLAN-IN

stop() {
    while $IPT -D INPUT -i $IF -j $CHAIN 2>/dev/null; do :; done
    while $IPT -D DOCKER-USER -i $IF -j DROP 2>/dev/null; do :; done
    while $IPT -D DOCKER-USER -o $IF -j DROP 2>/dev/null; do :; done
    $IPT -F $CHAIN 2>/dev/null || true    # išvalyti grandinę
    $IPT -X $CHAIN 2>/dev/null || true    # ištrinti grandinę
    while $IP6T -D INPUT -i $IF -j DROP 2>/dev/null; do :; done
    while $IP6T -D FORWARD -i $IF -j DROP 2>/dev/null; do :; done
}

start() {
    stop
    $IPT -N $CHAIN
    $IPT -A $CHAIN -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
    $IPT -A $CHAIN -p udp --dport 67 -j ACCEPT
    $IPT -A $CHAIN -p udp --dport 123 -j ACCEPT
    $IPT -A $CHAIN -p tcp --dport 1883 -j ACCEPT
    $IPT -A $CHAIN -p tcp --dport 8000 -j ACCEPT
    $IPT -A $CHAIN -p icmp -j ACCEPT
    $IPT -A $CHAIN -j DROP
    $IPT -I INPUT 1 -i $IF -j $CHAIN

    $IPT -N DOCKER-USER 2>/dev/null || true
    $IPT -I DOCKER-USER 1 -i $IF -j DROP
    $IPT -I DOCKER-USER 1 -o $IF -j DROP

    $IP6T -I INPUT 1 -i $IF -j DROP
    $IP6T -I FORWARD 1 -i $IF -j DROP
}

case "$1" in
    start) start ;;
    stop)  stop ;;
    *)     echo "Naudojimas: $0 start|stop"; exit 1 ;;
esac
