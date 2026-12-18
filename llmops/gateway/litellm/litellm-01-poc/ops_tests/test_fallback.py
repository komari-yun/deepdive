"""F1: 장애가 나서 게이트웨이가 다른 모델로 넘길 때 (config.yaml 의 router_settings.fallbacks).

요청에 mock_testing_* 값을 넣어 장애를 흉내 낸다. config.yaml 의
general_settings.dangerously_allow_mock_testing_request_params 가 켜져 있어야 한다 (운영에서는 끈다).
"""

from calls import ALIAS, attempted_fallbacks, attempted_retries, chat, message, served, stream_start


def test_fallback_serves_other_model(alias, messages_api, chat_api):
    """기본 모델이 실패하면 fallbacks 에 적은 모델이 대신 답하고, 클라이언트는 200 을 받는다."""
    for response in (
        message(messages_api, ALIAS, mock_testing_fallbacks=True),
        chat(chat_api, ALIAS, mock_testing_fallbacks=True),
    ):
        assert response.status_code == 200
        assert served(response) == "claude-sonnet-5-5"
        assert attempted_fallbacks(response) == 1
        # 본문의 model 이 별칭이 아니라 fallback 모델 이름으로 바뀐다.
        assert response.json()["model"] == "claude-sonnet-5-5"


def test_stream_fallback_is_invisible_in_body(alias, messages_api):
    """스트리밍에서는 fallback 이 일어나도 message_start 의 model 이 별칭 그대로다.

    OpenCode 는 항상 스트리밍하므로, 어느 모델이 답했는지는 헤더나 게이트웨이 로그로만 알 수 있다.
    """
    response, start = stream_start(messages_api, ALIAS, mock_testing_fallbacks=True)
    assert response.status_code == 200
    assert served(response) == "claude-sonnet-5-5"
    assert attempted_fallbacks(response) == 1
    assert start["model"] == ALIAS


def test_rate_limit_is_retried_on_same_model(alias, messages_api):
    """429 는 다른 모델로 넘기기 전에 같은 모델로 다시 시도한다."""
    response = message(messages_api, ALIAS, mock_testing_rate_limit_error=True)
    assert response.status_code == 200
    assert served(response) == "claude-opus-5-5"
    assert attempted_retries(response) >= 1
    assert attempted_fallbacks(response) == 0


def test_group_without_fallbacks_returns_error(messages_api):
    """fallbacks 에 없는 모델은 장애가 그대로 클라이언트에 간다."""
    response = message(messages_api, "claude-opus-5-5", mock_testing_fallbacks=True)
    assert response.status_code == 500
