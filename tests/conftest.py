"""Shared mock-hub fixtures. No live network."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from fusion_build.hub_client import HubClient, make_testclient_transport
from fusion_build.jobs import reset_default_job_store
from fusion_build.hypothesis import reset_default_hypothesis_store
from fusion_build.mock_hub import MOCK_TOKENS, MockHubState, create_mock_hub


@pytest.fixture
def mock_hub_state() -> MockHubState:
    return MockHubState()


@pytest.fixture
def mock_hub(mock_hub_state: MockHubState) -> TestClient:
    return TestClient(create_mock_hub(mock_hub_state))


@pytest.fixture
def fusion_client(mock_hub: TestClient) -> HubClient:
    return HubClient(
        token=MOCK_TOKENS["fusion-node1"],
        agent_id="fusion-node1",
        base_url="http://mock-hub",
        transport=make_testclient_transport(mock_hub),
    )


@pytest.fixture(autouse=True)
def _reset_stores() -> None:
    reset_default_job_store()
    reset_default_hypothesis_store()
