# Smart Indoor Climate Hub

An Internet of Things pipeline for indoor climate monitoring and control, built for the University of Oulu Internet of Things course project.

Two Raspberry Pi Pico W boards form the edge layer. The sender reads temperature and relative humidity from a DHT22 sensor and publishes the measurements over Wi-Fi using MQTT. The receiver subscribes to control messages and gives local feedback through an OLED display, alert LED, buzzer and animated fan indicator. A Docker based backend receives and processes the messages, stores time-series data, and serves a web dashboard and Android app for live monitoring, history and remote control.

## Demo video

[![Smart Indoor Climate System demo video](assets/youtube-thumbnail.jpg)](https://youtu.be/YB-ZWOM5jiU)

Watch the demo: https://youtu.be/YB-ZWOM5jiU

The video presents the complete Smart Indoor Climate System by Group 10. It shows the two separate Pico W circuit boards, the sender with the DHT22 sensor and the receiver with alarm and LED outputs, and explains how measurements travel through the HiveMQ MQTT broker and Node-RED into InfluxDB, the web dashboard and the Android app for live monitoring and remote control.

## Team

| Name | Student number |
| --- | --- |
| Sampath Herath Mudiyanselage | 2606534 |
| Tadib Chowdhury | 2611589 |
| Henry Laurila | 2381015 |
| Kalyani Mukherjee | 2606533 |
| Hua Chen | 2606169 |

## Architecture

```text
DHT22 sensor
    |
Sender Pico W -- MQTT --> HiveMQ broker --> Node-RED --> InfluxDB
                              |                |
                              |                +--> Web dashboard
                              |                +--> Android app
                              |
Receiver Pico W <-- MQTT control commands -----+
(OLED, alert LED, buzzer, fan indicator)
```

- **Sensor layer:** sender Pico W with DHT22 and OLED, receiver Pico W with OLED and alert outputs.
- **Networking layer:** Wi-Fi and MQTT publish/subscribe through HiveMQ Community Edition on port 1883.
- **Backend and data layer:** Node-RED processing flows and InfluxDB time-series storage, deployed with Docker.
- **Presentation layer:** HTML/CSS/JavaScript web dashboard served by Nginx, plus an Android WebView app with configurable server address and continuous monitoring.

## Repository structure

| Path | Contents |
| --- | --- |
| `firmware/` | MicroPython firmware for the sender and receiver Pico W boards |
| `docker/` | Docker Compose files, Nginx configuration and Node-RED flows |
| `web_app/` | Web dashboard HTML, CSS and JavaScript |
| `android_app/` | Android WebView application source and build scripts |
| `tests/` | Firmware, flow, web and authentication tests, plus the flow generator |
| `setup.bat`, `setup.ps1` | Windows double-click setup for the Docker backend |
| `SETUP_GUIDE.md` | Full installation and startup instructions |
| `BACKEND_GUIDE.md` | Backend operation guide |
| `REFERENCE_GUIDE.md` | Project reference material |
| `TEST_RESULTS.md` | Validation record |
| `Climate_Hub_Technical_Documentation.pdf` | Technical documentation |

## Quick start

1. Install Docker Desktop with Linux containers.
2. Clone this repository and open the project folder.
3. Double-click `setup.bat` and approve Windows administrator access. The installer generates `docker/.env`, starts HiveMQ, InfluxDB, Node-RED and the web service, checks them, configures Private-profile firewall rules and opens the dashboard.
4. Open <http://localhost:8080>.
5. In both firmware files, set `WIFI_SSID`, `WIFI_PASSWORD` and `MQTT_BROKER` to your private 2.4 GHz Wi-Fi network and the Docker PC LAN IPv4 address. Upload each file as `main.py` to its Pico board using Thonny.

See [SETUP_GUIDE.md](SETUP_GUIDE.md) for the full instructions, including existing-project migration, ports and troubleshooting.

Stop any old containers using ports 1880, 1883, 8080 or 8086 before a fresh deployment, but do not delete their volumes.

## Evaluation summary

Two scenarios were measured through the direct broker path and the Node-RED path:

- **Payload size at maximum publish rate:** increasing the average payload from 79.8 bytes to 242.8 bytes added no measurable latency penalty. Mean Node-RED latency was 5.647 ms for the compact payload and 5.393 ms for the extended payload, with publish throughput above 700 messages per second and 0% message loss.
- **Publish rate sweep with the extended payload:** mean Node-RED latency fell from 11.467 ms at 1 msg/s to 4.181 ms at 100 msg/s, again with 0% message loss.

## Security notes

- This is a trusted private LAN prototype. Do not expose it directly to the public internet.
- Never commit real Wi-Fi passwords or the generated `docker/.env` file. The firmware files in this repository contain placeholders, and `docker/.env.example` shows the required variables without real values.
- MQTT on port 1883 is not encrypted by itself. Use a private network, or add authenticated TLS before any wider deployment.
