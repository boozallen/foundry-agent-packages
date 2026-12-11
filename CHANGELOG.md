# Changelog

Cross-package summary of changes across the `foundry-agent-packages` monorepo.
For per-package detail see each package's own `CHANGELOG.md`:

- [foundry-agent-core](packages/foundry-agent-core/CHANGELOG.md)
- [foundry-agent-config](packages/foundry-agent-config/CHANGELOG.md)
- [foundry-agent-fastapi](packages/foundry-agent-fastapi/CHANGELOG.md)
- [foundry-strands-agent](packages/foundry-strands-agent/CHANGELOG.md)
- [foundry-langgraph-agent](packages/foundry-langgraph-agent/CHANGELOG.md)

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
Per-package versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [3.0.1] - 2026-12-10

### Changed

- foundry-auth: 0.3.0 to 0.3.1

## [3.0.0] - 2026-12-09

### Changed

- foundry-aws-utilities: 2.2.0 to 3.0.0
- foundry-langgraph-agent: 1.0.1 to 1.1.0
- foundry-strands-agent: 3.2.4 to 3.2.6

## [2.2.0] - 2026-12-07

### Changed

- foundry-langgraph-agent: 1.0.1 to 1.1.0
- foundry-strands-agent: 3.2.4 to 3.2.5

## [2.1.4] - 2026-11-17

### Changed

- foundry-strands-agent: 3.2.3 to 3.2.4

## [2.1.3] - 2026-11-12

### Changed

- foundry-langgraph-agent: 1.0.0 to 1.0.1
- foundry-strands-agent: 3.2.2 to 3.2.3

## [2.1.2] - 2026-11-09

### Changed

- foundry-strands-agent: 3.2.1 to 3.2.2

## [2.1.1] - 2026-11-05

### Changed

- foundry-strands-agent: 3.2.0 to 3.2.1

## [2.1.0] - 2026-10-28

### Changed

- foundry-agent-config: 1.0.1 to 1.1.0
- foundry-agent-core: 1.3.0 to 1.4.0
- foundry-langgraph-agent: initial public release at 1.0.0
- foundry-strands-agent: 3.1.0 to 3.2.0

## [2.0.0] - 2026-09-10

Updated public release. Includes a breaking change in `foundry-strands-agent`
(`AgentToolRegistry.load_tools_from_directory` is now async) — see its
CHANGELOG for detail.

## [1.0.0] - 2026-06-29

Initial public release.
