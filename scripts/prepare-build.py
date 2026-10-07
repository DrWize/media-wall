"""Small reproducible Windows-only fixes for the pinned upstream checkout."""
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[1]
source = ROOT/'.local/openhasp'
lock = json.loads((ROOT/'config/build-lock.json').read_text(encoding='utf-8-sig'))
# PlatformIO otherwise follows moving branches in several upstream dependencies.
for relative in ['platformio.ini','user_setups/win32/windows_sdl_64bits.ini']:
    file=source/relative
    text=file.read_text(encoding='utf-8')
    for dependency in lock['dependencies']:
        url=dependency['url'].removeprefix('git+')
        text=re.sub(r'(?m)^(\s*)(?:git\+)?'+re.escape(url)+r'(?:#[^\s]+)?\s*$',lambda m:m[1]+'git+'+url+'#'+dependency['commit'],text)
    file.write_text(text,encoding='utf-8')

def replace(path, before, after):
    file = source/path
    text = file.read_text(encoding='utf-8')
    if before in text:
        file.write_text(text.replace(before,after),encoding='utf-8')
    elif after not in text:
        raise RuntimeError(f'Upstream changed: {path}')

# PC config loader tested an uninitialized result and leaked its buffer.
replace('src/hasp_config.cpp', '    lv_fs_open(&f, "L:/config.json", LV_FS_MODE_RD);', '    res = lv_fs_open(&f, "L:/config.json", LV_FS_MODE_RD);')
replace('src/hasp_config.cpp', '                result = deserializeJson(settings, buf);', '                buf[size] = \'\\0\';\n                result = deserializeJson(settings, static_cast<const char*>(buf), size);')
replace('src/hasp_config.cpp', '            }\n        }\n        lv_fs_close(&f);', '            }\n            free(buf);\n        }\n        lv_fs_close(&f);')
# Copy JSON strings into the document before releasing the input buffer.
# Keep this PC experiment out of production HA discovery.
replace('src/mqtt/hasp_mqtt_paho_async.cpp', 'bool mqttHAautodiscover = true;', 'bool mqttHAautodiscover = false;')
(source/'platformio_override.ini').write_text('''[platformio]
extra_configs =
    user_setups/lcd_config.ini
    user_setups/win32/windows_sdl_64bits.ini
[override]
build_flags =
    -IC:/msys64/mingw64/include/SDL2
    -LC:/msys64/mingw64/lib
    -Wno-error=incompatible-pointer-types
    -std=gnu++17
''',encoding='utf-8')
print('Prepared pinned Windows build; runtime dimensions are supplied at launch.')
