# Observability

## Logging

Control verbosity via `StrandsAgentConfig.log_level` (default `INFO`):

```python
from foundry_strands_agent import StrandsAgentConfig

config = StrandsAgentConfig(log_level="DEBUG")
```

Or via environment variable:

```bash
STRANDS__LOG_LEVEL=DEBUG
```

Key log events and the fields they carry:

| Event | Extra fields |
|-------|-------------|
| Query received | `session_id`, `query_id`, `execution_strategy`, `query_preview` |
| Query completed | `session_id`, `query_id`, `processing_time_ms` |
| Query failed | `session_id`, `query_id`, `error`, `error_type` |
| Tool loaded | `tool_name`, `source` |
| Tool load failed | `tool_path`, `error` |
| Service initialized | — |
| Service shutdown | `active_queries_count` |

## Strands Telemetry

Enable the Strands SDK's built-in telemetry to emit OTel spans:

```python
config = StrandsAgentConfig(observability_enabled=True)
```

Configure an OTel exporter before creating the service and spans will flow to
any OTLP-compatible backend (Jaeger, Tempo, Honeycomb, Langfuse, etc.):

```python
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

provider = TracerProvider()
provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
trace.set_tracer_provider(provider)
```

## Health Checks

`AgentService.get_service_health()` returns a snapshot of all component states:

```python
async with service.service_lifecycle():
    health = await service.get_service_health()
    print(health)
```

```python
{
    "service_initialized": True,
    "shutdown_requested": False,
    "active_queries_count": 0,
    "components": {
        "agent_factory": True,
        "tool_registry": True,
        "query_processor": True,
        "chat_history_manager": True,
        "response_processor": True,
        "lifecycle_manager": True,
    },
    "tool_registry_stats": {
        "total_tools": 3,
        "validated": True,
        "tool_names": ["web_search", "get_weather", "calculator"],
    },
}
```

## Retries

`process_query` accepts an `ExecutionStrategy` argument. It does not change
how a request runs. Every strategy runs the request once and raises on any
error. This includes `RESILIENT` and `HIGH_AVAILABILITY`. The package does not
retry requests and has no circuit breaker.

`RetryPolicy` and `RetryContext` are exported, but no live code path uses them.

Retries for model calls come from the Strands SDK. Set them with the SDK retry
strategy on the agent.

## Query Timeout

The default query timeout is 30 seconds.  Override `max_response_time_ms` in
config to adjust:

```python
config = StrandsAgentConfig(max_response_time_ms=60000)  # 60 seconds
```

Queries that exceed the timeout raise `QueryProcessingError` and are cleaned up
from the active-query tracker.

## Graceful Shutdown

`AgentService.shutdown()` signals the shutdown event and waits up to 30 seconds
for in-flight queries to complete before cancelling stragglers:

```python
await service.shutdown()
```

Use the `service_lifecycle()` context manager to get automatic init and
shutdown in a single block:

```python
async with service.service_lifecycle():
    ...
```
