# 결과

- 날짜: 2026-12-18
- LiteLLM `v1.114.0`, 모델 `claude-opus-5-5` (3단계는 `claude-sonnet-5-5`, `claude-haiku-5-5`, Gemini 도)
- SDK: anthropic 2.22.0, openai 3.72.0

## 1단계: 게이트웨이 단독 테스트

| 항목 | A: OpenAI 호환 | B: Anthropic 네이티브 | B 직접 호출 (기준) |
|---|---|---|---|
| 기본 호출, system 프롬프트 | 통과 | 통과 | 통과 |
| 스트리밍 (텍스트 조각, 사용량) | 통과 | 통과 | 통과 |
| SSE wire 형식 | 통과 (`[DONE]` 으로 끝남) | 통과 (이벤트 순서 유지) | 통과 |
| tool calling (일반, 스트리밍) | 통과 | 통과 | 통과 |
| 병렬 tool calling (스트리밍) | 통과 (index 별 구분) | 통과 | 통과 |
| 멀티턴 tool 루프 | 통과 | 통과 | 통과 |
| 직접 만든 대화 기록 참조 | 통과 | 통과 | 통과 |
| thinking 블록 노출 | 통과 (`thinking_blocks` 확장 필드) | 통과 (`display` 전달됨) | 통과 |
| thinking 포함 tool 멀티턴 | 통과 | 통과 | 통과 |
| thinking 뺀 tool 멀티턴 (OpenCode 방식) | 통과 | 통과 | 통과 |
| effort 조절 | 통과 (`reasoning_effort`, 변환 내용 미확인) | 통과 (`output_config.effort`) | 통과 |

게이트웨이 경유 26개, 직접 호출 13개 모두 통과.

### 발견한 것

1. **단순 조회는 thinking 없이 바로 도구를 부른다.** "서울과 부산 중 더 따뜻한 곳" 같은 프롬프트는
   effort=high 에서도 tool 턴에 thinking 블록이 없었다 (직접 호출 6/6). 그래서 thinking 이 낀
   tool 멀티턴을 시험하려면 도구 인자를 정하기 전에 추론이 필요한 프롬프트(`THINK_THEN_TOOL`)를
   써야 했다. 이 프롬프트는 tool 턴에 thinking 이 3/3 나왔다.
2. **thinking 블록을 빼고 돌려보내도 지금은 400 이 나지 않는다.** 직접 호출도 같다. 다만
   - 모델이 앞 턴에서 한 추론이 다음 턴으로 이어지지 않고,
   - Opus 5.5 는 대화 기록 수정 여부를 검사하는데, 문서상 이 검사는 400 을 낼 수도 있다고 되어 있다.

   그래서 OpenCode 를 A 방식으로 붙였을 때 남는 위험으로 둔다. B 방식은 thinking 블록을 그대로
   돌려보내므로 이 문제가 없다. (2단계에서 OpenCode 가 B 방식에 이 검사용 옵션까지 보내는 것을 확인)
3. **A 방식에서 thinking 은 LiteLLM 전용 필드로만 온다** (`thinking_blocks`, `reasoning_content`).
   표준 OpenAI 클라이언트는 이 필드를 모른다.

### 아직 확인하지 않은 것

- `reasoning_effort` 가 Anthropic 쪽에서 실제로 어떤 값이 되는지 (LiteLLM 디버그 로그로 확인 필요)
- ~~에러 (잘못된 키, 없는 모델, rate limit) 가 클라이언트에 어떻게 보이는지~~ → 3단계에서 확인

## 2단계: OpenCode 연동

- OpenCode 2.5.1 (Homebrew), `./opencode/run.sh` 로 실행. 시나리오는 [opencode/scenarios.md](opencode/scenarios.md)
- 요청 내용은 `opencode/inspect_logs.py` 가 LiteLLM 요청 로그에서 모은다

