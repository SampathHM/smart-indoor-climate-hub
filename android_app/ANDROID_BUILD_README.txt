CLIMATE HUB V10.3 — Server IP settings (Android-only update)

INSTALL:
1. Back up android_app. Extract the supplied android_app folder into the existing
   climate_hub_v10 directory. Keep the existing backend, firmware and website.
2. Double-click android_app/build-apk.bat using your installed JDK 17 and Android
   SDK 36. Previous checksum and Java path fixes are preserved.
3. Install app/build/outputs/apk/debug/app-debug.apk. Same application ID and
   debug signing key allow an in-place update with preferences retained.
   Version code 13, version name 10.3.

CHANGE SERVER:
- From the bottom Settings tab, tap Change server IP under Android server address.
- Alternatively, scroll up to the native Settings button at the top. That button
  also works when the old server or its website is offline.
- Enter the new private IPv4 address only (e.g. 192.168.1.100), then Save & connect.
  Port 8080 is automatic. The app remembers the address. No new APK is needed for
  subsequent address changes. Invalid or public IPv4 addresses are rejected.
- The WebView reloads from the new host; old-origin requests and old navigation
  history are blocked. The native monitoring service changes target, cancels the
  previous polling cycle and baselines alert history on the new host. The current
  enabled/stopped preference is preserved. Unapplied website edits are discarded.
  Website local-storage preferences are origin-specific (new IP can use defaults).
- The new server must already serve the compatible Climate Hub V10 website/API on
  port 8080. WEB_AUTO_AUTH=true is needed for password-free native monitoring.
  The phone must reach the new IP over a trusted private network. If the MQTT broker
  address also changes, reconfigure the Pico firmware MQTT_BROKER independently.
- Verify: switch between two working servers; reopen app to confirm IP persistence;
  use an unreachable private IP and recover via native Settings; stop monitoring,
  switch IP and confirm it stays stopped; start monitoring and check notification.

VALIDATION: Java 17 syntax parsed; manifest/resources XML parsed; injected Settings
card tested in Chromium with the original V10 HTML/CSS and strict CSP using a
mocked native bridge. Native Android runtime, switching between real servers and
APK compilation still need local testing. No changes to server-side files.

PREVIOUS V10.2 BEHAVIOUR (installation instructions superseded by above):
NEW IN V10.2:
- Scroll down the dashboard to collapse the native IP/status/monitoring controls
  and slide the website's sticky brand header out of view. Scroll up to restore
  them. Bottom navigation remains visible. This does not stop monitoring, reload
  the page, or change any saved settings. The notification Stop action remains
  available while the panel is hidden. Reconnection errors reveal the top panel.
- Monitoring ON: red gradient layered button with a depressed pressed state and
  touch ripple. Monitoring OFF: green Start button with the same interaction.
- JavaScript uses CSSOM property changes to respect the existing Nginx CSP;
  the server-side website files and Docker configuration are unchanged.
- Test on a phone: scroll down/up on Overview and Controls, drag a horizontal
  slider without collapsing the top panel, verify the bottom navigation stays
  visible, and press Stop/Start. Test again with the screen locked.

BEHAVIOUR:
- On initial open, native monitoring is enabled by default. It runs in an Android
  foreground service, independently of the WebView, with a persistent status
  notification. The service reads /api/snapshot and /api/alerts through Nginx,
  using the same server-side authentication as the website; no secret is embedded.
- It polls on a 5-second fixed delay after each request cycle; network timeouts,
  system scheduling and Doze can make the actual interval longer. Notification
  shows the current reading/status, or unavailable/stale when applicable. It sends
  native warnings for newly observed active alert events (newest active event if
  multiple occur between polls). It baselines existing history on first connection,
  but can notify an already-active fresh warning. No duplicate warning from the
  WebView while service is active. The web test notification still works.
- Press Terminate continuous monitoring in the app or notification to stop the
  service, release the wake lock and persist the stopped preference. The open
  dashboard still updates using the existing V10 website timer. Press Start
  continuous monitoring to enable again. Native background alerts are controlled
  by this button, not by the website's foreground notification checkbox.
- WebView refresh speed remains the chosen 0.5–30s website setting. On resume,
  the app requests a fresh snapshot and alert list; a failed page load retries
  automatically (2s to 30s backoff) while visible. The page is not reloaded on
  every poll, so unsaved edits are not discarded. Open is for server IP changes.
- Samsung: Settings > Apps > Climate Hub > Battery > Unrestricted (if available).
  Settings > Battery > Background usage limits > Never auto sleeping apps: add
  Climate Hub if available. Allow notifications. Paths vary by One UI version.
  Continuous monitoring consumes more battery. Stop when no longer needed.
- Android can stop a foreground service, restrict Wi-Fi/network during Doze, or
  kill the process. Force stop, Android's active-app Stop, reboot, network loss,
  PC sleep or Docker downtime can interrupt monitoring. No automatic reboot start.
  Reopen the app to resume if the preference is enabled. Explicit in-app/notification
  stop remains off until Start is pressed. Not a safety-critical alarm system.

TEST ON YOUR PHONE:
1. Open app, confirm reading changes without manual refresh and notification is shown.
2. Press Home and lock screen. From desktop, change sensor to SIM_MANUAL with 29 C
   and humidity 45%, above max temp 25 C. First establish NORMAL to create a new
   warning transition. Wait for sender publication and native polling. Check alert.
3. Unlock; reopen app. Confirm fresh values and no manual reload. Restore REAL.
4. Press Terminate continuous monitoring. Confirm ongoing notification disappears.
   Home/lock again and trigger another warning from the desktop: native service
   should not send it. Reopen, confirm stopped preference; Start to resume.
5. Turn phone Wi-Fi off, then back on. Check retry/recovery while PC remains online.

VALIDATION: Java source parsed using javac compiler API at Java 17 language level;
manifest/resource XML parsed; existing build script and MonitoringService unchanged.
Header CSSOM hide/show tested in Chromium with the V10 HTML/CSS and a strict CSP
meta policy; direct local HTTP navigation was blocked by the test environment.
Native gesture and button rendering remain untested on Android. ZIP integrity checked.
No Android SDK compilation, Windows execution, or physical-device runtime test in
this environment. This is debug APK source for local use, not a Play Store release.
