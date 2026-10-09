#!/bin/bash
# Weekly read-only review; never change a running Python environment automatically.
set -euo pipefail
export UV_PYTHON_INSTALL_DIR=/opt/media-wall/python
echo 'Installed application Python:'
/opt/media-wall/current/.venv/bin/python --version
echo 'Application dependency updates:'
/opt/media-wall/tools/uv pip list --python /opt/media-wall/current/.venv/bin/python --outdated
echo 'Review Python 3.14 security releases and uv releases at their official sources.'
echo 'Debian pending package updates:'
apt list --upgradable 2>/dev/null
if [[ -e /var/run/reboot-required ]]; then echo 'Reboot required.'; fi
