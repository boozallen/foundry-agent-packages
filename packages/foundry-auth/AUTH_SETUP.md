# Auth Setup Guide

Get foundry-auth working end-to-end in under 15 minutes.

## Prerequisites

- **Python 3.11+**
- **Dependencies**: `fastapi`, `httpx`, `uvicorn` (installed automatically — see [Step 2](#2-install-the-package))
- **Running Keycloak instance** (or any OIDC provider): See the [Keycloak Setup](#keycloak-setup) section below

## Keycloak Setup

A `docker-compose.yml` for Keycloak is included in this package directory (`packages/foundry-auth/`):

```yaml
# packages/foundry-auth/docker-compose.yml
services:
  keycloak:
    image: quay.io/keycloak/keycloak:26.0
    command: start-dev
    environment:
      KC_HTTP_PORT: "8080"
      KEYCLOAK_ADMIN: admin
      KEYCLOAK_ADMIN_PASSWORD: admin
    ports:
      - "8080:8080"
```

Ensure Docker Desktop (or Rancher Desktop) is running, then start Keycloak from the package directory:

```bash
cd packages/foundry-auth
docker compose up keycloak -d
```

Wait for Keycloak to become healthy (typically 15–30 seconds), then check it answers. It prints `"master"`, the realm Keycloak starts with:

Linux/WSL:

```bash
curl -sf http://localhost:8080/realms/master | jq .realm
```

PowerShell:

```powershell
curl.exe -sf http://localhost:8080/realms/master | jq .realm
```

## Keycloak Admin Access

| Item | Value |
|------|-------|
| Admin Console | `http://localhost:8080/admin` |
| Default Admin User | `admin` |
| Default Admin Password | `admin` |

### Realm Setup

1. Log in to the admin console at `http://localhost:8080/admin`
2. Click the realm dropdown (top-left, says **master**) → **Create realm**
3. Set **Realm name** to `foundry`, ensure **Enabled** is ON, click **Create**
4. Verify: `curl -sf http://localhost:8080/realms/foundry | jq .realm` should return `"foundry"`
5. Navigate to **Clients** → **Create client**

### Client Configuration

1. **Client ID**: e.g., `foundry-app`, **Client type**: OpenID Connect, hit next
2. **Client authentication**: ON (confidential client), hit next
3. **Valid redirect URIs**: `http://localhost:8000/auth/callback`, **Web origins**: `http://localhost:3000`, `http://localhost:5173`; hit save
4. After creation, go to the **Credentials** tab to copy the client secret
5. (Optional) To enable programmatic testing via `curl` (resource owner password grant), go to the **Settings** tab and enable **Direct access grants**

## Test Credentials

> **WARNING: Development Only**
>
> These credentials are for local development only. Never use default or shared credentials in staging or production environments. See the package's [Security guide](docs/SECURITY.md) for production secret management.

Create a test user in Keycloak:

1. Navigate to **Users** → **Add user**
2. Set username: `testuser`
3. Set email: `testuser@example.com`
4. Set first name: `Test`, last name: `User`
5. Enable **Email verified** toggle
6. Click **Create**
7. Go to **Credentials** tab → **Set password** → enter `testpass`
8. Disable the "Temporary" toggle, click **Save**

> **Note (Keycloak 26+):** All of first name, last name, and email verified are required for the account to be considered "fully set up." Without them, login attempts will fail with "Account is not fully set up" even though `requiredActions` appears empty.

| Field | Value |
|-------|-------|
| Username | `testuser` |
| Password | `testpass` |
| Email | `testuser@example.com` |
| First Name | `Test` |
| Last Name | `User` |
| Email Verified | `true` |

## Step-by-Step Setup Walkthrough

### 1. Set Environment Variables

Create a `.env` file in `packages/foundry-auth/` (you can copy `docs/env.development` and replace `OIDC_CLIENT_SECRET`). On Windows, PowerShell reads the same `.env` in step 4. See the [README](README.md#windows-powershell) for the full list of variables.

```bash
OIDC_ISSUER=http://localhost:8080/realms/foundry
OIDC_CLIENT_ID=foundry-app
OIDC_CLIENT_SECRET=your-client-secret-from-keycloak
OIDC_CALLBACK_URL=http://localhost:8000/auth/callback
FRONTEND_URL=http://localhost:3000
CORS_ALLOWED_ORIGINS=http://localhost:3000,http://localhost:5173
SESSION_STORE_TYPE=sqlite
SESSION_STORE_PATH=./data/sessions.db
SECURE_COOKIES=false
FOUNDRY_AUTH_ALLOW_HTTP=1
```

Replace `your-client-secret-from-keycloak` with the client secret from Keycloak (Client Configuration, step 4). `FOUNDRY_AUTH_TOKEN_ENCRYPTION_KEY` is required: the session store encrypts the OAuth tokens it keeps with it (AES-256-GCM), and the app refuses to start without it. It is 64 hex characters (32 bytes); generate one with `uv run python -c "import secrets; print(secrets.token_hex(32))"`, and keep it secret. `FOUNDRY_AUTH_ALLOW_HTTP=1` lets the issuer and callback URLs be `http://` for local development; without it, both must be `https://`. Never set it in production. Add a new key to `.env`:

Linux/WSL:

```bash
echo "FOUNDRY_AUTH_TOKEN_ENCRYPTION_KEY=$(uv run python -c 'import secrets; print(secrets.token_hex(32))')" >> .env
```

PowerShell:

```powershell
Add-Content .env "FOUNDRY_AUTH_TOKEN_ENCRYPTION_KEY=$(uv run python -c 'import secrets; print(secrets.token_hex(32))')"
```

### 2. Install the Package

From the repo root, sync the workspace. It installs `foundry-auth` (editable) with `fastapi` and `httpx`, and `uvicorn` from its `dev` dependency group:

```bash
uv sync --all-packages --all-groups
```

### 3. Create a Minimal Python Application (call it main.py)

```python
from fastapi import FastAPI, Depends
from foundry_auth import AuthConfig, create_auth_router, create_require_session, get_session_store, SessionData

config = AuthConfig.from_env()
session_store = get_session_store()
app = FastAPI()

auth_router = create_auth_router(config=config, session_store=session_store)
app.include_router(auth_router)

require_session = create_require_session(config=config, session_store=session_store)

@app.get("/api/protected")
async def protected(session: SessionData = Depends(require_session)):
    return {"user": session.user_id, "expires_at": session.session_expires_at}
```

### 4. Run the Application

From `packages/foundry-auth/`:

```bash
# Create the data directory for SQLite session storage
mkdir -p data

# Activate the workspace venv
source ../../.venv/bin/activate

# Source env vars and start the server
set -a && source .env && set +a && uvicorn main:app --reload \
  --port 8000
```

PowerShell:

```powershell
mkdir -Force data
..\..\.venv\Scripts\activate
Get-Content .env | ForEach-Object { $name, $value = $_ -split '=', 2; Set-Item "env:$name" $value }
uvicorn main:app --reload --port 8000
```

In a second terminal, check the app answers before you sign in. Without a session, both the protected route and `/auth/user` refuse the request:

Linux/WSL:

```bash
curl -i http://localhost:8000/api/protected
curl -i http://localhost:8000/auth/user
```

PowerShell:

```powershell
curl.exe -i http://localhost:8000/api/protected
curl.exe -i http://localhost:8000/auth/user
```

Each prints `HTTP/1.1 401 Unauthorized` and `{"detail":"Not authenticated"}`.

### 5. Verify the Login Flow

1. Open `http://localhost:8000/auth/login` in your browser
2. You should be redirected to Keycloak's login page
3. Enter test credentials (`testuser` / `testpass`)
4. After login, the server redirects to your `FRONTEND_URL` (`http://localhost:3000`). If you don't have a frontend running, the browser will show a connection error — this is expected. The session cookie has already been set.
5. Navigate to `http://localhost:8000/auth/user` — you should see user info JSON confirming the session is active

## WebSocket Auth Patterns

WebSocket connections require session validation at connect time and periodic re-validation during the connection lifetime.

### Connection Flow

```
Client                    Server                    Session Store
  |                         |                           |
  |-- WS connect (sid) ---->|                           |
  |                         |-- get_session(sid) ------>|
  |                         |<-- SessionData -----------|
  |<-- accept() ------------|                           |
  |                         |                           |
  |== messages flow ========|                           |
  |                         |                           |
  |                         |-- periodic validation --->|
  |                         |<-- session valid/expired -|
  |                         |                           |
  |<-- close(1008) ---------|  (if session expired)     |
```

### Session Validation Task Example

```python
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from foundry_auth import AuthConfig, get_session_store
from foundry_auth.websocket import (
    register_connection,
    unregister_connection,
    start_session_validation_task,
)

app = FastAPI()
session_store = get_session_store()

@app.on_event("startup")
async def startup():
    await start_session_validation_task(session_store)

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, sid: str):
    session = session_store.get_session(sid)
    if not session:
        await websocket.close(code=1008, reason="Invalid session")
        return

    await websocket.accept()
    try:
        register_connection(sid, websocket)
        while True:
            data = await websocket.receive_text()
            await websocket.send_text(f"Echo: {data}")
    except WebSocketDisconnect:
        pass
    finally:
        unregister_connection(sid, websocket)
```

### Verify WebSocket Auth

1. `wscat` runs through `npx` (Node.js), with no global install; `npx --yes` fetches it on first use.
2. Add the WebSocket endpoint above to the existing `main.py`
   (do not replace the file — keep the auth routes): its imports, the
   `startup` handler and the `/ws` endpoint, not its `app = FastAPI()` and
   `session_store` lines, which `main.py` already has.
3. Restart uvicorn:
   ```bash
   set -a && source .env && set +a && \
     uvicorn main:app --reload --port 8000
   ```
4. Get your session ID from the browser (Application tab,
   Cookies, copy `sid`) or query the database:
   ```bash
   sqlite3 data/sessions.db \
     "SELECT session_id FROM sessions LIMIT 1;"
   ```
5. Connect with a valid session and send `hello`:
   ```bash
   npx --yes wscat -c "ws://localhost:8000/ws?sid=<your-sid>" -x hello -w 2
   ```
6. Verify you get `Echo: hello` back. (Leave out `-x hello -w 2` to type messages yourself.)
7. Test rejection with an invalid session:
   ```bash
   npx --yes wscat -c "ws://localhost:8000/ws?sid=invalid-session-id"
   ```
8. Expected: connection is rejected with HTTP 403 (the WebSocket
   handshake is denied before it completes): `error: Unexpected server response: 403`.

Environment variables for WebSocket management:

| Variable | Default | Description |
|----------|---------|-------------|
| `WEBSOCKET_SESSION_CHECK_INTERVAL_SECONDS` | `300` | Seconds between periodic session checks |
| `WEBSOCKET_MAX_CONNECTION_SECONDS` | `3600` | Max connection lifetime before forced close |

## Troubleshooting

### Token Exchange Fails (401)

**Symptom**: Login redirects to Keycloak successfully, but the callback returns a 500 with `httpx.HTTPStatusError: Client error '401 Unauthorized'` for the token endpoint.

**Fixes**:
- Verify `OIDC_CLIENT_SECRET` in your `.env` matches the value in Keycloak (Clients → foundry-app → Credentials)
- If you regenerated the secret in Keycloak, update `.env` and restart uvicorn

### Keycloak Unreachable

**Symptom**: `ConnectionRefusedError` or timeout when starting login flow.

**Fixes**:
- Verify Keycloak is running (from `packages/foundry-auth/`): `docker compose ps`
- Check the `OIDC_ISSUER` URL is accessible: `curl http://localhost:8080/realms/foundry/.well-known/openid-configuration`
- Ensure port 8080 is not blocked by another process

### Callback URL Mismatch

**Symptom**: "Invalid redirect URI" error from Keycloak after login.

**Fixes**:
- Ensure `OIDC_CALLBACK_URL` exactly matches the "Valid Redirect URIs" in your Keycloak client settings
- Check for trailing slashes — `http://localhost:8000/auth/callback` ≠ `http://localhost:8000/auth/callback/`
- Use `localhost`, not `0.0.0.0` or `127.0.0.1`, unless that's what you registered

### Missing Environment Variables

**Symptom**: `ValueError: Missing required environment variables: OIDC_ISSUER, ...`

**Fixes**:
- Verify all required variables are exported: `env | grep OIDC`
- If using a prefix, ensure it's consistent: `AuthConfig.from_env(prefix="MY_")` reads `MY_OIDC_ISSUER`
- Check for typos in variable names

### CORS Errors

**Symptom**: Browser console shows "Access to fetch has been blocked by CORS policy".

**Fixes**:
- Add your frontend origin to `CORS_ALLOWED_ORIGINS` (include protocol and port)
- Ensure no trailing slashes in origin URLs
- Restart the server after changing environment variables

### Cookie Issues

**Symptom**: Login succeeds but session is lost on next request / page refresh.

**Fixes**:
- For local HTTP development, set `SECURE_COOKIES=false` (secure cookies require HTTPS)
- Verify frontend and API are on the same domain (or configure cookie domain)
- Check browser dev tools → Application → Cookies to confirm `sid` cookie is set
- If using a proxy, ensure it forwards cookies correctly

### Account Not Fully Set Up (Keycloak 26+)

**Symptom**: `"error":"invalid_grant","error_description":"Account is not fully set up"` when attempting to log in, even though `requiredActions` is empty on the user.

**Fixes**:
- Ensure the user has **first name** and **last name** set (Keycloak 26 treats these as required for a complete profile)
- Ensure **Email verified** is enabled on the user
- After fixing, reset the password again via the Credentials tab (or the admin API) to clear any stale credential state

Via the admin API:
```bash
# Get an admin token
ADMIN_TOKEN=$(curl -sf -X POST http://localhost:8080/realms/master/protocol/openid-connect/token \
  -d "client_id=admin-cli&grant_type=password&username=admin&password=admin" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# Get user ID
USER_ID=$(curl -sf "http://localhost:8080/admin/realms/foundry/users?username=testuser" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)[0]['id'])")

# Fix the user profile
curl -sf -X PUT "http://localhost:8080/admin/realms/foundry/users/$USER_ID" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"firstName": "Test", "lastName": "User", "emailVerified": true}'

# Reset password
curl -sf -X PUT "http://localhost:8080/admin/realms/foundry/users/$USER_ID/reset-password" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"type": "password", "value": "testpass", "temporary": false}'
```

## Teardown

When you're done, shut down the services this guide had you start:

### Stop the Uvicorn Dev Server

If running in the foreground, press `Ctrl+C` in the terminal where `uvicorn main:app --reload --port 8000` is running.

### Stop Keycloak

From `packages/foundry-auth/`:

```bash
docker compose down
```

This stops and removes the Keycloak container. Add `-v` to also remove the named volume (deletes all realm/user data):

```bash
docker compose down -v
```

### Clean Up Session Data

Remove the SQLite session database created during development:

```bash
rm -rf data/
```

## See Also

- [Integration Guide](docs/INTEGRATION_GUIDE.md) — Add auth to any FastAPI service in 3 lines
- [Security guide](docs/SECURITY.md) — Production secret management and best practices
- [README](README.md) — Full API reference
