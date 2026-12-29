# Changelog

- 0.2.49: The dashboard LCD follows receiver DIMMER reports in Full Receiver and Zoom views. Estimated brightness is 100% for Bright, 50% for Dim and 25% for Dark. Wireless dimming remains independent.

- 0.2.48: Centered and enlarged the Full Receiver display proportionally to fit the black glass. Zoom display now has the same black surround. Wireless display is unchanged.

- 0.2.47: Fixed dashboard menus remaining visible after closing. The listening dial now opens Movie/TV, Music and Game shortcuts. Removed SEL steps from the full-panel input list. Zoom retains the full listening-mode selector.

- 0.2.46: Added an interactive TX-RZ50 panel with live input and listening-mode menus, volume and mute, and a native receiver dimmer button. Zoom display shows the existing remote and audio details. Moved dashboard appearance controls below the panel or listening-mode selector.

- 0.2.45: During receiver wake-up, OCD sends Power On once and retries missing status on the existing connection. The dashboard and wireless mirror can show the receiver’s display before audio is ready. A lost connection still triggers reconnect.

- 0.2.44: Moved Dynamic Input to Input Management and the AUTO STBY fallback to the bottom of Core Options. Both pages now have Save Settings at the top. Reduced repetitive Live Logs entries, used the OCD icon in the sidebar, and renamed the dashboard panel and wireless modes. Both displays share five fonts and 5% brightness menus. Wireless dimming also uses 5% menus. The wireless splash now plays before standby blackout.

- 0.2.43: Added optional **Dimmer integration** to Wireless Display. Set independent dimming percentages for Bright, Dim and Dark. A 100% setting blacks out the screen without disconnecting it. OCD reads the initial level and follows receiver pushes without periodic dimmer queries.

- 0.2.42: Detect audio changes without a receiver push using read-only audio checks on the existing connection. Set **Settings → Core Options → Audio polling interval** to 2–60 seconds (default 2). Temporary `N/A` poll replies preserve the last valid format.

- 0.2.41: **Show empty characters** now changes only the dim dots on the dashboard and wireless display. Lit text, the two-cell Dolby glyph and dB stay in place. Dot matrix uses its original pixel size again. Short labels align to whole cells in both states. Fixed lowercase j and adjusted font sizing to fit visible letters within seven rows.

- 0.2.40: add empty character cells and inactive brightness controls to Dashboard and Wireless Display. Keep text inside the cells across fonts. Remove the separate dashboard volume meter and empty-panel dash; retain the receiver readout and volume keys.

- 0.2.39: separate Pause/Resume receiver monitoring from dynamic input naming. Group the expanded Settings page into Core Options and Dynamic Input. Preserve disabled naming when upgrading older paused configurations.

- 0.2.38: run wireless display alongside automatic naming, with Pause/Resume controlling naming. Add adjustable inactive icon brightness and 25 locally available fonts fitted to the TX-RZ50 readout. Dot matrix remains the default.

- 0.2.37: align the dashboard and wireless mirror to the TX-RZ50's 14-cell display. Show dim inactive indicators on the dashboard only, separate solid Dolby status marks from the FLD pixel pair, and use live audio, video, zone, sleep and network reports for indicator updates.

- 0.2.36: use the photographed two-cell Dolby matrix in the readout and badges, add wireless text and indicator colors, and adjust wireless matrix proportions, slant, zero and dB. Show Surround for DD+ Game modes. Black out Pure Audio after three seconds of inactivity, waking on interaction. Scope template, factory and full-name resets to the selected mapping tab.

- 0.2.35: show the reported output speakers and listening-mode indicators on both displays during incomplete audio retries, independently of the wireless label and input channel count.

- 0.2.34: show the active input and native front panel during paused startup and reconnect before audio confirmation. Bound retries for incomplete audio and retain the wireless readout briefly until a fresh display arrives.

- 0.2.33: use saved wireless labels in both Full views, support the INFO volume overlay, and add passive FLD capture in Live Logs. Retry receiver disconnects with backoff and briefly retain the last wireless readout.

