#!/bin/sh
# Check an image the way OpenShift runs it: an unknown user ID in group 0, with a read-only filesystem.
#   deploy/images/smoke.sh <image> <hub|gateway|pack>
set -eu
image=$1 kind=$2
run="${CONTAINER_TOOL:-docker} run --rm --user 123456:0 --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges"

$run "$image" sh -c 'grep -q "Red Hat Enterprise Linux 9" /etc/redhat-release /etc/os-release'
case $kind in
hub)
    $run "$image" python -c 'import kubespawner, oauthenticator, psycopg2, statsforge_hub.hooks, statsforge_spawners.kubernetes'
    $run "$image" jupyterhub --version
    $run "$image" configurable-http-proxy --version
    ;;
gateway)
    $run -v "$PWD/deploy/k8s/statsforge.toml:/etc/statsforge/statsforge.toml:ro" \
        -e STATSFORGE_SETTINGS=/etc/statsforge/statsforge.toml -e STATSFORGE_HUB_API_URL=http://hub/hub/api \
        -e STATSFORGE_DATA_API_TOKEN=x -e STATSFORGE_DATABASE_READ_URL=postgresql://nowhere/x "$image" sh -c '
        python -m statsforge_gateway.server & sleep 8
        python -c "import urllib.request as u; print(u.urlopen(\"http://127.0.0.1:8082/health\").read())"'
    ;;
*)
    $run "$image" jupyterhub-singleuser --version
    $run "$image" python -c 'import jupyterlab, pyreadstat, statsforge_sas; print("libraries load")'
    ;;
esac
echo "$image is fine"
