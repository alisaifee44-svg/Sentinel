# Sentinel AI setup and operations

[Project overview](../README.md) · [Download the service monitor](https://github.com/alisaifee44-svg/Sentinel/archive/refs/heads/service-monitor.zip)

Monitor your own public HTTPS endpoints from one trusted computer. **No Groq, Qdrant, signup or downloaded AI model is required.** A fresh installation starts empty. Your service history stays in SQLite. The public Pages site is a separate simulator.

## Start on Windows

1. Extract the ZIP. Use Docker Desktop with Linux containers, or install Python 3.12 or 3.13 if you don't have Docker. First setup needs internet access.
2. Double-click **Start-Sentinel.bat**. It uses Docker when installed, otherwise it prepares a Python environment. An existing Python setup stays on Python. Set the environment variable SENTINEL_RUNTIME to python or docker to choose explicitly.
3. Open http://127.0.0.1:8080 and sign in as **owner** with the private password printed in the terminal. This is generated locally. Keep it private.
4. Choose **Add service**, enter a name and an authorized public HTTPS health URL, then select an interval. Open its row to see checks and guidance. For practice without a website choose **Testing lab**.
5. Keep the computer awake and online. With Python keep the terminal open. With Docker you may close the terminal while Docker runs. Verify fresh results after restarting.

Docker and Python have separate histories and owner passwords. Keep the same runtime and project folder when upgrading. On macOS or Linux without Docker, use Python 3.12 or 3.13 in a virtual environment, run `python -m pip install -r requirements.txt` and then `python desktop.py`. Protect the Python data directory, which includes owner.key. Python reads operating system environment variables. The .env instructions below apply to Compose.

## What works without keys

Services explains recent checks using rules, including DNS, TLS, timeout, redirect, rate limit and server errors. **Investigate with logs** counts matching lines in your browser and suggests checks. The lab searches six bundled guides locally and produces a measured incident brief. These are rules and calculations. They do not establish the underlying cause of an outage.

For an optional generated service review, run Ollama locally with a downloaded model and cloud features disabled (`OLLAMA_NO_CLOUD=1` on the Ollama server). Open **Investigate with logs → Optional local model**, enter the installed model name and select **Send summary to Ollama**. Sentinel sends the same limited summary described below. It never downloads a model or retries through Groq. Python connects to 127.0.0.1 on port 11434. Docker uses host.docker.internal, which may be unavailable on Linux or with loopback-only bindings. Use Python if unreachable. Keep Ollama private.

## Docker Compose on a computer or server

Run from the extracted project with Compose v2.

```sh
docker compose up -d --build --wait
docker compose exec -T sentinel cat /app/data/owner.key
docker compose ps
```

The second command shows the owner password. The port is bound to 127.0.0.1 only. For a server, use an SSH tunnel from your laptop (`ssh -N -L 8080:127.0.0.1:8080 user@server`) and open the same address. Never publish port 8080 or transmit HTTP Basic credentials over an untrusted network. Use a private browser session and close it to clear cached credentials. To rotate, remove /app/data/owner.key inside the container and restart immediately. Restrict Docker and backup access to trusted operators.

Use one worker and one replica per database. Stop with `docker compose down`. Keep the named volume. For a backup stop the service, archive the full volume including SQLite sidecars and key to protected storage, and restart. Restore to an empty volume with the original ownership before starting. Test restores independently. Keep the same Compose project name on upgrades to reuse the owner password and monitoring history. The old Python-only database is separate.

## Monitoring policy

- Up to 25 services. Intervals are 15, 30, 60 or 300 seconds from completion, with six concurrent workers. GET checks expect HTTP 2xx. No redirects, bodies, credentials, custom headers, fragments or query strings. A 5-second socket timeout and 10-second process deadline bound each probe.
- Public IPv4 HTTPS hostnames only, on port 443. Set SENTINEL_HOSTS to a comma-separated list of permitted hostnames to limit scope. Each probe revalidates DNS, rejects nonpublic addresses, pins an IPv4 address and verifies TLS against the hostname. Apply outbound firewall rules for your infrastructure too. Development tests can explicitly allow an exact loopback URL through SENTINEL_LOCAL_ENDPOINTS outside Compose.
- Two failures open an incident. Two successes close it. A pause keeps existing incidents open. Stale data is flagged after two intervals plus ten seconds. Last-day availability counts successful recorded checks divided by all recorded checks. Missed checks are excluded. Raw samples expire after seven days, resolved incidents after 90 days. The UI shows the most recent 60 probes and 50 incidents. Removal deletes service history.
- A failing probe indicates a symptom from this host. It cannot establish that a process crashed. DNS, TLS, network, application and monitor failures need separate investigation. Monitor the host independently for downtime. GET /api/health is a credential-free local readiness check.
- In a service, expand **Investigate with logs** for browser-only keyword counts. Optional Groq review sends category counts and up to five recent probe codes, error labels and timings only after approval. No raw logs, names or URLs are included. Responses are advisory. No changes are made to external targets. Qdrant runbooks are specific to the testing lab.

## Connections

Open **Connections** on the Services screen. Paste a Groq key, a Qdrant Cloud HTTPS endpoint and database key, or either integration separately. Apply, then choose **Check Groq** to send a short test. Qdrant checks the six existing runbooks. Only select the creation checkbox if you want to create a missing collection. Blank inputs keep existing settings. Session keys are held in the backend until it restarts. Choose **Use local analysis only** to disconnect both for this session. Remove saved variables to keep them off after restart.

For persistent Docker settings, keep GROQ_API_KEY, QDRANT_URL and QDRANT_API_KEY in the private .env file next to compose.yaml. Double-click the same launcher after changes. Do not commit this file. For existing installations stop the previous Compose project first without deleting volumes. Extract into a clean folder with the same name as your previous project and transfer your private .env if used. Avoid mixing old launchers with this release.

Select **Testing lab** for simulations, the live checkout lab and Incident brief. Select **Services** to return. The Alloy and Midnight themes and motion preference follow you between views. The availability meter counts successful checks over all checks for unpaused services over 24 hours.

## Optional notifications and AI

For Docker, set values privately in an untracked .env next to compose.yaml and recreate with `docker compose up -d`. For Groq set GROQ_API_KEY and optionally GROQ_MODEL. For alerts set SMTP_HOST, SMTP_PORT (default 465, implicit TLS), SMTP_USER, SMTP_PASSWORD, SMTP_FROM and SMTP_TO. Configure before an incident occurs. One email is queued per down or recovery transition, including service name and reason. Delivery retries with backoff and can duplicate after interruption. Check the pending count and container logs. Verify using a controlled service before relying on alerts. No SMTP or model credentials are bundled.

## Verification

Run `python -m pip install -r requirements.txt` and `python -m unittest -v` with Python 3.12. CI also builds the Docker image, exercises the bundled lab and, on pushes to this repository's service-monitor branch, performs one real homepage check from a temporary container. The temporary target is deleted immediately afterward. CI does not keep a monitor running.

## Testing lab

Investigate checkout timeouts, compare recovery options under load and practice recovering a running checkout service.

[Open the browser demo](https://alisaifee44-svg.github.io/Sentinel/)

### Try a traffic surge

Choose **Traffic surge** and open **Compare recovery under load**. The eight-connection preset clears the incident at 80 requests per second. At 120 requests per second it loses 352 of 2,400 requests. With 80 ms queries, 11 connections is the smallest tested pool with fewer than 1% errors at all three loads.

Select a cell for exact counts. **Load in Engineer mode** fills in the peak settings. **Test this fix** replays the workload. Export the matrix with **Save comparison**.

The deterministic simulator warms up for 10 seconds, measures for 20 seconds and times out requests after 100 ms in the queue. It checks the original load, 25% more and 50% more, searching from four through twelve connections. Results describe this workload only.

### Live monitor

1. Open **Live monitor**. Sentinel starts a separate loopback HTTP listener in the same process and probes a SQLite-backed shopping cart about once a second.
2. Choose **Add 450 ms delay** or **Return HTTP 503**. The chart retains 60 probes. CPU measures process time relative to one core. Memory shows resident process size on Linux and Windows where available. Both include the dashboard backend.
3. Optionally request Groq advice. This action shares the injected fault and up to five status codes and latency measurements. Model output is text only.
4. Select **Approve and restore checkout** to remove the injected fault. Three successive successful responses below 300 ms establish recovery. The safety timer removes faults after 90 seconds even if the dashboard closes.

The lab can only affect its own checkout handler. It has no production targets or shell execution. The public **Monitor demo** uses simulated values in the browser. Keep the single-user API bound to loopback.
