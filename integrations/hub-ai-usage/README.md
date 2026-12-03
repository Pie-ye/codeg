# Hub AI usage for Codeg v0.50.2

Optional integrations for a local Hub providing `GET http://127.0.0.1:50048/api/homepage`. These run alongside the stock Codeg binaries. No rebuild is required.

## Linux desktop (X11)

From a graphical session run `python3 desktop/chip.py ensure` using Python with PyGObject, GTK 3, GDK 3, and Wnck 3 installed. Start it alongside Codeg for automatic use. The overlay follows the active Codeg workspace, refreshes usage every minute, and expands on click. Its lock and log live under `$XDG_STATE_HOME/codeg/usage-chip` (default `~/.local/state/codeg/usage-chip`).

## Web (same-origin reverse proxy)

On the dedicated Codeg origin, add `<script defer src="/_codeg/usage.js"></script>` before `</body>` in successful Codeg HTML responses. In the proxy, dispatch the exact paths `/_codeg/usage.js` and `/_codeg/usage` to `web/codeg_usage.py`'s `serve(handler, target, path)`. `target` is the trusted local Codeg host and port configured by the operator. The handler supplies `command`, `headers`, and `_send_bytes(status, body, content_type, extra=None)` with `Cache-Control: no-store`. Keep the two `web/` files together. The script uses the existing Codeg browser login; the proxy validates it before fetching only the allowlisted usage fields. Keep Hub on the trusted network.

## Checks

From this directory: `PYTHONPATH=desktop:web python3 -m unittest discover -s tests` and `node --check web/codeg_usage.js`.
