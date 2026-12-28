# Configuration and receiver behavior

[Back to README](../README.md)

## WebUI

- Dashboard: receiver model, online status, real front-panel readback, input, format, listening mode and output channels. Power On/Off and the main-zone input dropdown send explicit receiver controls on the existing connection, including when automatic naming is off. Resume monitoring before sending receiver commands. Power On requires reachable network standby; if the receiver is disconnected from the network it cannot be powered on by OCD. Unsupported rename sources remain selectable without enabling name writes.
- Wireless Display: choose a shared display mode and open `/display`. The display runs independently of automatic input naming.
- Input Management: capture or edit the restoration name, see the current and last applied names, enable individual inputs, manually test and restore names.
- Audio Mappings: edit, test, save or delete labels. **Save All Changes** saves edits across both tabs. Each reset affects only the active tab. See [default mappings and reset options](AUDIO_MAPPINGS.md).
- Settings: **Core Options** covers the receiver address, port, audio polling interval, WebUI authentication, local subnets, backup/restore and the AUTO STBY fallback at the bottom. **Input Management → Dynamic Input** covers automatic naming, mode, timing and menu protection. Each page has its own **Save Settings** button at the top.
- Live Logs: filter, copy or download recent logs. Repeated monitoring and audio-confirmation cycles appear once until another status intervenes. **Capture FLD** records incoming display (`FLD`), audio (`IFA`), listening mode (`LMD`), volume (`MVL`) and dimmer (`DIM`) messages for up to three minutes. Capture sends no commands of its own. Normal monitoring continues, so the log can include polling replies.

### Dashboard and wireless display

The full receiver view uses the reported display line and indicators. Click an available input directly or hover over the arrow above the inputs for the list and SEL controls. Tap the arrow on touchscreens. Click the listening-mode dial for compatible modes or the volume dial for −, Mute and +. Popups fade after two seconds of inactivity. The blue LED indicates Pure Audio. **Dimmer** cycles the receiver's own brightness; it does not change wireless preferences.

Select **Zoom display** to see the larger readout, selectors, audio details and remote. Appearance controls sit below the receiver or, in zoom, below Listening Mode. Select **Full Receiver** to return. The main-zone remote supports power, mute, volume, input, Setup, Quick Menu, Info, navigation and Movie/TV, Music and Game shortcuts. The listening-mode list follows the detected source; receiver configuration can further restrict it. OCD reports unconfirmed requests. It does not control Zones 2 and 3.

**Pause** stops receiver monitoring and controls. **Resume** reconnects without changing the naming switch. To monitor without automatic writes, turn off **Enable Dynamic Input Naming**. The dashboard offers five fonts and saves appearance in the current browser. The separate volume meter has been removed; receiver volume text and volume keys remain.

**Dimmer integration** is off by default. Enable it under Wireless Display to follow the receiver’s DIMMER button on all wireless screens. Set the dimming amount in 5% steps from 0% (unchanged) to 100% (black) for **Bright** (DIM00, default 0%), **Dim** (DIM01, 50%) and **Dark** (DIM02, 100%). The whole wireless display dims, including both power splashes. It stays connected even when black. The dashboard, phone brightness and receiver settings are unaffected. OCD requests the current level once when needed, then listens for receiver updates. If the receiver does not report a level, the display stays undimmed.

**Show Empty Characters** fills unused positions with dim 5×7 dots. On both displays, **Inactive Icon Brightness** controls those dots and inactive indicators. Choose 0–100% in 5% steps. Zero hides both. Saved percentages between steps remain in effect until changed. The toggle never changes the lit text, the two-cell Dolby glyph or dB. The dashboard defaults to empty characters on and brightness 100; wireless defaults to off and zero. Dot matrix is the default font. Both use the same 14-cell layout for native text, including the receiver's spacing.

Speaker indicators follow the reported output layout, not the input channel count. Two and four height channels share HL/HR. Ambiguous positions stay unlit. Red codec indicators require a reported input format. Wi-Fi and AUTO STBY depend on receiver reports; an optional AUTO STBY fallback is in Settings. The small Dolby indicators are solid, unlike the two-cell glyph in the readout.

Pure Audio blanks both panels after three seconds of inactivity. Interaction temporarily wakes the readout without changing the mode. Automatic renaming is suspended during Pure Audio.

### Input management

Manual tests temporarily suspend automatic naming and expire after 10 seconds, with cleanup at the next safe poll. Explicit Restore turns off automatic naming. Re-enable it in Input Management → Dynamic Input. Original names are captured from receiver discovery or read before the first write; check these carefully if an earlier prototype has already renamed your inputs.

### Wireless display behavior

| Display mode | Readout |
|---|---|
| Mirror Dashboard | Native front-panel line, including volume and temporary messages |
| Listening Mode | Saved listening-mode mapping |
| Audio Codec | Saved audio-codec mapping |
| INFO - Input Format | Incoming audio format and source channel count, like the receiver's INFO screen |

