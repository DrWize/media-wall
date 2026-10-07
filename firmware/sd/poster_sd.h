#pragma once
#include "hasp_conf.h"
#if HASP_USE_SDCARD > 0 && defined(ARDUINO_ARCH_ESP32)
#include <SD.h>
bool posterSdMount();
void posterSdSetup();
bool posterSdReady();
#endif
