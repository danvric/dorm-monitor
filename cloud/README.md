# DormMonitor CloudBase

Cloud environment: `dorm-monitor-d5g5uw9v9e01a4c4e` (Shanghai).

This service stores only the latest room status. It never receives audio, waveforms, transcripts, or sound-classification details.

## Data

Run `schema.sql` once in the CloudBase PostgreSQL SQL console. It creates one row in `dm_status`.

## Deploy

Create an **HTTP Cloud Function V2** (Node.js 24.11) named `dm-api`. The supplied `cloudbaserc.json` is configured for this environment. Use the current CloudBase CLI:

```powershell
npm install -g @cloudbase/cli
tcb login
cd cloud
tcb fn deploy dm-api --httpFn
```

In the CloudBase console, open the `dm-api` function and enable **API Key Settings** for the function so the Node SDK can access PostgreSQL. The API key remains in CloudBase's function environment and must never be added to this repository.

In the function's configuration, enable **API Key Settings** and select an environment API key. This key is injected by CloudBase for the function's database access; never put it in source code.

Set these two additional function environment variables in the CloudBase console:

- `DM_WRITE_KEY`: a long random secret used only by the dorm laptop.
- `DM_READ_KEY`: a different long random secret entered on the phone.

Use at least 32 random characters for each. Generate each key separately in PowerShell with:

\`\`\`powershell
$b = New-Object byte[] 32
[Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b)
[Convert]::ToBase64String($b)
\`\`\`

Never commit either value. Put the write key only in the laptop's local `cloud_config.json`; enter the read key into the phone page when prompted.

## HTTP Gateway

Deployment config already declares the function as HTTP, exposes it publicly at the gateway layer, and maps the `/dm` route. The API itself still enforces the separate read/write tokens. After deployment, find the generated `/dm` endpoint in the function's HTTP access information.

The API URL is the selected default domain plus `/dm`.

Both requests use the `X-DM-Token` header:

- `POST /dm` with `DM_WRITE_KEY` updates the latest status.
- `GET /dm` with `DM_READ_KEY` reads the latest status.

The function validates state values and limits request bodies. The phone receives only the current status row.

## Payload

```json
{
  "state": "quiet",
  "quiet_seconds": 300,
  "client_time": "2026-12-26T12:00:00+08:00"
}
```

Allowed states: `quiet`, `speech`, `loud`, `noise`, `unavailable`.

## Important

Cloud Function V2 uses Node.js 24.11 or 24.14. Its runtime and instance specification affect billing. Check the CloudBase billing page before enabling resources beyond the available free quota. This repository does not enable paid billing or create any payment configuration.
