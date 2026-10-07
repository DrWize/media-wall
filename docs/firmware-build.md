# ESP32 firmware build

The repository contains local SD/render-timing extensions under `firmware/sd`, not an upstream firmware copy or a compiled flash image. Normal menu/weather updates require only a service deployment and no firmware change.

For a firmware rebuild, use Git and Python 3.12 on Windows:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-service.txt
git clone --recursive https://github.com/HASwitchPlate/openHASP.git .local/openhasp
git -C .local/openhasp checkout e896407c5ecc81299b90ab0e0e9ba0d41dddc1ba
git -C .local/openhasp submodule update --init --recursive
.\scripts\Build-SD.ps1
```

Skip environment creation if `.venv` already exists. Skip cloning if the checkout exists, and verify its revision before building. `config/build-lock.json` pins upstream and dependency revisions; `prepare-sd-build.py` rejects an unexpected checkout. The build targets `waveshare-esp32-s3-touch-lcd-7`; outputs stay under the ignored `.local/openhasp/.pio` directory. Upstream license files remain with that checkout.

Before flashing, retain the currently working firmware, configuration and manifest and identify the actual board/USB port. Use the board's established flash procedure; do not assume another panel's port or offsets. See [operations](operations.md) for backup and recovery. Flashing is separate from service deployment and is not part of this menu update.

The older Windows openHASP simulator uses `Setup-PC.ps1` and `Build-PC.ps1`, requires MSYS2/MinGW64 with SDL2 at `C:\msys64`, and is a development tool. The current Windows display is the WebView2 widget described in [desktop/README.md](../desktop/README.md).
