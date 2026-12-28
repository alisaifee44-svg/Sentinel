# Sentinel AI

Investigate checkout timeouts, compare recovery options under load and practice recovering a running checkout service.

[Open the browser demo](https://alisaifee44-svg.github.io/Sentinel/)

## Try a traffic surge

Choose **Traffic surge** and open **Compare recovery under load**. The eight-connection preset clears the incident at 80 requests per second. At 120 requests per second it loses 352 of 2,400 requests. With 80 ms queries, 11 connections is the smallest tested pool with fewer than 1% errors at all three loads.

Select a cell for exact counts. **Load in Engineer mode** fills in the peak settings. **Test this fix** replays the workload. Export the matrix with **Save comparison**.

The deterministic simulator warms up for 10 seconds, measures for 20 seconds and times out requests after 100 ms in the queue. It checks the original load, 25% more and 50% more, searching from four through twelve connections. Results describe this workload only.

## Choose a runtime

| Feature | GitHub Pages | Python launcher | Docker Compose |
|---|---|---|---|
| Investigate, compare and replay | In browser | Python | Python |
| History | Tab session | SQLite | SQLite volume |
| Monitor | Simulated demo | Live local probes | Live container probes |
| Optional Groq review | Disabled | Supported | Supported |
| Runbook retrieval | Offline help | Local or Qdrant | Local |

### Windows

Extract the project. With Python 3.9 or newer installed, double-click **Start-Sentinel.bat**. The default launcher needs only the Python standard library. Keep the terminal open and use the address it prints. On Linux and macOS run `python3 local.py`. To migrate saved tests, stop the old server and copy its data/history.sqlite3 into the new data folder before starting.

**Start-Fresh-Groq.bat** asks for a fresh Groq key and then Qdrant credentials. **Start-With-Qdrant.bat** reuses configured environment variables. **Start-Qdrant-Only.bat** disables Groq. Alternatively run `python local.py --ask-key --qdrant`. The optional variables are GROQ_API_KEY, GROQ_MODEL, QDRANT_URL and QDRANT_API_KEY. Keep secrets out of source and chat.

Use a Qdrant Cloud cluster URL and a database API key. If sentinel_checkout_guides_v1 is missing, approve creation with YES to upload the six included guides and TF-IDF vectors. Existing collections are checked first. A failed lookup falls back to local guides. **Incident brief** shows evidence before submission. **Check Groq** sends a short test request. **Send to Groq** sends the question, simulated incident evidence, recovery trials and selected guides. API charges may apply.

### Live monitor

1. Open **Live monitor**. Sentinel starts a separate loopback HTTP listener in the same process and probes a SQLite-backed shopping cart about once a second.
2. Choose **Add 450 ms delay** or **Return HTTP 503**. The chart retains 60 probes. CPU measures process time relative to one core. Memory shows resident process size on Linux and Windows where available. Both include the dashboard backend.
3. Optionally request Groq advice. This action shares the injected fault and up to five status codes and latency measurements. Model output is text only.
4. Select **Approve and restore checkout** to remove the injected fault. Three successive successful responses below 300 ms establish recovery. The safety timer removes faults after 90 seconds even if the dashboard closes.

The lab can only affect its own checkout handler. It has no production targets or shell execution. The public **Monitor demo** uses simulated values in the browser. Keep the single-user API bound to loopback.

### Docker

Run `docker compose up --build` and open [the dashboard](http://127.0.0.1:8080/). A named volume keeps history. Stop with `docker compose down`. To exercise both faults automatically on an idle local Compose lab, run `python smoke.py`. This test explicitly approves each restore.

### Development

Use Python 3.12 in a virtual environment. Install optional API and test dependencies with `python -m pip install -r requirements.txt`, then run `python -m unittest -v`. Run `python start.py` for the alternate FastAPI server. The GitHub Actions check runs unit tests and a Docker Compose smoke test. For GitHub Pages select the main branch and root folder. The dashboard is self-contained in index.html.

## Project map

| File | Responsibility |
|---|---|
| index.html | Dashboard, browser simulator, interactive comparisons and monitor |
| engine.py | Queue simulation, diagnosis and load search |
| monitor.py | Checkout service, probes, recovery approval and safety timer |
| local.py, server.py | Standard library and optional FastAPI entry points |
| analyst.py, knowledge.py | Evidence preparation, Groq and runbook retrieval |
