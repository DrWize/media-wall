#include "render_timing.h"
#if HASP_USE_SDCARD > 0 && defined(ARDUINO_ARCH_ESP32)
#include "hasplib.h"
#include "hasp/hasp_dispatch.h"
#include "esp_heap_caps.h"
#include <algorithm>
static char pendingId[33] = {};
static bool failed = false, confirming = false, flushed = false;

static bool validId(const char* id) {
    if(!id || strlen(id) != 32) return false;
    for(unsigned i=0; i<32; i++) if(!isxdigit(id[i])) return false;
    return true;
}
void renderTimingError() { if(pendingId[0]) failed = true; }
void renderTimingFlushed(bool last) { if(confirming && last) flushed = true; }

void renderTimingBegin(const char*, const char* payload, uint8_t) {
    DynamicJsonDocument doc(512);
    if(deserializeJson(doc, payload)) return;
    const char* id = doc["id"] | "";
    if(!validId(id)) return;
    strlcpy(pendingId, id, sizeof(pendingId));
    failed = false;
}

void renderTimingCommit(const char*, const char* payload, uint8_t) {
    DynamicJsonDocument doc(2048);
    if(deserializeJson(doc, payload)) return;
    const char* id = doc["id"] | "";
    if(!validId(id) || strcmp(id, pendingId)) return;
    uint8_t page = doc["page"] | 0;
    if(page != haspPages.get()) failed = true;
    const uint32_t internalCaps = MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT;
    const uint32_t psramCaps = MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT;
    uint32_t internalBefore = heap_caps_get_free_size(internalCaps);
    uint32_t psramBefore = heap_caps_get_free_size(psramCaps);
    uint32_t internalDecodeFree = internalBefore, psramDecodeFree = psramBefore;
    uint32_t decodeUs = 0, decoded = 0;
    // Reuse LVGL's fully decoded buffer instead of independently decompressing
    // the same immutable SD PNG again. A cache miss still performs a full decode.
    // Read the header afresh so a removed/unreadable file cannot pass via cache.
    for(JsonVariant value : doc["images"].as<JsonArray>()) {
        const char* path = value.as<const char*>();
        if(!path || strncmp(path, "S:/poster/", 10)) { failed = true; continue; }
        uint32_t decodeStart = micros();
        lv_img_header_t header;
        bool valid = lv_img_decoder_get_info(path, &header) == LV_RES_OK;
        lv_img_cache_entry_t* image = valid ? _lv_img_cache_open(path, LV_COLOR_BLACK) : nullptr;
        valid = image && image->dec_dsc.img_data && !image->dec_dsc.error_msg
                && image->dec_dsc.header.w == header.w && image->dec_dsc.header.h == header.h;
        decodeUs += micros() - decodeStart;
        internalDecodeFree = std::min(internalDecodeFree, (uint32_t)heap_caps_get_free_size(internalCaps));
        psramDecodeFree = std::min(psramDecodeFree, (uint32_t)heap_caps_get_free_size(psramCaps));
        if(!valid) failed = true;
        else ++decoded; // Cache owns the buffer; refresh reuses it and eviction closes it.
    }
    failed = failed || (doc["degraded"] | false);
    confirming = true; flushed = false;
    lv_obj_invalidate(lv_scr_act());
    uint32_t refreshStart = micros();
    lv_refr_now(NULL); // Synchronous refresh; driver hook observes completion of its final transfer.
    uint32_t refreshUs = micros() - refreshStart;
    confirming = false;
    if(!flushed) failed = true;
    char report[512];
    snprintf(report, sizeof(report),
             "{\"id\":\"%s\",\"page\":%u,\"outcome\":\"%s\",\"decoded\":%u,"
             "\"image_check\":\"cached_full_decode\",\"decode_us\":%u,\"refresh_us\":%u,\"internal_free_before\":%u,\"psram_free_before\":%u,"
             "\"internal_decode_free\":%u,\"psram_decode_free\":%u,"
             "\"internal_free_after\":%u,\"psram_free_after\":%u}",
             pendingId, page, failed ? "degraded" : "ready", decoded, decodeUs, refreshUs,
             internalBefore, psramBefore, internalDecodeFree, psramDecodeFree,
             (uint32_t)heap_caps_get_free_size(internalCaps), (uint32_t)heap_caps_get_free_size(psramCaps));
    dispatch_state_subtopic("render_complete", report);
    pendingId[0] = 0;
}
#endif
