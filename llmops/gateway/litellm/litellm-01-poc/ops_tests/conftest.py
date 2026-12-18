"""3단계 공용 설정: 게이트웨이 뒤에서 모델과 키를 바꿀 때 무엇이 깨지는지 본다.

    uv run pytest ops_tests

별칭 `claude` 와 virtual key 같은 게이트웨이 상태를 바꾸는 테스트라서 -n 없이 하나씩 돌린다.
.env 의 LITELLM_MASTER_KEY(관리용)와 LITELLM_API_KEY(호출용)를 쓴다.
"""

import os
from pathlib import Path

import httpx
import pytest
import swap_model
from calls import ALIAS
from dotenv import dotenv_values

ENV = {**dotenv_values(Path(__file__).parents[1] / ".env"), **os.environ}
URL = (ENV.get("LITELLM_URL") or "http://localhost:4000").rstrip("/")
TIMEOUT = 300.0


@pytest.fixture(scope="session", autouse=True)
def one_at_a_time():
    if os.environ.get("PYTEST_XDIST_WORKER"):
        pytest.exit("ops_tests 는 게이트웨이 상태를 바꾸므로 -n 없이 돌린다", returncode=2)


@pytest.fixture(scope="session")
def url() -> str:
    return URL


@pytest.fixture(scope="session")
def admin():
    """master key 로 모델과 키를 관리하는 클라이언트."""
    headers = {"Authorization": f"Bearer {ENV['LITELLM_MASTER_KEY']}"}
    with httpx.Client(base_url=URL, headers=headers, timeout=60) as client:
        yield client


@pytest.fixture(scope="session")
def messages_api():
    """B 방식 (/v1/messages). OpenCode 의 @ai-sdk/anthropic 처럼 x-api-key 로 인증한다."""
    headers = {"x-api-key": ENV["LITELLM_API_KEY"], "anthropic-version": "2023-06-01"}
    with httpx.Client(base_url=URL, headers=headers, timeout=TIMEOUT) as client:
        yield client


@pytest.fixture(scope="session")
def chat_api():
    """A 방식 (/v1/chat/completions)."""
    headers = {"Authorization": f"Bearer {ENV['LITELLM_API_KEY']}"}
    with httpx.Client(base_url=URL, headers=headers, timeout=TIMEOUT) as client:
        yield client


@pytest.fixture
def alias(admin):
    """별칭 claude 를 Opus 5.5 에 둔 채로 시작하고, 테스트가 끝나면 되돌린다.

    테스트 안에서는 alias("claude-sonnet-5-5") 처럼 불러 별칭이 가리키는 모델을 바꾼다.
    """
    swap_model.point(admin, ALIAS, "claude-opus-5-5")
    yield lambda target: swap_model.point(admin, ALIAS, target)
    swap_model.point(admin, ALIAS, "claude-opus-5-5")
