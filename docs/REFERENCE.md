# Configuration and receiver behavior

[Back to README](../README.md)

## WebUI

- Dashboard: receiver model, online status, real front-panel readback, input, format, listening mode and output channels. Power On/Off and the main-zone input dropdown send explicit receiver controls on the existing connection, including when automatic naming is off. Resume monitoring before sending receiver commands. Power On requires reachable network standby; if the receiver is disconnected from the network it cannot be powered on by OCD. Unsupported rename sources remain selectable without enabling name writes.
- Wireless Display: choose a shared display mode and open `/display`. The display runs independently of automatic input naming.
- Input Management: capture or edit the restoration name, see the current and last applied names, enable individual inputs, manually test and restore names.
- Audio Mappings: 40 listening-mode mappings and 18 codec mappings, excluding Pure Audio. Alternative receiver spellings resolve to a single editable entry. Printable Unicode is accepted as UTF-8; default labels fit the nine-byte front-panel space. Unsupported glyphs may not render.
- Settings: **Core Options** covers the receiver address, port, WebUI authentication, local subnets and backup/restore. **Dynamic Input** covers automatic naming, mode, timing, menu protection and AUTO STBY fallback.
- Live Logs: filter, copy or download recent application logs.
- Audio Mappings includes documented factory labels, row Test/Save/Delete, Save All Changes across both categories. Test uses the active input for a 10-second temporary preview without changing the saved naming preference. Cleanup waits for a safe receiver display. Restore Defaults replaces the mapping tables. AAC is retained as requested, but its exact eISCP input-format label is unverified. Factory labels are from [Onkyo TX-RZ50 listening modes](https://support.onkyousa.com/hc/en-us/articles/9649551709332-TX-RZ50-Listening-Modes-and-Descriptions) and manual pp. 188–190.
- Backup and restore: export or import configuration and reset mappings to defaults.

Manual tests temporarily suspend automatic naming and expire after 10 seconds, with cleanup at the next safe poll. Explicit Restore turns off automatic naming. Re-enable it in Settings → Dynamic Input. Original names are captured from receiver discovery or read before the first write; check these carefully if an earlier prototype has already renamed your inputs.

### Wireless display behavior

Display mode, font, colors, inactive icon brightness, wrap and volume preferences are shared across screens. Inactive icons are hidden at zero brightness. Tap the screen for fullscreen where supported.

The page uses the authenticated, read-only `/api/display/events` stream with `/api/display` as a fallback. It does not start another receiver connection, send input-name commands or change the dashboard's settings. Turn off **Enable Dynamic Input Naming** to keep monitoring without renaming. Pausing monitoring stops receiver updates on both displays. The screen stays black on standby or loss of receiver status. Only a detected transition from standby to on plays the two-second splash. Opening an already active display does not simulate a new power-on.

### Troubleshooting: Wireless Display won’t go fullscreen on iPhone

If tapping the display in Chrome leaves the address bar visible, the browser may not support fullscreen for this page. OCD can fill the available screen space but can’t force the browser controls to disappear.

1. Open `/display` on your OCD server in Chrome. Add the display page itself, not the dashboard.
2. Tap **Share** → **Add to Home Screen**. Enable **Open as Web App** if offered, then tap **Add**.
3. Launch the display from its Home Screen icon. If the option is missing or the shortcut opens a regular browser tab, repeat these steps in Safari with **Open as Web App** enabled.

A web app can hide the browser toolbar, but iOS may still show the home indicator. See [Chrome’s instructions](https://support.google.com/chrome/answer/9658361?co=GENIE.Platform%3DiOS&hl=en) and [Apple’s Safari guide](https://support.apple.com/guide/iphone/bookmark-a-website-iph42ab2f3a7/ios).

## Authentication

Authentication is enabled by default with **admin / admin** on initial startup. Change these credentials immediately in Settings → WebUI authentication; do not expose OCD directly to the internet. Set `REQUIRE_AUTH=False` to disable it on first initialization. Environment variables initialize authentication only if `/config/auth.json` does not exist; saved values take precedence thereafter.

The WebUI uses a dedicated login page and Logout button instead of HTTP Basic Authentication. API clients must POST JSON with `username` and `password` to `/api/login`, retain and send the returned `ocd_session` cookie, and POST an empty JSON object to `/api/logout` to revoke that session. Unauthenticated API requests return HTTP 401. Sessions expire after 12 hours and are invalidated on container restart or authentication changes. The cookie is HttpOnly and SameSite=Strict; for HTTPS behind a reverse proxy, forward the original Host and `X-Forwarded-Proto: https` (Cloudflare CF-Visitor is also supported) to set Secure. The WebUI can change the username, password, and whether authentication is required. Password changes are applied immediately; sign in again with the new credentials. The password is never returned by the API or included in configuration exports or application logs.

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

The deployment templates use the same nine environment variables below. Settings persisted in /config take precedence on restarts, except runtime variables such as WEBUI_PORT, TZ, PUID, PGID and UMASK. Choose Listening mode or Audio codec in WebUI Settings → Dynamic Input Naming Mode; the Docker DISPLAY_MODE option has been removed.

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

`/config/config.json` stores application settings, `inputs.json` tracks factory/original/current/last-applied names and per-input enable state, and `mappings.json` stores the customizable mappings; `auth.json` separately stores authentication credentials. Back up this directory before replacing containers. The app currently supports the TX-RZ50's known renameable input codes; the WebUI does not attempt to write unsupported selectors.

## Behavior and limitations

OCD maintains a persistent eISCP connection and waits for receiver-pushed status changes instead of periodic polling. It evaluates relevant updates immediately, without a configurable settling delay, and sends bounded status queries at startup, after relevant events, for explicit actions and to finish settling or preview cleanup. Pause closes the receiver connection and cancels queued commands. Resume reconnects and obtains fresh status before evaluating automatic naming. Neither changes the naming switch. Receiver controls and manual tests require monitoring, but work with naming off. On upgrade or import, an older paused configuration becomes monitoring on, naming off. Choose Listening mode or Audio codec under **Dynamic Input Naming Mode**. Both timed display options are off by default and mutually exclusive:

- **Show Input Name briefly:** show the saved original input name (not the factory name) for the configured duration before switching to the latest selected audio alias. Skip the original-name write if it is already displayed.
- **Show Listening Mode Name briefly / Show Audio Codec Name briefly:** show the selected audio alias when it changes or when a supported input becomes active, then restore its saved original input name after the configured duration. Repeated receiver updates with the same alias do not re-trigger the display. A new alias during the hold starts a new timer. Menu protection, standby or Pause can defer restoration until a safe receiver reading; an inactive temporary name is restored when a supported active input permits safe writes.
- **Neither selected:** immediately display the selected audio alias continuously, as before.

Each duration defaults to one second and accepts 1–300 whole seconds. These options do not detect silent HDMI audio and can require two name writes per transition. If firmware does not push codec or display changes, OCD may not detect those changes; after closing a menu, Pause then Resume to request a fresh check. Automatic writes are evaluated on the first normal pushed display state, without a second cached-state pass. The receiver input/audio/display are rechecked live immediately before writing. Manual tests and restoration retain the two-reading safeguard. Unrecognized audio does not start a new alias display; an outstanding brief-display timer may still restore the saved original name. In continuous mode it leaves the name unchanged; the former automatic no-audio restoration setting has been removed and its value is not carried over. Manual Restore remains available. Names accept printable Unicode text up to 10 UTF-8 bytes for compatibility with existing saved names; the TX-RZ50 shows only nine name bytes before clipping alongside volume. The mapping editor displays a nine-byte limit, excludes trailing spaces from the count, and flags existing aliases longer than nine without truncating them. The ten-byte storage limit remains for compatibility with existing aliases and input restoration. All name writes are unpadded; original-name restoration and manual tests also send only the name itself. Unpadded writes require hardware verification. Menu protection recognizes the expected truncated normal display and suspends on other display text. Pure Audio turns off the display, and the app will not override that. HDMI overlay and long-term nonvolatile memory write behavior have not been verified; frequent source/mode changes can produce more configuration writes.

The RZ50 commands used for BD/DVD are `sNMCQSTNSLBD ` and `sNMCSLBD NMAtmos` (no trailing padding). Writes are verified by reading the saved name back. Multiple concurrent controllers or connections from the same source IP may interfere; deploy on a different LAN host if a Home Assistant integration competes for receiver connections.

Native glyph injection was removed in 0.2.3 after a reported receiver WebUI interruption. Legacy mappings are migrated to canonical entries, with saved native glyphs converted to printable DD text. Existing custom mappings are retained where possible; conflicts prefer a custom canonical entry, otherwise the first custom alias. The complete old mappings are saved as mappings-pre-0.2.3.json; affected saved input names are backed up as inputs-pre-0.2.3.json. OCD checks actual affected receiver names and repairs only names containing the old glyph bytes, respecting menu protection even when automatic naming is off. Actual receiver-side recovery has not been live tested. If a listening mode or codec is unknown, OCD does not substitute the other category.
