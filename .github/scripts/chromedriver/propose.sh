#!/usr/bin/env bash
set -euo pipefail

branch="codex/chromedriver-$DRIVER_VERSION"
driver_dir=src/test/resources/drivers/chromedriver-linux64
driver_files=("$driver_dir/chromedriver" "$driver_dir/LICENSE.chromedriver" "$driver_dir/THIRD_PARTY_NOTICES.chromedriver")
base_sha=$(git rev-parse HEAD)

record_proposal() {
  local number=$1
  local head=$2
  [[ "$number" =~ ^[1-9][0-9]*$ && "$head" =~ ^[0-9a-f]{40}$ ]]
  {
    printf 'pr_number=%s\n' "$number"
    printf 'pr_head=%s\n' "$head"
    printf 'base_sha=%s\n' "$base_sha"
  } >> "$GITHUB_OUTPUT"
}

reuse_merged_proposal() {
  if [[ -z "$existing" ]]; then
    echo 'Master already has the selected driver. No prior recovery pull request was found.'
    return
  fi

  local number pull head merge
  number=$(jq -r .number <<< "$existing")
  [[ "$number" =~ ^[1-9][0-9]*$ ]]
  pull=$(gh api "repos/$GITHUB_REPOSITORY/pulls/$number")
  if ! jq -e --arg repo "$GITHUB_REPOSITORY" --arg branch "$branch" '
    .merged == true and .user.login == "github-actions[bot]" and
    .base.repo.full_name == $repo and .base.ref == "master" and
    .head.repo.full_name == $repo and .head.ref == $branch
  ' <<< "$pull" >/dev/null; then
    echo 'No matching bot-authored recovery merge was found.'
    return
  fi

  head=$(jq -r .head.sha <<< "$pull")
  merge=$(jq -r .merge_commit_sha <<< "$pull")
  [[ "$head" =~ ^[0-9a-f]{40}$ && "$merge" =~ ^[0-9a-f]{40}$ ]]

  local master_status jenkins_status previous_verification
  master_status=$(gh api "repos/$GITHUB_REPOSITORY/compare/$merge...$base_sha" --jq .status)
  if [[ "$master_status" != ahead && "$master_status" != identical ]]; then
    echo 'Current master does not include the prior recovery merge.'
    return
  fi
  jenkins_status=$(gh api "repos/$GITHUB_REPOSITORY/compare/$merge...$JENKINS_COMMIT" --jq .status)
  if [[ "$jenkins_status" != behind && "$jenkins_status" != diverged ]]; then
    echo 'The failed Jenkins revision already includes the recovery merge. Check the Chrome and ChromeDriver paths.'
    return
  fi

  previous_verification=$(gh api --paginate "repos/$GITHUB_REPOSITORY/commits/$head/statuses" \
    --jq '.[] | select(.context == "ChromeDriver / headless Linux" and .state == "success" and .creator.login == "github-actions[bot]") | .id')
  if [[ -z "$previous_verification" ]]; then
    echo 'No previous successful ChromeDriver verification was found on the merged pull request head.'
    return
  fi

  git fetch --no-tags --depth=1 origin "+refs/pull/$number/head:refs/remotes/origin/chromedriver-proof" "$merge"
  if [[ $(git rev-parse refs/remotes/origin/chromedriver-proof) != "$head" ]] ||
      ! git diff --quiet "$base_sha" "$head" -- "${driver_files[@]}" ||
      ! git diff --quiet "$base_sha" "$merge" -- "${driver_files[@]}"; then
    echo 'Current master and the prior recovery proposal or merge contain different ChromeDriver files.'
    return
  fi

  record_proposal "$number" "$head"
  printf 'Verifying previously merged ChromeDriver pull request #%s for the older Jenkins revision.\n' "$number"
}

existing=$(gh api --method GET "repos/$GITHUB_REPOSITORY/pulls" \
  -f "head=$GITHUB_REPOSITORY_OWNER:$branch" -f base=master -f state=all \
  --jq 'max_by(.number) // empty')
