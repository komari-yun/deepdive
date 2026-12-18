# litellm-01-poc

LiteLLM 게이트웨이에 OpenCode 를 붙이기 전에, 게이트웨이가 스트리밍, tool calling,
멀티턴을 제대로 번역하는지 검증한다. 결과는 [RESULTS.md](RESULTS.md).

OpenCode 와 LiteLLM 을 잇는 두 방식을 같은 시나리오로 비교한다.

| | A. OpenAI 호환 | B. Anthropic 네이티브 |
|---|---|---|
| LiteLLM 엔드포인트 | `/v1/chat/completions` | `/v1/messages` |
| 포맷 변환 | Anthropic ↔ OpenAI 번역을 거침 | 거의 그대로 전달 |

## 구성

```
litellm-01-poc/
├── docker-compose.yml     # LiteLLM + Postgres
├── config.yaml            # 게이트웨이가 노출하는 모델
├── .env                   # 키 (git 제외)
├── scripts/bootstrap.sh   # 스택 기동 + virtual key 준비
├── pyproject.toml
├── gateway_tests/         # 1단계: 게이트웨이 단독 테스트
│   ├── conftest.py        # .env 읽기, 클라이언트, --direct 옵션
│   ├── helpers.py         # 프롬프트, 도구 정의, 스트림 수집, tool 루프
│   ├── openai_compat/     # A 방식 (openai SDK)
│   └── anthropic_native/  # B 방식 (anthropic SDK)
├── opencode/              # 2단계: OpenCode 연동
│   └── opencode.json      # A, B 두 provider
└── RESULTS.md
```

## 실행

`.env` 에 `LITELLM_MASTER_KEY`, `LITELLM_SALT_KEY`, `ANTHROPIC_API_KEY` 가 있어야 한다.

```bash
./scripts/bootstrap.sh     # 스택 기동, LITELLM_API_KEY 가 없으면 발급해서 .env 에 저장

uv run pytest -n 6                          # A, B 전체 (게이트웨이 경유)
uv run pytest -n 6 -k streaming             # 항목별
uv run pytest -n 6 --direct gateway_tests/anthropic_native   # B 를 Anthropic 에 직접 (기준선)
```

실제 API 를 호출하므로 비용이 든다 (전체 한 번에 1달러 미만).

`--direct` 의 용도: 같은 테스트가 직접 호출에서는 통과하고 게이트웨이를 거치면 실패하면
원인이 LiteLLM 이다.

OpenCode 가 실제로 보낸 요청은 http://localhost:4000/ui 의 Logs 에서 본다
(`config.yaml` 의 `store_prompts_in_spend_logs`).
