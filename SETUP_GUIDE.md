# Climate Hub V10 — Double-click setup edition

## 1. What is included

V10 builds on the complete V9 project and retains its `setup.ps1` installer and adds `setup.bat` as a double-click Windows launcher. Both Pico firmware files, the Node-RED flow and web application now support adjustable update rates. Docker Compose services, Nginx and the Android WebView source are retained. Sender LED default is ON; explicit existing OFF settings are respected. Web auto-auth uses the existing `.env` API_KEY on the server, not in public JavaScript or the APK. The dashboard updates every 2 seconds by default, has gauges, live 10-minute graphs, sliders, receiver switches, historical reports, CSV, alerts, reset defaults, and version acknowledgements.

The script creates or reuses `.env`, starts Docker Desktop if it is installed but stopped, checks Linux-container support, validates Compose, copies upgrades into an existing installation with backups, starts HiveMQ, InfluxDB, Node-RED and Nginx, performs read-only backend checks, configures LAN firewall rules on Private networks (requires UAC approval), prints candidate IPs, and opens the dashboard. It never uses `down -v`, deletes volumes, resets your DB, or issues device commands. Docker Desktop itself must already be installed. Real hardware flashing and an optional Android APK build are separate from Docker deployment.

## 2. Prerequisites

- Windows 10/11 with Windows PowerShell 5.1 or later, Docker Desktop installed and configured for Linux containers, WSL 2 if required. First-run prompts, restart and sign-in/setup must be completed manually if Docker requests them. https://www.docker.com/products/docker-desktop/
- Internet access for the initial image pulls. Runtime is local afterward.
- Private trusted 2.4 GHz-compatible LAN. The server PC and Pico boards must be reachable on that LAN. Do not use this insecure demo on a public/shared network.
- Thonny with Pico W/WH MicroPython for firmware uploads. https://thonny.org/
- Android Studio/SDK 36/JDK 17+ only if you later choose to compile the optional Android wrapper. No Flutter or Visual Studio required.

## 3. Optional migration from an existing installation

Extract the V10 ZIP into Downloads, alongside the existing `climate_hub_v9` folder if you have already installed V9. Save any undeployed Node-RED changes. Back up the actual Pico main.py files with Thonny if needed.

Run in ordinary PowerShell:

```powershell
cd "$env:USERPROFILE\Downloads\climate_hub_v10"
powershell -ExecutionPolicy Bypass -File .\setup.ps1 -ExistingProject "$env:USERPROFILE\Downloads\climate_hub_v9"
```

V10 uses its own extracted directory by default. Explicitly specify `-ExistingProject` for a migration; the script prints the chosen target. It keeps existing `docker/.env`, base Compose, Node-RED settings/context, project name, database and MQTT volumes. It updates changed website, overlay, Nginx and flow files and copies upgraded firmware source (ordinary single-line Wi-Fi/broker assignments are preserved on the PC); an existing Android project is preserved. Custom flow edits are backed up but not automatically merged. If the flow differs, Node-RED is briefly stopped so the new flow is loaded at restart. Recreating the web container is intentional to reload its rendered Nginx configuration. Repeated runs reuse the same project and credentials.

