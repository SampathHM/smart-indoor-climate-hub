# Climate Hub V8 — Sender LED default ON and automatic web authentication

## Upgrade your existing V5/V6/V7 system (recommended)

Extract the full or upgrade ZIP alongside the working `Downloads\climate_hub` folder. Save/deploy any current Node-RED edits and back up your sender Pico main.py using Thonny. The upgrade replaces the supplied flow (custom edits must be merged separately), three website files, the Nginx configuration/Compose overlay and the sender source on your PC. It does not erase database volumes, context, credentials or receiver firmware.

```powershell
cd "$env:USERPROFILE\Downloads\climate_hub_v8"
powershell -ExecutionPolicy Bypass -File .\update-project.ps1
```

For another path, use `-ExistingProject "C:\path\to\climate_hub"`. The script saves a timestamped backup, temporarily stops Node-RED and the website, copies the files, starts Node-RED and recreates only the web container. If Docker is not running, start Docker Desktop first. Check `docker compose -f compose.yaml -f compose.web.yaml ps` inside the working docker folder. Do not start a second Compose project or delete volumes.

### Update the sender Pico (required)

Open the new `firmware/smart_climate_sender.py` in your existing project. Copy your real Wi-Fi credentials and broker IPv4 from your previous sender (the backed-up source or your saved Pico main.py). The distributed file deliberately uses placeholders. Confirm your PC IP with `ipconfig`. In Thonny, connect the sender, stop the old script, save the new one on the Pico as `main.py`, and reboot. The startup LED still blinks three times; after that the LED is manually controlled and defaults to ON. Climate alerts still work through telemetry, Node-RED and the receiver. Existing sender_config.json is migrated automatically when the LED setting is missing. An explicit previously saved OFF remains OFF; turn it ON once in Controls and Apply to preserve all other settings. Reset to defaults also turns it ON, but resets other thresholds and controls. No reflash of the receiver and no APK rebuild are needed.

## Automatic API connection (enabled by default)

No new API key is required. The existing Docker `.env` value of `API_KEY` is injected into the Nginx container by Compose. Nginx attaches it to approved API routes on requests from the website; the browser and Android wrapper never download the secret. The website first attempts automatic connection on load. If disabled or rejected, it opens Settings for manual login. If the server is temporarily unreachable, it retries. An explicit manual key is always checked by Node-RED. Direct calls to Node-RED port 1880 still require the API key.

**Security trade-off:** with automatic mode enabled, anyone able to reach port 8080 can use the dashboard and control both devices. The request marker is not a user authentication mechanism. Use this only on your own isolated, trusted private LAN; do not expose ports or use an untrusted shared network. Disconnect only stops the current page; it does not revoke LAN access.

To disable automatic authentication, open `docker\.env` and add or change this line (leave all existing credentials intact):

```ini
WEB_AUTO_AUTH=false
```

To enable it again set `WEB_AUTO_AUTH=true`. Missing setting defaults to `true`. Apply the change from the original project's docker folder:

```powershell
docker compose -f compose.yaml -f compose.web.yaml up -d --no-deps --force-recreate web
```

Reload the browser/app. If disabled, enter your existing API key manually in Settings. If the key itself changes, recreate **both** Node-RED and web so they use the same value. Use a URL-safe API key such as a 32-character GUID (`[guid]::NewGuid().ToString("N")`); Nginx startup rejects unsafe characters rather than interpolating them into configuration. Never put the key into JavaScript or the APK. No change to InfluxDB credentials is needed.

```powershell
docker compose -f compose.yaml -f compose.web.yaml up -d --no-deps --force-recreate node-red web
docker compose -f compose.yaml -f compose.web.yaml logs --tail 50 web
```

The Nginx proxy now also includes `/api/reset`, which was missing from the V7 route allowlist.

### Test the new functions

1. Open http://localhost:8080/ and press Ctrl+F5. The Overview should open automatically. Android WebView users reload the website; no APK rebuild needed. Manual entry remains available in Settings.
2. In Controls, toggle Sender onboard LED ON, click Apply sender configuration, verify physical LED and matching acknowledgement. Toggle OFF and Apply again. It stays off regardless of climate alerts. The Overview reports the last acknowledged GPIO state. Old firmware without GPIO reporting is explicitly identified as needing the update.
3. Click Reset to default settings, confirm. It sends a single authenticated POST /api/reset, restores both devices, increments both configuration versions and publishes retained MQTT commands. Wait for acknowledgements. Existing InfluxDB readings, alert history and Wi-Fi settings are not deleted. Unsaved edits are discarded on success.

| Setting | Default |
|---|---|
| Temperature | 20–25 °C |
| Humidity | 30–60% |
| Sensor mode | REAL |
| Simulation values | 21.5 °C / 45% |
| Sample / publish interval | 2500 / 5000 ms |
| Payload | extended |
| Sender OLED / onboard LED | ON / ON |
| Receiver | AUTO; OLED and buzzer enabled; onboard LED OFF |
| Receiver fan and alert LED | Automatic based on current conditions; manual defaults OFF |

