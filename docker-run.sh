#!/usr/bin/env bash
# OCD Docker CLI installation. Run on the Docker host with Bash.
set -euo pipefail

fail() { printf 'Error: %s\n' "$*" >&2; return 1; }

# Use sudo only with explicit approval; never add users to the docker group.
docker_prefix=()
docker() { command "${docker_prefix[@]}" docker "$@"; }

install_docker() {
    printf '%s\n' "Docker is not installed. This optional step installs Docker Engine system-wide."
    printf '%s\n' "It uses Docker's official convenience installer and requires administrator access."
    printf '%s\n' "For production or appliance systems, install Docker using your platform's supported method instead."
    read -r -p "Install Docker now? [y/N]: " answer
    [[ "${answer,,}" == y || "${answer,,}" == yes ]] || fail "Docker installation declined. No changes made."

    [[ "$(uname -s)" == Linux && -r /etc/os-release ]] ||
        fail "Automatic installation requires a supported Linux distribution. See https://docs.docker.com/get-docker/"
    (
        . /etc/os-release
        case "${ID:-}" in
            ubuntu|debian|fedora) ;;
            *) fail "Automatic installation is not supported on ${PRETTY_NAME:-this system}. See https://docs.docker.com/engine/install/" ;;
        esac
    )
    [[ ! -e /run/ostree-booted && -d /run/systemd/system ]] ||
        fail "Automatic installation requires a conventional systemd Linux host (not an immutable OS or appliance)."
    if grep -qi microsoft /proc/sys/kernel/osrelease; then
        fail "For Windows/WSL, use docker-run.ps1 and Docker Desktop instead."
    fi

    admin=()
    if (( EUID != 0 )); then
        command -v sudo >/dev/null || fail "Administrator access (sudo) is required."
        admin=(sudo)
        sudo -v
    fi
    command -v systemctl >/dev/null || fail "systemctl is unavailable."
    (
        installer=$(mktemp)
        trap 'rm -f -- "$installer"' EXIT
        if command -v curl >/dev/null; then
            curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' https://get.docker.com --output "$installer"
        elif command -v wget >/dev/null; then
            wget --https-only -O "$installer" https://get.docker.com
        else
            fail "Install curl or wget first, or install Docker manually."
        fi
        "${admin[@]}" sh "$installer"
    )
    "${admin[@]}" systemctl enable --now docker
    type -P docker >/dev/null || fail "Docker installation did not provide a CLI. Open a fresh terminal and retry."
}

ensure_docker() {
    if ! type -P docker >/dev/null; then
        install_docker
    fi
    if ! docker info >/dev/null 2>&1; then
        if (( EUID != 0 )) && command -v sudo >/dev/null; then
            printf '%s\n' "Docker is installed but your account cannot currently access its daemon."
            read -r -p "Try Docker with sudo for this installation? [y/N]: " answer
            if [[ "${answer,,}" == y || "${answer,,}" == yes ]]; then
                sudo -v
                docker_prefix=(sudo)
            fi
        fi
        docker info >/dev/null || fail "Cannot access the Docker daemon. Start Docker and retry."
    fi
}

prepare() {
    ensure_docker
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
    read -r -p "Host WebUI port [8080]: " host_port
    host_port=${host_port:-8080}
    check_port "$host_port"
    web_port=${WEBUI_PORT:-8080}
    check_port "$web_port"

    mkdir -p -- "$config_dir"
    config_dir=$(cd -- "$config_dir" && pwd -P)
    [[ "$config_dir" != / ]] || fail "The configuration directory must not resolve to the filesystem root."
    docker pull lamb0985/ocd:latest
    docker run -d --name ocd --network bridge \
        --publish "$host_port:$web_port" \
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
    printf 'WebUI: http://<Docker-host-IP>:%s\n' "$host_port"
    printf '%s\n' "Default login: admin / admin unless overridden. Change it in Settings (existing saved credentials take precedence)."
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