If your original installation is elsewhere, use its exact folder:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1 -ExistingProject "D:\Projects\climate_hub"
```

Both V10 sender and receiver must be uploaded to the actual Pico boards for the new rate controls to work. Old saved sender settings are migrated, with a default OLED interval if missing. The receiver rate settings are restored by retained MQTT control messages from the backend. The sender onboard LED remains ON by default. The setup script does not read or overwrite files on the actual Pico hardware. The existing app does not need rebuilding for this upgrade.

## 4. Fresh installation — double-click setup.bat (recommended)

1. Extract the entire ZIP to a normal folder such as Downloads. Open `climate_hub_v10` and keep `setup.bat` next to `setup.ps1` and all project folders.
2. If old Climate Hub containers remain in Docker Desktop, stop the ones using ports 1880, 1883, 8080 or 8086. Deleting a project folder does not remove its containers or volumes. Do not delete old volumes if you need their data.
3. Double-click `setup.bat`. Approve the standard Windows User Account Control prompt (Yes). Use the same Windows account that runs Docker Desktop. If already elevated, no additional prompt is needed. The setup runs from the extracted folder even if launched from a shortcut or different working directory.
4. On a first run, Notepad opens the generated `.env`. Keep the credentials or edit them, save and close Notepad, then press Enter in the administrator setup window.
5. The script starts Docker Desktop if needed, validates configuration, starts HiveMQ, InfluxDB, Node-RED and Nginx, verifies API and database access, configures Private-network firewall rules, prints the local IP addresses and opens the dashboard. Read any warnings and press Enter when finished. If it fails, the window stays open with the error; fix the problem and double-click again.

No PowerShell commands need to be copied or typed. Windows requires explicit UAC approval; the launcher does not bypass administrator security. Docker Desktop must already be installed with first-run setup completed.

A fresh installation generates a unique Compose project name. Rerunning `setup.bat` in the same folder does not overwrite existing `.env` or delete volumes. Keep the folder and `COMPOSE_PROJECT_NAME` unchanged. The script refuses to silently adopt containers from a different directory with the same project name.

On the first fresh run the script generates random credentials and opens Notepad with `docker/.env`. Example (illustrative, do not use literal placeholders):

```ini
INFLUX_PASSWORD=your_generated_password
INFLUX_TOKEN=your_generated_database_token
API_KEY=your_generated_app_key
WEB_AUTO_AUTH=true
COMPOSE_PROJECT_NAME=climatehub_v10_uniqueid
```

Keep the generated values or edit them before saving. Close Notepad and press Enter in PowerShell. No manual Docker commands are needed. The password must be at least eight characters; an API key must be a non-placeholder URL-safe token (letters, digits, dot, underscore, tilde, hyphen). Do not share `.env`. On existing installs, changing the stored Influx password/token in `.env` does not update the database itself. Use the actual valid credentials. Existing `.env` is not overwritten; to deliberately edit it, use:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1 -EditEnv
```

The script uses `.env` for service credentials even if the same variables are inherited from the PowerShell environment. If you use a custom Compose project name, keep it in `.env`. For a fresh project that already has a manually prepared `.env`, use a unique `COMPOSE_PROJECT_NAME` rather than the old generic `docker` name.

## 5. Automatic checks and expected outcome

| Service | Address | Check |
|---|---|---|
| HiveMQ CE | TCP 1883 | Local TCP listener reachable |
| InfluxDB 2.7 | http://localhost:8086 | Health, authenticated bucket access |
| Node-RED 4.0 | http://localhost:1880 | Authenticated snapshot, historical query to InfluxDB |
| Nginx web | http://localhost:8080 | HTML response and authenticated proxied snapshot |

The history query may return an empty array before telemetry exists; that is a successful query. These checks do not prove that physical Picos are connected or that live records are being written. The script waits for service readiness, stops with an error if checks fail, and leaves data and containers in place for troubleshooting.

InfluxDB login: username `climateadmin`, password from `.env`, organization `University of Oulu`, bucket `IoT-Ex4`. Node-RED imports the included flow via its bind-mounted directory automatically. Do not import a duplicate flow or install additional Node-RED packages.

When `WEB_AUTO_AUTH=true`, the website opens the Overview without asking for an API key; Nginx attaches the key server-side. If `false`, the script checks the proxy with the key and the browser prompts for manual entry. To disable or enable automatic mode later, rerun setup with `-EditEnv` and change only that setting. **Anyone reaching port 8080 can use the dashboard when automatic authentication is enabled.** This is not individual user authentication. Keep it on your own isolated trusted private LAN; do not port-forward any service or expose it publicly. Even with manual auth, HTTP and MQTT are not encrypted; the Node-RED editor and broker remain unhardened.

When launched via `setup.bat`, the whole installer requests administrator approval once at startup and reuses that elevation for firewall rules on ports 1883 and 8080, Private profile, LocalSubnet. If invoked directly through ordinary PowerShell, only the firewall helper requests administrator approval. It never changes your network profile or disables your firewall. If your trusted LAN is marked Public, set it to Private in Windows settings yourself and rerun. If you prefer to manage firewall rules yourself, use `-SkipFirewall`. The script does not remove existing rules. Node-RED's editor remains available on localhost; remote dashboard users do not need direct access to 1880. InfluxDB is bound to localhost.