When audio data is unavailable, these views can fall back to the input name and volume. **Hide volume unless volume is changed** shows input and volume for three seconds after an adjustment in the non-mirror views. Mirror always follows the receiver, including temporary messages and volume.

Wireless settings are shared across screens and saved separately in `/config/wireless.json`. Both displays offer Dot matrix, Onkyo matrix, Block pixel, Studio mono and Clean sans. Retired fonts fall back to Dot matrix. Adjust text and indicator colors, or use **Reset colors**. Red status indicators keep their color. Long labels can wrap or scale to one line. Tap the display to toggle fullscreen where supported. When OCD detects a new version, it reloads `/display`. If the browser exits fullscreen, tap again. Reconnecting to the same version does not trigger this reload.

The page uses the read-only `/api/display/events` stream with `/api/display` as a fallback. It does not start another receiver connection, send input-name commands or change the dashboard's settings. The two-second splash plays when the receiver turns on or enters standby, then the display shows the panel or goes black, respectively. Page loads and reconnections alone do not start the animation. Loss of receiver status blanks the screen.

### Troubleshooting: Wireless Display won’t go fullscreen on iPhone

If tapping the display in Chrome leaves the address bar visible, the browser may not support fullscreen for this page. OCD can fill the available screen space but can’t force the browser controls to disappear.

1. Open `/display` on your OCD server in Chrome. Add the display page itself, not the dashboard.
2. Tap **Share** → **Add to Home Screen**. Enable **Open as Web App** if offered, then tap **Add**.
3. Launch the display from its Home Screen icon. If the option is missing or the shortcut opens a regular browser tab, repeat these steps in Safari with **Open as Web App** enabled.

