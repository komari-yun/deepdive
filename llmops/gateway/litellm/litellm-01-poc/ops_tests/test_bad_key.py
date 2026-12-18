"""K1: 키가 틀렸을 때.

- 업스트림(Anthropic) 키: config.yaml 의 claude-badkey 는 일부러 틀린 키를 쓰고,
  fallbacks 에 claude-sonnet-5-5 가 있다.
- 클라이언트(virtual) 키: 게이트웨이에 없는 키.
"""

import time

import httpx
from calls import attempted_fallbacks, message, served


def test_upstream_auth_error_is_hidden_by_fallback(messages_api):
    """업스트림 키가 틀려도 fallback 이 있으면 클라이언트는 200 을 받는다.

    401 도 fallback 대상이라, 키가 만료되거나 잘못 바뀌어도 다른 모델이 조용히 대신 답한다.
    헤더(x-litellm-attempted-fallbacks)와 게이트웨이 로그에만 흔적이 남는다.
    """
    response = message(messages_api, "claude-badkey")
    assert response.status_code == 200
    assert served(response) == "claude-sonnet-5-5"
    assert attempted_fallbacks(response) == 1


def test_auth_error_then_cooldown_looks_like_rate_limit(messages_api):
    """fallback 을 끄면 401 이 보인다. 하지만 실패한 경로는 몇 초 동안 쉬게 되고(cooldown),
    그동안의 요청은 401 이 아니라 429 'No deployments available' 을 받는다.

    키 문제가 rate limit 처럼 보이므로, 게이트웨이의 429 는 메시지까지 보고 구분해야 한다.
    """

    def attempt():
        return message(messages_api, "claude-badkey", disable_fallbacks=True)

    deadline = time.monotonic() + 20
    while (first := attempt()).status_code == 429 and time.monotonic() < deadline:
        time.sleep(1)  # 앞 테스트가 만든 cooldown 이 끝나길 기다린다
    assert first.status_code == 401
    assert first.json()["error"]["type"] == "authentication_error"

    second = attempt()
    assert second.status_code == 429
    assert "cooldown" in second.json()["error"]["message"]


def test_invalid_client_key_is_rejected_at_gateway(url):
    """게이트웨이에 없는 virtual key 는 Anthropic 까지 가지 않고 게이트웨이가 401 로 막는다."""
    headers = {"x-api-key": "sk-not-a-real-virtual-key", "anthropic-version": "2023-06-01"}
    with httpx.Client(base_url=url, headers=headers, timeout=60) as client:
        response = message(client, "claude-opus-5-5")
    assert response.status_code == 401
    assert response.json()["error"]["type"] == "authentication_error"