## 6. Connect the two Pico WH boards (fresh installation or older firmware)

Check the PC's IP address on the LAN shared by the Picos. The script lists candidates. `ipconfig` also works. The previous address was 192.168.68.102, but it may have changed. In each firmware file, edit the four variables near the top:

```python
WIFI_SSID = 'YOUR_2_4_GHZ_WIFI'
WIFI_PASSWORD = 'YOUR_WIFI_PASSWORD'
MQTT_BROKER = '192.168.68.102'  # Replace with the actual PC LAN IPv4
MQTT_PORT = 1883
```

Do not use localhost, Docker internal hostname or the public broker. Sender and receiver use independent standalone scripts with embedded OLED and MQTT logic; no additional MicroPython library installs. Keep the 3-blink startup routine. With power off, verify actual module pin labels:

| Signal | Sender GPIO / physical pin | Receiver GPIO / physical pin |
|---|---|---|
| DHT22 DATA | GP16 / 21 | Not present |
| DHT22 power | 3V3 OUT / 36 | — |
| DHT22 ground | GND / 38 | — |
| OLED SDA | GP0 / 1 | GP2 / 4 |
| OLED SCL | GP1 / 2 | GP3 / 5 |
| OLED power | 3V3 OUT / 36 | 3V3 OUT / 36 |
| OLED ground | GND / 3 | GND / 3 |
| External LED | — | GP15 / 20 with current-limiting resistor |
| Buzzer | — | GP18 / 24, only suitable low-current 3.3V active buzzer directly; otherwise use driver |

1. Connect the sender to Thonny, select MicroPython (Raspberry Pi Pico), stop the old code, open `firmware/smart_climate_sender.py`, configure and test with F5. Save as `main.py` on sender Pico. Check Wi-Fi icon, MQTT:OK, DHT22:OK in REAL mode.
2. Repeat for `firmware/smart_climate_receiver.py` on the receiver. Save as its own `main.py`. Power both simultaneously. Check Wi-Fi icon, MQTT:OK, DATA:LIVE. The receiver does not have a DHT22 status display. SSD1306 is monochrome, so connected/disconnected icons are normal/crossed rather than green/red.
3. Node-RED Debug sidebar (bug icon) > `Latest validated data` should show live telemetry. The website Overview shows incoming measurements, sample freshness, reported device states and acknowledgement versions. A retained online message is not proof of fresh hardware data.
4. Check InfluxDB Data Explorer for measurement `climate`, fields `temperature`, `humidity`, mode REAL. If no data is stored, inspect Node-RED Debug/logs and verify actual telemetry. The setup check verifies reading access, not actual sensor writes.

## 7. Test the website and controls

Open http://localhost:8080. Live refresh is automatic every 2 seconds by default and is adjustable in Settings. Overview mini graphs accumulate observations from this page session, not invented history. History queries actual stored records. Under Controls, change settings using sliders or numerical inputs, then click Apply; edits are protected from automatic synchronization. Verify matching desired and reported configuration versions, not just HTTP success.

- Sender LED: ON by default after startup test, unless an explicit saved OFF exists. Toggle ON/OFF and Apply; verify physical LED. Existing OFF can be changed without resetting other settings.
- Sender SIM_MANUAL: 29 C / 45% with maximum threshold 25 C, receiver AUTO and buzzer enabled; on a transition from normal, expect HOT, fan animation, alert LED, three beeps. Normal 21.5 C / 45% restores normal outputs. High humidity 80% should trigger the high-humidity pattern. Return to REAL and AUTO after tests.
- Reset to default settings: confirm to restore 20–25 C, 30–60%, REAL, 2500 ms sample, 5000 ms publish, extended payload, sender OLED/LED ON, receiver AUTO/OLED/buzzer ON and onboard LED OFF; sender/receiver OLED data refresh 1000 ms, receiver state heartbeat 15000 ms, and the current browser refresh 2000 ms. It restores configurations without deleting InfluxDB records or alert history. Existing saved settings are not reset by the setup script itself.
- History: select range and source (REAL or SIM_MANUAL), verify charts, CSV export. Alerts displays prior transitions. Android native notifications require the wrapper, permission and the page running.

