# DynamoDB MCP Server Docker Setup

This directory provides Docker configuration for running the DynamoDB MCP Server with LocalStack for local development, using the uv package manager. The `foundry-aws-utilities` package supplies the DynamoDB MCP server functionality and resolves from the package index pinned in `pyproject.toml`; see [Package Resolution](#package-resolution).

## Prerequisites

1. **Docker and Docker Compose**: Latest versions recommended
2. **Environment Configuration**: Copy and customize env.template (optional)

## Quick Start

1. **Set up environment:** copy the template, then add `MCP_AUTH_TOKEN`, the bearer token every
   MCP request must send (only `GET /health` is open). The server refuses to start without it.
   ```bash
   cp env.template .env
   echo "MCP_AUTH_TOKEN=$(openssl rand -hex 32)" >> .env
   ```
   PowerShell:
   ```powershell
   Copy-Item env.template .env
   Add-Content .env "MCP_AUTH_TOKEN=$([guid]::NewGuid().ToString('N'))"
   ```

2. **Start the stack:**
   ```bash
   docker compose up -d
   ```

3. **Check health:**
   ```bash
   # LocalStack DynamoDB
   curl http://localhost:4566/_localstack/health

   # MCP Server
   curl http://localhost:9003/health

   # MCP endpoint without the token: refused with 401
   curl -i http://localhost:9003/mcp
   ```

4. **Test MCP operations:** an MCP client sends the bearer token, accepts both JSON and
   server-sent events, and opens a session first: `initialize` returns the session's ID in the
   `mcp-session-id` header, and every later request sends it back. From this folder:
   ```bash
   TOKEN=$(grep '^MCP_AUTH_TOKEN=' .env | cut -d= -f2)
   MCP=(-H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream")
   SID=$(curl -s -D - -o /dev/null -X POST http://localhost:9003/mcp "${MCP[@]}" -d '{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "curl", "version": "1.0"}}}' | grep -i '^mcp-session-id:' | cut -d' ' -f2 | tr -d '\r')
   curl -s -X POST http://localhost:9003/mcp "${MCP[@]}" -H "mcp-session-id: $SID" -d '{"jsonrpc": "2.0", "method": "notifications/initialized"}'
   curl -s -X POST http://localhost:9003/mcp "${MCP[@]}" -H "mcp-session-id: $SID" -d '{"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_tables", "arguments": {}}}'
   ```
   PowerShell:
   ```powershell
   $token = ((Get-Content .env | Where-Object { $_ -like 'MCP_AUTH_TOKEN=*' }) -split '=', 2)[1]
   $mcp = @{ Uri = 'http://localhost:9003/mcp'; Method = 'Post'; ContentType = 'application/json'; UseBasicParsing = $true; Headers = @{ Authorization = "Bearer $token"; Accept = 'application/json, text/event-stream' } }
   $init = Invoke-WebRequest @mcp -Body '{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "curl", "version": "1.0"}}}'
   $mcp.Headers['mcp-session-id'] = $init.Headers['mcp-session-id']
   Invoke-WebRequest @mcp -Body '{"jsonrpc": "2.0", "method": "notifications/initialized"}' | Out-Null
   (Invoke-WebRequest @mcp -Body '{"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_tables", "arguments": {}}}').Content
   ```
   The answer is a server-sent event whose `data:` line lists the tables, `strands-storage` among them
   (the server creates its default table at start-up).

## Services

### LocalStack DynamoDB
- **Purpose**: Local DynamoDB for development
- **Ports**:
  - `4566` - LocalStack main endpoint
  - `8001` - DynamoDB endpoint (for direct access)
- **Data**: Persisted in `./localstack-data/`

### MCP Server
- **Purpose**: DynamoDB MCP Server for agent integration
- **Port**: `9003` - MCP HTTP endpoint
- **Endpoints**:
  - `/health` - Health check
  - `/mcp` - MCP operations

## Environment Configuration

All settings have working defaults. Customize only if you need to:

```bash
cp env.template .env
# Edit .env as needed
```

### Key Variables

| Variable | Description | Example |
|----------|-------------|---------|
| `UV_EXTRA_INDEX_URL` | Additional package index, if resolving from one you host | `https://pypi.internal.example.com/simple` |
| `AWS_ENDPOINT_URL` | LocalStack endpoint | `http://localhost:4566` |
| `DYNAMODB_TABLE_NAME` | Default table name | `strands-storage` |
| `MCP_SERVER_PORT` | MCP server port | `9003` |

### Package Resolution

`pyproject.toml` resolves `foundry-aws-utilities` from a hosted package index via
`[[tool.uv.index]]` / `[tool.uv.sources]`, following the adopter flow in
[Adopting these packages](../../../../docs/foundry/releases/adopting.md):
download the wheel from a `foundry-agent-packages` GitHub Release, host it in your
own index (Artifactory, CodeArtifact, `devpi`, etc.), and replace the placeholder
`https://your-index.example.com/simple` URL with your actual index, adding whatever
authentication it requires.

## Available MCP Tools

The DynamoDB MCP Server provides these tools:

### Table Management
- `create_table` - Create DynamoDB table
- `list_tables` - List all tables

### Data Operations
- `dynamodb_store_content` - Store content in a table
- `dynamodb_retrieve_content` - Get content by its item ID
- `list_items` - List a table's items
- `update_content` - Update an item's content
- `delete_item` - Delete an item

Every tool works only on tables in the server's allow list: its default table (`strands-storage`)
and any named in `DYNAMODB_ALLOWED_TABLES`.

### Example Usage

In the same shell as Quick Start step 4 (it uses `MCP` and `SID`), store content in the default
table and read it back:

```bash
curl -s -X POST http://localhost:9003/mcp "${MCP[@]}" -H "mcp-session-id: $SID" -d '{"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "dynamodb_store_content", "arguments": {"content": "Hello, DynamoDB!", "item_id": "hello-1"}}}'
curl -s -X POST http://localhost:9003/mcp "${MCP[@]}" -H "mcp-session-id: $SID" -d '{"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "dynamodb_retrieve_content", "arguments": {"item_id": "hello-1"}}}'
```

PowerShell (it uses `$mcp`):

```powershell
(Invoke-WebRequest @mcp -Body '{"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "dynamodb_store_content", "arguments": {"content": "Hello, DynamoDB!", "item_id": "hello-1"}}}').Content
(Invoke-WebRequest @mcp -Body '{"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "dynamodb_retrieve_content", "arguments": {"item_id": "hello-1"}}}').Content
```

## Development Commands

```bash
# Start services
docker compose up -d

# View logs
docker compose logs -f foundry-aws-utilities-mcp-server
docker compose logs -f dynamodb-local

# Rebuild MCP server (after foundry package changes)
docker compose up -d --build foundry-aws-utilities-mcp-server

# Stop services
docker compose down

# Clean up (removes data, volumes and the image it built)
docker compose down -v --rmi local

# Build without starting
docker compose build
```

## Building Against a Local Wheel

To test your checkout's own `foundry-aws-utilities` rather than a published release:

1. **Build the wheel** from the repository root:
   ```bash
   just build foundry-aws-utilities
   ```

2. **Copy the wheel into this folder**, the Docker build context (the build sees nothing outside it).
   From this folder:
   ```bash
   cp ../../../../dist/foundry_aws_utilities-*.whl .
   ```
   PowerShell:
   ```powershell
   Copy-Item ..\..\..\..\dist\foundry_aws_utilities-*.whl .
   ```

3. **Point the example at it** by replacing the `[tool.uv.sources]` entry in
   `pyproject.toml` with a path source naming the wheel you copied:
   ```toml
   [tool.uv.sources]
   foundry-aws-utilities = { path = "foundry_aws_utilities-3.0.0-py3-none-any.whl" }
   ```

4. **Rebuild**:
   ```bash
   docker compose up -d --build foundry-aws-utilities-mcp-server
   ```

## Troubleshooting

### Build Fails Resolving Dependencies
- **Error**: `No solution found when resolving dependencies`
- **Cause**: the build fetches `foundry-aws-utilities` from the index configured in
  `[[tool.uv.index]]`, so this usually means no network access to that index, a
  wrong URL, or missing authentication.
- **Check**:
  ```bash
  # Confirm the index is reachable and serves the package
  curl -f https://your-index.example.com/simple/foundry-aws-utilities/

  # Rebuild without the layer cache
  docker compose build --no-cache foundry-aws-utilities-mcp-server
  ```

### MCP Server Won't Start
- Check LocalStack is healthy: `docker compose ps`
- View MCP server logs: `docker compose logs foundry-aws-utilities-mcp-server`
- Verify AWS credentials in environment
- Check if foundry-aws-utilities installed correctly:
  ```bash
  docker compose exec foundry-aws-utilities-mcp-server python -c "import foundry_aws_utilities; print('OK')"
  ```

### Can't Connect to DynamoDB
- Ensure LocalStack is running: `curl http://localhost:4566/_localstack/health`
- Check network connectivity between containers
- Verify `AWS_ENDPOINT_URL` points to `dynamodb-local:4566`

### Tables Not Creating
- Check LocalStack DynamoDB service status
- Verify AWS credentials (`test`/`test` for LocalStack)
- Check MCP server logs for error details

### Local Development Issues
- **UV_EXTRA_INDEX_URL not working**: use an absolute URL and confirm the index serves a `/simple` endpoint
- **Package not found**: verify the wheel path in `[tool.uv.sources]` resolves relative to `pyproject.toml`
- **Permission errors**: check file permissions on the directory holding the wheel

## Integration with Agents

Configure your Strands agent to use this MCP server:

```json
{
  "mcpServers": {
    "dynamodb": {
      "command": "http",
      "args": ["http://localhost:9003/mcp"]
    }
  }
}
```

## Production Usage

For production deployment:

1. **Replace LocalStack** with real AWS DynamoDB
2. **Configure real AWS credentials** via IAM roles
3. **Use HTTPS endpoints** with proper certificates
4. **Set up monitoring** and alerting
5. **Configure backup** and disaster recovery
