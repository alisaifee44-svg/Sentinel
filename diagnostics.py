"""Deterministic, provider-free guidance. The input is HTTP evidence, never raw logs."""

NETWORK = {
    "DNS lookup failed": ("The monitor could not resolve the hostname.",
                          "Confirm the hostname and check DNS from the machine running Sentinel."),
    "TLS verification failed": ("The HTTPS handshake failed.",
                               "Check the certificate chain, hostname, expiry and monitor clock."),
    "Timeout": ("The check exceeded the time limit.",
                "Compare response times from a second network and check upstream latency."),
    "Blocked by target policy": ("Sentinel blocked the address before checking it.",
                                "Check the public DNS record and approved host list. The service may still be up."),
    "Connection or protocol error": ("The connection failed before a valid HTTP response arrived.",
                                     "Check the listener, firewall and reverse proxy from the monitor network.")
}


def guidance(code, reason):
    if reason in NETWORK:
        return NETWORK[reason]
    if code in (401,403):
        return "The endpoint denied access.", "Use a public, read-only health route. Never put credentials in the URL."
    if code == 404:
        return "The route was not found.", "Check the path and deployment version, including the trailing slash."
    if code == 429:
        return "The endpoint is rate limiting requests.", "Pause checks and review the service's request limits."
    if 300 <= code < 400:
        return "The endpoint redirected the check.", "Register the final HTTPS address. Sentinel does not follow redirects."
    if code in (502,504):
        return "A gateway reported an upstream failure.", "Compare proxy errors with application logs and upstream response times."
    if code == 503:
        return "The server reported that the service was unavailable.", "Check maintenance windows, recent deployments and dependency health."
    if 500 <= code < 600:
        return "The server reported an error.", "Check application exceptions and recent changes at the time of the failure."
    if 400 <= code < 500:
        return "The endpoint rejected the request.", "Verify that the route accepts a GET request without a login."
    return "The check failed.", "Verify the endpoint and compare its response from another network."


def explain(service):
    points = service['points'][-5:]
    state = service['state']
    if state == 'Paused':
        return 'Checks are paused. Resume monitoring to get a current reading.'
    if state == 'Stale':
        return 'Results are overdue. Check the monitor and its network before assuming the application failed.'
    if not points or not service['checked']:
        return 'Waiting for a fresh check. No current conclusion is available.'
    last = points[-1]
    failed = sum(bool(p['reason']) for p in points)
    if last['reason']:
        observation, action = guidance(last['code'], last['reason'])
        return f"{failed} of the last {len(points)} checks failed. {observation} {action}"
    if state == 'Down':
        return 'The latest request succeeded. A second consecutive success will close the incident.'
    if failed:
        return f"The latest request succeeded, but {failed} of the last {len(points)} checks failed. Compare failure times with deployments and logs."
    return f"All {len(points)} recent checks succeeded. This confirms the monitored route responded. Check critical features separately."
