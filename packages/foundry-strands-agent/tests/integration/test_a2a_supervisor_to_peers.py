# Copyright 2026 Booz Allen Hamilton Inc.
# SPDX-License-Identifier: Apache-2.0
"""A supervisor reaches authenticated A2A peers with the headers configured on ``a2a_servers``.

Two real A2A servers (strands' ``A2AServer`` behind uvicorn) each require their own bearer key on
everything except the agent card, like a ``strands-base-agent`` peer. A supervisor built by the
real ``StrandsAgentFactory`` is configured with ``a2a_servers`` entries carrying those keys, and a
fake model makes it delegate to each peer through the real ``A2AClientToolProvider``. The tests
assert what each peer received on the wire, so they need no AWS account and no real model.
"""

import asyncio
import json
import socket
import threading
import time
from collections.abc import AsyncIterator, Iterator
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
import uvicorn
from strands import Agent
from strands.models import Model
from strands.multiagent.a2a import A2AServer

from foundry_agent_core import AgentCreationError
from foundry_strands_agent.config.models import AgentModelConfig, StrandsAgentConfig
from foundry_strands_agent.factory import StrandsAgentFactory

_CARD_PREFIX = "/.well-known/"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class _FixedAnswerModel(Model):
    """Answers every prompt with a fixed text."""

    def __init__(self, text: str) -> None:
        self._text = text

    def update_config(self, **model_config: Any) -> None:
        pass

    def get_config(self) -> dict[str, Any]:
        return {}

    async def structured_output(self, *args: Any, **kwargs: Any):  # pragma: no cover - unused
        raise NotImplementedError
        yield {}

    async def stream(self, messages, tool_specs=None, system_prompt=None, **kwargs: Any) -> AsyncIterator[Any]:
        yield {"messageStart": {"role": "assistant"}}
        yield {"contentBlockStart": {"start": {}}}
        yield {"contentBlockDelta": {"delta": {"text": self._text}}}
        yield {"contentBlockStop": {}}
        yield {"messageStop": {"stopReason": "end_turn"}}


class _DelegatingModel(Model):
    """Sends one message to each peer URL through ``a2a_send_message``, then reports every tool result."""

    def __init__(self, peer_urls: list[str]) -> None:
        self._peer_urls = peer_urls

    def update_config(self, **model_config: Any) -> None:
        pass

    def get_config(self) -> dict[str, Any]:
        return {}

    async def structured_output(self, *args: Any, **kwargs: Any):  # pragma: no cover - unused
        raise NotImplementedError
        yield {}

    async def stream(self, messages, tool_specs=None, system_prompt=None, **kwargs: Any) -> AsyncIterator[Any]:
        results = [
            block["toolResult"] for message in messages for block in message.get("content", []) if "toolResult" in block
        ]
        yield {"messageStart": {"role": "assistant"}}
        if len(results) < len(self._peer_urls):
            url = self._peer_urls[len(results)]
            yield {
                "contentBlockStart": {
                    "start": {"toolUse": {"toolUseId": f"call-{len(results)}", "name": "a2a_send_message"}}
                }
            }
            yield {
                "contentBlockDelta": {
                    "delta": {"toolUse": {"input": json.dumps({"message_text": "hello", "target_agent_url": url})}}
                }
            }
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "tool_use"}}
            return
        text = " | ".join(part.get("text", "") for result in results for part in result["content"])
        yield {"contentBlockStart": {"start": {}}}
        yield {"contentBlockDelta": {"delta": {"text": text}}}
        yield {"contentBlockStop": {}}
        yield {"messageStop": {"stopReason": "end_turn"}}


class _BearerPeer:
    """An A2A server that needs ``Authorization: Bearer <key>`` on everything but the agent card.

    ``seen`` records ``(method, path, authorization, status)`` for every request, so a test can
    assert what the peer received and what it answered.
    """

    def __init__(self, name: str, key: str) -> None:
        self.name = name
        self.key = key
        self.port = _free_port()
        self.url = f"http://127.0.0.1:{self.port}/"
        self.seen: list[tuple[str, str, str, int]] = []
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None

    @property
    def answer(self) -> str:
        return f"answer from {self.name}"

    def _guard(self, app: Any) -> Any:
        async def guarded(scope: dict, receive: Any, send: Any) -> None:
            if scope["type"] != "http":
                await app(scope, receive, send)
                return
            authorization = dict(scope["headers"]).get(b"authorization", b"").decode()
            allowed = scope["path"].startswith(_CARD_PREFIX) or authorization == f"Bearer {self.key}"
            self.seen.append((scope["method"], scope["path"], authorization, 200 if allowed else 401))
            if allowed:
                await app(scope, receive, send)
                return
            await send({"type": "http.response.start", "status": 401, "headers": [(b"content-type", b"text/plain")]})
            await send({"type": "http.response.body", "body": b"unauthorized"})

        return guarded

    def start(self) -> None:
        agent = Agent(
            model=_FixedAnswerModel(self.answer), name=self.name, description=f"Peer {self.name}", callback_handler=None
        )
        a2a = A2AServer(agent_factory=lambda _context_id: agent, host="127.0.0.1", port=self.port, http_url=self.url)
        config = uvicorn.Config(
            self._guard(a2a.to_starlette_app()), host="127.0.0.1", port=self.port, log_level="error"
        )
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self._thread.start()
        deadline = time.monotonic() + 15
        while not self._server.started:
            if time.monotonic() > deadline:
                raise RuntimeError(f"peer {self.name} did not start")
            time.sleep(0.05)

    def stop(self) -> None:
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=10)

    @property
    def message_sends(self) -> list[tuple[str, str, str, int]]:
        """The requests that are not agent-card discovery."""
        return [entry for entry in self.seen if not entry[1].startswith(_CARD_PREFIX)]


