#!/usr/bin/env bash
# Runner job-started hook (ACTIONS_RUNNER_HOOK_JOB_STARTED in ../.env).
# This repo is public, so a fork PR could add its own `runs-on: self-hosted`
# job. Labels don't help (the PR can name them). This hook lives on the host,
# where a PR can't change it, and refuses every job that isn't trusted code
# from main: a push to main or a manual dispatch on main.
# Exit non-zero = the job fails before any of its steps run.
set -u
fail() { echo "job-started hook: REFUSING job: $*" >&2; exit 1; }

[ "${GITHUB_REPOSITORY:-}" = "thbits/homeserver" ] || fail "repository '${GITHUB_REPOSITORY:-unset}'"
case "${GITHUB_EVENT_NAME:-}" in
  push|workflow_dispatch) ;;
  *) fail "event '${GITHUB_EVENT_NAME:-unset}'" ;;
esac
[ "${GITHUB_REF:-}" = "refs/heads/main" ] || fail "ref '${GITHUB_REF:-unset}'"
case "${GITHUB_WORKFLOW_REF:-}" in
  thbits/homeserver/.github/workflows/*@refs/heads/main) ;;
  *) fail "workflow ref '${GITHUB_WORKFLOW_REF:-unset}'" ;;
esac
echo "job-started hook: ok (${GITHUB_EVENT_NAME} ${GITHUB_REF} ${GITHUB_WORKFLOW_REF#*/.github/workflows/})"
