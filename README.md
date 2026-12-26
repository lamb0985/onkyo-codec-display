![OCD — Onkyo Codec Display](web/banner.png)

# OCD · Onkyo Codec Display

Automatically display the current **audio codec or listening mode** on your Onkyo receiver's physical front panel, alongside the volume. OCD works around the lack of a permanent audio display mode by updating the selected input's name through the receiver's network control protocol (eISCP).

**Preview release 0.2.36.** Verified rename protocol on the Onkyo TX-RZ50; other receiver models are not confirmed. OCD is an independent project, not affiliated with Onkyo.

## Features

- Automatic physical front-panel codec or listening-mode display through eISCP input renaming.
- Wireless Display for phones, tablets and monitors, with four display modes, full mapped names, customizable fonts and colors, and optional volume hiding.
- Live receiver panel with codec, listening-mode and output-speaker indicators, native-style Dolby graphics and Pure Audio blackout.
- Main-zone remote, input selection, source-filtered listening-mode selection, power and volume controls.
- Receiver-pushed updates, automatic reconnection, menu protection and pause/resume.
- Per-input enable/disable, original-name backups, temporary tests and restoration.
- Independent codec and listening-mode mappings with three reset choices per tab.
- Timed display options, configuration import/export, live logs with passive FLD capture, and session authentication.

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

