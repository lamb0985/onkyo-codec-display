![OCD — Onkyo Codec Display](web/banner.png)

# OCD · Onkyo Codec Display

Automatically display the current **audio codec or listening mode** on your Onkyo receiver's physical front panel, alongside the volume. OCD works around the lack of a permanent audio display mode by updating the selected input's name through the receiver's network control protocol (eISCP).

**Preview release 0.2.36.** Verified rename protocol on the Onkyo TX-RZ50; other receiver models are not confirmed. OCD is an independent project, not affiliated with Onkyo.

## Features

- Live codec or listening-mode display with customizable nine-byte names.
- Wireless Display for a phone, tablet or monitor. Mirror the dashboard or show a full codec or listening-mode name, with customizable fonts, colors and volume visibility.
- Receiver-pushed updates, menu protection, and pause/resume.
- Dashboard with live front-panel readback and a Main-zone remote beside the input selector, source-filtered listening mode selector and volume readout.
- Remote keys for power, mute, volume, input, Setup, Quick Menu, Info, navigation and Movie/TV, Music and Game. The receiver cycles through its own available modes. Zone 2 and Zone 3 are not enabled. Remote commands have been tested with a simulated receiver; hardware support can vary.
- Per-input enable/disable, original-name backups, manual tests and restoration.
- Separate listening-mode and audio-codec mappings, with bulk editing and tab-specific resets.
- Optional timed display modes, configuration import/export, live logs and WebUI authentication.

## WebUI screenshots

Screenshots from earlier OCD releases on a TX-RZ50. Current controls and styling may differ.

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

## Installation

