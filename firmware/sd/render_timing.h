#pragma once
#include "hasp_conf.h"
#if HASP_USE_SDCARD > 0 && defined(ARDUINO_ARCH_ESP32)
#include <stdint.h>
void renderTimingBegin(const char*, const char*, uint8_t);
void renderTimingCommit(const char*, const char*, uint8_t);
void renderTimingFlushed(bool last);
void renderTimingError();
#else
inline void renderTimingError() {}
#endif
