# Sentinel AI

Monitor public HTTPS endpoints from your computer and investigate outages with a history of checks, response times and practical next steps. A separate testing lab lets you experiment with checkout failures without sending traffic to your service.

[![Check Sentinel](https://github.com/alisaifee44-svg/Sentinel/actions/workflows/check.yml/badge.svg?branch=service-monitor)](https://github.com/alisaifee44-svg/Sentinel/actions/workflows/check.yml?query=branch%3Aservice-monitor)

**[Download the monitor](https://github.com/alisaifee44-svg/Sentinel/archive/refs/heads/service-monitor.zip)** · [Try the browser simulation](https://alisaifee44-svg.github.io/Sentinel/) · [30-second walkthrough (MP4)](docs/walkthrough.mp4) · [Setup guide](docs/guide.md)

![Services dashboard showing one open checkout incident and two healthy endpoints](docs/services.jpg)

*Sample data from the Services dashboard. A new installation starts empty. The browser demo runs simulations only.*

## Start monitoring

You need Docker Desktop or Python 3.12–3.13 and an internet connection for initial setup. **No API keys or cloud accounts are required.**

1. On Windows, extract the ZIP and double-click **Start-Sentinel.bat**. For macOS, Linux or a server, see the [setup guide](docs/guide.md).
2. Open [the local dashboard](http://127.0.0.1:8080) and sign in as `owner` with the private password printed in the terminal.
3. Select **Add service**. Enter a name, a public HTTPS URL you have permission to check and a check interval. Choose **Start monitoring**.

Keep the host awake and online. With Python, leave the terminal open. With Docker, keep the container running. Closing the browser is fine.

## What an incident tells you

Sentinel checks up to 25 endpoints. Two consecutive failures open an incident. Two consecutive successes close it. Open a service to see the recent checks and suggested next steps.

![Checkout API reporting three HTTP 503 responses with an open incident and local guidance](docs/incident.jpg)

In this example, the checkout endpoint returned HTTP 503 three times. That tells you what the monitor saw. To find out why, check recent deployments and dependency health. A homepage can stay online while checkout fails, so choose a read-only health route that reflects the feature you care about.

**Investigate with logs** counts matching lines in your browser. Built-in guidance uses rules, and the lab searches six bundled troubleshooting guides locally. You can optionally connect Ollama for service reviews, Groq for generated reviews, Qdrant for lab guide search or SMTP for email alerts. [Configure integrations](docs/guide.md#connections).

## Try a recovery experiment

In **Testing lab**, choose **Traffic surge** and open **Compare recovery under load**. Eight database connections handle 80 requests per second. At 120 requests per second, 352 of 2,400 requests time out.

| Compare the options | Replay the peak |
| --- | --- |
| [![Recovery matrix by connection count and request rate](docs/compare.jpg)](docs/compare.jpg) | [![Successful simulation with eleven connections at 120 requests per second](docs/result.jpg)](docs/result.jpg) |

Select **Load in Engineer mode**, then **Test this fix**. With 11 connections and 80 ms queries, the simulation finishes all 2,400 requests on time. The experiment changes only the simulated checkout. Your monitored services stay untouched.

## How it works

```mermaid
flowchart TD
    UI["Local dashboard"] --> API["FastAPI"]
    API --> Registry["Service registry and scheduler"]
    Registry --> Probe["HTTPS checks"]
    Probe -->|Result| Registry
    Registry --> DB[("SQLite history")]
    DB --> Guide["Rule-based guidance"]
    Guide --> UI
    API --> Lab["Isolated checkout lab"]
```

The dashboard is designed for one owner on a trusted computer. Each check expects an HTTP 2xx response from a public IPv4 HTTPS hostname on port 443. Redirects count as failures. Monitoring covers endpoint availability and latency. It cannot inspect remote processes or automatically collect their logs.

[Monitoring policy and data retention](docs/guide.md#monitoring-policy) · [Docker and backups](docs/guide.md#docker-compose-on-a-computer-or-server) · [Run the tests](docs/guide.md#verification)