@pytest.fixture
def peers() -> Iterator[tuple[_BearerPeer, _BearerPeer]]:
    peer_a, peer_b = _BearerPeer("peer-a", "key-for-a"), _BearerPeer("peer-b", "key-for-b")
    peer_a.start()
    peer_b.start()
    yield peer_a, peer_b
    peer_a.stop()
    peer_b.stop()


async def _ask_supervisor(a2a_servers: list[dict[str, Any]], peer_urls: list[str]) -> str:
    """Build a supervisor with the real factory and a delegating fake model, and return its answer."""
    container = MagicMock()
    container.resolve.return_value = StrandsAgentConfig(
        model=AgentModelConfig(),
        a2a_servers=a2a_servers,
        allow_insecure_credentialed_endpoints=True,  # the peers are local http
    )
    factory = StrandsAgentFactory(container=container)
    with patch("foundry_strands_agent.factory.BedrockModel", return_value=_DelegatingModel(peer_urls)):
        builder = await factory.create_agent_builder()
        agent = builder.build()
    agent.callback_handler = lambda **_: None
    result = await asyncio.wait_for(agent.invoke_async("delegate to both peers"), timeout=60)
    return str(result)


@pytest.mark.asyncio
async def test_supervisor_delegates_to_two_authenticated_peers(
    peers: tuple[_BearerPeer, _BearerPeer], monkeypatch: pytest.MonkeyPatch
) -> None:
    peer_a, peer_b = peers
    monkeypatch.setenv("PEER_A_KEY", peer_a.key)
    monkeypatch.setenv("PEER_B_KEY", peer_b.key)

    answer = await _ask_supervisor(
        [
            {"url": peer_a.url, "headers": {"Authorization": "Bearer ${PEER_A_KEY}"}},
            {"url": peer_b.url, "headers": {"Authorization": "Bearer ${PEER_B_KEY}"}},
        ],
        [peer_a.url, peer_b.url],
    )

    assert peer_a.answer in answer and peer_b.answer in answer, answer
    for peer in peers:
        assert peer.message_sends, f"{peer.name} never received a message"
        # Each peer saw only its own key, on every request that was not agent-card discovery, and never a 401.
        assert {entry[2] for entry in peer.message_sends} == {f"Bearer {peer.key}"}
        assert {entry[3] for entry in peer.seen} == {200}


@pytest.mark.asyncio
async def test_without_configured_headers_the_peers_answer_401(peers: tuple[_BearerPeer, _BearerPeer]) -> None:
    """The control: the peers really enforce the key, so the passing test above proves the headers are sent."""
    peer_a, peer_b = peers

    answer = await _ask_supervisor([{"url": peer_a.url}, {"url": peer_b.url}], [peer_a.url, peer_b.url])

    assert peer_a.answer not in answer and peer_b.answer not in answer, answer
    for peer in peers:
        assert peer.message_sends
        assert {entry[3] for entry in peer.message_sends} == {401}


@pytest.mark.asyncio
async def test_one_peer_keyed_and_one_open_origin_gets_no_credential_of_the_other(
    peers: tuple[_BearerPeer, _BearerPeer], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only peer A has a key configured: peer B is a different origin and must receive none."""
    peer_a, peer_b = peers
    monkeypatch.setenv("PEER_A_KEY", peer_a.key)

    await _ask_supervisor(
        [{"url": peer_a.url, "headers": {"Authorization": "Bearer ${PEER_A_KEY}"}}, {"url": peer_b.url}],
        [peer_a.url, peer_b.url],
    )

    assert {entry[2] for entry in peer_a.message_sends} == {f"Bearer {peer_a.key}"}
    assert {entry[2] for entry in peer_b.seen} == {""}


@pytest.mark.asyncio
async def test_two_keys_for_one_origin_fail_before_any_request(peers: tuple[_BearerPeer, _BearerPeer]) -> None:
    peer_a, _ = peers

    with pytest.raises(AgentCreationError) as raised:
        await _ask_supervisor(
            [
                {"url": peer_a.url, "headers": {"Authorization": "Bearer one"}},
                {"url": f"{peer_a.url}other", "headers": {"Authorization": "Bearer two"}},
            ],
            [peer_a.url],
        )

    assert "entries [0, 1]" in str(raised.value)
    assert "Bearer one" not in str(raised.value) and "Bearer two" not in str(raised.value)
    assert peer_a.seen == []
