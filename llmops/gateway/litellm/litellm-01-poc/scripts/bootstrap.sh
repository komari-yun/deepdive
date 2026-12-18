#!/usr/bin/env bash
# PoC 스택을 띄우고, 테스트와 OpenCode가 쓸 virtual key 를 준비한다.
#
#   ./scripts/bootstrap.sh
#
# .env 에 LITELLM_MASTER_KEY, LITELLM_SALT_KEY, ANTHROPIC_API_KEY 가 있어야 한다.
# LITELLM_API_KEY 가 없거나 이 게이트웨이에서 유효하지 않으면 새로 발급해 .env 에 쓴다.
set -euo pipefail

cd "$(dirname "$0")/.."
URL=${LITELLM_URL:-http://localhost:4000}

die() {
  echo "error: $*" >&2
  exit 1
}

setting() {
  sed -n "s/^$1=//p" .env | tail -n 1
}

# 키가 프로세스 목록(ps)에 보이지 않도록 헤더는 파일 디스크립터로 넘긴다.
authed_curl() {
  local key=$1
  shift
  curl -fsS -H @<(printf 'Authorization: Bearer %s\n' "$key") "$@"
}

[[ -f .env ]] || die ".env 가 없습니다"
for name in LITELLM_MASTER_KEY LITELLM_SALT_KEY ANTHROPIC_API_KEY; do
  [[ -n $(setting "$name") ]] || die ".env 에 $name 이 없습니다"
done

docker compose up -d

printf '게이트웨이 기다리는 중'
for _ in $(seq 60); do
  curl -fsS -o /dev/null "$URL/health/liveliness" 2>/dev/null && break
  printf '.'
  sleep 2
done
echo
curl -fsS -o /dev/null "$URL/health/liveliness" || die "게이트웨이가 뜨지 않았습니다: docker compose logs litellm"

key=$(setting LITELLM_API_KEY)
if [[ -n $key ]] && authed_curl "$key" -o /dev/null "$URL/v1/models" 2>/dev/null; then
  echo "기존 LITELLM_API_KEY 를 그대로 씁니다"
  exit 0
fi

echo "virtual key 발급 중..."
new_key=$(jq -n '{key_alias: "litellm-01-poc"}' |
  authed_curl "$(setting LITELLM_MASTER_KEY)" -H 'Content-Type: application/json' \
    "$URL/key/generate" -d @- | jq -r '.key')
[[ $new_key == sk-* ]] || die "key 발급 실패"

{
  grep -v '^LITELLM_API_KEY=' .env || true
  printf 'LITELLM_API_KEY=%s\n' "$new_key"
} >.env.tmp
mv .env.tmp .env
echo "새 LITELLM_API_KEY 를 .env 에 저장했습니다"
