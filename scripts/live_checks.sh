#!/bin/sh
# Test the configured model: messy wording first, then every scripted suite once.
# These runs cost money. The free checks are in checks.sh.
set -eu
[ -n "${PROVIDER_KEY:-}" ] || { echo "Set the model key in .env first."; exit 2; }
alembic upgrade head

logs=$(mktemp -d)
start() {
    name=$1
    shift
    # Test the result here. Under set -e a bare failure would end the subshell
    # before its exit code is saved, and hide every other part.
    (if "$@" >"$logs/$name" 2>&1; then echo 0; else echo $?; fi >"$logs/$name.exit") &
}
start wording python -m evals.wording
start official python -m evals.run --suite official
start adversarial python -m evals.run --suite adversarial
start hinglish python -m evals.run --suite hinglish
wait

failed=0
for name in wording official adversarial hinglish; do
    echo "== $name"
    cat "$logs/$name"
    code=$(cat "$logs/$name.exit")
    [ "$code" = 0 ] || { echo "$name failed with exit code $code"; failed=1; }
done
exit $failed
