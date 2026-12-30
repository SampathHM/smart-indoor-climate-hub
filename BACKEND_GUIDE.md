# Climate Hub V4 — Complete backend-first setup guide

**Installation order:** Docker → HiveMQ/Node-RED/InfluxDB → sender Pico → receiver Pico → automatic alerts and controls → database/history → reconnection → **Flutter Android and Windows (last).**

This guide applies to the existing `climate_hub_v4_complete.zip`. No source code changes are required for this revised setup order. Commands assume Windows PowerShell, an isolated trusted LAN, and the example extraction path `C:\Projects\climate_hub`. Change the path if you extracted elsewhere. Your previously shown PC LAN address is `192.168.68.102`; verify it with `ipconfig` before using it. Do not copy passwords or tokens into screenshots. Rotate previously exposed secrets before deployment. The broker and Node-RED editor are not authenticated in this prototype, and MQTT/HTTP are unencrypted. Never port-forward these services or use them on an untrusted shared network.

## 1. Prepare files and install only backend tools

Extract the complete V4 ZIP. Keep the directory structure:

```text
climate_hub/
  docker/
    compose.yaml
    .env.example
    node-red/flows.json
    node-red/settings.js
  firmware/
    smart_climate_sender.py
    smart_climate_receiver.py
  flutter_app/
    bootstrap.ps1
    lib/main.dart
    pubspec.yaml
    android_patch/MainActivity.kt
  tests/
  README.md
  SETUP_GUIDE.md
```

Install Docker Desktop (Linux containers / WSL 2) and Thonny if needed. MQTTX is optional for testing. Do not install Flutter, Android Studio or Visual Studio yet.

- Docker: https://www.docker.com/products/docker-desktop/
- Thonny: https://thonny.org/
- MQTTX: https://mqttx.app/

Start Docker Desktop. In PowerShell, run:

```powershell
docker --version
docker compose version
docker info
```

If WSL is missing, use Administrator PowerShell `wsl --install` and `wsl --update`, restart if requested, then open Docker Desktop again.

## 2. Configure and start the three local servers

Open PowerShell inside `docker`:

```powershell
cd C:\Projects\climate_hub\docker
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

For a new deployment, choose a new password of at least eight characters. Run the following separately twice to generate an InfluxDB token and an application API key:

```powershell
[guid]::NewGuid().ToString('N')
```

Save the actual values in `.env`, without placeholder text:

```ini
INFLUX_PASSWORD=YOUR_CHOSEN_PASSWORD
INFLUX_TOKEN=YOUR_GENERATED_TOKEN
API_KEY=YOUR_SEPARATELY_GENERATED_KEY
```

The password signs into InfluxDB, the token authorizes Node-RED to write and query records, and the API key authorizes REST requests. No Pico needs any of these three secrets. For an existing database, retain its actual token/password; editing `.env` does not change initialized InfluxDB credentials. Changing only API_KEY requires recreating Node-RED to load the new environment value.

```powershell
docker compose config --quiet
docker compose up -d
docker compose ps
```

Check that these three services are Up:

| Service | Host port | Function |
|---|---|---|
| hivemq | 1883 | MQTT message broker |
| node-red | 1880 | Rules, REST endpoints, configuration and storage integration |
| influxdb | 127.0.0.1:8086 | Local historical database |

Docker assigns the services an internal network. Node-RED uses `hivemq:1883` and `http://influxdb:8086`, not localhost. The Picos use the PC's LAN IP. The supplied `flows.json` is bind-mounted into Node-RED, so no additional import or palette plugin is needed.

If a service fails, run `docker compose logs --tail 80 hivemq node-red influxdb`. If ports are already in use, identify the conflicting service and stop it if appropriate; do not delete data volumes.

## 3. Verify Node-RED and InfluxDB on the PC

Open http://localhost:1880. The Climate Hub flow should already be visible. MQTT nodes should show connected. Open Debug sidebar; no telemetry is expected until the sender runs.

Open http://localhost:8086 and sign in as `climateadmin` with `INFLUX_PASSWORD`. On a fresh database Compose initializes organization `University of Oulu` and bucket `IoT-Ex4`. Check that the bucket exists.

