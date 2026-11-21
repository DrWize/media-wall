#!/bin/bash
# Install a release without starting it; safe for staging and fresh homes.
set -euo pipefail
[[ $EUID == 0 ]] || { echo 'Run with sudo.' >&2; exit 1; }
[[ $(uname -m) == x86_64 ]] || { echo 'This installer targets Debian amd64 VMs.' >&2; exit 1; }
release_source=${1:?Usage: install.sh SOURCE_DIR RELEASE_ID}
release_id=${2:?Usage: install.sh SOURCE_DIR RELEASE_ID}
python_version=${PYTHON_VERSION:-3.14.8}
uv_version=${UV_VERSION:-0.12.23}
[[ $python_version =~ ^3\.14\.[0-9]+$ ]] || { echo 'Use a tested Python 3.14 patch release.' >&2; exit 1; }
[[ $uv_version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || exit 1
[[ $release_id =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || { echo 'Invalid release ID.' >&2; exit 1; }
release_root=/opt/media-wall/releases/$release_id
[[ ! -e $release_root ]] || { echo 'Release already exists; choose a new release ID.' >&2; exit 1; }
[[ -f $release_source/requirements-service.txt && -f $release_source/service/app.py ]] || exit 1
install -d -m 755 /opt/media-wall/{releases,tools,python}
install -d -m 750 /etc/media-wall
id media-wall >/dev/null 2>&1 || useradd --system --home-dir /var/lib/media-wall --shell /usr/sbin/nologin media-wall
install -d -o media-wall -g media-wall -m 700 /var/lib/media-wall
chown root:media-wall /etc/media-wall
if [[ ! -x /opt/media-wall/tools/uv ]] || [[ $(/opt/media-wall/tools/uv --version) != "uv $uv_version"* ]]; then
  temporary=$(mktemp -d)
  trap 'rm -rf -- "$temporary"' EXIT
  artifact=uv-x86_64-unknown-linux-gnu.tar.gz
  base=https://github.com/astral-sh/uv/releases/download/$uv_version
  curl -fLsS --retry 3 "$base/$artifact" -o "$temporary/$artifact"
  curl -fLsS --retry 3 "$base/$artifact.sha256" -o "$temporary/$artifact.sha256"
  (cd "$temporary"; sha256sum --check "$artifact.sha256")
  tar -xzf "$temporary/$artifact" -C "$temporary"
  install -m 755 "$temporary/uv-x86_64-unknown-linux-gnu/uv" /opt/media-wall/tools/uv.new
  [[ ! -x /opt/media-wall/tools/uv ]] || cp /opt/media-wall/tools/uv /opt/media-wall/tools/uv.previous
  mv /opt/media-wall/tools/uv.new /opt/media-wall/tools/uv
fi
[[ $(/opt/media-wall/tools/uv --version) == "uv $uv_version"* ]] || { echo 'Unexpected uv version.' >&2; exit 1; }
export UV_PYTHON_INSTALL_DIR=/opt/media-wall/python
export UV_CACHE_DIR=/opt/media-wall/uv-cache
echo 'STAGE: Preparing the Python runtime'
/opt/media-wall/tools/uv python install "$python_version"
install -d -m 755 "$release_root"
cp -a "$release_source/service" "$release_root/"
cp "$release_source/requirements-service.txt" "$release_root/"
for directory in tests deploy scripts desktop firmware docs integrations custom_components; do
  if [[ -d $release_source/$directory ]]; then cp -a "$release_source/$directory" "$release_root/"; fi
done
install -d -m 755 "$release_root/config"
if [[ -d $release_source/config ]]; then
  while IFS= read -r -d '' config_file; do
    cp "$config_file" "$release_root/config/"
  done < <(find "$release_source/config" -maxdepth 1 -type f \( -name '*.example.*' -o -name 'build-lock.json' \) -print0)
fi
for filename in README.md TODO.md requirements.txt requirements-native.in; do
  if [[ -f $release_source/$filename ]]; then cp "$release_source/$filename" "$release_root/"; fi
done
/opt/media-wall/tools/uv venv --python "$python_version" "$release_root/.venv"
if [[ -f $release_source/requirements-native.lock ]]; then
  cp "$release_source/requirements-native.lock" "$release_root/"
else
  input_requirements=$release_root/requirements-service.txt
  if [[ -f $release_source/requirements-native.in ]]; then cp "$release_source/requirements-native.in" "$release_root/"; input_requirements=$release_root/requirements-native.in; fi
  /opt/media-wall/tools/uv pip compile --python "$release_root/.venv/bin/python" --generate-hashes "$input_requirements" -o "$release_root/requirements-native.lock"
fi
echo 'STAGE: Installing Python dependencies'
/opt/media-wall/tools/uv pip sync --python "$release_root/.venv/bin/python" --require-hashes "$release_root/requirements-native.lock"
chown -R root:root "$release_root" /opt/media-wall/python
chmod -R u+rwX,go+rX,go-w "$release_root" /opt/media-wall/python
printf 'Python=%s\nuv=%s\n' "$python_version" "$uv_version" > "$release_root/runtime-versions.txt"
find "$release_root" -type d -name __pycache__ -prune -exec rm -rf -- {} +
"$release_root/.venv/bin/python" --version
echo "Installed $release_root; validate before activating."
