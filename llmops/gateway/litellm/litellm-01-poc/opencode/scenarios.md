# OpenCode 시나리오

`run.sh` 가 방식(A, B)마다 아래 순서로 돌린다. `sample-repo` 는 `total_value` 가 수량(qty)을
곱하지 않는 버그 때문에 테스트 1개가 실패하는 작은 프로젝트다.

| # | 세션 | 프롬프트 | 통과 기준 | 확인하는 것 |
|---|---|---|---|---|
| s1 | 새 세션 | 리스트 컴프리헨션을 두 문장으로 설명 | 답이 비어 있지 않음 | 도구 없는 기본 호출, 스트리밍 |
| s2 | 새 세션 | inventory.py 의 함수 이름 나열 | 세 함수 이름이 모두 있음 | 파일 읽기 tool 호출 |
| s3 | s2 이어서 | 테스트를 돌려 실패를 찾고 코드를 고쳐 통과시키기 | 테스트 통과, 테스트 파일은 그대로 | 여러 도구를 잇는 tool 루프 (멀티턴) |
| s4 | s3 이어서 | 방금 고친 버그를 기억만으로 한 문장 요약 | 답에 `total_value` 가 있음 | `opencode run` 호출을 넘어서는 대화 유지 |

각 시나리오가 끝나면 `inspect_logs.py` 가 그 시간대의 LiteLLM 요청 로그를 모아서
요청 수, 스트리밍 여부, 실패, prompt cache 적중, thinking 을 돌려보냈는지를 보여 준다.

## 3단계: 모델, 키 교체 (`swap_session.sh`, B 방식)

클라이언트 설정은 그대로 두고 게이트웨이 뒤의 모델이나 키만 바꿨을 때 OpenCode 에서 무엇이 보이는지 본다.
OpenCode 는 별칭 `claude` 만 부르고, 실제 모델은 `scripts/swap_model.py` 로 바꾼다.

| # | 모델 | 프롬프트 | 통과 기준 | 확인하는 것 |
|---|---|---|---|---|
| k1_upstream_key | `claude-badkey` | 리스트 길이 함수 이름 | 답이 옴 | 업스트림 키가 틀려도 fallback 이 대신 답해 문제가 가려지는지 |
| k1_client_key | `claude-opus-5-5`, 없는 virtual key | 안녕 | 답이 없음 | 게이트웨이가 거절할 때 OpenCode 에 보이는 에러 |
| s2_read@opus | `claude` → Opus 5.5 | inventory.py 의 함수 이름 나열 | 세 함수 이름 | 새 세션 시작 |
| s3_fix@opus | Opus 5.5 | 실패 테스트 고치기 | 테스트 통과 | tool 루프 |
| s4_followup@sonnet | `claude` → **Sonnet 5.5** | 고친 버그를 기억만으로 | `total_value` | 세션 도중 모델 교체 (M1) |
| s5_recall@opus | `claude` → **Opus 5.5** | 처음 나열한 함수와 고친 함수를 기억만으로 | 네 이름 모두 | 원래 모델로 복귀 (M2) |

로그 요약의 '실제 모델' 열에서 시나리오마다 어느 모델이 답했는지 본다.
