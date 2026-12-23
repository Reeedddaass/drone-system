#!/bin/sh
# Atsisiunčia siųstuvui reikalingas bibliotekas UŽFIKSUOTOMIS versijomis ir sudeda į lib/.
# Paleisti vieną kartą iš firmware/transmitter aplanko:  sh fetch-libs.sh
# Rezultatas (lib/ aplankas) keliamas į git, kad projektas kompiliuotųsi ir be interneto.
#
#  - id_open + utm (Steve Jack, MIT licencija): Remote ID siuntimas ESP32 plokštėje.
#  - opendroneid-core-c v2.0 (Apache 2.0): Remote ID pranešimų kodavimas pagal standartą.
#    id_open aprašas nurodo šiuos failus nukopijuoti į id_open aplanką ir v2.0 kaip išbandytą versiją.

# Sustoti esant klaidai
set -e

# Dirbame aplanke, kuriame yra šis skriptas
cd "$(dirname "$0")"

UAV_COMMIT=627a3283ae1da507cf30ab23ae018f420eded9b3   # uav_electronic_ids, 2023-05-07
ODID_TAG=v2.0                                         # opendroneid-core-c

TMP=$(mktemp -d)
git clone -q https://github.com/sxjack/uav_electronic_ids.git "$TMP/uav"
git -C "$TMP/uav" checkout -q "$UAV_COMMIT"
git clone -q https://github.com/opendroneid/opendroneid-core-c.git "$TMP/odid"
git -C "$TMP/odid" checkout -q "$ODID_TAG"

# Seni failai pašalinami, kad neliktų kitos versijos likučių
rm -rf lib/id_open lib/utm
mkdir -p lib/id_open lib/utm

# id_open: tik ESP32 reikalingi failai (be ESP8266 ir nRF52 variantų)
for f in id_open.h id_open.cpp id_open_esp32.cpp id_open_beacon.cpp; do
    cp "$TMP/uav/id_open/$f" lib/id_open/
done

# opendroneid-core-c failai, kuriuos id_open reikalauja turėti šalia savęs
for f in opendroneid.h opendroneid.c odid_wifi.h wifi.c; do
    cp "$TMP/odid/libopendroneid/$f" lib/id_open/
done

# utm: pagalbinė biblioteka (UTM_data struktūra, metrų skaičiavimas laipsniui)
cp "$TMP/uav/utm/utm.h" "$TMP/uav/utm/utm.cpp" lib/utm/

# Licencijos kartu su kodu
cp "$TMP/uav/LICENSE" lib/id_open/LICENSE-uav_electronic_ids
cp "$TMP/uav/LICENSE" lib/utm/LICENSE-uav_electronic_ids
cp "$TMP/odid/LICENSE" lib/id_open/LICENSE-opendroneid-core-c

rm -rf "$TMP"
echo "Bibliotekos sudėtos į lib/:"
ls lib/id_open lib/utm