If reset returns 404, the old Node-RED flow or V7 Nginx route allowlist may still be loaded; rerun the upgrade and recreate web. If the LED command is pending, check sender firmware, MQTT connectivity and the reported version. The reset is not a factory wipe or database reset. On an HTTP failure, check live settings before retrying; the request may have been accepted even if the response was lost.

### Rollback
Stop Node-RED and web, restore all backed-up files including flows.json, static files and the previous compose.web.yaml and nginx/default.conf. Recreate web using the restored Compose overlay, start Node-RED, and restore the previous Pico main.py if necessary. The new nginx/entrypoint.sh is unused after rollback. Durable settings and database records are intentionally not rolled back; the old sender can ignore the extra LED field.

## V8 interface
- Overview updates automatically every 2 seconds, alerts every 5 seconds. The MQTT publish interval is unchanged.
- Temperature, humidity and comfort gauges animate when readings change. Temperature scale is the DHT22 range (-40 to 80 °C); humidity scale 0–100%. Targets appear below each gauge.
- Mini charts show the last ten minutes of observations from this page session. They start empty, deduplicate repeated snapshots, separate modes and do not fabricate historical measurements. During 500 ms publishing, polling may skip intermediate MQTT records; use History for stored data. Stale/invalid readings are hidden.
- Eight range sliders pair with exact numeric inputs. Switches control OLED, LEDs, fan animation and buzzer. AUTO fan and alert LED switches are read-only and show the reported output when available; MANUAL sends explicit output selections.
- Forms sync automatically when clean and not focused. Unsaved edits are preserved; click Apply to transmit changes. Reset to default settings requests confirmation before discarding edits and restoring both devices. Live version acknowledgements appear directly below both forms.
- History automatically loads on opening, on range/source changes, and every 30 seconds while visible. Existing CSV and alerts features remain. Browser background timer throttling may delay refreshes. Automatic mode never sends the API key to the browser. Manual mode keeps the entered key in page memory only.

## Upgrade a V4 installation without a website (full archive only)
The receiver, InfluxDB, HiveMQ and credentials are reused. After installing the website with install-web.ps1, run update-project.ps1 and update the sender Pico as described above. Do not run `docker compose down -v`. Do not start a second Compose project from the new extracted directory: it would create separate volumes and may conflict with the existing ports.

1. Extract the V8 ZIP to Downloads, so `Downloads\climate_hub_v8` exists alongside `Downloads\climate_hub` (your working project). If the V4 project is elsewhere, change the ExistingProject argument.
2. In regular PowerShell:

```powershell
cd "$env:USERPROFILE\Downloads\climate_hub_v8"
powershell -ExecutionPolicy Bypass -File .\install-web.ps1 -ExistingProject "$env:USERPROFILE\Downloads\climate_hub"
cd "$env:USERPROFILE\Downloads\climate_hub\docker"
docker compose -f compose.yaml -f compose.web.yaml config --quiet
docker compose -f compose.yaml -f compose.web.yaml up -d web
docker compose -f compose.yaml -f compose.web.yaml ps
```

The installer copies only new website, Nginx, overlay and Android source files; it refuses to overwrite existing files. After installing those files on V4, also run update-project.ps1 to install the new flow and sender firmware, then reflash sender as above. The original compose.yaml and .env remain intact. The overlay adds a fourth service, `web`, on port 8080. Docker may download Nginx the first time. Nginx serves the static site and forwards only the seven named API routes to Node-RED inside Docker. Nginx reads the existing API_KEY from the server environment and supplies it to Node-RED in automatic mode; it is not embedded in static files. Manual mode passes an explicitly supplied key through. No CORS or MQTT WebSocket configuration is needed.

## Test from Windows before Android
Open http://localhost:8080/ in your PC browser. The Overview opens automatically when server-side automatic authentication is enabled. Otherwise Settings offers manual entry of the existing API_KEY from `docker\.env` (not the Influx token or password). Live snapshot requests occur every 2 seconds, alerts every 5 seconds; the original MQTT publishing interval is unchanged. No demo data is inserted. Device availability and outputs are last-reported, not a guarantee of present connectivity. The website hides stale telemetry. Controls automatically load and synchronize when clean; only changed fields are submitted. Check requested/reported versions in Overview. Avoid simultaneous edits of the same field on multiple devices: last accepted write wins.

Test Controls. Set mode SIM_MANUAL, sim temp 29 and humidity 45, max 25; apply. Receiver in AUTO mode should trigger the high-temperature response on a transition from normal. Restore REAL mode and AUTO mode afterward. History > select REAL or SIM_MANUAL; CSV exports aggregated rows. Alerts shows the recent event log and offers foreground warning sound. Browser notifications are in-page only. Android native notifications require the wrapper and permission. No background service or push notification system is included.

## Allow other devices on your trusted LAN
In Administrator PowerShell (only if an equivalent rule is absent):

```powershell
New-NetFirewallRule -DisplayName 'Climate Hub Web LAN' -Direction Inbound -Protocol TCP -LocalPort 8080 -Action Allow -Profile Private -RemoteAddress LocalSubnet
```

