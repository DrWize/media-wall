"""Apply reproducible SD-only extensions to the pinned openHASP checkout."""
from pathlib import Path
import shutil
import json
import re
import subprocess
ROOT=Path(__file__).resolve().parents[1]
source=ROOT/'.local/openhasp'
lock=json.loads((ROOT/'config/build-lock.json').read_text(encoding='utf-8-sig'))
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=source,text=True).strip()
if head!=lock['openhasp']: raise RuntimeError('SD overlay requires the pinned openHASP checkout')
platform=source/'platformio.ini'; config=platform.read_text(encoding='utf-8')
for dep in lock['dependencies']:
    url=dep['url'].removeprefix('git+')
    config=re.sub(r'(?m)^(\s*)(?:git\+)?'+re.escape(url)+r'(?:#[^\s]+)?\s*$',lambda m:m[1]+'git+'+url+'#'+dep['commit'],config)
platform.write_text(config,encoding='utf-8')
def patch(relative,before,after):
    path=source/relative; text=path.read_text(encoding='utf-8-sig')
    if after in text: return
    if before not in text: raise RuntimeError(f'Unexpected upstream: {relative}')
    path.write_text(text.replace(before,after,1),encoding='utf-8')
for path in (ROOT/'firmware/sd').iterdir():
    shutil.copyfile(path,source/'src'/path.name)
patch('src/hasp/hasp_event.cpp',
      'void generic_event_handler(lv_obj_t* obj, lv_event_t event)',
      '#include "edge_touch.h"\n\nvoid generic_event_handler(lv_obj_t* obj, lv_event_t event)')
patch('src/hasp/hasp_event.cpp',
      '    log_event("generic", event);',
      '    if(!edgeTouchAllowed(obj, event)) return;\n    log_event("generic", event);')
patch('src/main.cpp','    guiSetup();','    guiSetup();\n#if HASP_USE_SDCARD > 0\n    posterSdSetup();\n#endif')
patch('src/main.cpp','#include "hasp_oobe.h"','#include "hasp_oobe.h"\n#include "poster_sd.h"')
patch('src/sys/svc/hasp_http.cpp','void httpSetup()','#include "poster_sd_http.inc"\n\nvoid httpSetup()')
patch('src/sys/svc/hasp_http.cpp','    webServer.on("/list", HTTP_GET, handleFileList);','    webServer.on("/list", HTTP_GET, handleFileList);\n#if HASP_USE_SDCARD > 0\n    sdRegisterHttp();\n#endif')
patch('src/hasp/hasp_attribute.cpp',
      '            if(payload == strstr_P(payload, PSTR("L:"))) { // startsWith command/',
      """            if(payload == strstr_P(payload, PSTR("L:")) || payload == strstr_P(payload, PSTR("S:"))) {
                if(payload[0] == 'S') {
                    lv_img_header_t header;
                    if(lv_img_decoder_get_info(payload, &header) != LV_RES_OK) { renderTimingError(); return HASP_ATTR_TYPE_STR; }
                }""")
patch('src/hasp/hasp_attribute.cpp', '#include "hasplib.h"', '#include "hasplib.h"\n#include "render_timing.h"')
patch('src/hasp/hasp_attribute.cpp',
      'if(lv_img_decoder_get_info(payload, &header) != LV_RES_OK) return HASP_ATTR_TYPE_STR;',
      'if(lv_img_decoder_get_info(payload, &header) != LV_RES_OK) { renderTimingError(); return HASP_ATTR_TYPE_STR; }')
patch('src/hasp/hasp_dispatch.cpp', '#include "hasplib.h"', '#include "hasplib.h"\n#include "render_timing.h"')
patch('src/hasp/hasp_dispatch.cpp', 'haspCommand_t commands[29];', 'haspCommand_t commands[31];')
patch('src/hasp/hasp_dispatch.cpp',
      '    dispatch_add_command(PSTR("json"), dispatch_parse_json);',
      '    dispatch_add_command(PSTR("json"), dispatch_parse_json);\n#if HASP_USE_SDCARD > 0 && defined(ARDUINO_ARCH_ESP32)\n    dispatch_add_command(PSTR("render_begin"), renderTimingBegin);\n    dispatch_add_command(PSTR("render_commit"), renderTimingCommit);\n#endif')
patch('src/drv/tft/tft_driver_lovyangfx.cpp', '#include "tft_driver_lovyangfx.h"', '#include "tft_driver_lovyangfx.h"\n#include "render_timing.h"')
patch('src/drv/tft/tft_driver_lovyangfx.cpp',
      '    tft.endWrite(); /* terminate TFT transaction */',
      '    tft.endWrite(); /* terminate TFT transaction */\n#if HASP_USE_SDCARD > 0 && defined(ARDUINO_ARCH_ESP32)\n    tft.waitDMA();\n    renderTimingFlushed(lv_disp_flush_is_last(disp));\n#endif')
patch('src/drv/tft/tft_driver_arduinogfx.cpp', '#include "tft_driver_arduinogfx.h"', '#include "tft_driver_arduinogfx.h"\n#include "render_timing.h"')
patch('src/drv/tft/tft_driver_arduinogfx.cpp',
      '    lv_disp_flush_ready(disp);',
      '    // RGB draw copies the pixels into the display framebuffer synchronously.\n#if HASP_USE_SDCARD > 0 && defined(ARDUINO_ARCH_ESP32)\n    renderTimingFlushed(lv_disp_flush_is_last(disp));\n#endif\n    lv_disp_flush_ready(disp);')
(source/'platformio_override.ini').write_text("""[platformio]
extra_configs =
    user_setups/lcd_config.ini
    user_setups/esp32/_esp32.ini
    user_setups/esp32s3/_esp32s3.ini
    user_setups/esp32s3/waveshare-esp32-s3-touch-lcd-7.ini

[override]
build_flags =
    -D HASP_USE_SDCARD=1
""",encoding='utf-8')
print('Prepared SD image drive and dedicated /sd endpoints.')
