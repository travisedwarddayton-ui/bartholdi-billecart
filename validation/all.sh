#!/usr/bin/env bash
# The one command that says whether the Billecart Lovers app is right, the way Beta's
# validation/all.sh does: build the image, run the whole suite INSIDE the container, then
# run the traceability gate on the outcomes it recorded. Exit non zero on any failure,
# any failing requirement, or any untraced requirement.
set -euo pipefail
cd "$(dirname "$0")/.."
ENVF="${BILLECART_ENV_FILE:-$HOME/.config/billecart-cockpit/env}"
set -a; . "$ENVF"; set +a
echo "== 1. evidence intact (requirements and QAW quotes verbatim against the artifact table)"
~/.venvs/billecart/bin/python tools/requirements.py >/dev/null && ~/.venvs/billecart/bin/python tools/qaw.py >/dev/null && echo "   ok"
echo "== 2. build the image"
sudo -E docker compose build -q app 2>&1 | grep -v "buildx isn't installed" || true
echo "== 3. store up"
sudo -E docker compose up -d store >/dev/null
echo "== 4. the suite, inside the container"
sudo -E docker compose run --rm -e BILLECART_OPERATOR_PW=op-test -e BILLECART_REVIEWER_PW=rev-test --entrypoint "" app \
  python -m pytest -q -p no:cacheprovider poc/tests
echo "== 5. traceability gate on the recorded outcomes"
~/.venvs/billecart/bin/python tools/trace.py
echo "== 6. compose publishes loopback only"
python3 - <<'PY'
import yaml
y = yaml.safe_load(open("docker-compose.yml"))
bad = [(n, p) for n, s in y["services"].items() for p in s.get("ports", []) if not str(p).startswith("127.0.0.1:")]
assert not bad, bad
print("   ok")
PY
echo "ALL GATES PASS"
