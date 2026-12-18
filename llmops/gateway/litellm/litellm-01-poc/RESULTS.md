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
   돌려보내므로 이 문제가 없다.
3. **A 방식에서 thinking 은 LiteLLM 전용 필드로만 온다** (`thinking_blocks`, `reasoning_content`).
   표준 OpenAI 클라이언트는 이 필드를 모른다.

### 아직 확인하지 않은 것

- `reasoning_effort` 가 Anthropic 쪽에서 실제로 어떤 값이 되는지 (LiteLLM 디버그 로그로 확인 필요)
- prompt caching 적중 여부 (`cache_read_input_tokens`)
- 에러 (잘못된 키, 없는 모델, rate limit) 가 클라이언트에 어떻게 보이는지

## 2단계: OpenCode 연동

아직 진행하지 않음.