A web app can hide the browser toolbar, but iOS may still show the home indicator. See [Chrome’s instructions](https://support.google.com/chrome/answer/9658361?co=GENIE.Platform%3DiOS&hl=en) and [Apple’s Safari guide](https://support.apple.com/guide/iphone/bookmark-a-website-iph42ab2f3a7/ios).

## Authentication

**Skip login on local subnets** is opt-in. Enter comma-separated private IPv4 or unique-local IPv6 CIDRs. Each matching direct client has full access. Do not include gateway or reverse proxy addresses. Forwarded requests must authenticate. Clear the field to disable this exception.

Authentication is enabled by default with **admin / admin** on initial startup. Change these credentials immediately in Settings → WebUI authentication; do not expose OCD directly to the internet. Set `REQUIRE_AUTH=False` to disable it on first initialization. Environment variables initialize authentication only if `/config/auth.json` does not exist; saved values take precedence thereafter.

The WebUI has a dedicated login page, a top-right Logout button and an optional profile picture. It does not use HTTP Basic Authentication. API clients must POST JSON with `username` and `password` to `/api/login`, retain and send the returned `ocd_session` cookie, and POST an empty JSON object to `/api/logout` to revoke that session. Unauthenticated API requests return HTTP 401. Sessions expire after 12 hours and are invalidated on container restart or authentication changes. The cookie is HttpOnly and SameSite=Strict; for HTTPS behind a reverse proxy, forward the original Host and `X-Forwarded-Proto: https` (Cloudflare CF-Visitor is also supported) to set Secure. The WebUI can change the username, password, and whether authentication is required. Password changes are applied immediately; sign in again with the new credentials. The password is never returned by the API or included in configuration exports or application logs.

To configure or recover access manually, edit `/config/auth.json` and restart OCD:

```json
{
  "REQUIRE_AUTH": true,
  "AUTH_USER": "admin",
  "AUTH_PSWD": "admin"
}
```

The file contains plaintext credentials and is restricted to permission 0600. Keep the config directory private and protect backups. Login and session cookies over plain HTTP are not encrypted; use a trusted LAN or HTTPS reverse proxy. Do not use the default credentials on an exposed interface.

## Environment variables

The deployment templates use the same nine environment variables below. Settings persisted in /config take precedence on restarts, except runtime variables such as WEBUI_PORT, TZ, PUID, PGID and UMASK. Choose Listening mode or Audio codec in Input Management → Dynamic Input → Dynamic Input Naming Mode; the Docker DISPLAY_MODE option has been removed.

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

The following legacy initial-default variables remain supported for backwards compatibility, but are omitted from all deployment templates. Configure receiver port, timing and menu protection in WebUI Settings. The name limit is an internal compatibility constraint, not a user-facing setting.

| Variable | Built-in default | Purpose |
|---|---|---|
| ONKYO_PORT | 60128 | Receiver eISCP TCP port |
| SHOW_ORIGINAL_BEFORE_SWITCH | False | Enable Show Input Name briefly by default for a new configuration (duration configured in WebUI) |
| MENU_PROTECTION | True | Suppress writes while the receiver display is occupied |
| NAME_LIMIT | 10 | Internal storage compatibility limit; nine name bytes are visible on the receiver. Leave unchanged. |

Legacy ONKYOIP, ONKYOPORT, RECEIVER_IP and WEB_PORT variables remain supported when the corresponding new variable is absent. WEBUI_PORT is read at every startup; receiver settings stored in /config take precedence over environment defaults.

The entrypoint starts as root only to prepare the /config directory and OCD-owned files, then drops to the configured non-root UID/GID. It does not recursively chown unrelated files. Default file permissions are 0664 for data files with UMASK=002; auth.json is always 0600. Do not expose the WebUI or receiver port to the public internet.

## Configuration


Settings → Core Options provides backup and restore. Back up the entire `/config` directory to retain all preferences. `/config/config.json` stores application settings, `inputs.json` tracks factory/original/current/last-applied names and per-input enable state, and `mappings.json` stores the customizable mappings; `auth.json` stores credentials, `profile.json` stores the profile picture and `wireless.json` stores shared display preferences. Authentication, profile and wireless preferences are separate from receiver configuration exports. The app currently supports the TX-RZ50's known renameable input codes; the WebUI does not attempt to write unsupported selectors.

## Behavior and limitations


OCD processes receiver pushes immediately on one persistent eISCP connection. When the receiver is on and idle, OCD also requests audio information (`IFAQSTN`) after **Audio polling interval** seconds without an audio report. Choose 2–60 seconds in **Settings → Core Options** (default 2) and select **Save Settings**. This works with automatic naming off. Unchanged replies do not trigger naming. Temporary `N/A` poll replies preserve the last usable format. Standby, protected menus and Pure Audio suspend these checks. Startup, controls and settling can still request status separately. Pause closes the receiver connection and cancels queued commands. Resume reconnects and obtains fresh status before evaluating automatic naming. Neither changes the naming switch. Receiver controls and manual tests require monitoring, but work with naming off. On upgrade or import, an older paused configuration becomes monitoring on, naming off. Choose Listening mode or Audio codec under **Dynamic Input Naming Mode**. Both timed display options are off by default and mutually exclusive:

- **Show Input Name briefly:** show the saved original input name (not the factory name) for the configured duration before switching to the latest selected audio alias. Skip the original-name write if it is already displayed.
- **Show Listening Mode Name briefly / Show Audio Codec Name briefly:** show the selected audio alias when it changes or when a supported input becomes active, then restore its saved original input name after the configured duration. Repeated receiver updates with the same alias do not re-trigger the display. A new alias during the hold starts a new timer. Menu protection, standby or Pause can defer restoration until a safe receiver reading; an inactive temporary name is restored when a supported active input permits safe writes.
- **Neither selected:** immediately display the selected audio alias continuously, as before.

Each duration defaults to one second and accepts 1–300 whole seconds. These options do not detect silent HDMI audio and can require two name writes per transition. Audio polling can detect a format change on the same input without a receiver push. This check requests audio information, not front-panel text. If the display stays stale after closing a menu, use **Pause** then **Resume** to request fresh status. Changed audio readings follow the same naming and menu checks as pushed updates. The receiver input/audio/display are rechecked live immediately before writing. Manual tests and restoration retain the two-reading safeguard. Unrecognized audio does not start a new alias display; an outstanding brief-display timer may still restore the saved original name. In continuous mode it leaves the name unchanged; the former automatic no-audio restoration setting has been removed and its value is not carried over. Manual Restore remains available. Automatic aliases use up to nine printable ASCII bytes. Full source and factory labels can be longer on wireless; only the receiver alias is shortened. Non-ASCII aliases are skipped for automatic writes, except supported double-D spellings converted to DD. Manual names and legacy entries can use up to 10 printable UTF-8 bytes. The mapping editor displays a nine-byte limit, excludes trailing spaces from the count, and flags existing aliases longer than nine without truncating them. The ten-byte storage limit remains for compatibility with existing aliases and input restoration. All name writes are unpadded; original-name restoration and manual tests also send only the name itself.  Menu protection recognizes the expected truncated normal display and suspends on other display text. Pure Audio turns off the display, and the app will not override that. Frequent source/mode changes can produce more configuration writes.

Other receiver models, HDMI overlays and long-term effects of repeated configuration writes remain unverified. Not all hardware indicators are exposed over eISCP; some are inferred from reported status.

The RZ50 commands used for BD/DVD are `sNMCQSTNSLBD ` and `sNMCSLBD NMAtmos` (no trailing padding). Writes are verified by reading the saved name back. Multiple concurrent controllers or connections from the same source IP may interfere; deploy on a different LAN host if a Home Assistant integration competes for receiver connections.

Native glyph injection was removed in 0.2.3 after a reported receiver WebUI interruption. Legacy mappings are migrated to canonical entries, with saved native glyphs converted to printable DD text. Existing custom mappings are retained where possible; conflicts prefer a custom canonical entry, otherwise the first custom alias. The complete old mappings are saved as mappings-pre-0.2.3.json; affected saved input names are backed up as inputs-pre-0.2.3.json. OCD checks actual affected receiver names and repairs only names containing the old glyph bytes, respecting menu protection even when automatic naming is off. Actual receiver-side recovery has not been live tested. If a listening mode or codec is unknown, OCD does not substitute the other category.
