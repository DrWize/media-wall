#include "poster_sd.h"
#if HASP_USE_SDCARD > 0 && defined(ARDUINO_ARCH_ESP32)
#include <Wire.h>
#include <SPI.h>
#include <new>
#include "lvgl.h"
static bool mounted = false;
static bool initialized = false;
static SPIClass sdSpi(FSPI);
static const char* folders[] = {"/poster", "/poster/movies", "/poster/tv", "/poster/music", "/poster/screensaver"};
static bool chWrite(uint8_t address, uint8_t value) {
    Wire.beginTransmission(address); Wire.write(value); return Wire.endTransmission() == 0;
}
static void cleanTemps(const char* folder) {
    File dir = SD.open(folder); if(!dir || !dir.isDirectory()) return;
    for(File f = dir.openNextFile(); f; f = dir.openNextFile()) {
        String path = String(folder) + "/" + f.name();
        // Arduino File.name() is a basename on this core.
        if(String(f.name()).startsWith("/")) path = f.name();
        bool temporary = !f.isDirectory() && (path.endsWith(".png.tmp") || path.endsWith(".json.tmp")); f.close();
        if(temporary) SD.remove(path);
    }
}
bool posterSdReady() { return mounted; }
bool posterSdMount() {
    if(mounted) return true;
    if(!initialized) {
        // Preserve LCD, touch reset and USB selection; change only SD_CS (EXIO4).
        Wire.requestFrom((uint8_t)0x26, (uint8_t)1);
        if(!Wire.available()) return false;
        uint8_t pins = Wire.read();
        if(!chWrite(0x38, pins & ~(1 << 4)) || !chWrite(0x24, 0x01)) return false;
        sdSpi.begin(12, 13, 11, -1); sdSpi.setHwCs(false); initialized = true;
    }
    // Never format a user's card. SD_CS is held low by the expander.
    if(!SD.begin((uint8_t)-1, sdSpi, 10000000, "/sd", 8, false)) return false;
    if(SD.cardType() == CARD_NONE) { SD.end(); return false; }
    for(auto folder : folders) {
        if(!SD.exists(folder) && !SD.mkdir(folder)) { SD.end(); return false; }
        cleanTemps(folder);
    }
    // Recover an interrupted index rename before serving it to the controller.
    if(!SD.exists("/poster/index.json") && SD.exists("/poster/index.json.previous.json"))
        SD.rename("/poster/index.json.previous.json", "/poster/index.json");
    mounted = true;
    Serial.printf("Poster SD mounted: %llu bytes, image drive S, revision sd-v1\n", SD.totalBytes());
    return true;
}
static File*& handle(void* p) { return *static_cast<File**>(p); }
void posterSdSetup() {
    lv_fs_drv_t drv; lv_fs_drv_init(&drv); drv.letter = 'S'; drv.file_size = sizeof(File*);
    drv.ready_cb = [](lv_fs_drv_t*) { return mounted; };
    drv.open_cb = [](lv_fs_drv_t*, void* p, const char* path, lv_fs_mode_t mode) -> lv_fs_res_t {
        handle(p) = nullptr;
        if(mode != LV_FS_MODE_RD) return LV_FS_RES_DENIED;
        String absolute = String("/") + path;
        File f = SD.open(absolute, FILE_READ);
        if(!f || f.isDirectory()) return LV_FS_RES_NOT_EX;
        handle(p) = new(std::nothrow) File(f);
        return handle(p) ? LV_FS_RES_OK : LV_FS_RES_OUT_OF_MEM;
    };
    drv.close_cb = [](lv_fs_drv_t*, void* p) -> lv_fs_res_t { if(handle(p)) { handle(p)->close(); delete handle(p); handle(p)=nullptr; } return LV_FS_RES_OK; };
    drv.read_cb = [](lv_fs_drv_t*, void* p, void* buffer, uint32_t count, uint32_t* read) -> lv_fs_res_t {
        int n=handle(p)->read(static_cast<uint8_t*>(buffer),count); *read=n<0?0:n; return n<0?LV_FS_RES_HW_ERR:LV_FS_RES_OK;
    };
    drv.seek_cb = [](lv_fs_drv_t*, void* p, uint32_t pos) -> lv_fs_res_t { return handle(p)->seek(pos)?LV_FS_RES_OK:LV_FS_RES_HW_ERR; };
    drv.tell_cb = [](lv_fs_drv_t*, void* p, uint32_t* pos) -> lv_fs_res_t { *pos=handle(p)->position(); return LV_FS_RES_OK; };
    drv.size_cb = [](lv_fs_drv_t*, void* p, uint32_t* size) -> lv_fs_res_t { *size=handle(p)->size(); return LV_FS_RES_OK; };
    lv_fs_drv_register(&drv);
    posterSdMount();
}
#endif
