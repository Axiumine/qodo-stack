# Who writes the review comments

## What you see

On a pull request the Qodo review appears as comments "PR Reviewer Guide", "PR Description" and "Code Suggestions" (and the answers to the `/review`,
`/describe` and `/improve` commands). The author is `github-actions[bot]`, the built-in identity of the `GITHUB_TOKEN` of the workflow, or your own
GitHub App when you set one up (below). The bot is not a model: it is only the account that publishes the text of the local model.

## Where the text comes from

```
pull request opened (or /review comment by a member)
  -> caller workflow in the repository  (rollout/pr-agent-caller.yml, at a tag or commit of the reusable one)
  -> .github/workflows/pr-agent-review.yml, in a public repository of yours (your fork of this one)
  -> a runner with the label pr-agent    (docs/runners.md)
  -> PR-Agent 0.51.0 in a Python venv    (python -m pr_agent.servers.github_action_runner)
  -> https://<endpoint>/r/<owner>/<repo>/<pr>/v1   (docs/repository-in-path.md)
  -> nginx -> qodo-dispatcher (fair queue per repository, GPU gate) -> llama.cpp router
  -> model qodo-review (Bonsai 2.5 27B), or qodo-backup (Qwen4-35B-A3B) when the first fails
  -> PR-Agent posts the answer
```

The review job holds `contents: read`, `issues: write` and `pull-requests: write` (the reusable workflow sets them on the job; the top level is
`permissions: {}`).

## What is reviewed and what is skipped

A review runs when a pull request is opened, reopened, marked ready, has a review requested or gets a new commit, whatever its base
branch, pull requests of bots included. It skips draft pull requests and pull requests from forks. A comment written by a bot cannot start
a run, and a command comment (`/review`, ...) starts one only from an `OWNER`, `MEMBER` or `COLLABORATOR`.

A run started by Dependabot gets only Dependabot secrets: set `PR_AGENT_API_BASE`, `PR_AGENT_API_KEY`, `PR_AGENT_CA_CERT` (and, for the
App's name on the review, `PR_AGENT_APP_PRIVATE_KEY`) as organisation secrets for Dependabot too, or those pull requests are not reviewed.

## Where to look when a comment is missing or wrong

- the run `pr-agent / Review` in the Actions tab of the pull request (the step "Model address" shows the endpoint, the PR-Agent step the model calls);
- the dispatcher: metrics `dispatcher_*` (Grafana dashboard `qodo`), the request log line `source=owner/repo#N`, and the audit database;
- the model switch: `qodo-backup` answers when `qodo-review` fails; both ids are the organisation variables `PR_AGENT_MODEL` and `PR_AGENT_FALLBACK_MODELS`.

## Posting as your own GitHub App (optional)

- Create a GitHub App owned by your organisation and install it on the repositories that run Qodo. Permissions: Contents read, Issues write,
  Pull requests write. No webhook, no user authorisation.
- Set the organisation variable `PR_AGENT_APP_ID` to the client id or the App id and the organisation secret `PR_AGENT_APP_PRIVATE_KEY` to its private key,
  visible only to the repositories that run Qodo.
- The reusable workflow makes a token for the repository of the run only, with the three permissions above (`actions/create-github-app-token`,
  pinned to a commit). When the id or the key is missing or the App is not installed, the review is still posted with the workflow token.
- The workflow gives PR-Agent the login of the App (`<app-slug>[bot]`), so it knows its own comments. The log still says once "Could not
  resolve the GitHub user login": PR-Agent asks GitHub first, and the token of an App may not ask that.
- PR-Agent keeps one "Persistent review" comment and updates it; it cannot edit a comment of another author, so after switching identity the first
  run adds a new comment.
- Who can use the key: every workflow of the repositories that can see the secret. A leaked key gives read access to the contents of all
  repositories where the App is installed, so keep the list small and rotate the key when needed.
