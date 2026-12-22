![OCD — Onkyo Codec Display](web/banner.png)

# OCD · Onkyo Codec Display

Do what the receiver does not expose as a permanent display mode. OCD automatically renames the selected Onkyo input to show the active audio format or listening mode on the receiver's physical front panel. It uses the receiver's native input-name configuration command rather than repeatedly forcing the temporary information screen.

**Preview release 0.2.15.** The underlying rename protocol was verified on a TX-RZ50. The management application and other receiver models need live testing. This is an independent project and is not affiliated with Onkyo.

## Installation

The container is named **ocd**. Once the Docker Hub publish workflow succeeds:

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

Set ONKYO_IP to your receiver's address or leave it blank and configure it in the WebUI. Set TZ to your preferred timezone (UTC by default). To use a different host port in bridge mode (for example 8090), set the mapping to "8090:8080" and leave WEBUI_PORT at 8080. If changing the internal listening port, update the container side of the mapping to match. The Unraid template defaults to PUID=99, PGID=100, UMASK=002; the general Compose defaults remain 1000:100. Start the stack and open the host's port 8080. See [compose.yaml](compose.yaml) and the [Unraid template](ocd.xml). To build from source, replace the image directive with `build: .` and run Docker Compose from the checked-out directory. For every installation method, select a dedicated persistent host directory and mount it at `/config`. Replace `./config` in Compose or the Config host path in the Unraid template with your chosen directory. Reuse that same directory when updating OCD; removing an unmounted container discards its settings and original-name backups.

## Dedicated LAN IP (optional)

Use [compose.macvlan.yaml](compose.macvlan.yaml) instead of the bridge Compose file when OCD must have a distinct LAN IP, such as when Home Assistant and OCD share a host and their receiver connections interfere.

Edit the network settings directly in the Compose file: `ONKYO_IP` (optional receiver address; can also be set in the WebUI), `ipv4_address` (example 192.168.1.96; choose an unused IP outside the DHCP allocation range), `parent` (example eno1), `subnet` (example 192.168.1.0/24), and `gateway` (example 192.168.1.1). Adapt these example values to your environment and do not deploy both Compose files at once. No separate environment substitutions are required.

Macvlan requires a supported Linux host and LAN interface. The container uses its own address and WEBUI_PORT (8080 by default; set WEBUI_PORT to another port if desired), so an existing service on the host's port 8080 is not a conflict. Host-to-container connectivity is normally isolated with Macvlan; use another LAN client to access the WebUI or configure host-side connectivity separately. No published port is required.

## Docker CLI installation (without Compose)

Download the standalone script for your operating system and run it on the computer that will host OCD. The scripts can optionally install Docker if it is missing. They prompt for a **dedicated absolute host configuration directory** (for example `/opt/ocd/config`), the receiver IP/hostname (or leave blank to configure in the WebUI), and PUID/PGID. They bind-mount the selected directory to `/config`, pull `lamb0985/ocd:latest`, and create the container with `--restart unless-stopped`. They will not remove or replace an existing container named `ocd`.

### Linux: Docker is not installed yet?