If login fails, check:

```powershell
Invoke-RestMethod http://localhost:8086/health
docker compose logs --tail 50 influxdb
```

An existing volume may contain a different password from `.env`. Recreating containers does not reset that password. To preserve data, back up the volume and use official InfluxDB password recovery (stop InfluxDB first), or sign in with the original credentials. See https://docs.influxdata.com/influxdb/v2/admin/users/recover-credentials/. Existing API tokens remain unchanged by a password reset; Node-RED needs a valid token. On an empty disposable installation only, `docker compose down -v` followed by `docker compose up -d` reinitializes all Compose volumes. **This permanently removes the project's InfluxDB and HiveMQ volume data.** Do not use it to troubleshoot an existing database with records you need.

### Test the REST API locally

From the same `docker` folder, keep this PowerShell window open for the rest of the backend tests:

```powershell
$base = 'http://localhost:1880/api'
$key = ((Get-Content .env | Where-Object { $_ -match '^API_KEY=' } | Select-Object -First 1) -replace '^API_KEY=', '').Trim()
$headers = @{'x-api-key' = $key}
Invoke-RestMethod "$base/snapshot" -Headers $headers | ConvertTo-Json -Depth 10
```

This assumes a simple unquoted alphanumeric key in `.env` as recommended above. If you get 401, verify the key and recreate Node-RED with `docker compose up -d --force-recreate node-red`. On first startup, `latest`, sender and receiver may be null; availability may be unknown. Default configuration: 20–25 C, 30–60% RH, sample_ms 2500, publish_ms 5000, REAL, extended. Persisted settings may differ.

## 4. Set up LAN connectivity (Picos first, phone later)

Connect PC and both Pico WH boards to the same accessible private network. The Pico requires 2.4 GHz Wi-Fi. PC may use wired Ethernet on the same LAN. Run `ipconfig` and use the actual LAN adapter IPv4 (previously `192.168.68.102`). Do not use Docker/VPN addresses. Prefer stable DHCP reservation.

In Administrator PowerShell:

```powershell
Get-NetConnectionProfile
```

For a trusted private network only, set its active profile to Private in Windows Settings or with `Set-NetConnectionProfile -InterfaceAlias 'Wi-Fi' -NetworkCategory Private` (replace Wi-Fi with the actual alias). If missing, add these scoped inbound firewall rules:

```powershell
New-NetFirewallRule -DisplayName 'Climate Hub MQTT LAN' -Direction Inbound -Protocol TCP -LocalPort 1883 -Action Allow -Profile Private -RemoteAddress LocalSubnet
New-NetFirewallRule -DisplayName 'Climate Hub NodeRED LAN' -Direction Inbound -Protocol TCP -LocalPort 1880 -Action Allow -Profile Private -RemoteAddress LocalSubnet
```

Do not duplicate existing equivalent rules or disable the firewall. `docker compose ps` should show 1883 and 1880 published to host interfaces, and 8086 restricted to 127.0.0.1. Check local listeners with `Test-NetConnection 192.168.68.102 -Port 1883` and `Test-NetConnection 192.168.68.102 -Port 1880` (replace IP as needed). These PC-local tests do not prove reachability from other devices; the Pico connection will be the LAN test. If LAN client isolation blocks devices, use a trusted main router network or PC hotspot (verify its new IPv4).

**Phone browser testing is deferred to the final app stage.** Chrome's `ERR_LOCAL_NETWORK_PERMISSION_MISSING` is a phone/browser permission error, not evidence that Docker needs reinstalling.

## 5. Install the sender Pico firmware

Keep existing wiring (power off before changing wires):

| Sender component | Pico GPIO / physical pin |
|---|---|
| DHT22 DATA | GP16 / 21 |
| DHT22 VCC | 3V3 OUT / 36 |
| DHT22 GND | GND / 38 |
| OLED SDA | GP0 / 1 |
| OLED SCL | GP1 / 2 |
| OLED VCC | 3V3 OUT / 36 |
| OLED GND | GND / 3 |

Use a recent Pico W/WH MicroPython build, not desktop Python or plain Pico firmware. Connect sender by USB, select MicroPython (Raspberry Pi Pico) in Thonny, stop old code and back up `main.py`. Open `firmware/smart_climate_sender.py`. Edit four variables near the top after startup LED blinking:

```python
WIFI_SSID = 'YOUR_2_4_GHZ_WIFI'
WIFI_PASSWORD = 'YOUR_WIFI_PASSWORD'
MQTT_BROKER = '192.168.68.102'  # verify actual PC IPv4
MQTT_PORT = 1883
```

Press F5. Expected: three LED startup blinks, OLED detected (usually address 60 / 0x3c), Wi-Fi connection and `[MQTT] connected sender`, then `[SAMPLE]` and `[TX]` logs. The sender OLED should show a Wi-Fi signal icon, MQTT:OK, DHT22:OK in REAL mode, temperature, humidity and comfort. SSD1306 is monochrome; a crossed Wi-Fi icon indicates disconnection, not a red pixel colour. DHT22:OK confirms a valid physical measurement, not calibration accuracy. SIM, SIM ERR, FAIL, WAIT and STALE are distinct statuses. No page rotation.

Use File → Save as → Raspberry Pi Pico → `main.py`. Power-cycle to check automatic startup. Keep sender powered via USB or suitable USB supply. No separate OLED or MQTT Python modules are needed; both are embedded. The sender may automatically create `sender_config.json` for applied settings. Do not remove it unless deliberately resetting configuration; the retained backend config can override local values.

In Node-RED Debug sidebar, check the `Latest validated data` debug node is enabled and receiving messages roughly every 5 seconds. Verify `device=pico01`, `mode=REAL`, `reading_ok=true`, `sensor_ok=true`, and numeric temperature/humidity. If it is in simulation, use the REST command in section 7 to restore REAL. Inspect the snapshot: `latest` and `sender` should now be populated. Resolve errors before proceeding.

## 6. Install the receiver Pico firmware

| Receiver component | Pico GPIO / physical pin |
|---|---|
| OLED SDA | GP2 / 4 |
| OLED SCL | GP3 / 5 |
| OLED VCC | 3V3 OUT / 36 |
| OLED GND | GND / 3 or another GND |
| External LED signal | GP15 / 20 |
| Buzzer signal | GP18 / 24 |

Keep the original current-limiting LED resistor and common ground. Use a suitable low-current 3.3V active buzzer; higher-current hardware needs a driver. There is no physical fan, heater or relay in this project; fan is an OLED animation.

Connect receiver to Thonny, stop old script, back up `main.py`. Open `firmware/smart_climate_receiver.py`; set the same Wi-Fi and broker address. Press F5, check three startup blinks and `[MQTT] connected receiver`, then save as `main.py` on receiver. Keep both Picos powered at the same time.

Receiver OLED shows temperature/humidity, fan animation, local Wi-Fi icon, MQTT:OK and DATA:LIVE (or DATA:SIM/--). It intentionally does not display DHT22 status. Receiver internally checks the age/validity of incoming data, so a failed/offline sender will cause dashes. Snapshot should show both availability values online and reported states. If both MQTT clients are connected but OLEDs are off, re-enable via section 7.

## 7. Test all controls using PowerShell — no Flutter required

Return to the PowerShell window in section 3; if closed, recreate `$base`, `$headers` there. Define these convenience functions:

```powershell
function Set-Climate($body) {
  Invoke-RestMethod "$base/config" -Method Post -Headers $headers -ContentType 'application/json' -Body ($body | ConvertTo-Json -Compress)
}
function Set-Receiver($body) {
  Invoke-RestMethod "$base/control" -Method Post -Headers $headers -ContentType 'application/json' -Body ($body | ConvertTo-Json -Compress)
}
function Get-Climate {
  Invoke-RestMethod "$base/snapshot" -Headers $headers | ConvertTo-Json -Depth 10
}
```

Each POST queues a desired configuration/control (HTTP 202); it does not prove a device applied it. Wait for acknowledgements and new telemetry (often several seconds; allow moving-average settling, e.g. 15 seconds at default intervals). Use `Get-Climate` to check `config.version` vs `sender.config.version`, `controls.version` vs `receiver.version`, `latest`, and device availability. Retained state alone does not establish current presence; check fresh telemetry and availability.