Choose **one** installation method. All use the same [Docker Hub image](https://hub.docker.com/r/lamb0985/ocd), `lamb0985/ocd:latest`.

### Docker Compose (recommended)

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

1. Select a dedicated persistent host configuration directory in place of `./config` and mount it at `/config`. Keep this directory when updating OCD.
2. Set `ONKYO_IP` to your receiver's IP or hostname, or configure it in the WebUI. Set your preferred timezone with `TZ`.
3. Deploy the stack and open the Docker host's IP on port 8080.
4. Sign in and change the default credentials immediately.

If port 8080 is already in use, change the host side of the port mapping (for example, `8090:8080`).

### Other installation options

| Method | File | Setup |
|---|---|---|
| Docker Compose (bridge) | [compose.yaml](compose.yaml) | Standard Docker networking |
| Docker Compose (macvlan) | [compose.macvlan.yaml](compose.macvlan.yaml) | Dedicated LAN IP |
| Unraid | [ocd.xml](ocd.xml) | Unraid container template |
| Linux CLI (bridge) | [docker-run.sh](docker-run.sh) | Interactive installer |
| Linux CLI (macvlan) | [docker-run-macvlan.sh](docker-run-macvlan.sh) | Interactive dedicated-IP installer |
| Windows CLI | [docker-run.ps1](docker-run.ps1) | PowerShell installer using Docker Desktop |

The CLI installers prompt for a persistent configuration directory and can optionally install Docker if it is missing. Windows uses bridge networking.

For macvlan, use a supported Linux Docker host, select the correct LAN interface, subnet and gateway, and reserve an **unused local IP outside your DHCP pool** for OCD. This can help when Home Assistant and OCD share a host and receiver connections interfere. Access the WebUI using OCD's dedicated IP and port rather than the host's port; macvlan normally isolates the host from its containers.

See the [installation guide](docs/INSTALLATION.md) for full instructions, including Docker installation, Windows setup and macvlan requirements.

## Using OCD

- **Dashboard:** use **Font** above the receiver display to customize its appearance. The dashboard font stays local to each browser. Both displays use a black background and scalable TX-RZ50 indicators. Only active indicators appear. Direction indicators follow available receiver reports and remote interactions. MUTE flashes red and volume levels have a small dB suffix. Monitor receiver activity, pause/resume automation, change inputs, select a listening mode compatible with the detected audio source, or control power. Live state streams to the WebUI; polling is only a fallback. Speaker layout, headphones and AVR settings may further restrict the available modes. The input selector uses saved custom names. A pending mode selection stays visible separately from the receiver-reported mode and display. OCD verifies the actual resulting mode, retains the last valid status during bounded DSP reconfiguration, and reports rejected or unconfirmed requests. Temporary listening-mode notifications do not count as setup menus; automatic renaming still waits for the normal input display. IMAX is not directly selectable through OCD. Pure Audio blanks the simulated panel after three seconds of inactivity; remote controls remain available. Power On requires reachable network standby.
- **Wireless Display:** select **Mirror Dashboard**, **Full listening mode** or **Full audio codec**, then open the display. Choose a font, including the Onkyo-style matrix, and customize text and indicator colors. Dolby glyphs use a pixel-style logo; red status indicators retain their color. Reset colors restores the original green. Turn off **Word wrap** to fit the entire readout on one line. The active display uses pure black. Mode, font, colors and wrap sync across all clients of the same OCD server. The latest change accepted by the server wins per setting. Settings persist in `/config/wireless.json` and are separate from receiver configuration exports. On upgrade, choose the shared settings once in the Web UI; old browser preferences and URL parameters do not override the server. Bookmark `/display` on your device. Tap to toggle native full screen where supported; use Back to return. Standby is black. A two-second OCD splash appears when the receiver powers on from standby. Temporary receiver messages take priority over the selected full name until the normal input display returns. The display is read-only and does not change automatic renaming. To monitor without automatic renames, use **Pause** on the dashboard. **Hide volume unless volume is changed** shows input and volume for three seconds after the last change in non-mirror modes. Mirror Dashboard follows the dashboard instead. Wi-Fi follows NDS network reports. If the receiver does not report Auto Standby, use the fallback in Settings only when Auto Standby is enabled.
- **Input Management:** review saved original names, select enabled inputs and test or restore names. Verify originals if an older installation already renamed your inputs. Manual Restore pauses automation; Resume re-enables it.
- **Audio Mappings:** edit aliases for listening modes and codecs, preview a name for 10 seconds, save individually or use Save All Changes. Each tab has **Reset to Default**, **Reset to Factory Name**, and **Reset to Listening Mode** or **Reset to Codec** (full first-column names). Resets affect only the selected tab; entries without a default or factory label retain their saved value. See the [default mappings](docs/AUDIO_MAPPINGS.md). Full names stay in the UI; physical input aliases are limited to nine ASCII bytes.
- **Settings:** select **Display Type** (Listening mode or Audio codec), configure timed display and menu protection, manage authentication and import/export configuration.
- **Live Logs:** filter, copy or download application logs.

### Display Type

Both optional timed modes are off by default and mutually exclusive.

| Setting | Behavior |
|---|---|
| Neither enabled | Continuously show the selected codec or listening mode |
| Show Input Name briefly | Show the saved original input name, then the selected codec or listening mode |
| Show Display Type briefly | Show the selected codec or listening mode, then restore the saved original input name |

Each timed mode accepts 1–300 seconds (default: 1 second).

## Environment variables

| Variable | Default | Description |
|---|---|---|
| PUID | 1000 (99 on Unraid) | UID used to run the application and own its config files |
| PGID | 100 | GID used to run the application and own its config files |
| UMASK | 002 | Octal file creation mask; auth.json is always 0600 |
| TZ | UTC | Log timezone; change to your preferred timezone |
| ONKYO_IP | empty | Receiver IP/hostname; configure in UI if not set |
| WEBUI_PORT | 8080 | WebUI listening port; match the container-side mapping in bridge mode |
| REQUIRE_AUTH | True | Initial session authentication setting |
| AUTH_USER | admin | Authentication user |
| AUTH_PSWD | admin | Initial password; change immediately |

Receiver settings and authentication saved in `/config` take precedence over initial environment defaults. Display Type and timing are configured in the WebUI, not Docker.

## Authentication and backups

**Skip login on local subnets** is opt-in. Enter comma-separated private IPv4 or unique-local IPv6 CIDRs. Each matching direct client has full access. Do not include gateway or reverse proxy addresses. Forwarded requests must authenticate. Clear the field to disable this exception.

Default login: **admin / admin**. OCD opens a dedicated sign-in page and provides a top-right Logout button and customizable avatar. Uploaded profile pictures are stored separately in the persistent configuration directory and excluded from configuration exports. The display preview lights only indicators inferred from reported status; not all hardware icons are available over eISCP. Sessions expire after 12 hours, on logout, or when the container restarts. Changing authentication settings invalidates existing sessions. Change it immediately under Settings → WebUI authentication. Do not expose OCD directly to the internet; use a trusted LAN or HTTPS. Keep the persistent host configuration directory private and backed up, including saved original input names. Authentication credentials are stored separately and excluded from configuration exports.

## Compatibility and limitations

- TX-RZ50 displays up to nine input-name bytes alongside volume. OCD uses ASCII for physical input aliases; native Dolby symbols are rendered graphically in the WebUI, not injected into receiver input names.
- Pure Audio disables the physical display; OCD mirrors the blackout behavior without treating it as standby.
- OCD cannot reliably determine silent HDMI audio or detect whether content is actively playing. It does not automatically restore the input name on silence.
- Menu protection defers writes when the receiver is displaying menus or other temporary information. Updates depend on receiver firmware and its pushed status events.
- HDMI on-screen overlays, long-term receiver configuration-write effects and other receiver models have not been verified.

## Documentation

- [Installation guide](docs/INSTALLATION.md)
- [Default audio mappings](docs/AUDIO_MAPPINGS.md)
- [Configuration, receiver behavior and troubleshooting](docs/REFERENCE.md)
- [Development and publishing](docs/DEVELOPMENT.md)
- [Changelog](CHANGELOG.md)
