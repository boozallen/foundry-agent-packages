# Copyright 2026 Booz Allen Hamilton Inc.
# SPDX-License-Identifier: Apache-2.0
"""Tests that configured ``a2a_servers[].headers`` are sent to A2A peers.

The credential guard already treats these headers as credentials, so the A2A
client has to send them. Each entry's headers go only to that entry's origin.
"""

from unittest.mock import MagicMock, patch

import httpx
import pytest
from strands_tools.a2a_client import A2AClientToolProvider

from foundry_agent_core import AgentCreationError, ExternalServiceError, InvalidConfigurationError
from foundry_strands_agent.config.models import AgentModelConfig, StrandsAgentConfig
from foundry_strands_agent.factory import StrandsAgentFactory, _a2a_httpx_client_args

PEER_A = "https://peer-a.example/"
PEER_B = "https://peer-b.example:8443/"


async def _seen_headers(args: dict, url: str) -> httpx.Headers:
    """Send one request through a client built from ``args`` and return the headers the server saw."""
    seen: list[httpx.Headers] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers)
        return httpx.Response(200)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), event_hooks=args.get("event_hooks", {})
    ) as client:
        await client.get(url)
    return seen[0]


class TestA2AHttpxClientArgs:
    def test_without_headers_only_tls_is_configured(self):
        args = _a2a_httpx_client_args([{"url": PEER_A}])

        assert set(args) == {"verify"}

    @pytest.mark.asyncio
    async def test_headers_are_sent_to_the_configured_peer(self):
        args = _a2a_httpx_client_args([{"url": PEER_A, "headers": {"Authorization": "Bearer key-a"}}])

        headers = await _seen_headers(args, PEER_A + ".well-known/agent-card.json")

        assert headers["authorization"] == "Bearer key-a"

    @pytest.mark.asyncio
    async def test_each_peer_gets_only_its_own_headers(self):
        args = _a2a_httpx_client_args(
            [
                {"url": PEER_A, "headers": {"Authorization": "Bearer key-a"}},
                {"url": PEER_B, "headers": {"Authorization": "Bearer key-b"}},
            ]
        )

        assert (await _seen_headers(args, PEER_A))["authorization"] == "Bearer key-a"
        assert (await _seen_headers(args, PEER_B))["authorization"] == "Bearer key-b"

    @pytest.mark.asyncio
    async def test_headers_are_not_sent_to_other_hosts_or_ports(self):
        args = _a2a_httpx_client_args([{"url": PEER_B, "headers": {"Authorization": "Bearer key-b"}}])

        for other in ("https://other.example:8443/", "https://peer-b.example/", "http://peer-b.example:8443/"):
            assert "authorization" not in await _seen_headers(args, other)

    @pytest.mark.asyncio
    async def test_default_port_matches_an_url_without_a_port(self):
        args = _a2a_httpx_client_args([{"url": "https://peer-a.example/", "headers": {"X-Api-Key": "k"}}])

        assert (await _seen_headers(args, "https://peer-a.example:443/rpc"))["x-api-key"] == "k"

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("configured", "requested"),
        [
            ("https://peer-a.example./", "https://peer-a.example/rpc"),
            ("https://peer-a.example/", "https://peer-a.example./rpc"),
        ],
        ids=["entry-has-trailing-dot", "request-has-trailing-dot"],
    )
    async def test_a_trailing_dot_on_the_host_still_matches(self, configured: str, requested: str):
        args = _a2a_httpx_client_args([{"url": configured, "headers": {"X-Api-Key": "k"}}])

        assert (await _seen_headers(args, requested))["x-api-key"] == "k"

    @pytest.mark.asyncio
    async def test_entry_without_headers_does_not_disable_others(self):
        args = _a2a_httpx_client_args([{"url": PEER_A}, {"url": PEER_B, "headers": {"X-Api-Key": "k"}}])

        assert (await _seen_headers(args, PEER_B))["x-api-key"] == "k"
        assert "x-api-key" not in await _seen_headers(args, PEER_A)

    @pytest.mark.asyncio
    async def test_env_var_references_are_resolved(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("PEER_A_KEY", "from-env")
        args = _a2a_httpx_client_args([{"url": PEER_A, "headers": {"Authorization": "Bearer ${PEER_A_KEY}"}}])

        assert (await _seen_headers(args, PEER_A))["authorization"] == "Bearer from-env"

    def test_undefined_env_var_fails_instead_of_sending_the_literal(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.delenv("MISSING_PEER_KEY", raising=False)

        with pytest.raises(ExternalServiceError):
            _a2a_httpx_client_args([{"url": PEER_A, "headers": {"Authorization": "Bearer ${MISSING_PEER_KEY}"}}])

    def test_undefined_env_var_error_names_the_entry_and_variable(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.delenv("MISSING_PEER_KEY", raising=False)

        with pytest.raises(ExternalServiceError) as raised:
            _a2a_httpx_client_args(
                [{"url": PEER_A}, {"url": PEER_B, "headers": {"Authorization": "Bearer ${MISSING_PEER_KEY}"}}]
            )

        assert "a2a_servers[1]" in str(raised.value)
        assert "MISSING_PEER_KEY" in str(raised.value)


class TestEntriesOnOneOrigin:
    """Headers are matched on scheme, host and port, so entries that share one must not disagree."""

    GATEWAY_A = "https://gateway.example/agentA"
    GATEWAY_B = "https://gateway.example/agentB"

    @pytest.mark.parametrize("swap", [False, True], ids=["a-first", "b-first"])
    def test_different_credentials_on_one_origin_are_rejected(self, swap: bool):
        entries = [
            {"url": self.GATEWAY_A, "headers": {"Authorization": "Bearer secret-a"}},
            {"url": self.GATEWAY_B, "headers": {"Authorization": "Bearer secret-b"}},
        ]
        if swap:
            entries.reverse()

        with pytest.raises(InvalidConfigurationError) as raised:
            _a2a_httpx_client_args(entries)

        assert raised.value.context["entry_indices"] == [0, 1]
        assert raised.value.config_value == "https://gateway.example:443"

    @pytest.mark.parametrize("headers_first", [True, False], ids=["headers-first", "headers-last"])
    def test_headers_against_no_headers_on_one_origin_are_rejected(self, headers_first: bool):
        entries = [{"url": self.GATEWAY_A, "headers": {"Authorization": "Bearer secret-a"}}, {"url": self.GATEWAY_B}]
        if not headers_first:
            entries.reverse()

        with pytest.raises(InvalidConfigurationError):
            _a2a_httpx_client_args(entries)

    def test_the_error_carries_no_credentials(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("GATEWAY_KEY", "env-secret-value")
        entries = [
            {"url": self.GATEWAY_A, "headers": {"Authorization": "Bearer ${GATEWAY_KEY}"}},
            {"url": "https://user:url-secret@gateway.example/agentB", "headers": {"X-Api-Key": "header-secret"}},
        ]

        with pytest.raises(InvalidConfigurationError) as raised:
            _a2a_httpx_client_args(entries)

        shown = f"{raised.value} {raised.value.context!r} {raised.value.config_value!r}"
        for secret in ("env-secret-value", "url-secret", "header-secret", "Authorization", "X-Api-Key"):
            assert secret not in shown

    def test_default_port_counts_as_the_same_origin(self):
        entries = [
            {"url": "https://gateway.example/agentA", "headers": {"X-Api-Key": "a"}},
            {"url": "https://gateway.example:443/agentB", "headers": {"X-Api-Key": "b"}},
        ]

        with pytest.raises(InvalidConfigurationError):
            _a2a_httpx_client_args(entries)

    @pytest.mark.asyncio
    async def test_equivalent_headers_after_env_substitution_and_name_case_are_allowed(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setenv("GATEWAY_KEY", "shared")
        args = _a2a_httpx_client_args(
            [
                {"url": self.GATEWAY_A, "headers": {"Authorization": "Bearer ${GATEWAY_KEY}"}},
                {"url": self.GATEWAY_B, "headers": {"authorization": "Bearer shared"}},
            ]
        )

        assert (await _seen_headers(args, self.GATEWAY_A))["authorization"] == "Bearer shared"
        assert (await _seen_headers(args, self.GATEWAY_B))["authorization"] == "Bearer shared"

    def test_a_trailing_dot_host_counts_as_the_same_origin(self):
        entries = [
            {"url": "https://gateway.example./agentA", "headers": {"X-Api-Key": "a"}},
            {"url": "https://gateway.example/agentB", "headers": {"X-Api-Key": "b"}},
        ]

        with pytest.raises(InvalidConfigurationError):
            _a2a_httpx_client_args(entries)

    def test_header_values_are_compared_exactly(self):
        entries = [
            {"url": self.GATEWAY_A, "headers": {"X-Api-Key": "Key"}},
            {"url": self.GATEWAY_B, "headers": {"X-Api-Key": "key"}},
        ]

        with pytest.raises(InvalidConfigurationError):
            _a2a_httpx_client_args(entries)

    def test_entries_without_headers_on_one_origin_are_allowed(self):
        args = _a2a_httpx_client_args([{"url": self.GATEWAY_A}, {"url": self.GATEWAY_B}])

        assert set(args) == {"verify"}

    @pytest.mark.asyncio
    async def test_different_origins_may_use_different_credentials(self):
        args = _a2a_httpx_client_args(
            [
                {"url": self.GATEWAY_A, "headers": {"X-Api-Key": "a"}},
                {"url": "https://other-gateway.example/agentB", "headers": {"X-Api-Key": "b"}},
            ]
        )

        assert (await _seen_headers(args, self.GATEWAY_A))["x-api-key"] == "a"
        assert (await _seen_headers(args, "https://other-gateway.example/agentB"))["x-api-key"] == "b"


class TestBuilderUsesPeerHeaders:
    @pytest.mark.asyncio
    async def test_builder_and_per_agent_providers_send_configured_headers(self):
        container = MagicMock()
        container.resolve.return_value = StrandsAgentConfig(
            model=AgentModelConfig(),
            a2a_servers=[{"url": PEER_A, "headers": {"Authorization": "Bearer key-a"}}],
        )
        factory = StrandsAgentFactory(container=container)
        client_args: list[dict] = []
        real_provider_cls = A2AClientToolProvider

        def record(*args, **kwargs):
            client_args.append(kwargs["httpx_client_args"])
            return real_provider_cls(*args, **kwargs)

        with (
            patch("foundry_strands_agent.factory.BedrockModel") as mock_bedrock,
            patch("foundry_strands_agent.factory.A2AClientToolProvider", side_effect=record),
            patch.object(real_provider_cls, "_discover_agent_card", autospec=True),
        ):
            mock_bedrock.return_value = MagicMock(stateful=False)
            builder = await factory.create_agent_builder()
            builder.build()

        assert len(client_args) == 2  # the builder's provider and the one built for the agent
        for args in client_args:
            # What a peer receives through a client built from the arguments the provider was given.
            assert (await _seen_headers(args, PEER_A))["authorization"] == "Bearer key-a"
            assert "authorization" not in await _seen_headers(args, PEER_B)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("entry_point", ["create_agent_builder", "create_agent"])
    async def test_conflicting_entries_fail_before_any_discovery(self, entry_point: str):
        container = MagicMock()
        container.resolve.return_value = StrandsAgentConfig(
            model=AgentModelConfig(),
            a2a_servers=[
                {"url": "https://gateway.example/agentA", "headers": {"Authorization": "Bearer secret-a"}},
                {"url": "https://gateway.example/agentB", "headers": {"Authorization": "Bearer secret-b"}},
            ],
        )
        factory = StrandsAgentFactory(container=container)

        with (
            patch("foundry_strands_agent.factory.BedrockModel") as mock_bedrock,
            patch("foundry_strands_agent.factory.A2AClientToolProvider") as provider,
        ):
            mock_bedrock.return_value = MagicMock(stateful=False)
            with pytest.raises(AgentCreationError) as raised:
                await getattr(factory, entry_point)()

        provider.assert_not_called()
        assert "a2a_servers" in str(raised.value)
        assert "entries [0, 1]" in str(raised.value)
        assert "secret-a" not in str(raised.value) and "secret-b" not in str(raised.value)