If either Bash script detects that Docker is missing, it offers to install Docker Engine using [Docker's official convenience installer](https://docs.docker.com/get-docker/engine/). Answer Yes to install it and start the Docker service, or No to stop without installing anything. Automatic installation is limited to supported conventional Ubuntu, Debian and Fedora hosts with systemd; it requires root or sudo plus curl or wget. For production machines, immutable distributions, Unraid and other appliances, follow [Docker's official installation instructions](https://docs.docker.com/engine/install/) or your platform's documentation instead. Existing Docker installations are not upgraded or replaced. If your account cannot access Docker, the script can try sudo with your consent; it does not change group membership.

### Standard bridge network

Use [docker-run.sh](docker-run.sh) for the normal Docker bridge installation:

```bash
bash docker-run.sh
```

Choose an available host port (default 8080). Open the Docker host's IP address on that port.

### Dedicated LAN IP (macvlan)

Use [docker-run-macvlan.sh](docker-run-macvlan.sh) for a dedicated IP on your LAN:

```bash
bash docker-run-macvlan.sh
```

In addition to your config directory, enter the Linux host's parent LAN interface, IPv4 subnet, gateway, and an **unused local IPv4 address for OCD** in that subnet. Reserve or exclude that IP from your DHCP pool before continuing; Docker cannot reliably identify addresses already in use by other LAN devices. The script creates the selected macvlan network if needed or reuses an exactly matching network. Open OCD's dedicated IP on the chosen WebUI port (default 8080); no host port mapping is needed. Use another LAN device if the Docker host cannot directly reach the macvlan container.

### Windows (Docker Desktop)

Download [docker-run.ps1](docker-run.ps1) using the GitHub file's download button, then open Windows PowerShell in the download directory and run the script. Review the downloaded script first. If Windows marks it as downloaded, open its file Properties and select Unblock if present. In PowerShell, from the directory containing the script, run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\docker-run.ps1
```

This changes the execution policy only for that PowerShell process, not system-wide. The script displays and copies its installation output.

If Docker is missing, the script offers to install Docker Desktop via Windows Package Manager (WinGet). If WinGet is unavailable, install Docker Desktop from [the official Windows download and setup page](https://docs.docker.com/desktop/setup/install/windows-install/). Follow the Docker Desktop prompts to enable WSL 2 if needed, accept its terms, and restart Windows if requested. Open Docker Desktop and wait for its Linux container engine to start, then continue or rerun the installer. Hardware virtualization and a supported Windows version are required. Docker Desktop licensing may require a paid subscription for larger organizations.

Select a dedicated host directory (the suggested default is `%LOCALAPPDATA%\OCD\config`), enter the receiver address, and choose the host port. Open `http://localhost:8080` (or your chosen port) when the container starts. Keep Docker Desktop running; you can enable its start-at-login setting if you want OCD to start automatically. Windows uses bridge networking only because [macvlan is not supported by Docker Desktop on Windows](https://docs.docker.com/engine/network/drivers/macvlan/). Use a native Linux Docker host for a separate macvlan IP.

Use only one of the Docker CLI, Compose, or Unraid installation methods for the same receiver. All CLI scripts display their output and copy it to the clipboard when a supported clipboard is available. Default authentication is admin/admin; change it immediately in the WebUI. The scripts also accept the environment variables UMASK, TZ, WEBUI_PORT, REQUIRE_AUTH, AUTH_USER, and AUTH_PSWD from the invoking shell; PUID and PGID can be supplied as prompt defaults.

## WebUI

- Dashboard: receiver model, online status, real front-panel readback, input, format, listening mode and output channels. Power On/Off and the main-zone input dropdown send explicit receiver controls on the existing connection, including when automation is paused. Power On requires reachable network standby; if the receiver is disconnected from the network it cannot be powered on by OCD. Unsupported rename sources remain selectable without enabling name writes.
- Input Management: capture or edit the restoration name, see the current and last applied names, enable individual inputs, manually test and restore names.
- Audio Mappings: 40 listening-mode mappings and 18 codec mappings, excluding Pure Audio. Alternative receiver spellings resolve to a single editable entry. Use printable ASCII only; default labels fit the nine-character front-panel space.
- Settings: receiver IP and port, Display Type, mutually exclusive timed display options, menu protection, pause/resume.
- Live Logs: filter, copy or download recent application logs.
- Audio Mappings includes documented factory labels, row Test/Save/Delete, Save All Changes across both categories. Test uses the active input for a 10-second temporary preview without changing the saved pause setting. Press Resume to cancel a queued or running test; cleanup waits for a safe receiver display. Restore Defaults replaces the mapping tables. AAC is retained as requested, but its exact eISCP input-format label is unverified. Factory labels are from [Onkyo TX-RZ50 listening modes](https://support.onkyousa.com/hc/en-us/articles/9649551709332-TX-RZ50-Listening-Modes-and-Descriptions) and manual pp. 188–190.
- Backup and restore: export or import configuration and reset mappings to defaults.

Manual tests temporarily suspend automatic naming and expire after 10 seconds, with cleanup at the next safe poll. Explicit Restore pauses automatic renaming; use Resume in the header to resume. Original names are captured from receiver discovery or read before the first write; check these carefully if an earlier prototype has already renamed your inputs.

### WebUI screenshots

Screenshots from OCD 0.2.14 on a TX-RZ50. Local addresses and the login name have been removed for privacy.

**Dashboard**

![OCD dashboard](docs/screenshots/dashboard.webp)

<details>
<summary>Input Management, Audio Mappings, Settings and Live Logs</summary>

**Input Management**

![OCD input management](docs/screenshots/input-management.webp)

**Audio Mappings**

![OCD audio mappings](docs/screenshots/audio-mappings.webp)

**Settings**

![OCD settings](docs/screenshots/settings.webp)

**Live Logs**

![OCD live logs](docs/screenshots/live-logs.webp)

</details>

## Authentication

Authentication is enabled by default with **admin / admin** on initial startup. Change these credentials immediately in Settings → WebUI authentication; do not expose OCD directly to the internet. Set `REQUIRE_AUTH=False` to disable it on first initialization. Environment variables initialize authentication only if `/config/auth.json` does not exist; saved values take precedence thereafter.

The WebUI can change the username, password, and whether authentication is required. Password changes are applied immediately; sign in again with the new credentials. The password is never returned by the API or included in configuration exports or application logs.

To configure or recover access manually, edit `/config/auth.json` and restart OCD:

```json
{
  "REQUIRE_AUTH": true,
  "AUTH_USER": "admin",
  "AUTH_PSWD": "admin"
}
```

The file contains plaintext credentials and is restricted to permission 0600. Keep the config directory private and protect backups. Basic authentication over plain HTTP is not encrypted; use a trusted LAN or HTTPS reverse proxy. Do not use the default credentials on an exposed interface.

## Environment variables

All five deployment templates use the same nine environment variables below. Settings persisted in /config take precedence on restarts, except runtime variables such as WEBUI_PORT, TZ, PUID, PGID and UMASK. Choose Listening mode or Audio codec in WebUI Settings → Display Type; the Docker DISPLAY_MODE option has been removed.

| Variable | Default | Description |
|---|---|---|
| PUID | 1000 (99 on Unraid) | UID used to run the application and own its config files |
| PGID | 100 | GID used to run the application and own its config files |
| UMASK | 002 | Octal file creation mask; auth.json is always 0600 |
| TZ | UTC | Log timezone; change to your preferred timezone |
| ONKYO_IP | empty | Receiver IP/hostname; configure in UI if not set |
| WEBUI_PORT | 8080 | WebUI listening port; match the container-side mapping in bridge mode |
| REQUIRE_AUTH | True | Initial HTTP Basic authentication setting |
| AUTH_USER | admin | Authentication user |
| AUTH_PSWD | admin | Initial password; change immediately |

The following advanced initial-default variables remain supported for backwards compatibility, but are omitted from all deployment templates. Configure them in WebUI Settings instead:

| Variable | Built-in default | Purpose |
|---|---|---|
| ONKYO_PORT | 60128 | Receiver eISCP TCP port |
| SHOW_ORIGINAL_BEFORE_SWITCH | False | Enable Show Input Name briefly by default for a new configuration (duration configured in WebUI) |
| MENU_PROTECTION | True | Suppress writes while the receiver display is occupied |
| NAME_LIMIT | 10 | Storage limit; nine characters are visible on the receiver |

Legacy ONKYOIP, ONKYOPORT, RECEIVER_IP and WEB_PORT variables remain supported when the corresponding new variable is absent. WEBUI_PORT is read at every startup; receiver settings stored in /config take precedence over environment defaults.

The entrypoint starts as root only to prepare the /config directory and OCD-owned files, then drops to the configured non-root UID/GID. It does not recursively chown unrelated files. Default file permissions are 0664 for data files with UMASK=002; auth.json is always 0600. Do not expose the WebUI or receiver port to the public internet.

## Configuration

`/config/config.json` stores application settings, `inputs.json` tracks factory/original/current/last-applied names and per-input enable state, and `mappings.json` stores the customizable mappings; `auth.json` separately stores authentication credentials. Back up this directory before replacing containers. The app currently supports the TX-RZ50's known renameable input codes; the WebUI does not attempt to write unsupported selectors.

## Default audio mappings

All 58 default aliases are printable ASCII and fit within nine characters. Existing saved mappings are preserved when updating from current releases; choose Audio Mappings → Restore Defaults to load the table below (this replaces both mapping categories).

### Listening Modes

| Listening Mode | Default display name |
|---|---|
| Dolby Atmos | Atmos |
| Dolby Surround | Surround |
| Dolby Digital | Digital |
| Dolby Digital Plus | Digital+ |
| Dolby TrueHD | TrueHD |
| DTS | DTS |
| DTS:X | DTSX |
| DTS Neural:X | DTS NX |
| DTS 96/24 | DTS 96/24 |
| DTS Express | Express |
| DTS-HD Master Audio | DTS-HD MA |
| DTS-HD High Resolution | DTS-HD HR |
| DTS-ES Discrete | Discrete |
| DTS-ES Matrix | Matrix |
| IMAX DTS | IMAX DTS |
| IMAX DTS:X | IMAX DTSX |
| IMAX Neural:X | IMAX NX |
| Stereo | Stereo |
| All Channel Stereo | AllCh Ste |
| Mono | Mono |
| Mono Music | MonoMusic |
| Direct | Direct |
| Multichannel | Multich |
| PCM | PCM |
| DSD | DSD |
| THX Cinema | THXCinema |
| THX Music | THXMusic |
| THX Games | THXGames |
| THX Select Cinema | THXSelCin |
| THX Select Music | THXSelMus |
| THX Select Games | THXSelGam |
| Orchestra | Orchestra |
| Unplugged | Unplugged |
| Studio-Mix | StudioMix |
| TV Logic | TV Logic |
| Theater-Dimensional | T-D |
| Game-Action | Action |
| Game-Rock | Rock |
| Game-RPG | RPG |
| Game-Sports | Sport |

### Audio Codecs

| Audio Codec | Default display name |
|---|---|
| Dolby Atmos | Atmos |
| Dolby Digital | DD |
| Dolby Digital Plus | DD+ |
| Dolby TrueHD | TrueHD |
| DTS | DTS |
| DTS:X | DTS:X |
| DTS 96/24 | DTS 96/24 |
| DTS Express | DTS Expre |
| DTS-HD Master Audio | DTS-HD MA |
| DTS-HD High Resolution | DTS-HD HR |
| DTS-ES Discrete | ESDiscret |
| DTS-ES Matrix | ESMatrix |
| IMAX DTS | IMAX DTS |
| IMAX DTS:X | IMAXDTS:X |
| Multichannel PCM | MCH PCM |
| PCM | PCM |
| DSD | DSD |
| AAC | AAC |

## Behavior and limitations

OCD maintains a persistent eISCP connection and waits for receiver-pushed status changes instead of periodic polling. It evaluates relevant updates immediately, without a configurable settling delay, and sends bounded status queries at startup, after relevant events, for explicit actions and to finish settling or preview cleanup. Pause closes the connection and cancels queued automatic work; explicitly requested manual actions can temporarily connect. Choose Listening mode or Audio codec under **Display Type**. Both timed display options are off by default and mutually exclusive:

- **Show Input Name briefly:** show the saved original input name (not the factory name) for the configured duration before switching to the latest selected audio alias. Skip the original-name write if it is already displayed.
- **Show Display Type briefly:** show the selected audio alias when it changes or when a supported input becomes active, then restore its saved original input name after the configured duration. Repeated receiver updates with the same alias do not re-trigger the display. A new alias during the hold starts a new timer. Menu protection, standby or Pause can defer restoration until a safe receiver reading; an inactive temporary name is restored when a supported active input permits safe writes.
- **Neither selected:** immediately display the selected audio alias continuously, as before.

Each duration defaults to one second and accepts 1–300 whole seconds. These options do not detect silent HDMI audio and can require two name writes per transition. If firmware does not push codec or display changes, OCD may not detect those changes; after closing a menu, Pause then Resume to request a fresh check. Automatic writes are evaluated on the first normal pushed display state, without a second cached-state pass. The receiver input/audio/display are rechecked live immediately before writing. Manual tests and restoration retain the two-reading safeguard. Unrecognized audio does not start a new alias display; an outstanding brief-display timer may still restore the saved original name. In continuous mode it leaves the name unchanged; the former automatic no-audio restoration setting has been removed and its value is not carried over. Manual Restore remains available. Names accept up to 10 printable ASCII characters for compatibility with existing saved names; the TX-RZ50 shows only nine name characters before clipping alongside volume. The mapping editor displays a nine-character limit, excludes trailing spaces from the count, and flags existing aliases longer than nine without truncating them. The ten-character storage limit remains for compatibility with existing aliases and input restoration. All name writes are unpadded; original-name restoration and manual tests also send only the name itself. Unpadded writes require hardware verification. Menu protection recognizes the expected truncated normal display and suspends on other display text. Pure Audio turns off the display, and the app will not override that. HDMI overlay and long-term nonvolatile memory write behavior have not been verified; frequent source/mode changes can produce more configuration writes.

The RZ50 commands used for BD/DVD are `sNMCQSTNSLBD ` and `sNMCSLBD NMAtmos` (no trailing padding). Writes are verified by reading the saved name back. Multiple concurrent controllers or connections from the same source IP may interfere; deploy on a different LAN host if a Home Assistant integration competes for receiver connections.

Native glyph injection was removed in 0.2.3 after a reported receiver WebUI interruption. Legacy mappings are migrated to canonical entries, with saved native glyphs converted to printable DD text. Existing custom mappings are retained where possible; conflicts prefer a custom canonical entry, otherwise the first custom alias. The complete old mappings are saved as mappings-pre-0.2.3.json; affected saved input names are backed up as inputs-pre-0.2.3.json. OCD checks actual affected receiver names and repairs only names containing the old glyph bytes, respecting menu protection even when automatic renaming is paused. Actual receiver-side recovery has not been live tested. If a listening mode or codec is unknown, OCD does not substitute the other category.

## Development and publishing

Run `python -m unittest discover -s tests -v` from the repo root. The publish workflow runs tests, then builds AMD64 and ARM64 and publishes `lamb0985/ocd:latest` plus a commit SHA tag if the repository's Actions secret `DOCKERHUB_TOKEN` is configured. Existing secret values in other repositories cannot be retrieved by GitHub; add the same appropriately scoped token to this repository separately.

## Changelog

- 0.2.15: consolidated Input Management and Audio Mappings row-action help into a single Actions column tooltip; individual feature help remains unchanged.
- 0.2.14: linked the OCD icon and banner to GitHub, renamed Display Priority to Display Type, and added mutually exclusive adjustable input-name and display-type timers.
- 0.2.13: optional Docker Engine installation in Linux CLI scripts, Windows Docker Desktop installer, and individual WebUI feature help buttons, and hide the internal display-width and name-limit settings. No receiver naming or menu-protection algorithm changes.
- 0.2.12 preview: add dashboard Power On/Off and main-zone input selection, with receiver-confirmed status and automatic rename safeguards unchanged.

- 0.2.11 preview: replace automatic no-audio restoration with the optional Show original name before switching setting, off by default. When enabled, show the saved original name for one second before applying a changed alias; retain menu protection and avoid unchanged-name writes.

- 0.2.10 preview: revise all built-in audio mapping defaults to fit the nine-character display. Existing current-release mappings remain untouched until Restore Defaults is selected.

- 0.2.9 preview: automatic naming proceeds on the first normal display evaluation, including immediately after menu exit, with live pre-write safety checks retained.

- 0.2.8 preview: remove right-padding from every name write and remove its WebUI option. Busy-display logs show the actual receiver display text. Menu protection remains unchanged.

- 0.2.7 preview: persistent receiver-pushed events, no periodic status polling, true network-disconnecting Pause, and menu suspension until a normal display update. Push coverage on actual hardware remains unverified.
- 0.2.5 preview: temporary tests and Resume cancellation, explicit operation status, two stable readings and final menu/audio checks, and a 10-second no-audio restoration grace period. Remote activity between a final query and rename cannot be ruled out.
- 0.2.4 preview: updated supplied default labels, factory-name columns, padding option, bulk save, per-row Test, expandable help, and Pure Audio exclusion. Back up existing mappings before updating unchanged defaults; preserve custom labels. Display mode is now WebUI-only.
- 0.2.3 preview: 41 canonical TX-RZ50 listening modes, 18 canonical codecs, strict alias matching, removal of glyph injection, legacy mapping backup and migration, and safe glyph-name recovery.
- 0.2.2 preview: optional native Dolby glyph insertion, safe WebUI representation, physical character counting, and glyph-aware name validation.
- 0.2.1 preview: canonical ONKYO_IP and WEBUI_PORT variables, optional advanced ONKYO_PORT, legacy variable compatibility, configurable WebUI port examples, and Unraid UID 99 / GID 100 defaults.
- 0.2.0 preview: persistent WebUI authentication, default admin/admin, authentication editor, PUID/PGID/UMASK runtime support, optional dedicated-IP Compose example, updated Unraid template.
- 0.1.0 preview: eISCP rename and readback, immediate five-second polling, no-audio restoration, listening mode/codec mapping, clipped-display guard, Dracula management UI, persistent optional configuration, Docker and Unraid packaging.

