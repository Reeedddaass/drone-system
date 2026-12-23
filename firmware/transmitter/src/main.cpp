// Remote ID siųstuvas („dronas“) ESP32-S3 plokštei. Žvalgybinis bandymas (2 žingsnis).
//
// Ką daro: transliuoja tikrus Remote ID Wi-Fi Beacon kadrus 6 kanalu (id_open biblioteka).
// Drono ID, vieta ir judėjimas – užprogramuoti: „dronas“ skrenda apskritimu aplink centrinį tašką.
// Kas sekundę į USB išvestį rašo, kur „dronas“ turėjo būti (palyginimo „tiesa“).

#include <Arduino.h>
#include <math.h>
#include <sys/time.h>
#include "id_open.h"

// ---------------- Nustatymai ----------------

// Drono ir operatoriaus identifikatoriai (bandomieji)
static const char *DRONE_ID    = "TEST-DRONE-01";
static const char *OPERATOR_ID = "LTU-OP-TEST01";

// Maršruto centras; čia pat „stovi“ operatorius. Laikinas taškas, tikslinsime prieš S7.
static const double CENTER_LAT = 55.7000;
static const double CENTER_LON = 21.1400;

static const float RADIUS_M  = 50.0f;   // apskritimo spindulys, m
static const float ALT_AGL_M = 50.0f;   // aukštis virš žemės, m
static const float SPEED_MS  = 5.0f;    // greitis, m/s (vienas ratas ~63 s)

static const uint32_t UPDATE_MS = 500;  // kas kiek ms perskaičiuojama vieta ir kviečiamas siuntimas

// ---------------- Kintamieji ----------------

static ID_OpenDrone  squitter;    // Remote ID siųstuvas (id_open)
static UTM_Utilities utm_utils;   // pagalbinės funkcijos (metrai laipsniui)
static UTM_parameters params;     // pastovūs duomenys: ID, operatorius, kategorija
static UTM_data       data;       // kintantys duomenys: laikas, vieta, greitis

static double m_per_deg_lat = 0.0, m_per_deg_lon = 0.0;

// Laikrodį įrašo į UTM_data laukus. Iš jų id_open sudaro Remote ID laiko žymą.
static void fill_time(UTM_data *d) {
    struct timeval tv;
    struct tm      t;

    gettimeofday(&tv, NULL);
    gmtime_r(&tv.tv_sec, &t);

    d->years   = t.tm_year + 1900;
    d->months  = t.tm_mon + 1;
    d->days    = t.tm_mday;
    d->hours   = t.tm_hour;
    d->minutes = t.tm_min;
    d->seconds = t.tm_sec;
    d->csecs   = tv.tv_usec / 10000;   // šimtosios sekundės dalys
}

void setup() {
    Serial.begin(115200);
    delay(1000);
    Serial.println("\nRemote ID siustuvas (id_open), 6 kanalas");

    // Laikrodis. Kol kas nustatoma fiksuota data: bandymui svarbu tik tai, kad laikas eina.
    // Kaip siųstuvui gauti tikrą laiką, nuspręsime po bandymo.
    struct tm start = {};
    start.tm_year = 2026 - 1900;
    start.tm_mon  = 11;           // gruodis (0 = sausis)
    start.tm_mday = 13;
    start.tm_hour = 12;
    struct timeval tv = { mktime(&start), 0 };
    settimeofday(&tv, NULL);

    // Pastovūs duomenys
    memset(&params, 0, sizeof(params));
    strncpy(params.UAV_id, DRONE_ID, sizeof(params.UAV_id) - 1);
    strncpy(params.UAS_operator, OPERATOR_ID, sizeof(params.UAS_operator) - 1);
    params.ID_type     = 1;   // ID tipas: serijos numeris
    params.UA_type     = 2;   // orlaivio tipas: sraigtasparnis / multikopteris
    params.region      = 1;   // ES
    params.EU_category = 1;   // „Open“ kategorija
    params.EU_class    = 1;   // C1 klasė

    squitter.init(&params);

    // Kintantys duomenys: pradinės reikšmės
    memset(&data, 0, sizeof(data));
    data.base_latitude  = CENTER_LAT;   // operatoriaus vieta
    data.base_longitude = CENTER_LON;
    data.base_alt_m     = 0.0f;
    data.base_valid     = 1;            // operatoriaus vieta žinoma (R3 taisyklei)
    data.satellites     = 8;            // id_open siunčia vietą tik tada, kai „palydovų“ pakanka

    // Kiek metrų yra viename platumos ir ilgumos laipsnyje šioje vietoje
    utm_utils.calc_m_per_deg(CENTER_LAT, &m_per_deg_lat, &m_per_deg_lon);
}

void loop() {
    static uint32_t last_update = 0, last_print = 0;
    uint32_t now_ms = millis();

    if (now_ms - last_update < UPDATE_MS) {
        return;
    }
    last_update = now_ms;

    // Vieta apskritime: kampas didėja pastoviu greičiu (kampinis greitis = v / r)
    float angle = fmodf((SPEED_MS / RADIUS_M) * (now_ms / 1000.0f), 2.0f * PI);
    float x_m   = RADIUS_M * sinf(angle);   // poslinkis į rytus nuo centro
    float y_m   = RADIUS_M * cosf(angle);   // poslinkis į šiaurę nuo centro

    data.latitude_d  = CENTER_LAT + y_m / m_per_deg_lat;
    data.longitude_d = CENTER_LON + x_m / m_per_deg_lon;
    data.alt_agl_m   = ALT_AGL_M;
    data.alt_msl_m   = ALT_AGL_M;   // supaprastinimas: žemės aukštis 0 m

    // Skrenda pagal laikrodžio rodyklę, todėl kryptis = kampas + 90°
    data.heading  = ((int)(angle * 180.0f / PI) + 90) % 360;
    data.speed_kn = (int)(SPEED_MS / 0.514444f + 0.5f);   // m/s → mazgai

    fill_time(&data);
    squitter.transmit(&data);   // biblioteka pati sprendžia, kada siųsti beacon kadrą

    // Kartą per sekundę: kur „dronas“ turėjo būti
    if (now_ms - last_print >= 1000) {
        last_print = now_ms;
        Serial.printf("%02d:%02d:%02d.%02d  lat=%.6f lon=%.6f  kryptis=%d  greitis=%d kn\n",
                      data.hours, data.minutes, data.seconds, data.csecs,
                      data.latitude_d, data.longitude_d, data.heading, data.speed_kn);
    }
}