### 7.1 Restore known defaults and normal simulation

```powershell
Set-Receiver @{mode='AUTO'; oled=$true; buzzer_enabled=$true; onboard_led=$false}
Set-Climate @{temp_min=20;temp_max=25;hum_min=30;hum_max=60;sample_ms=2500;publish_ms=5000;payload='extended';oled=$true;mode='SIM_MANUAL';sim_temp=21.5;sim_hum=45}
Get-Climate
```

Expected NORMAL, sender DHT22:SIM, receiver DATA:SIM, fan and alert LED off. SIM is not a physical sensor test.

### 7.2 High temperature then high humidity

```powershell
Set-Climate @{sim_temp=29;sim_hum=45}
```

Expect HOT, fan animation on, external alert LED on, three beeps on the transition. Verify snapshot status. Return to normal and wait for recovery:

```powershell
Set-Climate @{sim_temp=21.5;sim_hum=45}
```

Next:

```powershell
Set-Climate @{sim_temp=21.5;sim_hum=80}
```

Expect HUMID, fan animation on, alert LED on, one beep. Return to normal and wait for recovery. Low-temperature (16 C / 45%) and low-humidity (21.5 C / 15%) warnings are logged but do not activate ventilation alone. Beeps are transition-based, not repeated each message; one-shot beep events are unacknowledged QoS 0. If both high conditions start together, high temperature has beep priority. There is no threshold hysteresis in V4.

### 7.3 Threshold and manual controls

With simulated 27 C / 45%, compare max temperature 25 vs 28:

```powershell
Set-Climate @{sim_temp=27;sim_hum=45;temp_max=25}
# Wait for applied config and HOT status before next command.
Set-Climate @{temp_max=28}
Get-Climate
```

After acknowledgement and fresh readings, status becomes NORMAL. Test manual output state:

```powershell
Set-Receiver @{mode='MANUAL';fan=$true;alert_led=$true;onboard_led=$true}
Get-Climate
```

Expect fan animation and both LEDs on. Turn them off and test one-time beep:

```powershell
Set-Receiver @{fan=$false;alert_led=$false;onboard_led=$false}
Invoke-RestMethod "$base/beep" -Method Post -Headers $headers
```

Test receiver OLED off/on if desired using `Set-Receiver @{oled=$false}` then `Set-Receiver @{oled=$true}`. Sender OLED uses `Set-Climate @{oled=$false}` then `Set-Climate @{oled=$true}`. Wait for confirmation between changes. Restore AUTO and original threshold.

### 7.4 Sensor failure and recovery

```powershell
Set-Receiver @{mode='AUTO';oled=$true;buzzer_enabled=$true;onboard_led=$false}
Set-Climate @{temp_max=25;sim_temp=21.5;sim_hum=45;mode='SIM_ERROR'}
```

Expect sender DHT22:SIM ERR, receiver DATA:--, SENSOR ERROR event; invalid readings must not be stored as 0. Automatic output state retains its prior state during failure; this is not a physical-actuator safety controller. Restore:

```powershell
Set-Climate @{mode='REAL';temp_max=25;oled=$true}
Get-Climate
```

Check fresh actual DHT22 readings. Optionally test physical sensor failure by powering the sender off, unplugging DHT22 DATA, restarting in REAL mode, verifying FAIL, and powering off before restoring the wire. This tests communication failure rather than calibration.

## 8. Verify InfluxDB and alert history

Open http://localhost:8086 → Data Explorer. Select bucket `IoT-Ex4`, measurement `climate`, time range Past 1h, field `temperature` or `humidity`, tag `mode=REAL`. View results. Repeat with `SIM_MANUAL` to see earlier tests. Other stored fields include `avg_temperature`, `avg_humidity`, `comfort`, `reading_ok`, `alert`, `sequence`, `sample`. Records use server reception timestamps; invalid readings omit numeric climate values. Original `Temp` records do not migrate automatically.

Verify the actual endpoints Flutter will use:

