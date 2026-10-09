#!/bin/bash
# Build/test a new environment while the old release stays installed.
set -euo pipefail
[[ $EUID == 0 ]] || exit 1
source_root=${1:?Usage: update.sh SOURCE_DIR RELEASE_ID}
release_id=${2:?Usage: update.sh SOURCE_DIR RELEASE_ID}
script_dir=$(dirname "$(readlink -f "$0")")
bash "$script_dir/install.sh" "$source_root" "$release_id"
release_root=/opt/media-wall/releases/$release_id
cd "$release_root"
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests
for suite in tests/test_*.js; do node "$suite"; done
echo 'Tests passed. Take a consistent backup, then activate this release during maintenance.'