| 시나리오 | A: OpenAI 호환 | B: Anthropic 네이티브 |
|---|---|---|
| s1 단순 질문 | 통과 | 통과 |
| s2 파일 읽기 | 통과 (grep) | 통과 (glob, grep) |
| s3 실패 테스트 고치기 | 통과 (read, shell×2, edit) | 통과 (read, shell×2, edit) |
| s4 기억만으로 후속 답변 | 통과 | 통과 |

LiteLLM 요청 로그로 본 것 (시나리오 4개 합계):

| | A | B |
|---|---|---|
| LLM 요청 수 | 7 | 8 |
| 스트리밍 | 모두 | 모두 |
| 실패 | 0 | 0 |
| 입력 중 prompt cache 에서 읽은 비율 | 0% | 첫 요청 45%, 이후 97~99% |
| 비용 (LiteLLM 집계) | $0.35 | $0.08 |
| 이전 thinking 을 다음 요청에 돌려보냄 | 안 함 | 함 |

### 발견한 것

1. **A 방식은 prompt caching 이 전혀 안 된다.** OpenCode 의 OpenAI 호환 provider 는 `cache_control` 을
   보내지 않고, LiteLLM 도 기본으로는 넣지 않는다. 요청마다 약 11K 토큰(시스템 프롬프트와 도구 10개)을
   정가로 다시 낸다. 같은 시나리오에서 비용이 4.3배였다. LiteLLM 에는 게이트웨이 쪽에서 캐시 지점을 넣는
   설정(`cache_control_injection_points`)이 있지만 아직 시험하지 않았다.
2. **B 방식에서 OpenCode 는 thinking 기록 검사에 스스로 대비한다.** 매 요청에
   `thinking: {type: "adaptive", block_binding: {prefix_mismatch_behavior: "drop_block"}}` 을 보낸다.
   검사에 걸리면 400 대신 그 thinking 블록만 버리라는 뜻이다. 그리고 thinking 이 나온 응답은
   다음 요청에 그대로 돌려보냈다.
3. **A 방식은 thinking 을 한 번도 돌려보내지 않았다** (1단계 예상과 같음).
4. OpenCode 요청 하나의 기본 입력이 약 11K 토큰이다. 시스템 프롬프트와 도구 10개
   (edit, glob, grep, question, read, shell, skill, subagent, write, execute).
5. `opencode run --format json` 은 완성된 텍스트 단위로 출력한다. 스트리밍 여부는 LiteLLM 로그의
   `stream: true` 로 확인했다.
6. OpenCode 2.x 는 기본적으로 백그라운드 서비스에 붙는다. 실행마다 다른 설정과 키를 주려면
   `--standalone` 이 필요하다. 설정 형식도 바뀌었다 (`provider`/`npm`/`options` →
   `providers`/`package`/`settings`, 옛 형식도 읽는다).

### 지금까지의 결론

OpenCode 로 Claude 를 쓸 때는 **B 방식(`/v1/messages`)** 을 권장한다. 기능은 두 방식 모두 동작하지만,
A 방식은 prompt cache 가 없어 비용이 4배 이상이고 thinking 을 다음 턴으로 이어 가지 못한다.

### 아직 확인하지 않은 것

- A 방식에 게이트웨이 쪽 캐시 지점 넣기 (`cache_control_injection_points`)
- thinking 이 많이 나오는 어려운 작업 (이번 시나리오에서는 thinking 이 거의 나오지 않았다)
- 긴 세션에서 compaction
- rate limit 이 OpenCode 화면에 어떻게 보이는지 (틀린 키는 3단계에서 확인)

## 3단계: 모델, 키 교체 (운영 주의점)

LiteLLM 을 쓰는 이유 중 하나는 클라이언트 설정을 그대로 두고 게이트웨이 뒤의 모델과 키를 바꿀 수 있다는 것이다.
이 단계는 그때 무엇이 깨지는지 본다. K2(다른 workspace 키로 교체)는 뺐다.
제공자 교체(Claude ↔ Gemini)는 Gemini 무료 등급 키로 따로 시험했다 (아래 '제공자 교체').

