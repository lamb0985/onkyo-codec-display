![OCD — Onkyo Display Manager](web/banner.png)

# OCD · Onkyo Codec Display

Do what the receiver does not expose as a permanent display mode. OCD automatically renames the selected Onkyo input to show the active audio format or listening mode on the receiver's physical front panel. It uses the receiver's native input-name configuration command rather than repeatedly forcing the temporary information screen.

**Preview release 0.1.0.** The underlying rename protocol was verified on a TX-RZ50. The management application and other receiver models need live testing. This is an independent project and is not affiliated with Onkyo.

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
      ONKYOIP: "192.168.1.100"
      POLL_INTERVAL: "5"
      DISPLAY_MODE: "LISTENING_MODE"
      REQUIRE_AUTH: "False"
    volumes:
      - ./config:/config
```

Replace the example address with your receiver's address. Start the stack and open the host's port 8080. See [compose.yaml](compose.yaml) and the [Unraid template](ocd.xml). To build from source, replace the image directive with `build: .` and run Docker Compose from the checked-out directory. The config mount is optional; removing an unmounted container discards its settings and original-name backups.

## WebUI

- Dashboard: receiver model, online status, real front-panel readback, input, format, listening mode and output channels.
- Input Management: capture or edit the restoration name, see the current and last applied names, enable individual inputs, manually test and restore names.
- Audio Mappings: separately edit listening-mode and audio-format labels.
- Settings: receiver IP and port, polling interval, priority, display width and name limit, restoration, menu protection, pause/resume.
- Live Logs: filter, copy or download recent application logs.
- Backup and restore: export or import configuration and reset mappings to defaults.

Manual test and restore operations pause automatic renaming. Resume using the header button. Original names are captured from receiver discovery or read before the first write; check these carefully if an earlier prototype has already renamed your inputs.

## Environment variables

Environment values provide initial defaults. Settings persisted in /config take precedence on restarts.

| Variable | Default | Description |
|---|---|---|
| ONKYOIP | empty | Receiver IP/hostname; configure in UI if not set |
| ONKYOPORT | 60128 | eISCP TCP port |
| POLL_INTERVAL | 5 | Seconds between checks |
| DISPLAY_MODE | LISTENING_MODE | LISTENING_MODE or CODEC |
| RESTORE_ON_NO_AUDIO | True | Restore captured input name when no recognized audio is reported |
| MENU_PROTECTION | True | Suppress writes during unrecognized front-panel displays |
| NAME_LIMIT | 10 | Maximum visible ASCII name length |
| WEB_PORT | 8080 | Internal HTTP port |
| REQUIRE_AUTH | False | Enable HTTP Basic authentication |
| AUTH_USER | admin | Authentication user |
| AUTH_PSWD | empty | Required nonempty password when authentication enabled |
| TZ | runtime default | Log timezone |

Use authentication and HTTPS via a trusted reverse proxy if necessary. Do not expose the WebUI or receiver port to the public internet.

## Configuration

`/config/config.json` stores application settings, `inputs.json` tracks factory/original/current/last-applied names and per-input enable state, and `mappings.json` stores the customizable mappings. Back up this directory before replacing containers. The app currently supports the TX-RZ50's known renameable input codes; the WebUI does not attempt to write unsupported selectors.

## Behavior and limitations

OCD polls every five seconds by default and writes only when the target name differs from the actual stored name. No cooldown is imposed. Names are limited to 10 printable ASCII characters and padded to the original protocol-field width. The RZ50 fits only 14 display characters total, so long labels may be clipped alongside volume. Menu protection recognizes the expected truncated normal display and suspends on other display text. Pure Audio turns off the display, and the app will not override that. HDMI overlay and long-term nonvolatile memory write behavior have not been verified; frequent source/mode changes can produce more configuration writes.

The RZ50 commands used for BD/DVD are `sNMCQSTNSLBD ` and `sNMCSLBD NMAtmos        ` (trailing spaces are meaningful). Writes are verified by reading the saved name back. Multiple concurrent controllers or connections from the same source IP may interfere; deploy on a different LAN host if a Home Assistant integration competes for receiver connections.

## Development and publishing

Run `python -m unittest discover -s tests -v` from the repo root. The publish workflow runs tests, then builds AMD64 and ARM64 and publishes `lamb0985/ocd:latest` plus a commit SHA tag if the repository's Actions secret `DOCKERHUB_TOKEN` is configured. Existing secret values in other repositories cannot be retrieved by GitHub; add the same appropriately scoped token to this repository separately.

## Changelog

- 0.1.0 preview: eISCP rename and readback, immediate five-second polling, no-audio restoration, listening mode/codec mapping, clipped-display guard, Dracula management UI, persistent optional configuration, Docker and Unraid packaging.
