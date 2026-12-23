#include <Arduino.h>
#include <WiFi.h>
#include <esp_wifi.h>

static void sniffer_cb(void *buf, wifi_promiscuous_pkt_type_t type);
static bool is_remote_id(const uint8_t * frame, int len);

static volatile uint32_t beacon_count = 0;
static volatile uint32_t rid_count = 0;

void setup() {
  Serial.begin(115200);
  delay(1000);

  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  esp_wifi_set_ps(WIFI_PS_NONE);

  esp_wifi_set_promiscuous_rx_cb(&sniffer_cb);
  esp_wifi_set_promiscuous(true);
  esp_wifi_set_channel(6, WIFI_SECOND_CHAN_NONE);

  Serial.println("Listening to channel 6");
}

void loop() {
  delay(1000);
  uint32_t n_beacon = beacon_count;
  uint32_t n_rid = rid_count;
  beacon_count = 0;
  rid_count = 0;
  Serial.printf("Beacon FPS: %lu  RemoteID FPS: %lu\n", (unsigned long) n_beacon, (unsigned long) n_rid);
}

static void sniffer_cb(void *buf, wifi_promiscuous_pkt_type_t type) {
  const wifi_promiscuous_pkt_t *pkt = (const wifi_promiscuous_pkt_t *) buf;

  if (type == WIFI_PKT_MGMT && pkt->payload[0] == 0x80) {
    beacon_count++;

    if (is_remote_id(pkt->payload, pkt->rx_ctrl.sig_len)) {
      rid_count++;
    }
  }
}

static bool is_remote_id(const uint8_t *frame, int len) {
  int pos = 36;
  int end = len - 4;

  while (pos + 2 <= end) {
    uint8_t id = frame[pos];
    uint8_t size = frame[pos + 1];
    const uint8_t *data = &frame[pos + 2];

    if (pos + 2 + size > end) {
      break;
    }

    if (id == 0xDD && size >= 4 && data[0] == 0xFA && data[1] == 0x0B && data[2] == 0xBC && data[3] == 0x0D) {
      return true;
    }

    pos += 2 + size;
  }

  return false;
}