<!-- SPDX-License-Identifier: MIT -->
# omamobile-ai

On-device AI supervisor for Omamobile.

It exposes an OpenAI-compatible HTTP endpoint on `127.0.0.1:8080` by default
(`172.16.42.1:8080` with a USB drop-in, so the laptop reaches it over the USB
link) and manages the `llama.cpp` inference server lifecycle, so the model
only runs when a client actually asks for it. Never listen on `0.0.0.0` —
the USB address is the right bind for the laptop link.

## How it works

The daemon serves:

* `GET /health` — device status, battery, memory, load average, model state
* `GET /v1/models` — model list (OpenAI-compatible)
* `POST /v1/chat/completions` — chat with the local model, streaming or JSON
* `POST /v1/unload` — free the model's RAM now; the supervisor stays up
* the llama.cpp router surface (`/models`, `/props`, `/models/load`,
  `/models/unload`), so a client that validates a llama.cpp server accepts
  the phone

When the first chat request arrives the supervisor starts `llama-server` on
`127.0.0.1:LLAMA_PORT` (default `18080`), waits for its `/health`, proxies the
response back untouched (SSE included), and starts an idle timer. After
`IDLE_TIMEOUT` seconds (default 180) with no requests the server is stopped and
the model is unloaded from RAM. The supervisor itself is a small Rust process
and keeps running.

## Configuration

Base defaults live in `/etc/omamobile-ai.conf`; a device package drops
overrides into `/etc/omamobile-ai.conf.d/`. Keys: `MODEL_PATH`, `MODEL_ID`,
`LLAMA_BIN`, `LISTEN_HOST`, `LISTEN_PORT`, `LLAMA_PORT`, `CPU_AFFINITY`,
`THREADS`, `CTX_SIZE`, `GPU_LAYERS`, `LOAD_MODE`, `PARALLEL`, `KV_UNIFIED`,
`IDLE_TIMEOUT`, `API_TOKEN`.

The defaults are hardware-neutral: `CPU_AFFINITY` is empty (the OS schedules),
`THREADS=2`, `CTX_SIZE=8192`, `PARALLEL=1`. A device drop-in can pin inference
to a specific cluster (e.g. `CPU_AFFINITY=4-6`, `THREADS=4`).

### API_TOKEN

`API_TOKEN` is empty by default, which disables the bearer check — appropriate
for phone-only localhost use. Set it to a non-empty value to require
`Authorization: Bearer <token>` on every route except `GET /health` (which
stays exempt so systemd healthchecks and monitors keep working). Requests
with a missing or wrong token get `401 Unauthorized`.

### Security and systemd drop-ins

The unit runs unprivileged (`DynamicUser`, `ProtectSystem=strict`,
`ProtectHome`, `PrivateTmp`, `NoNewPrivileges`, and loopback-only
`IPAddressDeny=any` with `IPAddressAllow=localhost`). The unit can bind
addresses, but answers only localhost: with that pair it cannot serve on the
USB address or reach the network on purpose.

If you enable USB listening (`LISTEN_HOST=172.16.42.1`), you need a systemd
drop-in for `omamobile-ai.service` that widens the network allow-list, e.g.:

```ini
[Service]
IPAddressAllow=localhost 172.16.42.0/24
```

Without that, the supervisor cannot bind or serve on the USB address.

If you enable `USB_BOOST=1`, the supervisor shells out to `powerprofilesctl`,
which talks to `power-profiles-daemon` over the system D-Bus (`AF_UNIX` is
already allowed in the unit). On systems whose polkit policy permits
`HoldProfile` for local/unprivileged callers, `USB_BOOST=1` works under
`DynamicUser=yes` as shipped; on systems with stricter polkit rules, add a
drop-in with a fixed system user (`DynamicUser=no` + `User=omamobile-ai`) and
a polkit rule allowing `net.hadess.PowerProfiles.HoldProfile`. Without D-Bus
permission, boost acquisition logs a warning and the supervisor continues
serving normally without changing the power profile.

## Status and control

From the laptop, the device harness drives the API at `http://172.16.42.1:8080`
(with an SSH fallback) and can `unload`, `stop`, `start` and `push-model`.

## License

MIT — see `LICENSE` in the package.