- `uv run pytest ops_tests`: 13개 통과 (별칭 교체, fallback, 틀린 키, virtual key 교체)
- `./opencode/swap_session.sh`: 6개 통과 (OpenCode 세션 도중 모델 교체, 틀린 키)
- `./scripts/probe_config_edit.sh`: 실행 중 config.yaml 수정 문제 재현
- `MODEL=claude-sonnet-5-5 uv run pytest -n 6` (Haiku 도): 1단계 테스트를 다른 모델로

클라이언트는 별칭 `claude` 만 부르고, 별칭이 가리키는 모델은 `scripts/swap_model.py` 로 바꾼다.

| # | 바꾼 것 | 결과 | 운영상 의미 |
|---|---|---|---|
| M1 | 대화 도중 Opus 5.5 → Sonnet 5.5 | 400 없이 이어짐. Opus 의 thinking 은 API 가 에러 없이 버림 (`input_transformations` 의 `model_binding_mismatch`). 대화 캐시는 처음부터 다시 씀 | 교체 직후 요청은 비싸고, 앞 턴의 추론이 이어지지 않는다 |
| M2 | 다시 Opus 5.5 | Opus 캐시를 다시 읽음 (OpenCode 97%). 기록 속 thinking 도 버려지지 않음 | 캐시가 살아 있는 동안(기본 5분) 돌아오면 손실이 적다 |
| M3 | 1단계 테스트를 다른 모델로 | Haiku 5.5: 26/26. Sonnet 5.5: 24/26 | Sonnet 은 1단계 계산 프롬프트에 thinking 을 내지 않았다 (직접 호출도 3/3 같음). LiteLLM 문제가 아니라 모델 동작 차이 |
| M4 | 교체 방법 | DB 별칭 수정: 다음 요청부터 바뀜 (약 1초). 진행 중인 스트림은 원래 모델로 끝까지 옴. 실행 중 config.yaml 수정: 몇 초~30초 뒤 그 모델이 사라져 400 ('없는 모델'), 파일을 되돌려도 재시작 전까지 안 돌아옴 | 자주 바꿀 모델은 DB 로 둔다. config.yaml 은 고치면 바로 재시작한다 |
| F1 | 장애 → fallback | 200, Sonnet 5.5 가 대신 답함. 429 는 같은 모델로 재시도. fallback 이 없는 모델은 500 | 아래 '어느 모델이 답했나' 참고 |
| K1 | 업스트림(Anthropic) 키가 틀림 | fallback 이 있으면 200 (Sonnet 이 조용히 대신 답함, OpenCode 에서도 정상 답). fallback 을 끄면 401, 그 직후 약 5초는 429 `No deployments available ... cooldown` | 키 장애가 가려지거나 rate limit 처럼 보인다 |
| K1 | 클라이언트(virtual) 키가 틀림 | 게이트웨이가 401 (`token_not_found_in_db`). OpenCode 는 `provider.auth` 에러를 내고 종료 코드 1 | 정상 |
| K3 | virtual key 교체 | `/key/regenerate`(유예 기간 두고 교체)는 Enterprise 전용. 새 키 발급 → 클라이언트 교체 → 옛 키 삭제: 삭제 즉시 401 | 겹쳐 쓰는 기간을 직접 관리한다 |

### 어느 모델이 답했나

응답 본문만 보면 알 수 없다.

| 경우 | 본문의 `model` | 실제 모델이 보이는 곳 |
|---|---|---|
| 별칭으로 요청 (A, B) | 별칭 `claude` | `x-litellm-model-name` 헤더, 요청 로그의 `model` |
| fallback, 스트리밍 아님 | fallback 모델 이름 | 위와 같음 + `x-litellm-attempted-fallbacks` |
| fallback, 스트리밍 (OpenCode) | `message_start` 에 별칭 그대로 | 헤더, 요청 로그 |

### OpenCode 세션 도중 교체 (LiteLLM 요청 로그)

