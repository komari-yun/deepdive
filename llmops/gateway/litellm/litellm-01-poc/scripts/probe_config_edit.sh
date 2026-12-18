#!/usr/bin/env bash
# 실행 중인 게이트웨이의 config.yaml 에서 모델을 고치면 어떻게 되는지 재현한다 (3단계 M4).
#
#   ./scripts/probe_config_edit.sh
#
# store_model_in_db 가 켜져 있으면 LiteLLM 은 30초마다 config.yaml 을 다시 읽어, 파일과 맞지 않는
# deployment 를 지운다. 다시 더하는 것은 DB 모델뿐이다. 그래서 파일에서 모델 설정을 바꾸면 그 모델은
# 서비스에서 빠지고('없는 모델' 400), 파일을 되돌려도 재시작 전까지 돌아오지 않는다.
#
# 이 스크립트는 claude-haiku-5-5 를 잠시 다른 모델로 바꿔 보고, 끝나면(중간에 멈춰도) 파일을
# 되돌리고 게이트웨이를 재시작해 원래대로 만든다. 다른 테스트와 동시에 돌리지 않는다.
set -euo pipefail

cd "$(dirname "$0")/.."
URL=${LITELLM_URL:-http://localhost:4000}
MASTER=$(sed -n 's/^LITELLM_MASTER_KEY=//p' .env | tail -n 1)
backup=$(mktemp)
cp config.yaml "$backup"

# 키가 프로세스 목록(ps)에 보이지 않도록 헤더는 파일 디스크립터로 넘긴다.
has_haiku() {
  curl -fsS -H @<(printf 'Authorization: Bearer %s\n' "$MASTER") "$URL/model/info" |
    jq -e '[.data[] | select(.model_name == "claude-haiku-5-5")] | length > 0' >/dev/null
}

# watch SECONDS: claude-haiku-5-5 가 목록에서 빠질 때까지 기다리고, 빠지면 걸린 초를 출력한다.
watch() {
  local start=$SECONDS
  while ((SECONDS - start < $1)); do
    has_haiku || { echo $((SECONDS - start)); return 0; }
    sleep 2
  done
  return 1
}

# 같은 파일(inode)에 덮어써야 컨테이너 안에서도 바뀐 내용이 보인다 (단일 파일 bind mount).
write_config() { cat "$1" >config.yaml; }

restore() {
  write_config "$backup"
  docker compose restart litellm >/dev/null 2>&1
  for _ in $(seq 60); do
    curl -fsS -o /dev/null "$URL/health/liveliness" 2>/dev/null && break
    sleep 2
  done
  if has_haiku; then echo "재시작 후: claude-haiku-5-5 가 돌아왔다"; else echo "경고: 재시작 후에도 claude-haiku-5-5 가 없다"; fi
  rm -f "$backup"
}
trap restore EXIT

has_haiku || { echo "시작할 때 claude-haiku-5-5 가 없다. docker compose restart litellm 후 다시 실행하세요." >&2; exit 1; }

echo "1. config.yaml 에서 claude-haiku-5-5 의 model 을 claude-sonnet-5-5 로 바꾼다 (재시작 없이)"
edited=$(mktemp)
sed 's|model: anthropic/claude-haiku-5-5|model: anthropic/claude-sonnet-5-5|' "$backup" >"$edited"
write_config "$edited"
rm -f "$edited"
if gone=$(watch 60); then
  echo "   ${gone}초 뒤 claude-haiku-5-5 가 목록에서 빠졌다. 바꾼 모델로 다시 생기지도 않는다"
else
  echo "   60초 동안 그대로다 (이 버전에서는 재현되지 않음)"
  exit 0
fi

echo "2. 파일을 원래대로 되돌린다 (재시작 없이)"
write_config "$backup"
sleep 45
if has_haiku; then echo "   claude-haiku-5-5 가 돌아왔다"; else echo "   45초가 지나도 돌아오지 않는다"; fi

echo "3. 재시작한다"
