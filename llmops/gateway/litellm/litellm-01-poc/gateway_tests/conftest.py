"""게이트웨이 단독 테스트 공용 설정.

키는 ../.env 에서 읽는다 (환경 변수가 있으면 그쪽이 우선).
  LITELLM_API_KEY   게이트웨이 호출용 virtual key
  ANTHROPIC_API_KEY --direct 로 Anthropic API를 직접 부를 때만 사용
  LITELLM_URL       기본값 http://localhost:4000
  MODEL             기본값 claude-opus-5-5

--direct 를 주면 B 방식(anthropic_native) 테스트를 게이트웨이 대신 Anthropic API로
보낸다. 같은 테스트가 직접 호출에서는 통과하고 게이트웨이를 거치면 실패하면
원인이 LiteLLM 이라는 뜻이다. A 방식 테스트는 게이트웨이 전용이라 건너뛴다.
"""

import os
from pathlib import Path

import anthropic
import openai
import pytest
from dotenv import dotenv_values

ENV = {**dotenv_values(Path(__file__).parents[1] / ".env"), **os.environ}
TIMEOUT = 180.0


def setting(name: str, default: str | None = None) -> str:
    value = ENV.get(name) or default
    if not value:
        pytest.exit(f"{name} 이 없습니다 (.env 또는 환경 변수)", returncode=2)
    return value


def pytest_addoption(parser):
    parser.addoption(
        "--direct",
        action="store_true",
        help="B 방식 테스트를 LiteLLM 대신 Anthropic API로 직접 보낸다",
    )


@pytest.fixture(scope="session")
def direct(request) -> bool:
    return request.config.getoption("--direct")


@pytest.fixture(scope="session")
def gateway_url() -> str:
    return setting("LITELLM_URL", "http://localhost:4000").rstrip("/")


@pytest.fixture(scope="session")
def gateway_key() -> str:
    return setting("LITELLM_API_KEY")


@pytest.fixture(scope="session")
def model() -> str:
    return setting("MODEL", "claude-opus-5-5")


@pytest.fixture(scope="session")
def openai_client(gateway_url, gateway_key) -> openai.OpenAI:
    return openai.OpenAI(base_url=f"{gateway_url}/v1", api_key=gateway_key, timeout=TIMEOUT)


@pytest.fixture(scope="session")
def anthropic_target(direct, gateway_url, gateway_key) -> tuple[str, str]:
    """B 방식이 보낼 (base_url, api_key). SDK가 뒤에 /v1/messages 를 붙인다."""
    if direct:
        return "https://api.anthropic.com", setting("ANTHROPIC_API_KEY")
    return gateway_url, gateway_key


@pytest.fixture(scope="session")
def anthropic_client(anthropic_target) -> anthropic.Anthropic:
    base_url, api_key = anthropic_target
    # api_key 는 x-api-key 헤더로 간다. OpenCode의 @ai-sdk/anthropic 도 같은 헤더를 쓴다.
    return anthropic.Anthropic(base_url=base_url, api_key=api_key, timeout=TIMEOUT)
