# 결과

- 날짜: 2026-12-18
- LiteLLM `v1.114.0`, 모델 `claude-opus-5-5`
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
- 에러 (잘못된 키, 없는 모델, rate limit) 가 클라이언트에 어떻게 보이는지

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
- 에러, rate limit 이 OpenCode 화면에 어떻게 보이는지