## 7A. Configure independent update speeds

All interval inputs use milliseconds (1000 ms = 1 second). Slider and exact-number input are linked. The sender/receiver rate changes use the existing authenticated endpoints and retained MQTT topics. They take effect after Apply and device acknowledgement; the web refresh setting is immediate after Save, with no firmware command needed.

| Where | Option | Default | Allowed range |
|---|---|---:|---:|
| Controls > Sender | DHT22 sensor sampling (`sample_ms`) | 2500 ms | 2500–60000 ms |
| Controls > Sender | MQTT publishing (`publish_ms`) | 5000 ms | 500–60000 ms |
| Controls > Sender | Sender OLED data update (`display_ms`) | 1000 ms | 500–60000 ms |
| Controls > Receiver | Receiver OLED data update (`display_ms`) | 1000 ms | 500–60000 ms |
| Controls > Receiver | Receiver MQTT status reporting (`state_ms`) | 15000 ms | 1000–60000 ms |
| Settings > Dashboard update speed | Live dashboard refresh (`web_ms`) | 2000 ms | 500–30000 ms |

Suggested starting configuration: 2500/2500/1000 ms sender sample/publish/OLED; 1000/5000 ms receiver OLED/state; 1000 ms web polling. Or keep all factory defaults for lower traffic. For a burst test set publishing to 500 ms, while sampling remains 2500 ms. The DHT22 must not be sampled faster than the firmware minimum; repeated MQTT publications carry the latest available sample rather than new measurements. Physical OLED transfers, network delay, sensor measurement and reconnect operations can make the effective cadence slower.

The OLED rates limit normal numeric data redraws, not Wi-Fi/MQTT health changes, sensor failures, stale data hiding, or control changes. Receiver numeric values are held between updates even when fan animation redraws the framebuffer. Fan animation, warning LEDs, buzzer and immediate command acknowledgements are not throttled by the selected numeric interval. MQTT state reporting is a periodic heartbeat; an output command or reconnection triggers a report independently. The receiver still subscribes to every sender message; slowing its display does not reduce inbound MQTT traffic. The sender's publication interval controls that traffic.

Web polling is saved per browser/WebView using localStorage when available. It is not a shared global setting, and the API key is not stored there. The live badge reflects the chosen interval. No overlapping snapshot requests are started by the periodic timer. Browser background tabs, network failures and slow requests can delay updates. Live mini graphs include distinct snapshots observed by that browser, not every MQTT packet. Alerts continue polling every 5 s; historical graphs refresh every 30 s while viewing History. These two heavier queries are intentionally not tied to the live slider. Reset to default settings resets both device intervals and this browser's live interval (other browsers keep their own preference).

### Test the rates before building the mobile app

1. Open Controls, set sender sample to 2500, publish to 1000, OLED data update to 5000, Apply sender configuration. Verify requested/reported versions and interval acknowledgement. Thonny [SAMPLE] and [TX] logs should show the different nominal cadences.
2. Set receiver OLED data update to 5000 and MQTT status reporting to 3000, Apply receiver controls. Verify acknowledgement. In SIM_AUTO or by varying actual readings, verify numeric refresh. You can inspect `climate/receiver/state` in MQTTX for periodic reports; the receiver fan/LED/buzzer must still respond to alerts.
3. Open Settings, choose 500 ms and Save refresh speed. Overview should show `LIVE · Auto 0.5s`. Switch to 10000 ms and verify the badge and slower polling, then reload the browser and verify that the setting is restored. Values only change when new telemetry exists.
4. Check that temporary disconnection hides stale readings and a change to the control settings is acknowledged. Use Reset to default settings to restore the values listed above without erasing history. Restore REAL and AUTO after simulation.
5. If acknowledgement remains pending after both devices are online, verify that both physical Picos are running V10 `main.py`, not just the files on your PC. The site checks the new reported interval fields as well as configuration version.

### Optional direct API test

Use the existing `$headers` containing your actual API key. For example, from PowerShell in the Docker folder:

```powershell
$base = 'http://localhost:1880/api'
$key = ((Get-Content .env | Where-Object { $_ -match '^API_KEY=' } | Select-Object -First 1) -replace '^API_KEY=', '').Trim()
$headers = @{'x-api-key' = $key}
Invoke-RestMethod "$base/config" -Method Post -Headers $headers -ContentType 'application/json' -Body '{"sample_ms":2500,"publish_ms":1000,"display_ms":5000}'
Invoke-RestMethod "$base/control" -Method Post -Headers $headers -ContentType 'application/json' -Body '{"display_ms":5000,"state_ms":3000}'
Invoke-RestMethod "$base/snapshot" -Headers $headers | ConvertTo-Json -Depth 10
```

HTTP 202 means the command was accepted, not that it has been applied by the physical device. Compare desired `config` and `controls` with reported `sender.config` and `receiver` fields. `display_ms` refers to the appropriate device depending on which endpoint is called.

## 8. Access from another device and build the Android app LAST

On the same accessible LAN open `http://PC_LAN_IP:8080` (for example `http://192.168.68.102:8080`). Confirm the address printed by setup. Do not use localhost from a phone. If Chrome displays `ERR_LOCAL_NETWORK_PERMISSION_MISSING`, grant local-network/Nearby devices permission where offered, or try Samsung Internet. The Android wrapper targets API 36 and has its own permission state.

You do not need an APK for browser access. If you want one, install Android Studio and SDK Platform 36, Build-Tools, Platform-Tools, accept SDK licenses, and use JDK 17+ (compatible Android Studio JBR or configure JAVA_HOME). Then run the same entry point with:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1 -BuildApk
```

This first verifies and starts the web backend, then calls the included Android build helper to download Gradle 8.13, check its checksum, generate the wrapper and build a debug APK. Initial build requires internet. The APK path is `android_app\app\build\outputs\apk\debug\app-debug.apk` in the selected target project. Copy it to the phone and sideload using the trusted file application. Enter your PC's IPv4 in the native top bar, tap Open, and allow notification permission when requested. The APK opens the same hosted website. No APK rebuild for ordinary web UI changes. Background notifications are not guaranteed when the app is closed or suspended; receiver alerts continue independently. APK build has not been tested here on Windows/Android SDK.

## 9. Repeat startup, stop and troubleshooting

Double-click `setup.bat` again from the extracted root or installed target root. Advanced users can also run `setup.ps1` directly. It does not regenerate an existing `.env`; it restarts the required services and checks them. It may recreate the web container, causing a short web interruption. Optional switches: `-ExistingProject "path"`, `-Fresh`, `-EditEnv`, `-SkipFirewall`, `-NoBrowser`, `-BuildApk`. When migrating explicitly, the existing target directory is the real working location for subsequent commands.

Inside that project's `docker` folder:

```powershell
docker compose -f compose.yaml -f compose.web.yaml ps
docker compose -f compose.yaml -f compose.web.yaml logs --tail 80 hivemq influxdb node-red web
docker compose -f compose.yaml -f compose.web.yaml stop
```

Avoid `docker compose down -v`; it deletes persistent data. Do not share unredacted logs or the rendered `docker compose config` output (it can include credentials). A failure does not trigger a volume reset. If a port is already allocated, identify the existing container or process; use the original project instead of starting another. If InfluxDB health passes but token check fails, restore the valid database token; if the login password is wrong, recover it without deleting data. If a configuration file was replaced and a migration failed, restore the relevant files from the printed `v10_backup_...` directory, restart the affected service or rerun after fixing the issue. Backups may contain Wi-Fi credentials and must remain private. Any old custom Node-RED changes must be merged manually. Existing database records are intentionally not rolled back.

### Validation limits

The V10 installer is written for Windows PowerShell 5.1+ and Docker Compose v2. The authoring environment does not provide Windows PowerShell, Docker Desktop, or connected Picos; the actual double-click Windows installation, UAC/firewall elevation, image pulls and Android APK still require local verification. Both firmware files, the flow and UI have changed; the proxy and Android source are retained. Source-level regression checks are listed in TEST_RESULTS.md. See V8_REFERENCE_GUIDE.md and V4_BACKEND_GUIDE.md for historical implementation details only; use this V10 guide for installation, not their legacy installer or Flutter commands.