- 0.2.32: add wireless INFO input format, an opt-in wireless display switch that suspends automatic naming, and input/volume fallback during signal loss. Render Dolby marks in Full modes and reload the wireless page once on version changes.

- 0.2.31: preserve native FLD spacing and draw the Dolby pair across two cells. Mirror mode always shows the receiver's volume line. Bound malformed FLD handling and keep automatic aliases within nine printable ASCII bytes.

- 0.2.30: recover blank display reports with bounded retries, keep the dashboard and wireless mirror in sync, recognize Dolby Surround abbreviations and show native Dolby INFO text and directional indicators.

- 0.2.29: add shared wireless volume hiding with a three-second input/volume readout, private subnet login exceptions, and a separate factory name restore. Keep embedded surround marks green, show Wi-Fi from receiver network status, and support explicit Auto Standby reports with a manual fallback.

- 0.2.28: share Wireless Display mode, font and word wrap across devices using the existing live stream. The server saves the latest settings and restores them on reconnect. Dashboard fonts remain local.

- 0.2.27: hide inactive indicators, color active Dolby and DTS marks red, flash MUTE red and add a small dB suffix. Wireless Display mirrors temporary receiver messages before resuming the selected full name. Distinguish TX-RZ50 listening-mode and input-format factory labels.

- 0.2.26: use scalable TX-RZ50 indicator artwork and pure black on the dashboard and Wireless Display. Show dot-matrix cursors only for NET. Choose a dashboard font independently of the wireless font. Render readouts at higher pixel densities.

- 0.2.25: use pure black on the wireless display and startup splash. Add five font choices and a per-browser Word wrap toggle. Turn wrap off to scale the full readout to one line.

- 0.2.24: add Wireless Display with a responsive dot-matrix readout, shared dashboard indicators, a black standby screen and a two-second power-on splash. Choose a front-panel mirror or the full codec or listening mode with volume per browser. The authenticated display stream is read-only and does not change input naming.

- 0.2.23: add an always-visible Main-zone remote beside stacked Input, Listening Mode and live Volume controls below the receiver display. Add separate power buttons, mute, navigation, menu, input and volume steps, and listening-mode shortcuts. Keep saved custom input names, source filtering and menu protection.

- 0.2.22: restore saved custom input names in the dashboard and selector, including Volume. Keep a requested listening mode selected while awaiting confirmation. Process audio pushes without waiting for an LMD echo and verify renames immediately, including when the receiver omits a display echo.

- 0.2.21: distinguish temporary listening-mode display notifications from setup menus; retain valid audio status during DSP transitions, confirm the actual mode after temporary incomplete IFA replies, and read back active-input renames immediately when the receiver echoes the new display. Preserve real menu safeguards and show the input selector identity when a legacy original name is Volume.

- 0.2.20: add source-filtered listening mode controls beside Input, validate and confirm receiver commands, and stream live WebUI state via authenticated Server-Sent Events with a polling fallback. Preserve in-progress edits and focused dashboard selectors.

- 0.2.19: align WebUI pages at the top, move Logout to the top-right account controls, add persistent customizable avatars with PNG upload, and add status-derived TX-RZ50 display indicators. Unreported indicators remain unlit.

- 0.2.18: complete the session authentication migration by removing API Basic authentication, using a dedicated /login route and Logout button, strengthening cookie flags, and updating the Docker smoke tests. Preserve existing credentials and HTTP HEAD/disconnect handling.

- 0.2.17: dedicated WebUI login and sign out with expiring server-side sessions, existing credentials and explicit API Basic authentication preserved; handle client disconnects gracefully and support HTTP HEAD requests. Receiver processing is unchanged.

- 0.2.16: accept printable UTF-8 input names and mapping aliases, count encoded bytes in the WebUI, and recognize UTF-8 display readback in menu protection. Preserve existing storage limits, default aliases and legacy control-byte safeguards. Receiver glyph rendering varies.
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
