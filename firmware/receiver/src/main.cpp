#include <Arduino.h>
#include <WiFi.h>
#include <esp_wifi.h>
#include <opendroneid.h>
#include <PubSubClient.h>
#include <esp_sntp.h>
#include "secrets.h"

struct RidFrame {
  uint64_t t_rx;
  int8_t rssi;
  uint8_t counter;
  uint8_t pack_len;
  uint8_t pack[sizeof(ODID_MessagePack_encoded)];
  uint8_t src[6];
};

struct IdEntry {
  uint8_t mac[6];
  char id[ODID_ID_SIZE + 1];
  bool has_operator;
  double operator_lat;
  double operator_lon;
};

static void sniffer_cb(void *buf, wifi_promiscuous_pkt_type_t type);
static int find_remote_id(const uint8_t * frame, int len);
static void remember_id(const uint8_t *mac, const char *id);
static void remember_operator(const uint8_t *mac, double lat, double lon);
static IdEntry *find_entry(const uint8_t *mac);
static uint64_t now_ms_utc();
static void mqtt_connect();
static void publish_event(const RidFrame &f, const ODID_UAS_Data &uas, const IdEntry &entry);
static void publish_heartbeat();

static QueueHandle_t rid_queue;
static IdEntry id_table[4];
static int id_count = 0;
static WiFiClient wifi_client;
static PubSubClient mqtt(wifi_client);
static const uint32_t HEARTBEAT_MS = 5000;
static uint32_t last_heartbeat = 0;

