# Copyright 2026 Booz Allen Hamilton Inc.
# SPDX-License-Identifier: Apache-2.0
"""Tests for the MCP servers' port setting (FOUNDRY_AWS_UTILITIES_PORT)."""

from unittest.mock import patch

import pytest
from starlette.testclient import TestClient

from foundry_aws_utilities import create_bedrock_kb_mcp_server, create_dynamodb_mcp_server, create_s3_mcp_server
from foundry_aws_utilities._port import DEFAULT_PORT, PORT_ENV_VAR, server_port

SERVERS = (
    ("foundry_aws_utilities.mcp_server", create_dynamodb_mcp_server),
    ("foundry_aws_utilities.s3_mcp_server", create_s3_mcp_server),
    ("foundry_aws_utilities.bedrock_kb_mcp_server", create_bedrock_kb_mcp_server),
)


def _make(module: str, factory):
    with patch(f"{module}.boto3") as boto3:
        boto3.Session.return_value.region_name = "us-east-1"
        return factory()


class TestServerPort:
    def test_default_is_8000(self, monkeypatch):
        monkeypatch.delenv(PORT_ENV_VAR, raising=False)
        assert server_port() == DEFAULT_PORT == 8000

    def test_blank_is_the_default(self, monkeypatch):
        monkeypatch.setenv(PORT_ENV_VAR, "  ")
        assert server_port() == DEFAULT_PORT

    def test_env_var_sets_it(self, monkeypatch):
        monkeypatch.setenv(PORT_ENV_VAR, "8123")
        assert server_port() == 8123

    @pytest.mark.parametrize("value", ["eighty", "80.5"])
    def test_not_a_number_is_refused(self, monkeypatch, value):
        monkeypatch.setenv(PORT_ENV_VAR, value)
        with pytest.raises(ValueError, match=PORT_ENV_VAR):
            server_port()

    @pytest.mark.parametrize("value", ["0", "65536", "-1"])
    def test_out_of_range_is_refused(self, monkeypatch, value):
        monkeypatch.setenv(PORT_ENV_VAR, value)
        with pytest.raises(ValueError, match="from 1 to 65535"):
            server_port()


@pytest.mark.parametrize(("module", "factory"), SERVERS)
class TestServersListenOnTheSetting:
    def test_run_uses_the_default(self, monkeypatch, module, factory):
        monkeypatch.delenv(PORT_ENV_VAR, raising=False)
        monkeypatch.setenv("MCP_AUTH_TOKEN", "test-token")
        server = _make(module, factory)
        with patch("uvicorn.run") as uvicorn_run:
            server.run()
        assert uvicorn_run.call_args.kwargs["port"] == 8000

    def test_run_uses_the_env_var(self, monkeypatch, module, factory):
        monkeypatch.setenv(PORT_ENV_VAR, "8321")
        monkeypatch.setenv("MCP_AUTH_TOKEN", "test-token")
        server = _make(module, factory)
        with patch("uvicorn.run") as uvicorn_run:
            server.run()
        assert uvicorn_run.call_args.kwargs["port"] == 8321

    def test_run_argument_wins_and_health_reports_it(self, monkeypatch, module, factory):
        monkeypatch.setenv(PORT_ENV_VAR, "8321")
        monkeypatch.setenv("MCP_AUTH_TOKEN", "test-token")
        server = _make(module, factory)
        with patch("uvicorn.run") as uvicorn_run:
            server.run(port=8456)
        assert uvicorn_run.call_args.kwargs["port"] == 8456
        with TestClient(server.http_app()) as client:
            assert client.get("/health").json()["mcp_port"] == 8456

    @pytest.mark.parametrize("port", [0, 70000])
    def test_run_refuses_a_port_outside_the_range(self, monkeypatch, module, factory, port):
        monkeypatch.delenv(PORT_ENV_VAR, raising=False)
        monkeypatch.setenv("MCP_AUTH_TOKEN", "test-token")
        server = _make(module, factory)
        with patch("uvicorn.run") as uvicorn_run, pytest.raises(ValueError, match="1 to 65535"):
            server.run(port=port)
        uvicorn_run.assert_not_called()

    def test_a_bad_setting_stops_the_server_being_made(self, monkeypatch, module, factory):
        monkeypatch.setenv(PORT_ENV_VAR, "not-a-port")
        with pytest.raises(ValueError, match=PORT_ENV_VAR):
            _make(module, factory)
