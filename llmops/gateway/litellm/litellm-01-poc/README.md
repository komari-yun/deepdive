# litellm-01-poc

LiteLLM 게이트웨이에 OpenCode 를 붙이기 전에, 게이트웨이가 스트리밍, tool calling,
멀티턴을 제대로 번역하는지 검증한다. 그다음 게이트웨이 뒤에서 모델과 키를 바꿀 때
운영상 무엇을 조심해야 하는지 본다. 결과는 [RESULTS.md](RESULTS.md).

1. 게이트웨이 단독 테스트 (`gateway_tests/`)
2. OpenCode 연동 (`opencode/run.sh`)
3. 모델, 키, 제공자 교체와 장애 전환 (`ops_tests/`, `opencode/swap_session.sh`, `opencode/provider_swap.sh`, `scripts/`)

OpenCode 와 LiteLLM 을 잇는 두 방식을 같은 시나리오로 비교한다.

| | A. OpenAI 호환 | B. Anthropic 네이티브 |
|---|---|---|
| LiteLLM 엔드포인트 | `/v1/chat/completions` | `/v1/messages` |
| 포맷 변환 | Anthropic ↔ OpenAI 번역을 거침 | 거의 그대로 전달 |

## 구성

```
litellm-01-poc/
├── docker-compose.yml     # LiteLLM + Postgres
├── config.yaml            # 게이트웨이가 노출하는 모델, fallback
├── .env                   # 키 (git 제외)
├── scripts/
│   ├── bootstrap.sh           # 스택 기동 + virtual key 준비
│   ├── swap_model.py          # 별칭 claude 가 가리키는 모델 바꾸기 (재시작 없이)
│   └── probe_config_edit.sh   # 실행 중 config.yaml 을 고치면 생기는 문제 재현
├── pyproject.toml
├── gateway_tests/         # 1단계: 게이트웨이 단독 테스트
│   ├── conftest.py        # .env 읽기, 클라이언트, --direct 옵션
│   ├── helpers.py         # 프롬프트, 도구 정의, 스트림 수집, tool 루프
│   ├── openai_compat/     # A 방식 (openai SDK)
│   └── anthropic_native/  # B 방식 (anthropic SDK)
├── ops_tests/             # 3단계: 모델 교체, fallback, 키 (게이트웨이 상태를 바꿈)
├── opencode/              # 2, 3단계: OpenCode 연동
│   ├── opencode.json      # A, B 두 provider (OpenCode 2.x 형식)
│   ├── sample-repo/       # 테스트 1개가 실패하는 작은 프로젝트
│   ├── scenarios.md       # 시나리오와 통과 기준
│   ├── run.sh             # 2단계 시나리오 실행 + 통과 여부 확인
│   ├── swap_session.sh    # 3단계: 세션 도중 모델 교체, 틀린 키
│   ├── provider_swap.sh   # 3단계: 세션 도중 제공자 교체 (Claude ↔ Gemini)
│   ├── lib.sh             # 두 스크립트가 같이 쓰는 함수
│   └── inspect_logs.py    # LiteLLM 요청 로그 요약 (캐시, thinking, 실제 모델)
└── RESULTS.md
```

## 실행

`.env` 에 `LITELLM_MASTER_KEY`, `LITELLM_SALT_KEY`, `ANTHROPIC_API_KEY` 가 있어야 한다.
제공자 교체(3단계)를 하려면 `GEMINI_API_KEY` 도 넣는다.

```bash
./scripts/bootstrap.sh     # 스택 기동, LITELLM_API_KEY 가 없으면 발급해서 .env 에 저장

uv run pytest -n 6                          # A, B 전체 (게이트웨이 경유)
uv run pytest -n 6 -k streaming             # 항목별
uv run pytest -n 6 --direct gateway_tests/anthropic_native   # B 를 Anthropic 에 직접 (기준선)
```

실제 API 를 호출하므로 비용이 든다 (전체 한 번에 1달러 미만).

OpenCode 연동 (OpenCode 2.x 필요: `brew install opencode`):

```bash
./opencode/run.sh                     # A, B 두 방식으로 시나리오 실행, 끝나면 로그 요약
./opencode/run.sh litellm-anthropic   # 한 방식만
```

시나리오를 돌리는 동안 OpenCode 는 임시 폴더에서 파일 수정과 명령 실행을 자동 승인한다(`--auto`).
작업 폴더 밖 접근과 웹 검색은 `opencode.json` 에서 막아 두었다.

모델, 키 교체 (3단계). 별칭과 키를 바꾸므로 -n 없이, 다른 테스트와 동시에 돌리지 않는다:

```bash
uv run pytest ops_tests                     # 모델 교체, fallback, 틀린 키, 키 교체
MODEL=claude-sonnet-5-5 uv run pytest -n 6  # 1단계 테스트를 다른 모델로 (M3)
./opencode/swap_session.sh                  # OpenCode 세션 도중 모델 교체
./opencode/provider_swap.sh litellm-openai  # OpenCode 세션 도중 제공자 교체 (Gemini 요청 3번)
./scripts/probe_config_edit.sh              # config.yaml 을 실행 중에 고치면? (끝나면 재시작)
uv run python scripts/swap_model.py claude-sonnet-5-5   # 별칭 claude 를 직접 바꾸기
uv run python scripts/swap_model.py gemini/gemini-3.5-flash --alias agent   # 다른 제공자로
```

`ops_tests` 는 `config.yaml` 의 `dangerously_allow_mock_testing_request_params` 가 켜져 있어야 한다
(장애를 흉내 내는 요청 값을 받게 하는 설정, 운영에서는 끈다).

`--direct` 의 용도: 같은 테스트가 직접 호출에서는 통과하고 게이트웨이를 거치면 실패하면
원인이 LiteLLM 이다.

OpenCode 가 실제로 보낸 요청은 http://localhost:4000/ui 의 Logs 에서 본다
(`config.yaml` 의 `store_prompts_in_spend_logs`).