void setup() {
  Serial.begin(115200);
  delay(1000);

  rid_queue = xQueueCreate(20, sizeof(RidFrame));

  WiFi.onEvent([](WiFiEvent_t e, WiFiEventInfo_t info) {
    Serial.printf("\nDisconnected, reason=%d\n", info.wifi_sta_disconnected.reason);
  }, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("Connect to Wi-Fi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.printf("\nConnected, IP: %s, channel: %d\n", WiFi.localIP().toString().c_str(), WiFi.channel());
  esp_wifi_set_ps(WIFI_PS_NONE);

  sntp_set_sync_interval(60000);
  configTime(0, 0, "192.168.50.1");
  Serial.print("Waiting for time");
  while (time(nullptr) < 1700000000) {
    delay(500);
    Serial.print(".");
  }
  Serial.println(" OK");

  esp_wifi_set_promiscuous_rx_cb(&sniffer_cb);
  esp_wifi_set_promiscuous(true);
  Serial.printf("Listening on channel %d\n", WiFi.channel());

  mqtt.setServer("192.168.50.1", 1883);
  mqtt.setBufferSize(512);
  mqtt_connect();
}

void loop() {
  if (!mqtt.connected()) {
    mqtt_connect();
  }
  mqtt.loop();

  if (millis() - last_heartbeat >= HEARTBEAT_MS) {
    last_heartbeat = millis();
    publish_heartbeat();
  }

  RidFrame f;
  if (xQueueReceive(rid_queue, &f, pdMS_TO_TICKS(100)) == pdTRUE) {
    ODID_MessagePack_encoded enc;
    memset(&enc, 0, sizeof(enc));
    memcpy(&enc, f.pack, f.pack_len);

    ODID_UAS_Data uas;
    odid_initUasData(&uas);
    decodeMessagePack(&uas, &enc);

    if (uas.BasicIDValid[0]) {
      remember_id(f.src, uas.BasicID[0].UASID);
    }

    if (uas.SystemValid) {
      remember_operator(f.src, uas.System.OperatorLatitude, uas.System.OperatorLongitude);
    }

    IdEntry *entry = find_entry(f.src);

    if (entry != NULL && uas.LocationValid) {
      publish_event(f, uas, *entry);
    }

    Serial.printf("cnt=%3u   RSSI=%d   ID=%s  lat=%.6f  lon=%.6f  time_stamp=%.1f   time=%llu\n",
       f.counter, f.rssi,
       entry ? entry->id : "unknown",
       uas.Location.Latitude, uas.Location.Longitude, uas.Location.TimeStamp,
       (unsigned long long) f.t_rx);
  }
}

static void sniffer_cb(void *buf, wifi_promiscuous_pkt_type_t type) {
  const wifi_promiscuous_pkt_t *pkt = (const wifi_promiscuous_pkt_t *) buf;

  if (type == WIFI_PKT_MGMT && pkt->payload[0] == 0x80) {
    int pos = find_remote_id(pkt->payload, pkt->rx_ctrl.sig_len);
    if (pos >= 0) {
      uint8_t size = pkt->payload[pos + 1];
      const uint8_t *data = &pkt->payload[pos + 2];

      RidFrame f;
      f.t_rx = now_ms_utc();
      f.rssi = pkt->rx_ctrl.rssi;
      f.counter = data[4];
      f.pack_len = min((int) size - 5, (int) sizeof(f.pack));
      memcpy(f.pack, &data[5], f.pack_len);
      memcpy(f.src, &pkt->payload[10], 6);
      xQueueSend(rid_queue, &f, 0);
    }
  }
}

static int find_remote_id(const uint8_t *frame, int len) {
  int pos = 36;
  int end = len - 4;

  while (pos + 2 <= end) {
    uint8_t id = frame[pos];
    uint8_t size = frame[pos + 1];
    const uint8_t *data = &frame[pos + 2];

    if (pos + 2 + size > end) {
      break;
    }

    if (id == 0xDD && size - 5 >= 0 && data[0] == 0xFA && data[1] == 0x0B && data[2] == 0xBC && data[3] == 0x0D) {
      return pos;
    }

    pos += 2 + size;
  }

  return -1;
}

static void remember_id(const uint8_t *mac, const char *id) {
  for (int i = 0; i < id_count; i++) {
    if (memcmp(id_table[i].mac, mac, 6) == 0) {
      strncpy(id_table[i].id, id, ODID_ID_SIZE);
      return;
    }
  }
  if (id_count < 4) {
    memcpy(id_table[id_count].mac, mac, 6);
    strncpy(id_table[id_count].id, id, ODID_ID_SIZE);
    id_table[id_count].id[ODID_ID_SIZE] = '\0';
    id_count++;
  }
}


static IdEntry *find_entry(const uint8_t *mac) {
  for (int i = 0; i < id_count; i++) {
    if (memcmp(id_table[i].mac, mac, 6) == 0) {
      return &id_table[i];
    }
  }
  return NULL;
}

static void remember_operator(const uint8_t *mac, double lat, double lon) {
  IdEntry *entry = find_entry(mac);
  if (entry == NULL) return;
  if (lat == 0.0 && lon == 0.0) return;

  entry->operator_lat = lat;
  entry->operator_lon = lon;
  entry->has_operator = true;
}

static uint64_t now_ms_utc() {
  struct timeval tv;
  gettimeofday(&tv, NULL);
  return (uint64_t) tv.tv_sec * 1000 + tv.tv_usec / 1000;
}

static void mqtt_connect() {
  while (!mqtt.connected()) {
    Serial.print("Connecting to MQTT... ");
    if (mqtt.connect(MQTT_USER, MQTT_USER, MQTT_PASS)) {
      Serial.println("OK");
    }
    else {
      Serial.printf("failed, state=%d, retry in 2 s\n", mqtt.state());
      delay(2000);
    }
  }
}

static void publish_event(const RidFrame &f, const ODID_UAS_Data &uas, const IdEntry &entry) {
  char topic[48];
  snprintf(topic, sizeof(topic), "drones/rid/%s/events", MQTT_USER);

  char op[64] = "";
  if (entry.has_operator) {
    snprintf(op, sizeof(op), ",\"operator_lat\":%.7f,\"operator_lon\":%.7f",
             entry.operator_lat, entry.operator_lon);
  }

  char json[384];
  snprintf(json, sizeof(json),
    "{\"event_id\":\"%s-%llu\",\"receiver_id\":\"%s\",\"transport\":\"mqtt\","
    "\"drone_id\":\"%s\",\"counter\":%u,\"rssi\":%d,"
    "\"lat\":%.7f,\"lon\":%.7f,\"alt\":%.1f,\"t_drone\":%.1f,\"t_rx\":%llu%s}",
    MQTT_USER, (unsigned long long) f.t_rx, MQTT_USER,
    entry.id, f.counter, f.rssi,
    uas.Location.Latitude, uas.Location.Longitude, uas.Location.AltitudeGeo,
    uas.Location.TimeStamp, (unsigned long long) f.t_rx, op);

  bool ok = mqtt.publish(topic, json);
  if (!ok) Serial.println("publish failed");
}

static void publish_heartbeat() { 
  char topic[48];
  snprintf(topic, sizeof(topic), "nodes/%s/heartbeat", MQTT_USER);
  
  char json[128];
  snprintf(json, sizeof(json),
   "{\"receiver_id\":\"%s\",\"t_rx\":%llu,\"uptime_s\":%lu}",
    MQTT_USER, (unsigned long long) now_ms_utc(), (unsigned long) (millis() / 1000));

  if (!mqtt.publish(topic, json)) {
    Serial.println("heartbeat publish failed");
  }
}