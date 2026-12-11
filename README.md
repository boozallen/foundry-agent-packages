# foundry-agent-packages

![Python](https://img.shields.io/badge/python-3.13%2B-blue)

A uv-workspace monorepo of the shared Python libraries that Foundry-built
agents install and extend. Each package is independently versioned and
ships as a wheel attached to a GitHub Release; adopters host the wheels
in their own internal index. Composition roots like [`strands-base-agent`](https://github.com/boozallen/strands-base-agent)
wire these libraries into a runnable service - they do not re-implement
what lives here.

## Packages

| Package | Purpose | Depends on |
|---------|---------|------------|
| [`foundry-agent-core`](packages/foundry-agent-core) | DI container, protocols, types, exceptions, lifecycle | _(none)_ |
| [`foundry-agent-config`](packages/foundry-agent-config) | YAML loader with env-var overrides, bounded input controls | _(none)_ |
| [`foundry-agent-fastapi`](packages/foundry-agent-fastapi) | CORS / error / logging middleware, request models, health router | `foundry-agent-core` |
| [`foundry-strands-agent`](packages/foundry-strands-agent) | AWS Strands SDK adapter - backend, factory, orchestrator, tool loader | `foundry-agent-core`, `foundry-agent-config` |
| [`foundry-aws-utilities`](packages/foundry-aws-utilities) | DynamoDB, S3, and Bedrock Knowledge Base MCP servers | _(none)_ |
| [`foundry-auth`](packages/foundry-auth) | OIDC authentication - authorization-code + PKCE flow, session storage, FastAPI router factory | `foundry-agent-core` |
| [`foundry-langgraph-agent`](packages/foundry-langgraph-agent) | LangGraph workflows on any platform - config-driven models, state and tracing, offline testing, HTTP run API, A2A, resumable batch | `foundry-agent-core`, `foundry-agent-config` |

Building an agent? [Choosing an agent package](docs/foundry/packages/index.md#choosing-an-agent-package)
compares `foundry-strands-agent` and `foundry-langgraph-agent`.

```
foundry-agent-core ◄── foundry-agent-fastapi
       ▲          ▲
       │          └──────── foundry-auth
       ├──────────────── foundry-strands-agent
       │                        ▲
       ├──────────────── foundry-langgraph-agent
       │                        ▲
foundry-agent-config ───────────┘

foundry-aws-utilities (standalone - no dependents here)
```

## Requirements

- Python ≥ 3.13
- [uv](https://docs.astral.sh/uv/)
- [just](https://github.com/casey/just)

## Quick Start

```bash
just setup           # uv sync + pre-commit install
just check           # full gate: ruff lint + format check + basedpyright + tests
just test            # unit + integration tiers across all packages, looped per package
just test-unit       # the `tests/unit/` tier only
just test-integration # the `tests/integration/` tier only; 0 collected is not a failure
```

HTML coverage is always on, written per package to `htmlcov/<module>/index.html`
from each package's pytest `addopts`; there is no separate coverage recipe.

Per-package commands:

```bash
just test-pkg foundry-agent-core      # test a single package
just check-pkg foundry-agent-core     # lint + format + type-check + test, one package
just build foundry-agent-core         # build a single wheel
```

`just --list` shows the full recipe surface, grouped as *Setup & Dependencies*,
*Code Quality*, *Testing*, and *Building & Release* - the same grouping and shared
recipe names used by the sibling [`temporal-packages`](https://github.com/boozallen/temporal-packages) repo.

## Documentation

| If you want to… | Read |
|---|---|
| Install the workspace and build a wheel | [Quickstart](docs/foundry/getting-started/quickstart.md) |
| Run the daily developer loop | [Local development](docs/foundry/getting-started/local-development.md) |
| Understand the codebase (layout, packages, conventions) | [AGENTS.md](AGENTS.md) |
| See per-package summaries | [Packages](docs/foundry/packages/index.md) |
| Consume these packages from a downstream repo | [Adopting](docs/foundry/releases/adopting.md) |
| Understand the security posture | [Security posture](docs/foundry/index.md#security-posture) |
| Contribute changes | [CONTRIBUTING.md](CONTRIBUTING.md) |

## Release model

Releases ship as GitHub Releases - adopters host the wheels in their own
internal index (no public PyPI yet).

- PRs to `develop` → CI runs (lint, type-check, test, dry-run build, bandit narrow set)
- PRs to `main` → release validation runs
- Tag a release on `main` → builds wheels + Syft SBOM + Grype scan per
  changed package and attaches them to the GitHub Release

See Adopting these packages for the adopter flow.

## License

Apache-2.0 - see [LICENSE](LICENSE) and [NOTICE](NOTICE).
