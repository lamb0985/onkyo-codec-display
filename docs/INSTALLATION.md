# Installation guide

[Back to README](../README.md)

## Installation

**Automatic naming is on by default.** To use OCD as a display only, leave the receiver address blank until you disable naming in Settings.

The container is named **ocd**. The standard Docker Compose configuration is:

```yaml
services:
  ocd:
    image: lamb0985/ocd:latest
    container_name: ocd
    restart: unless-stopped
    ports:
      - "8080:8080"
    environment:
      PUID: "1000"
      PGID: "100"
      UMASK: "002"
      TZ: "UTC"
      ONKYO_IP: "" # Set here or in WebUI Settings
      WEBUI_PORT: "8080"
      REQUIRE_AUTH: "True"
      AUTH_USER: "admin"
      AUTH_PSWD: "admin"
    volumes:
      - ./config:/config
```

Set ONKYO_IP to your receiver's address or leave it blank and configure it in the WebUI. Set TZ to your preferred timezone (UTC by default). To use a different host port in bridge mode (for example 8090), set the mapping to "8090:8080" and leave WEBUI_PORT at 8080. If changing the internal listening port, update the container side of the mapping to match. The Unraid template defaults to PUID=99, PGID=100, UMASK=002; the general Compose defaults remain 1000:100. Start the stack and open the host's port 8080. See [compose.yaml](../compose.yaml) and the [Unraid template](../ocd.xml). To build from source, replace the image directive with `build: .` and run Docker Compose from the checked-out directory. For every installation method, select a dedicated persistent host directory and mount it at `/config`. Replace `./config` in Compose or the Config host path in the Unraid template with your chosen directory. Reuse that same directory when updating OCD; removing an unmounted container discards its settings and original-name backups.

### First sign-in

Use one installation method per receiver. Sign in with **admin / admin** on first startup unless you set different credentials, then change them in **Settings → WebUI authentication**. Keep the configuration directory private and backed up. Disable naming with **Input Management → Dynamic Input → Enable Dynamic Input Naming**.

[Environment variables](REFERENCE.md#environment-variables) · [Authentication](REFERENCE.md#authentication) · [Receiver settings and troubleshooting](REFERENCE.md)

## Dedicated LAN IP (optional)

Use [compose.macvlan.yaml](../compose.macvlan.yaml) instead of the bridge Compose file when OCD must have a distinct LAN IP, such as when Home Assistant and OCD share a host and their receiver connections interfere.

Edit the network settings directly in the Compose file: `ONKYO_IP` (optional receiver address; can also be set in the WebUI), `ipv4_address` (example 192.168.1.96; choose an unused IP outside the DHCP allocation range), `parent` (example eno1), `subnet` (example 192.168.1.0/24), and `gateway` (example 192.168.1.1). Adapt these example values to your environment and do not deploy both Compose files at once. No separate environment substitutions are required.

Macvlan requires a supported Linux host and LAN interface. The container uses its own address and WEBUI_PORT (8080 by default; set WEBUI_PORT to another port if desired), so an existing service on the host's port 8080 is not a conflict. Host-to-container connectivity is normally isolated with Macvlan; use another LAN client to access the WebUI or configure host-side connectivity separately. No published port is required.

## Docker CLI installation (without Compose)

Download the standalone script for your operating system and run it on the computer that will host OCD. The scripts can optionally install Docker if it is missing. They prompt for a **dedicated absolute host configuration directory** (for example `/opt/ocd/config`), the receiver IP/hostname (or leave blank to configure in the WebUI), and PUID/PGID. They bind-mount the selected directory to `/config`, pull `lamb0985/ocd:latest`, and create the container with `--restart unless-stopped`. They will not remove or replace an existing container named `ocd`.

### Linux: Docker is not installed yet?

If either Bash script detects that Docker is missing, it offers to install Docker Engine using [Docker's official convenience installer](https://docs.docker.com/get-docker/engine/). Answer Yes to install it and start the Docker service, or No to stop without installing anything. Automatic installation is limited to supported conventional Ubuntu, Debian and Fedora hosts with systemd; it requires root or sudo plus curl or wget. For production machines, immutable distributions, Unraid and other appliances, follow [Docker's official installation instructions](https://docs.docker.com/engine/install/) or your platform's documentation instead. Existing Docker installations are not upgraded or replaced. If your account cannot access Docker, the script can try sudo with your consent; it does not change group membership.

### Standard bridge network

Use [docker-run.sh](../docker-run.sh) for the normal Docker bridge installation:

```bash
bash docker-run.sh
```

Choose an available host port (default 8080). Open the Docker host's IP address on that port.

### Dedicated LAN IP (macvlan)

Use [docker-run-macvlan.sh](../docker-run-macvlan.sh) for a dedicated IP on your LAN:

```bash
bash docker-run-macvlan.sh
```

In addition to your config directory, enter the Linux host's parent LAN interface, IPv4 subnet, gateway, and an **unused local IPv4 address for OCD** in that subnet. Reserve or exclude that IP from your DHCP pool before continuing; Docker cannot reliably identify addresses already in use by other LAN devices. The script creates the selected macvlan network if needed or reuses an exactly matching network. Open OCD's dedicated IP on the chosen WebUI port (default 8080); no host port mapping is needed. Use another LAN device if the Docker host cannot directly reach the macvlan container.

### Windows (Docker Desktop)

Download [docker-run.ps1](../docker-run.ps1) using the GitHub file's download button, then open Windows PowerShell in the download directory and run the script. Review the downloaded script first. If Windows marks it as downloaded, open its file Properties and select Unblock if present. In PowerShell, from the directory containing the script, run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\docker-run.ps1
```

This changes the execution policy only for that PowerShell process, not system-wide. The script displays and copies its installation output.

If Docker is missing, the script offers to install Docker Desktop via Windows Package Manager (WinGet). If WinGet is unavailable, install Docker Desktop from [the official Windows download and setup page](https://docs.docker.com/desktop/setup/install/windows-install/). Follow the Docker Desktop prompts to enable WSL 2 if needed, accept its terms, and restart Windows if requested. Open Docker Desktop and wait for its Linux container engine to start, then continue or rerun the installer. Hardware virtualization and a supported Windows version are required. Docker Desktop licensing may require a paid subscription for larger organizations.

Select a dedicated host directory (the suggested default is `%LOCALAPPDATA%\OCD\config`), enter the receiver address, and choose the host port. Open `http://localhost:8080` (or your chosen port) when the container starts. Keep Docker Desktop running; you can enable its start-at-login setting if you want OCD to start automatically. Windows uses bridge networking only because [macvlan is not supported by Docker Desktop on Windows](https://docs.docker.com/engine/network/drivers/macvlan/). Use a native Linux Docker host for a separate macvlan IP.

Use only one of the Docker CLI, Compose, or Unraid installation methods for the same receiver. All CLI scripts display their output and copy it to the clipboard when a supported clipboard is available. Default authentication is admin/admin; change it immediately in the WebUI. The scripts also accept the environment variables UMASK, TZ, WEBUI_PORT, REQUIRE_AUTH, AUTH_USER, and AUTH_PSWD from the invoking shell; PUID and PGID can be supplied as prompt defaults.
