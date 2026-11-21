#!/bin/bash
# Build/test a new environment while the old release stays installed.
set -euo pipefail
[[ $EUID == 0 ]] || exit 1
source_root=${1:?Usage: update.sh SOURCE_DIR RELEASE_ID [--isolated-tests]}
release_id=${2:?Usage: update.sh SOURCE_DIR RELEASE_ID [--isolated-tests]}
test_runner=()
case ${3:-} in
  '') ;;
  --isolated-tests)
    # Bring up loopback for fixture servers without exposing saved LAN providers.
    test_runner=(unshare --net bash -c 'ip link set lo up && exec "$@"' bash)
    "${test_runner[@]}" true
    ;;
  *) echo 'Unknown test option.' >&2; exit 1 ;;
esac
[[ $# -le 3 ]] || exit 1
script_dir=$(dirname "$(readlink -f "$0")")
bash "$script_dir/install.sh" "$source_root" "$release_id"
release_root=/opt/media-wall/releases/$release_id
cd "$release_root"
export PYTHONDONTWRITEBYTECODE=1
"${test_runner[@]}" bash -e -c '
  echo "STAGE: Running Python tests"
  .venv/bin/python -m unittest discover -s tests -v
  echo "STAGE: Running JavaScript tests"
  for suite in tests/test_*.js; do
    echo "JavaScript suite: $suite"
    node "$suite"
  done
'
echo 'Tests passed. Take a consistent backup, then activate this release during maintenance.'