if [[ "$RECOVERY_MODE" == reuse-merge ]]; then
  gh auth setup-git
  reuse_merged_proposal
  exit 0
fi
[[ "$RECOVERY_MODE" == update ]]

if [[ -n "$existing" ]]; then
  if [[ $(jq -r .user.login <<< "$existing") != 'github-actions[bot]' ]]; then
    echo 'A different author owns the existing recovery pull request. Review it before continuing.' >&2
    exit 1
  fi
  if [[ $(jq -r .state <<< "$existing") == closed ]]; then
    echo "The previous proposal for ChromeDriver $DRIVER_VERSION is closed. Review it before trying another update."
    exit 0
  fi
fi

gh auth setup-git
if git ls-remote --exit-code origin "refs/heads/$branch" >/dev/null; then
  git fetch --no-tags --depth=1 origin "refs/heads/$branch"
  proposal_sha=$(git rev-parse FETCH_HEAD)
  changed_files=$(gh api --method GET "repos/$GITHUB_REPOSITORY/compare/$base_sha...$proposal_sha" --jq .files)
  allowed_files=$(printf '%s\n' "${driver_files[@]}" | jq -R -s 'split("\n") | map(select(length > 0))')
  if ! jq -e --arg driver "$driver_dir/chromedriver" --argjson allowed "$allowed_files" '
    any(.[]; .filename == $driver) and
    all(.[]; .filename as $name | .status == "modified" and ($allowed | index($name) != null))
  ' <<< "$changed_files" >/dev/null; then
    echo 'The existing recovery branch includes changes outside the expected driver update.' >&2
    exit 1
  fi
  for path in "${driver_files[@]}"; do
    if ! git show "$proposal_sha:$path" | cmp -- "$path" -; then
      echo "The existing recovery branch does not contain the expected official ChromeDriver files." >&2
      exit 1
    fi
  done
else
  # git ls-remote returns 2 when the branch is absent. Propagate other failures.
  result=$?
  if [[ "$result" != 2 ]]; then
    exit "$result"
  fi
  if [[ -n "$existing" ]]; then
    echo "The existing pull request's recovery branch could not be found." >&2
    exit 1
  fi
  git add -- "${driver_files[@]}"
  git add --chmod=+x -- "$driver_dir/chromedriver"
  git -c user.name='github-actions[bot]' -c user.email='41898282+github-actions[bot]@users.noreply.github.com' \
    commit -m "Update Linux ChromeDriver to $DRIVER_VERSION"
  proposal_sha=$(git rev-parse HEAD)
  git push origin "$proposal_sha:refs/heads/$branch"
fi

if [[ -z "$existing" ]]; then
  body=$(mktemp)
  trap 'rm -f -- "$body"' EXIT
  {
    printf 'Update the vendored Linux x86-64 ChromeDriver and accompanying notices from Chrome for Testing.\n\n'
    printf 'Jenkins build %s observed Chrome `%s` and ChromeDriver `%s` on `%s` at `%s`.\n\n' \
      "$JENKINS_BUILD_URL" "$OBSERVED_CHROME_VERSION" "$OBSERVED_DRIVER_VERSION" "$JENKINS_BRANCH" "$JENKINS_COMMIT"
    printf 'The recovery run verifies the head commit with a headless Chrome `%s` session.\n' "$SMOKE_BROWSER_VERSION"
  } > "$body"
  gh pr create --repo "$GITHUB_REPOSITORY" --base master --head "$branch" --draft \
    --title "Update Linux ChromeDriver to $DRIVER_VERSION" --body-file "$body"
fi

pr=$(gh pr view "$branch" --repo "$GITHUB_REPOSITORY" --json number,state,headRefOid,url)
if [[ $(jq -r .state <<< "$pr") != OPEN || $(jq -r .headRefOid <<< "$pr") != "$proposal_sha" ]]; then
  echo "Recovery pull request changed before verification could start." >&2
  exit 1
fi
pr_number=$(jq -r .number <<< "$pr")
record_proposal "$pr_number" "$proposal_sha"
printf 'Verifying ChromeDriver pull request %s.\n' "$(jq -r .url <<< "$pr")"
