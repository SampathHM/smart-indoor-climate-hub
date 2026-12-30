# V10 validation record

V10 is derived from the supplied V9 archive. Both firmware files, Node-RED flow/generator, website HTML/JS and deployment documentation are updated. The existing base and web Compose files, Nginx template/entrypoint, Android WebView project and premium CSS are preserved.

Executed in this environment:

- Python firmware syntax and embedded MQTT mock broker tests: passed.
- Sender GPIO/LED control, migration, persistence and display interval validation: passed (mocked GPIO).
- Receiver interval validation, immediate application, old message compatibility: passed (mocked GPIO).
- OLED health and freshness regression; cached receiver numeric data during animation, refresh and immediate invalidation: passed (mocked display).
- Node-RED 35-node mock regression, intervals/range/type validation, retained commands, migration and reset: passed.
- JavaScript syntax and Chromium in-memory mock API test: passed. Tested sender and receiver controls, actual fast/slow snapshot timer, mocked local storage save/restore, reset, auto/manual login, sliders, acknowledgements, gauges, trends, history, mobile layout and offline recovery.
- Nginx local proxy test: passed, including auto-auth and reset routing.
- Separate Chromium HTTP localhost integration test was blocked by the authoring environment (ERR_BLOCKED_BY_ADMINISTRATOR). The in-memory Chromium test above is not a real LAN or real browser storage-origin test.

Not executed: Windows PowerShell runtime, Docker Desktop Compose deployment, actual InfluxDB queries/writes, physical Pico firmware execution and timing, Android APK build. All update intervals are nominal; actual timing depends on hardware and network. The optional Android source is unchanged and APK work is deferred.

## Double-click launcher revision

- Added `setup.bat` with Windows CRLF line endings; uses its own directory to locate `setup.ps1`.
- Added `-DoubleClick` mode to the existing installer: detects administrator role, requests UAC through RunAs if required, waits for completion, propagates exit status, and keeps the result visible. Elevated setup reuses its privileges for the firewall helper.
- Verified archive integrity and byte-for-byte preservation of firmware, web UI, Node-RED, Docker configuration and Android source against the original V10 archive.
- Launcher and PowerShell control flow reviewed statically. Windows CMD, PowerShell, UAC and Docker Desktop runtime are not available in this authoring environment; the new launch path has not been executed on Windows. The earlier V10 regression results above refer to the unchanged application components.