```powershell
Invoke-RestMethod "$base/history?range=1h&mode=REAL" -Headers $headers | ConvertTo-Json -Depth 10
Invoke-RestMethod "$base/history?range=1h&mode=SIM_MANUAL" -Headers $headers | ConvertTo-Json -Depth 10
Invoke-RestMethod "$base/alerts" -Headers $headers | ConvertTo-Json -Depth 10
```

History should contain timestamped points with available temperature, humidity and comfort values; new data may take a short time to appear. Alerts should contain transitions from the earlier tests. If 502/history fails, inspect InfluxDB and Node-RED logs, token, bucket and org. An empty array before matching records exist is normal. History is aggregated (1h/30s, 24h/5min, 7d/30min, 30d/2h). Report extrema are extrema of aggregated windows, not raw samples. Alert history stores the latest 200 transition events in durable flow context.

## 9. MQTT and reconnection verification

Optionally install MQTTX and connect to `mqtt://localhost:1883` with unique client ID and empty credentials on isolated LAN. Subscribe to `climate_system1122`, `climate/#`, `sujeewa/pico/#`, `picow/control`. Inspect messages without publishing arbitrary retained controls.

| Topic | Responsibility |
|---|---|
| climate_system1122 | Sender telemetry |
| sujeewa/pico/oled | Node-RED formatted receiver readings |
| sujeewa/pico/alert | One-shot buzzer/warning commands |
| picow/control | Legacy unmanaged LED commands |
| climate/sender/config | Retained desired configuration |
| climate/sender/state | Applied settings acknowledgement |
| climate/receiver/control | Retained output state |
| climate/receiver/state | Applied outputs |
| climate/sender/availability | Sender online/offline |
| climate/receiver/availability | Receiver online/offline |
| climate/alerts | Alert events for applications |

Stop HiveMQ briefly: `docker compose stop hivemq`. Wi-Fi may stay connected; MQTT should become NO when failure is detected. Sender can still sense; receiver should lose current data. Restart with `docker compose up -d hivemq`; check both reconnect. Power off only sender and verify receiver DATA:-- after timeout (default no-message timeout 13s; availability can lag). Restore power. Both firmware scripts retain one-page OLED layout. On restart, confirm new telemetry and current settings. If using a burst rate, repeated messages cannot refresh the physical sample age.

### Optional project evaluation before app installation

At fixed sample_ms=2500, compare publish_ms=5000 vs 500 for 15 minutes each. Nominal messages are 180 vs 1800, not measurements; the 500ms rate republishes the latest physical sample. Observe sender `[TX]` counts and payload sizes in compact/extended modes. For delivery measurement compare boot/sequence IDs with captured messages, and use a separate timestamped experiment for latency. Restore baseline `Set-Climate @{mode='REAL';sample_ms=2500;publish_ms=5000;payload='extended'}`.

## 10. Backend acceptance gate — finish this before Flutter

- [ ] All three Docker containers run, Node-RED MQTT nodes connected.
- [ ] InfluxDB login and REST snapshot work.
- [ ] Both Picos connect through LAN, sender DHT22:OK and receiver DATA:LIVE.
- [ ] Normal/hot/humid simulation and warning beeps behave as expected.
- [ ] Threshold and manual controls receive device acknowledgement.
- [ ] REAL data restored; history and alerts endpoints return actual records.
- [ ] Broker/device reconnection and receiver stale-data suppression verified.

The entire IoT system now runs independently of a mobile or desktop app. No app is required for automatic rules, physical warning LED/buzzer, sensor collection or database storage.

## 11. FINAL TASK — Build and connect Flutter

Only begin this section after passing the backend gate. The source project is supplied; APK/EXE binaries are not included.

### 11.1 Install development tools

Install Flutter SDK (with Git for Windows if needed), add `flutter\bin` to PATH, install Visual Studio Community with Desktop development with C++ workload and Windows SDK, and Android Studio with SDK platform/build/command-line tools. VS Code is optional, not a substitute for Visual Studio's C++ compiler.

Official instructions: https://docs.flutter.dev/install/manual ; https://docs.flutter.dev/platform-integration/windows/setup ; https://docs.flutter.dev/platform-integration/android/setup

Open a new PowerShell:

```powershell
flutter doctor -v
flutter doctor --android-licenses
flutter config --enable-windows-desktop
```

