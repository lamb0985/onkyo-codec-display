![OCD — Onkyo Codec Display](web/banner.png)

# OCD · Onkyo Codec Display

OCD mirrors your Onkyo receiver’s front panel in a browser. Use a phone, tablet or monitor as a [wireless display](docs/REFERENCE.md#wireless-display-behavior), or let OCD show the current codec or listening mode on the receiver itself by renaming the active input over eISCP.

**[Preview 0.2.44](CHANGELOG.md)** · Input renaming verified on the TX-RZ50. Other models are unconfirmed. Independent project, not affiliated with Onkyo.

## Quick start

1. Choose one installation method. For Docker Compose, start with [compose.yaml](compose.yaml) and the [installation guide](docs/INSTALLATION.md). The image is [`lamb0985/ocd:latest`](https://hub.docker.com/r/lamb0985/ocd).
2. Keep a dedicated, persistent directory mounted at `/config`. The default receiver port is 60128.
3. Open the Docker host on port **8080** (or the container’s LAN IP with macvlan). Sign in with **admin / admin** and immediately change the credentials under **Settings → WebUI authentication**. Keep OCD on a trusted network.
4. **Automatic naming is on by default.** For display-only use, leave `ONKYO_IP` blank and turn off **Enable Dynamic Input Naming** in **Input Management → Dynamic Input** before connecting. Enter the receiver address in **Settings → Core Options** or set `ONKYO_IP` at startup. Check saved originals in **Input Management** if using automatic naming.

## Using OCD

- **Dashboard:** See the **Emulated Receiver Display**, audio format, listening mode and output channels. Control the main zone, including power, input, volume and listening mode. **Pause** stops receiver monitoring and controls. **Resume** reconnects. Neither changes the naming setting.
- **Audio polling:** When the receiver sends no audio updates, OCD checks the format even with automatic naming off. Set **Settings → Core Options → Audio polling interval** to 2–60 seconds (default 2).
- **Wireless Display:** Open `/display` and choose **Mirror Dashboard**, **Listening Mode**, **Audio Codec** or **INFO - Input Format**. Mirror follows the receiver’s volume line regardless of the hide-volume setting. Optional **Dimmer integration** follows the receiver’s DIMMER button with separate settings for Bright, Dim and Dark. A two-second splash plays on power-on and before standby blackout.
- **Both displays:** Choose from the same five fonts. **Show Empty Characters** adds dim dots without resizing or moving lit text. **Inactive Icon Brightness** controls those dots and inactive indicators. Choose 0–100% in 5% steps. At zero, both are hidden.
- **Input Management and Audio Mappings:** Configure **Dynamic Input**, test or restore input names and customize [codec and listening-mode labels](docs/AUDIO_MAPPINGS.md). Each reset affects only the active tab. Automatic receiver aliases use up to nine printable ASCII bytes.
- **Live Logs:** Filter, copy or download logs without repeated monitoring messages. **Capture FLD** records display, audio, listening mode, volume and dimmer messages without sending extra commands.

OCD relies on receiver reports. Some indicators are unavailable, and silence alone does not reliably signal that playback stopped. See [receiver behavior and limitations](docs/REFERENCE.md#behavior-and-limitations).

## Documentation

- [Installation: Compose, macvlan, Unraid, Linux and Windows](docs/INSTALLATION.md)
- [Settings, authentication, backups and environment variables](docs/REFERENCE.md)
- [Wireless display and iPhone fullscreen troubleshooting](docs/REFERENCE.md#wireless-display-behavior)
- [Default audio mappings and reset options](docs/AUDIO_MAPPINGS.md)
- [Changelog](CHANGELOG.md) · [Development and publishing](docs/DEVELOPMENT.md)

<details>
<summary>WebUI screenshots from earlier releases</summary>

**Dashboard**

![OCD dashboard](docs/screenshots/dashboard.webp)

**Input Management**

![OCD input management](docs/screenshots/input-management.webp)

**Audio Mappings**

![OCD audio mappings](docs/screenshots/audio-mappings.webp)

**Settings**

[Core Options and Dynamic Input](docs/REFERENCE.md#webui)

**Live Logs**

![OCD live logs](docs/screenshots/live-logs.webp)

</details>