| 시나리오 | 요청 | 캐시 읽음 | 실제 모델 |
|---|---|---|---|
| k1_upstream_key | 1 | 0% | claude-sonnet-5-5 (fallback) |
| k1_client_key | 0 | - | (게이트웨이에서 거절) |
| s2_read@opus | 2 | 49% | claude-opus-5-5 |
| s3_fix@opus | 3 | 97% | claude-opus-5-5 |
| s4_followup@sonnet | 1 | 39% | claude-sonnet-5-5 |
| s5_recall@opus | 1 | 97% | claude-opus-5-5 |

- 네 시나리오 모두 통과했다. Sonnet 으로 바꾼 뒤에도 앞 대화(고친 버그)를 기억했다. 대화 기록은 OpenCode 가
  매번 다시 보내기 때문이다.
- s4 의 39% 는 대화 캐시가 아니라, 같은 실행에서 k1 요청이 Sonnet 에 남긴 공통 앞부분(시스템 프롬프트 일부)이다.
  대화 부분은 다시 썼다.
- 이번 OpenCode 실행에서는 thinking 이 한 번도 나오지 않아 thinking 버림은 OpenCode 로는 못 봤다.
  `ops_tests` 의 직접 테스트에서 확인했다.

### 운영 체크리스트

모델을 바꿀 때

1. 클라이언트에는 별칭만 알려 주고, 별칭은 DB 모델로 둔다. 바꾸면 재시작 없이 다음 요청부터 적용된다.
2. config.yaml 의 모델을 실행 중에 고치지 않는다. 고쳤다면 바로 재시작한다.
3. 바꾸기 전에 새 모델로 `gateway_tests` 를 돌린다. 모델마다 thinking 을 내는 조건, 기본 effort, 받는 파라미터가 다르다.
4. 교체 직후에는 캐시를 다시 쌓아 비용이 오르고, 새 모델이 못 읽는 thinking 은 버려진다. 한가한 시간에 바꾸고 미리 알린다.
5. 실제 모델은 `x-litellm-model-name` 헤더와 요청 로그로 확인한다. 응답 본문의 `model` 은 믿지 않는다.

키를 바꾸거나 키에 문제가 생길 때

1. 업스트림 키 오류는 fallback 이 가린다. fallback 횟수에 알림을 건다. 이 버전에서 '401 은 fallback 하지 않음' 같은
   오류별 설정은 찾지 못했다 (`disable_fallbacks` 는 요청이나 키 단위).
2. 키 오류 직후 그 경로는 몇 초 동안 cooldown 이고 429 로 보인다. 게이트웨이의 429 는 메시지로 Anthropic 한도와 구분한다.
3. 사용자 virtual key 는 새 키 발급 → 클라이언트 교체 → 옛 키 삭제 순서로 바꾼다. 삭제하면 바로 막힌다.
4. 운영에서는 `dangerously_allow_mock_testing_request_params` 를 끈다.

### 아직 확인하지 않은 것

- K2: 다른 workspace 의 Anthropic 키로 바꿀 때 캐시 (문서상 workspace 끼리는 캐시를 나누지 않는다)
- 게이트웨이가 여러 대일 때 키 삭제와 모델 교체가 모든 인스턴스에 퍼지는 시간
- thinking 이 많이 나오는 OpenCode 세션에서의 교체
- 스트림 도중 업스트림 연결이 끊길 때 OpenCode 의 반응

### 제공자 교체 (Claude ↔ Gemini)

같은 OpenCode 세션에서 OpenCode 설정은 그대로 두고, 게이트웨이 별칭 `agent` 가 가리키는 모델만
Claude Opus 5.5 → Gemini → Claude Opus 5.5 로 바꿨다 (`./opencode/provider_swap.sh`).
Gemini 는 무료 등급 키라 요청 수를 아끼려고 게이트웨이의 `agent` 재시도를 0 으로 두고, fallback 도 두지 않았다.

**A 방식 (OpenAI 호환), `gemini-3.5-flash`**

