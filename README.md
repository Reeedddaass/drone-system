# Dronų incidentų koreliavimo ir valdymo sistema oro uostui

Kursinio darbo prototipas. Du ESP32 imtuvai priima drono transliuojamą Remote ID signalą, o serveris jų pranešimus susieja į incidentus, įvertina pasitikėjimą ir pagal taisykles įspėja atsakingus asmenis.

## Projekto struktūra

```
├── compose.yaml            Mosquitto ir serverio konteineriai
├── firmware/               ESP32 programos (PlatformIO)
│   ├── transmitter/        siųstuvas, imituojantis droną
│   └── receiver/           imtuvas; aplinkos rx1 ir rx2
├── server/                 serveris (Python)
│   ├── main.py             FastAPI: skydelio puslapis, SSE, darbuotojo veiksmai
│   ├── dashboard.html      skydelis
│   ├── mqtt_client.py      pranešimų priėmimas ir tikrinimas, laikmatis
│   ├── models.py           pranešimų formatas
│   ├── dedup.py            pasikartojančių pranešimų atpažinimas
│   ├── confidence.py       pasitikėjimo skaičiavimas
│   ├── incidents.py        incidentai ir jų būsenos (T1–T8)
│   ├── alerts.py           įspėjimų taisyklės (R1–R5)
│   ├── storage.py          SQLite duomenų bazė
│   └── Dockerfile
├── mosquitto/              MQTT brokerio nustatymai ir teisės (ACL)
├── host/                   Raspberry Pi nustatymai: Wi-Fi prieigos taškas, DHCP, laikas, ugniasienė
└── tools/                  bandymų ir matavimų įrankiai
    ├── measure.py          delsa, praradimas, laikrodžių skirtumas
    ├── gaps.py             imtuvų ryšio trūkiai
    ├── report.py           būsenų ir įspėjimų eiga nuo nurodyto laiko
    └── load.py             apkrovos bandymas
```

## Paleidimas

Reikia Raspberry Pi su Docker, pritaikytais `host/` nustatymais ir sukurtais Mosquitto naudotojais (`server`, `rx1`, `rx2`).

Šakniniame aplanke sukurti `.env`:

```
MQTT_PASS='server naudotojo slaptažodis'
```

Paleisti:

```bash
docker compose up -d --build
```

Skydelis: `http://<Raspberry Pi adresas>:8000`

Imtuvams reikia failo `firmware/receiver/include/secrets.h` su Wi-Fi ir MQTT prisijungimo duomenimis. Įkelti:

```bash
cd firmware/receiver
pio run -e rx1 -t upload
pio run -e rx2 -t upload
```

Slaptažodžiai (`.env`, `secrets.h`, Mosquitto slaptažodžių failas) saugykloje nelaikomi.

## Naudojamos bibliotekos

- [uav_electronic_ids](https://github.com/sxjack/uav_electronic_ids) (`id_open`) – Remote ID siuntimas, MIT
- [opendroneid-core-c](https://github.com/opendroneid/opendroneid-core-c) – Remote ID formatas, Apache 2.0
- PubSubClient, FastAPI, Pydantic, paho-mqtt
