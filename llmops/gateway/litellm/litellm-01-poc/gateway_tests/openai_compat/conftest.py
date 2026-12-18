import pytest


@pytest.fixture(autouse=True)
def _gateway_only(direct):
    # /v1/chat/completions 는 LiteLLM 이 만든 번역 계층이라 직접 호출로 비교할 대상이 없다.
    if direct:
        pytest.skip("A 방식은 게이트웨이 전용")
