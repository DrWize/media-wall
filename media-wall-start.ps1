param([switch]$Live)

if ($Live) {
    docker compose -f deploy/docker/compose.yaml -f deploy/docker/compose.live.yaml up -d --build
} else {
    docker compose -f deploy/docker/compose.yaml up -d --build
}