| 단계 | 모델 | 결과 |
|---|---|---|
| 파일 읽기, 실패 테스트 고치기 | Claude | 통과 |
| 앞 작업을 기억만으로 답하기 | Gemini | 통과. Claude 의 대화 기록과 도구 호출을 읽음 |
| 도구 호출 | Gemini | 통과. Gemini 가 shell 을 호출하고 OpenCode 가 실행함 |
| 도구 결과를 받아 답하기 | Gemini | 미확인. Gemini 503 (과부하) |
| 다시 Claude 로, 기억만으로 답하기 | Claude | 통과. Gemini 가 실행한 명령을 기억함 |

- Gemini 가 도구를 부를 때 주는 thought signature 는 LiteLLM 이 tool call id 안에 넣는다
  (`call_…__thought__<서명>`). OpenCode 는 `provider_specific_fields` 는 버리지만 id 는 그대로 돌려보내서
  서명이 이어졌다. 실패한 요청도 서명을 담고 있었으므로 실패 원인은 형식이 아니라 과부하다.
- Gemini 는 캐시 표시가 없어도 앞부분을 자동으로 캐시했다 (도구 호출 다음 요청에서 75%).
  같은 A 방식에서 Claude 는 0% 였다.
- `gemini-3.8-flash` 는 두 번 모두 503 (과부하) 이었다. 직접 보낸 요청은 첫 토큰까지 162초 걸렸다.

**B 방식 (Anthropic 네이티브), `gemini-3.8-flash`**

- OpenCode 가 실제로 보낸 B 요청(Claude 와의 대화 기록 13개, tool 호출과 결과, 도구 10개, 캐시 표시,
  `max_tokens: 128000`)을 별칭만 Gemini 로 바꿔 직접 보내면 성공했다. Gemini 는 Claude 의 기록을 읽고 맞게 답했다.
- OpenCode 세션에서는 Gemini 차례가 모두 429 로 실패했다:
  `TotalCachedContentStorageTokensPerModelFreeTier limit exceeded ... limit=0, requested=7343`.
  LiteLLM 은 Anthropic 의 `cache_control` 표시를 Gemini 의 명시적 캐시(`cachedContents`) 생성으로 바꾸는데,
  무료 등급은 캐시 저장 한도가 0 이다. 직접 보낸 요청은 캐시할 부분이 최소 크기보다 작아 캐시를 만들지 않아서 성공한 것으로 보인다.
  유료 등급에서는 실패하지 않는 대신, 요청하지 않은 캐시가 만들어져 저장 비용과 추가 호출이 생긴다.
  이 버전에서 이 변환을 끄는 설정은 찾지 못했다.

**함께 알게 된 것**

- **별칭으로 부르면 OpenCode 가 모델별 옵션을 보내지 않는다.** `claude-opus-5-5` 로 부를 때는
  `thinking: {type: "adaptive", block_binding: …}` 을 보냈지만, 별칭(`claude`, `agent`)으로 부를 때는 보내지 않았다.
- **게이트웨이 재시도를 0 으로 둬도 OpenCode 가 429 를 10번 더(총 11번) 보낸다** (간격 4~12초).
  그래서 `provider_swap.sh` 는 Gemini 차례 동안 게이트웨이 로그를 보다가 첫 실패에서 OpenCode 를 멈춘다.
- Gemini 요청은 모두 28번이었고 성공은 3번이다 (B 방식 캐시 생성 429 22번, 과부하 503 3번).

**운영 판단**

- 제공자를 바꿔 가며 쓸 별칭은 A 방식으로 붙인다. B 방식은 Claude 전용 별칭에만 쓴다.
- Claude 만 쓰면 B 방식이 캐시로 비용이 약 1/4 이므로, 두 용도를 다른 별칭으로 나누는 것이 낫다.
- 제공자 과부하(503)는 fallback 이 없으면 그대로 실패하고, 있으면 가려진다. 다른 제공자로의 fallback 을 두고 그 횟수에 알림을 건다.

**아직 확인하지 않은 것**

- Gemini 가 도구 결과를 받아 답하는 요청 (실패한 요청이 요청 로그에 남아 있어 한 번 다시 보내면 된다)
- 유료 등급에서 B 방식으로 Gemini 를 부를 때 만들어지는 캐시와 그 비용