Keep the original 1883 and 1880 rules as needed; do not disable the firewall. Check `ipconfig` to confirm your PC IPv4. With the previously reported 192.168.68.102, browse `http://192.168.68.102:8080` from another device on the same accessible LAN. Do not use localhost on a phone. If Chrome gives ERR_LOCAL_NETWORK_PERMISSION_MISSING, grant local network/Nearby devices permission in Android app permissions where offered, or try Samsung Internet. The wrapper has its own permission state, and uses target SDK 36 for this locally sideloaded demo. Android 17 enforces the new ACCESS_LOCAL_NETWORK permission for apps targeting 37 or higher; if you upgrade target SDK later, declare and request that runtime permission. See https://developer.android.com/privacy-and-security/local-network-permission . The wrapper uses HTTP only on private IPv4 addresses with fixed port 8080. This is not a public internet deployment; HTTPS, authentication and hardened broker/editor would be needed for shared/untrusted networks. Never forward these ports to the internet. Android WebView bridge is limited to notification permission, notification posting and a user-confirmed CSV file picker. HTTP is not tamper-proof; use only your own trusted server/network.

## Build the Android APK (last)
1. Install Android Studio from https://developer.android.com/studio . In SDK Manager install Android SDK Platform 36 and Platform Tools / Build Tools. Accept the license prompts. Use JDK 17 (AGP 8.12 needs JDK 17 and Gradle 8.13). Android Studio's bundled JBR can be used if compatible. No Flutter or Visual Studio C++ required.
2. In regular PowerShell:

```powershell
cd "$env:USERPROFILE\Downloads\climate_hub\android_app"
powershell -ExecutionPolicy Bypass -File .\build-apk.ps1
```

The script finds the standard Android Studio JBR and SDK location unless JAVA_HOME or ANDROID_HOME/ANDROID_SDK_ROOT are already configured. It downloads Gradle 8.13 from the official site, checks SHA-256 using the official checksum, generates the wrapper and runs assembleDebug. Internet is required for build dependencies. For nonstandard paths, set JAVA_HOME and ANDROID_HOME to actual locations before running. If SDK license errors occur, accept licenses in Android Studio SDK Manager and rerun. If Android Studio's JBR is incompatible, install JDK 17 and set JAVA_HOME to it. You may open the android_app project in Android Studio after wrapper generation and sync/build there instead.

3. Output: `android_app\app\build\outputs\apk\debug\app-debug.apk`. This is a debug-signed APK for sideloading, not a Play Store release. Copy to your phone, open it and allow installation from the relevant trusted file app if asked. Or use USB debugging and `adb install -r app\build\outputs\apk\debug\app-debug.apk` with Platform Tools on PATH.
4. Open Climate Hub. The native top bar defaults to 192.168.68.102. Enter your actual PC LAN IPv4 (no http or port), tap Open. The same website loads inside WebView. The website connects automatically when enabled; otherwise enter the same API key in Settings. Use Alerts to enable Android native notifications and accept permission; tap Test notification. Android CSV Export opens a document save picker. The WebView is not an offline copy; PC/Docker must be running. Website changes are loaded on refresh (manual mode requires key re-entry). No background alert guarantees.

## Start/stop and rollback
Always work in the existing docker directory. Use `docker compose -f compose.yaml -f compose.web.yaml up -d` to start all four services. Use `docker compose -f compose.yaml -f compose.web.yaml stop web` to stop only the website. `docker compose -f compose.yaml -f compose.web.yaml logs --tail 80 web` shows Nginx logs. The base V4 services are unchanged and can still be controlled via original PowerShell API commands. No volumes are deleted. For updates, edit the copied `web_app` files and reload the website. No APK rebuild for ordinary web UI edits. Native wrapper changes require rebuilding.

## Fresh install only
The full archive also contains updated sender, original receiver, compose.yaml, updated Node-RED files and V4 backend-first guide (`V4_BACKEND_GUIDE.md`). Follow its stages 1–8 with the extracted V8 path substituted; skip Flutter. Create `.env` from `.env.example` before the first start. Configure both Pico files' Wi-Fi and broker IPv4, then upload as main.py to their respective devices. Test backend first. Finally run the combined Compose command and proceed with the website and APK steps above. If you have an existing database, use upgrade procedure instead.

## Validation and limitations
V8 source tests passed: real local Nginx with mocked upstream (automatic/manual access, disabled mode, reset route, no secret in served content); Chromium mocked automatic login and fallback; 35-node Node-RED flow syntax, validation, legacy config migration, LED commands, reset authentication, retained messages, version increments and history preservation; mocked sender GPIO and persistence tests; OLED and embedded MQTT tests; Chromium mocked API UI tests including LED toggling, reset cancellation/confirmation and auto-refresh. Actual Pico, Docker runtime and Android APK tests remain to be performed locally. The PowerShell upgrade script has not been executed on Windows here. Local HTTP and unauthenticated MQTT are intended only for a trusted private network. Native notifications depend on the running page and Android permissions. No public remote access or background notification guarantee.
