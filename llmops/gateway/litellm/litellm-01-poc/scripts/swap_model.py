"""게이트웨이 별칭(기본 `claude`)이 가리키는 실제 모델을 바꾼다. 재시작 없이 바로 반영된다.

    uv run python scripts/swap_model.py                                  # 지금 가리키는 모델
    uv run python scripts/swap_model.py claude-sonnet-5-5                # claude → Anthropic 모델
    uv run python scripts/swap_model.py gemini/gemini-3.8-flash --alias agent   # 다른 제공자로

대상은 LiteLLM 모델 이름(`제공자/모델`)이다. 제공자를 빼면 anthropic 으로 본다.
제공자마다 쓰는 키(.env)는 KEYS 에 있다.

별칭은 config.yaml 이 아니라 DB 에 둔다 (config.yaml 의 general_settings.store_model_in_db).
config.yaml 의 모델은 재시작해야 바뀌고, 실행 중에 파일을 고치면 그 모델이 사라진다
(scripts/probe_config_edit.sh).

별칭이 없으면 만들고(/model/new), 있으면 그 deployment 의 모델과 키만 바꾼다
(PATCH /model/{id}/update). 지웠다가 다시 만들면 그 사이의 요청은 '없는 모델' 400 으로 실패한다.
"""

import argparse
from pathlib import Path

import httpx
from dotenv import dotenv_values

POC = Path(__file__).resolve().parents[1]
URL = "http://localhost:4000"
# 제공자 → 게이트웨이 컨테이너에 넘긴 키 환경 변수 (docker-compose.yml)
KEYS = {"anthropic": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY"}


def admin_client() -> httpx.Client:
    key = dotenv_values(POC / ".env")["LITELLM_MASTER_KEY"]
    return httpx.Client(base_url=URL, headers={"Authorization": f"Bearer {key}"}, timeout=60)


def deployments(client: httpx.Client, alias: str) -> list[dict]:
    data = client.get("/model/info").raise_for_status().json()["data"]
    return [m for m in data if m["model_name"] == alias]


def current(client: httpx.Client, alias: str) -> str | None:
    """alias 가 가리키는 LiteLLM 모델 이름 (예: anthropic/claude-opus-5-5)."""
    found = deployments(client, alias)
    return found[0]["litellm_params"]["model"] if found else None


def litellm_params(target: str) -> dict:
    model = target if "/" in target else f"anthropic/{target}"
    provider = model.split("/", 1)[0]
    if provider not in KEYS:
        raise SystemExit(f"{provider} 의 키를 모른다. KEYS 에 추가하세요.")
    return {"model": model, "api_key": f"os.environ/{KEYS[provider]}"}


def point(client: httpx.Client, alias: str, target: str) -> None:
    """alias 가 target 모델을 가리키게 한다."""
    params = litellm_params(target)
    found = deployments(client, alias)
    if len(found) > 1:
        raise SystemExit(f"{alias} 에 deployment 가 {len(found)}개 있다. 하나만 남기고 다시 실행하세요.")
    if found:
        model_id = found[0]["model_info"]["id"]
        client.patch(f"/model/{model_id}/update", json={"litellm_params": params}).raise_for_status()
    else:
        client.post("/model/new", json={"model_name": alias, "litellm_params": params}).raise_for_status()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("target", nargs="?", help="바꿀 모델 (예: claude-sonnet-5-5, gemini/gemini-3.8-flash)")
    parser.add_argument("--alias", default="claude")
    args = parser.parse_args()
    with admin_client() as client:
        if args.target:
            point(client, args.alias, args.target)
        print(f"{args.alias} → {current(client, args.alias) or '(없음)'}")


if __name__ == "__main__":
    main()