Resolve Windows/Android toolchain errors. From project directory:

```powershell
cd C:\Projects\climate_hub\flutter_app
powershell -ExecutionPolicy Bypass -File .\bootstrap.ps1
cd generated
flutter analyze
```

Bootstrap generates native Android and Windows runners, copies the supplied Dart and Kotlin source, adds Internet/cleartext/notification/vibration manifest settings, and fetches dependencies. Do not overwrite an existing `generated` project; back it up and update the source manually if already generated. Internet is required for initial dependencies, not normal runtime.

### 11.2 Run and connect Windows app

```powershell
flutter run -d windows
```

First run is offline demo mode. In Settings enter server `127.0.0.1` (if Docker is on the same PC) and actual `.env` API_KEY, then Connect live. MQTT and API should connect. Open Controls → Load server settings, confirm values, modify thresholds and check applied version. Refresh History and Alerts. App uses MQTT TCP 1883 and HTTP 1880; it does not connect directly to InfluxDB.

### 11.3 Check Android LAN access and build

Connect phone to same LAN. In Chrome try `http://192.168.68.102:1880` (replace IP if changed). Your earlier ERR_LOCAL_NETWORK_PERMISSION_MISSING means Chrome lacks local-network access. In Samsung Settings → Apps → Chrome → Permissions, allow Nearby devices/local network permission if offered; reopen Chrome. Check Chrome site permissions or try Samsung Internet. If error changes to timeout, check firewall, phone/PC subnet and router client isolation. This browser test verifies HTTP only and is optional if actual app connectivity works.

Enable Developer options (Settings → About phone → Software information → tap Build number seven times), USB debugging, connect a USB data cable and authorize PC. In `flutter_app\generated`:

```powershell
flutter devices
flutter run -d YOUR_ANDROID_DEVICE_ID
```

Replace placeholder with real ID. On app Settings use the PC LAN IPv4, not localhost, and actual API_KEY; Connect live. Grant notification permission. Android 17 / target SDK 37+ requires ACCESS_LOCAL_NETWORK declared and requested at runtime; V4 bootstrap does NOT add this permission or runtime request. If your generated project targets 37+ and LAN access fails, update the Android manifest/native bridge to declare and request this permission before connecting; see https://developer.android.com/privacy-and-security/local-network-permission. This is a compatibility condition, not a verified failure on your specific phone. Android 16 opt-in local network restrictions can also affect access. The browser permission is separate from the Flutter app's permission.

### 11.4 Test actual app features

Overview should receive live MQTT readings, climate status, device state and comfort. Controls uses REST to send changes; compare desired and applied versions, not just HTTP acceptance. History retrieves InfluxDB window averages; Copy CSV copies aggregated data to clipboard. Alerts receives transition events and fetches recent history. Test normal → hot → normal → humid, then restore REAL. Android notifications require the app running and receiving MQTT; this version has no background monitoring service or cloud push. Windows provides in-app alerts and optional sound, not native Windows notification banners. Hardware warning outputs continue even if Flutter closes.

### 11.5 Build final binaries

From `flutter_app\generated`:

```powershell
flutter build windows --release
flutter build apk --release
```

Windows release typically `build\windows\x64\runner\Release\`; keep the complete folder, not only EXE. Android APK usually `build\app\outputs\flutter-apk\app-release.apk`. Copy APK to phone or install with ADB; allow installation from the trusted source. This is for local demonstration, not Play Store distribution.

## 12. Normal startup after installation

Start Docker Desktop, open the original Docker folder and `docker compose up -d`; power both Picos; confirm OLED Wi-Fi and MQTT; open the app and Connect live. To stop backend use `docker compose stop`; never use `down -v` as routine shutdown. Preserve original directory, .env, database volumes and Node-RED durable context. No new firmware/helper files or backend changes are required by this guide.

**Validation boundary:** The supplied V4 source package was previously checked with desktop Python/JavaScript and mocked tests. Real Docker/InfluxDB, Flutter compilation, actual Pico hardware and phone connectivity require testing on your machine. This guide was checked against the actual V4 ZIP and its REST functions; no runtime tests were performed for this revision. The Android target SDK permission caveat above is not implemented in the existing source.
