# Self-hosted runner hooks

`job-started.sh` is the runner's job-started hook. It runs on the host before
every job and refuses anything that is not a push or `workflow_dispatch` on
`main` of this repo. The repo is public, so a fork PR could otherwise add its
own `runs-on: self-hosted` job. Labels don't help, because the PR can name
them too.

The runner itself is installed on the host (`/data/git/actions-runner`, not
managed here). One-time host setup:

```sh
# runner's .env (read at runner start):
ACTIONS_RUNNER_HOOK_JOB_STARTED=/data/git/actions-runner/hooks/job-started.sh
# point that path at the copy that every deploy syncs from main (CONFIGDIR):
ln -sfn /data/git/homeserver/runner/job-started.sh /data/git/actions-runner/hooks/job-started.sh
```

Changes merged to `main` take effect from the next job: the deploy
fast-forwards CONFIGDIR, and the hook is read fresh for every job. A PR can't
change it before it is merged.
