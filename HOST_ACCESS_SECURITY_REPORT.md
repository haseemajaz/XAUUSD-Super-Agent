# Desktop host access and browser expiry revision

## What changed

The desktop Flask server previously checked the Host header for writes but did not restrict reads. A browser visiting a malicious domain that later resolves to the local server could, subject to browser and network behavior, request desktop pages and API data as that domain. The original version returned HTTP 200 for `/api/ping` with an arbitrary Host in a local Flask test. Some other APIs can expose account and research data when available; the test did not access real account data.

The server now rejects unexpected Host authorities before serving **any** route, including read APIs, pages, static paths and OPTIONS. Local `localhost`, `localhost.` and loopback IP authorities are accepted by default. Unrecognized API requests get a JSON 403; pages get a responsive light/dark guidance screen. The error page never echoes the incoming host. This is independent of and does not replace the existing origin and write-token checks. Forwarded Host headers are not trusted. These checks apply to the desktop Flask server, not the separate browser-only launcher.

The browser dashboard now hides the provider's observation time when its spot price is no longer recent, alongside the already-hidden price. Its label identifies that time as provider-supplied. The display changes do not alter expiry thresholds, feeds or calculations.

## Compatibility and deliberate custom addresses

The default desktop launch and `http://127.0.0.1:5000/` need no configuration. Custom names, LAN IPs, and reverse-proxy addresses are **now rejected** unless explicitly listed. To opt in, set `XAUUSD_ALLOWED_HOSTS` before starting the desktop server to a comma-separated list of exact request Host authorities, including ports when present. For example, `studio.example:5000` only matches that name and port, not `studio.example`, `studio.example:5001`, subdomains or wildcards. Hostname comparisons ignore letter case; IPv6 uses brackets, for example `[2001:db8::1]:5000`. A proxy must forward the intended Host and have a separately secured configuration; forwarded headers are not interpreted by this check. Restart after changing the environment. Set only addresses you control.

PowerShell example for a deliberately configured address (replace with your actual controlled address):

```powershell
$env:XAUUSD_ALLOWED_HOSTS = 'studio.example:5000'
python server.py
```

The default loopback bind remains recommended. A host allow-list is **not authentication**: a direct HTTP client can forge a Host header, and read APIs do not require the write token. `XAUUSD_API_TOKEN` protects certain nonlocal writes, not reads; changing `XAUUSD_HOST` to a LAN or public interface can expose research and account information. Do not expose the development server publicly. For any intentional remote deployment, use independently authenticated, encrypted access and network restrictions, and evaluate that architecture separately; this revision does not secure a reverse proxy or remote network.

## Validation and limitations

- Eight new unit tests cover exact host matching, malformed authorities, IPv4/IPv6 loopback, read/page/static/OPTIONS denial, forwarded-header handling and independent write protection using actual Flask routes. They run on Linux without MT5.
- 4,170 desktop Python tests passed in this environment. Synthetic browser expiry tests cover 36 assertions across 390/1280px and light/dark; retained tests passed: 116 general dashboard checks, 128 streaming/timestamp assertions, 285 chart assertions and 11 core calculation tests.
- The desktop blocked-host screen and browser stale state were inspected at desktop and mobile widths in light and dark mode. Browser tests used mocked data; no live provider response is claimed.
- This is not a full security audit, does not establish resistance against every browser/network attack, and does not authenticate local processes. No real broker, native Windows/MT5, reverse proxy, or remote network was tested. Execution remains disabled.
