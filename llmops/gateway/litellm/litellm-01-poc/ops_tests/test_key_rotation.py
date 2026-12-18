"""K3: 사용자에게 준 virtual key 를 바꿀 때.

오픈소스 LiteLLM 에서 /key/regenerate (기존 키를 새 값으로 바꾸고 유예 기간을 두는 기능)는
Enterprise 전용이다. 그래서 '새 키 발급 → 클라이언트 교체 → 옛 키 삭제' 순서로 바꾼다.
"""

import time

import httpx
import pytest


def works(url: str, key: str) -> int:
    """키로 /v1/models 를 불러 상태 코드를 돌려준다 (모델을 호출하지 않아 비용이 없다)."""
    return httpx.get(f"{url}/v1/models", headers={"Authorization": f"Bearer {key}"}, timeout=30).status_code


@pytest.fixture
def issue(admin):
    """테스트용 키를 발급해 (키, 별칭)을 돌려주고, 끝나면 남은 것을 지운다."""
    aliases = []

    def _issue(name: str) -> tuple[str, str]:
        alias = f"ops-test-{name}-{time.time_ns()}"
        response = admin.post("/key/generate", json={"key_alias": alias, "max_budget": 0.01})
        response.raise_for_status()
        aliases.append(alias)
        return response.json()["key"], alias

    yield _issue
    admin.post("/key/delete", json={"key_aliases": aliases})


def test_regenerate_is_enterprise_only(admin, issue):
    response = admin.post("/key/regenerate", json={"key": issue("regen")[0], "grace_period": "1h"})
    assert response.status_code != 200
    assert "Enterprise" in response.text


def test_rotate_by_issue_then_delete(admin, issue, url):
    """새 키를 발급해 둘 다 쓰다가 옛 키를 지우면, 옛 키는 바로 막히고 새 키는 계속 된다."""
    (old, old_alias), (new, _) = issue("old"), issue("new")
    assert works(url, old) == works(url, new) == 200

    admin.post("/key/delete", json={"key_aliases": [old_alias]}).raise_for_status()

    assert works(url, old) == 401
    assert works(url, new) == 200
