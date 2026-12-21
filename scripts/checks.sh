#!/bin/sh
# Run every backend check against the isolated test database.
# Migrations come first. The remaining parts are independent and run together.
set -eu
alembic upgrade head
alembic check

logs=$(mktemp -d)
start() {
    name=$1
    shift
    # Test the result here. Under set -e a bare failure would end the subshell
    # before its exit code is saved, and hide every other part.
    (if "$@" >"$logs/$name" 2>&1; then echo 0; else echo $?; fi >"$logs/$name.exit") &
}
start tests python -m pytest -p no:cacheprovider api/tests -q
start official python -m evals.run --suite official --repeats 3
start adversarial python -m evals.run --suite adversarial --repeats 3
start hinglish python -m evals.run --suite hinglish --repeats 3
start ablation python -m evals.ablation
wait

failed=0
for name in tests official adversarial hinglish ablation; do
    echo "== $name"
    cat "$logs/$name"
    code=$(cat "$logs/$name.exit")
    [ "$code" = 0 ] || { echo "$name failed with exit code $code"; failed=1; }
done
exit $failed
