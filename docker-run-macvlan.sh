#!/usr/bin/env bash
# OCD Docker CLI installation. Run on the Docker host with Bash.
set -euo pipefail

fail() { printf 'Error: %s\n' "$*" >&2; return 1; }

prepare() {
    command -v docker >/dev/null || fail "Docker is not installed."
    docker info >/dev/null || fail "Cannot access the Docker daemon."
    if docker container inspect ocd >/dev/null 2>&1; then
        fail "A container named ocd already exists. Use only one installation method; back up your configuration before replacing it."
    fi

    printf '%s\n' "Select a dedicated host directory for OCD configuration and original-name backups."
    read -r -p "Absolute host config directory: " config_dir
    [[ "$config_dir" == /* && "$config_dir" != / && "$config_dir" != *:* ]] ||
        fail "Enter a dedicated absolute directory path (not / or a path containing a colon)."
    read -r -p "Onkyo receiver IP or hostname [configure in WebUI if blank]: " receiver
    [[ "$receiver" != *[[:space:]]* ]] ||
        fail "Enter a valid receiver IP or hostname, or leave blank."
    read -r -p "PUID [${PUID:-1000}]: " uid
    uid=${uid:-${PUID:-1000}}
    read -r -p "PGID [${PGID:-100}]: " gid
    gid=${gid:-${PGID:-100}}
    [[ "$uid" =~ ^[1-9][0-9]*$ && "$gid" =~ ^[1-9][0-9]*$ ]] ||
        fail "PUID and PGID must be positive numeric IDs."
}

check_port() {
    [[ "$1" =~ ^[1-9][0-9]{0,4}$ ]] && (( 10#$1 <= 65535 )) ||
        fail "Port must be between 1 and 65535."
}

main() {
    prepare
    printf '%s\n' "Macvlan requires a Linux LAN interface and a dedicated, unused local IP."
    read -r -p "Parent LAN interface (e.g. eth0): " parent
    read -r -p "LAN IPv4 subnet (e.g. 192.168.0.0/24): " subnet
    read -r -p "LAN IPv4 gateway (e.g. 192.168.0.1): " gateway
    read -r -p "Unused local IPv4 for OCD (outside the DHCP pool): " container_ip
    read -r -p "Docker macvlan network name [ocd_network]: " network
    network=${network:-ocd_network}
    read -r -p "WebUI port [${WEBUI_PORT:-8080}]: " web_port
    web_port=${web_port:-${WEBUI_PORT:-8080}}
    check_port "$web_port"
    [[ -n "$parent" && -n "$subnet" && -n "$gateway" && -n "$container_ip" ]] ||
        fail "All four LAN network settings are required."
    [[ "$container_ip" != "$gateway" && "$container_ip" != "$receiver" ]] ||
        fail "The container IP must differ from the gateway and receiver."
    printf '%s\n' "Verify this address is not used by any device, is in the subnet, and is reserved/excluded from DHCP. Docker cannot detect every LAN IP conflict."
    read -r -p "Confirmed unused and excluded from DHCP? [y/N]: " confirmed
    [[ "$confirmed" == y || "$confirmed" == Y || "$confirmed" == yes || "$confirmed" == YES ]] ||
        fail "No container or network created."

    # Reuse an existing network only when its driver and LAN settings match.
    if docker network inspect "$network" >/dev/null 2>&1; then
        actual=$(docker network inspect --format '{{.Driver}}|{{index .Options "parent"}}|{{range .IPAM.Config}}{{.Subnet}}|{{.Gateway}}{{end}}' "$network")
        [[ "$actual" == "macvlan|$parent|$subnet|$gateway" ]] ||
            fail "Existing network $network does not match the selected LAN settings. Choose another network name."
    else
        docker network create --driver macvlan --subnet "$subnet" --gateway "$gateway" \
            --opt "parent=$parent" "$network"
    fi

    mkdir -p -- "$config_dir"
    config_dir=$(cd -- "$config_dir" && pwd -P)
    [[ "$config_dir" != / ]] || fail "The configuration directory must not resolve to the filesystem root."
    docker pull lamb0985/ocd:latest
    docker run -d --name ocd --network "$network" --ip "$container_ip" \
        --restart unless-stopped \
        --env "PUID=$uid" \
        --env "PGID=$gid" \
        --env "UMASK=${UMASK:-002}" \
        --env "TZ=${TZ:-UTC}" \
        --env "ONKYO_IP=$receiver" \
        --env "WEBUI_PORT=$web_port" \
        --env "REQUIRE_AUTH=${REQUIRE_AUTH:-True}" \
        --env "AUTH_USER=${AUTH_USER:-admin}" \
        --env "AUTH_PSWD=${AUTH_PSWD:-admin}" \
        --volume "$config_dir:/config" \
        lamb0985/ocd:latest
    printf 'WebUI: http://%s:%s\n' "$container_ip" "$web_port"
    printf '%s\n' "Default login: admin / admin unless overridden. Change it in Settings (existing saved credentials take precedence)."
    printf '%s\n' "Access from another LAN device if the Docker host cannot reach the macvlan container."
}

# Display complete output and copy it to a supported local clipboard.
log=$(mktemp) || exit 1
trap 'rm -f -- "$log"' EXIT
set +e
( set -e; main ) 2>&1 | tee "$log"
status=${PIPESTATUS[0]}
set -e
if [[ -n "${WAYLAND_DISPLAY:-}" ]] && command -v wl-copy >/dev/null && wl-copy < "$log"; then :
elif [[ -n "${DISPLAY:-}" ]] && command -v xclip >/dev/null && xclip -selection clipboard < "$log"; then :
elif [[ -n "${DISPLAY:-}" ]] && command -v xsel >/dev/null && xsel --clipboard --input < "$log"; then :
elif command -v pbcopy >/dev/null && pbcopy < "$log"; then :
elif command -v clip.exe >/dev/null && clip.exe < "$log"; then :
elif [[ -n "${SSH_CONNECTION:-}" ]] && command -v base64 >/dev/null && [[ -w /dev/tty ]] &&
    ( printf '\033]52;c;'; base64 < "$log" | tr -d '\n'; printf '\a' ) > /dev/tty 2>/dev/null; then
    printf '%s\n' "Clipboard output sent via OSC 52 (terminal support required)."
else
    printf '%s\n' "Clipboard unavailable; output is displayed above." >&2
fi
exit "$status"