[Core Options and Dynamic Input](docs/REFERENCE.md#webui)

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

### Dashboard

Monitor the receiver's live front-panel readback, codec, listening mode and output speakers. Choose a dashboard font independently of the wireless display. The Main-zone remote provides power, mute, volume, input, Setup, Quick Menu, Info, navigation and Movie/TV, Music and Game shortcuts.

The listening-mode selector is filtered by the detected source; receiver configuration may further restrict available modes. OCD confirms the resulting mode and reports unconfirmed requests. Power On requires reachable network standby. Zone 2 and Zone 3 are not controlled.

Use **Pause** to disconnect receiver monitoring. The dashboard and wireless display stop receiving updates, and receiver controls wait for **Resume**. Resume reconnects and refreshes the receiver state without changing automatic naming. To keep both displays live without renaming inputs, turn off **Enable Dynamic Input Naming** in Settings. Live WebUI updates use streaming with a polling fallback.

### Wireless Display

Choose **Open full screen** or visit `/display`. Automatic input naming can run at the same time.

| Display mode | Readout |
|---|---|
| Mirror receiver display | Native front-panel line, including volume and temporary messages |
| Full listening mode | Saved listening-mode mapping |
| Full audio codec | Saved audio-codec mapping |
| INFO – Input format | Incoming audio format and source channel count, like the receiver's INFO screen |

Full views fall back to input and volume when audio information is unavailable. The dashboard shows inactive indicators dimly. On wireless, **Inactive icon brightness** defaults to zero (hidden); higher settings keep inactive icons dim without changing active icons. Mirror uses the receiver’s 14-cell spacing. The small Dolby indicators are solid; the two-cell Dolby glyph in the text line is a dot pattern.

Speaker indicators follow the reported output layout, not the input channel count. Both two and four height channels share HL/HR. OCD leaves ambiguous positions unlit. A listening mode without an input format does not light a red codec logo.

- 25 wireless fonts, bundled locally. Dot matrix is the default. Fonts fit the same 14-cell display; longer names scale down or wrap. See [font licenses](web/fonts/LICENSES.txt).
- Separate text and indicator colors, with Reset colors. Red indicators retain their status color.
- Onkyo-style rectangular pixels, unslashed zero and matching pixel Dolby symbols.
- Word wrap can be disabled to scale the readout onto one line.
- **Hide volume unless volume is changed** shows input and volume for three seconds after a volume adjustment. Mirror mode always follows the receiver's line.
- Settings sync across devices and persist in `/config/wireless.json`, separately from receiver configuration exports.
- Tap the display to toggle full screen where supported. Standby is black, with a brief OCD splash on power-on.

Both panels simulate Pure Audio blackout after three seconds of inactivity. Interaction temporarily wakes the panel without changing the selected listening mode. Wi-Fi and Auto Standby indicators depend on receiver reports; an optional Auto Standby fallback is available in Settings.

### Input Management

Review or edit saved original input names, enable or disable individual inputs, test names for 10 seconds, or restore originals. Verify saved originals if a previous installation already renamed inputs. Manual restoration turns off automatic naming without stopping monitoring. Re-enable it in Settings.

### Audio Mappings

Edit, add, test, delete or save custom labels. **Save All Changes** saves pending edits in both tabs. Each reset affects only the active tab:

| Reset | Source for Custom Name |
|---|---|
| Reset to Default | OCD template names |
| Reset to Factory Name | Known Onkyo factory names |
| Reset to Listening Mode / Reset to Codec | Full names from the first column |

Rows without a template or factory label retain their saved values. Full names are available in the wireless views; automatic physical aliases are limited to nine printable ASCII bytes. See the [default mappings](docs/AUDIO_MAPPINGS.md).

### Settings and Live Logs

**Core Options** contains the receiver IP and eISCP port, WebUI authentication, local subnets, and backup and restore. **Dynamic Input** contains the naming switch, mode, timing, setup menu protection and AUTO STBY fallback.

Filter, copy or download logs. **Capture FLD** records incoming display and audio frames for up to three minutes without sending commands.

### Dynamic Input Naming Mode

Choose **Listening mode** or **Audio codec** for automatic input names. The dashboard mirrors the receiver in either mode. Both optional timed modes are off by default and mutually exclusive.

| Setting | Behavior |
|---|---|
| Neither enabled | Continuously show the selected codec or listening mode |
| Show Input Name briefly | Show the saved original input name, then the selected codec or listening mode |
| Show Listening Mode Name briefly / Show Audio Codec Name briefly | Show the selected codec or listening mode, then restore the saved original input name |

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

Receiver settings and authentication saved in `/config` take precedence over initial environment defaults. Dynamic Input Naming Mode and timing are configured in the WebUI, not Docker.

## Authentication and backups

**Skip login on local subnets** is opt-in. Enter comma-separated private IPv4 or unique-local IPv6 CIDRs. Each matching direct client has full access. Do not include gateway or reverse proxy addresses. Forwarded requests must authenticate. Clear the field to disable this exception.

Default login: **admin / admin**. OCD opens a dedicated sign-in page and provides a top-right Logout button and customizable avatar. Uploaded profile pictures are stored separately in the persistent configuration directory and excluded from configuration exports. Sessions expire after 12 hours, on logout, or when the container restarts. Changing authentication settings invalidates existing sessions. Change it immediately under Settings → WebUI authentication. Do not expose OCD directly to the internet; use a trusted LAN or HTTPS. Keep the persistent host configuration directory private and backed up, including saved original input names. Authentication credentials are stored separately and excluded from configuration exports.

## Compatibility and limitations

- TX-RZ50 displays up to nine input-name bytes alongside volume. OCD uses ASCII for physical input aliases; native Dolby symbols are rendered graphically in the WebUI, not injected into receiver input names.
- Pure Audio is not an automatic rename mapping. OCD suspends renaming and simulates its blackout while it is active.
- OCD cannot reliably determine silent HDMI audio or detect whether content is actively playing. It does not automatically restore the input name on silence.
- Menu protection defers writes when the receiver is displaying menus or other temporary information. Updates depend on receiver firmware and its pushed status events.
- Not all hardware indicators are exposed over eISCP; some are inferred from receiver status. Remote command support varies by model.
- HDMI on-screen overlays, long-term receiver configuration-write effects and other receiver models have not been verified.

## Documentation

- [Installation guide](docs/INSTALLATION.md)
- [Default audio mappings](docs/AUDIO_MAPPINGS.md)
- [Configuration, receiver behavior and troubleshooting](docs/REFERENCE.md)
- [Development and publishing](docs/DEVELOPMENT.md)
- [Changelog](CHANGELOG.md)
