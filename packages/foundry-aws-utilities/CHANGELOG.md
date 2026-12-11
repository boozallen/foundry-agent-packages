# Changelog

All notable changes to this project are documented in this file.

## [Unreleased]

## 3.0.0 - 2026-12-11

### Features

- `FOUNDRY_AWS_UTILITIES_PORT` sets the port the DynamoDB, S3 and Bedrock Knowledge Base MCP servers listen on (default `8000`, unchanged), and `run(port=...)` sets it in code; both refuse a port outside 1 to 65535. `/health` reports the port in use.

### Maintenance

- Security and maintenance update

## 2.2.0 - 2026-11-18

- Initial public release
