#!/bin/sh
# Check an image the way OpenShift runs it: an unknown user ID in group 0, with a read-only filesystem.
#   deploy/images/smoke.sh <image> <app|pack>
set -eu
image=$1 kind=$2
run="${CONTAINER_TOOL:-docker} run --rm --user 123456:0 --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges"

$run "$image" sh -c 'grep -q "Red Hat Enterprise Linux 9" /etc/redhat-release /etc/os-release'
case $kind in
app)
    secrets=$(mktemp -d) && trap 'rm -rf "$secrets"' EXIT
    for name in gateway-token database-read-password database-write-password; do echo x > "$secrets/$name"; done
    chmod 755 "$secrets" && chmod 644 "$secrets"/*
    $run "$image" python -c 'import kubespawner, oauthenticator, psycopg2, statsforge_hub.hooks, statsforge_spawners.kubernetes'
    $run "$image" jupyterhub --version
    $run "$image" configurable-http-proxy --version
    $run -v "$PWD/deploy/k8s/statsforge.toml:/etc/statsforge/statsforge.toml:ro" \
        -e STATSFORGE_SETTINGS=/etc/statsforge/statsforge.toml -e STATSFORGE_HUB_API_URL=http://hub/hub/api \
        -v "$secrets:/etc/statsforge-secrets:ro" "$image" sh -c '
        python -m statsforge_gateway.server & sleep 8
        python -c "import urllib.request as u; print(u.urlopen(\"http://127.0.0.1:8082/health\").read())"'
    $run -v "$PWD/deploy/k8s/statsforge.toml:/etc/statsforge/statsforge.toml:ro" \
        -e STATSFORGE_SETTINGS=/etc/statsforge/statsforge.toml -e STATSFORGE_HUB_API_URL=http://hub/hub/api \
        -v "$secrets:/etc/statsforge-secrets:ro" "$image" sh -c '
        python -m statsforge_gateway.packages & sleep 6
        python -c "import urllib.request as u; print(u.urlopen(\"http://127.0.0.1:8083/health\").read())"'
    ;;
*)
    $run "$image" jupyterhub-singleuser --version
    $run "$image" python -c 'import jupyterlab, pyreadstat, statsforge_sas; print("libraries load")'
    # A personal project installs and runs, although the image is read-only.
    $run --tmpfs /work:exec,mode=1777 -e HOME=/work/home -e PIXI_CACHE_DIR=/work/cache \
        -e STATSFORGE_PROJECTS='{"channels": ["conda-forge"], "pypi_index": "https://pypi.org/simple"}' "$image" sh -c '
        mkdir -p "$HOME" && python -c "import statsforge_sas as s; s.new_project(\"trial\", pypi=[\"cowsay\"])" &&
        cd "$HOME/projects/trial" && pixi run --locked python -c "import cowsay, statsforge_sas; print(\"project runs\")"'
    ;;
esac
echo "$image is fine"
