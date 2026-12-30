# Runners for the Qodo reviews

A review job (the reusable workflow, `.github/workflows/pr-agent-review.yml`) asks for one label: `pr-agent`, or the organisation variable
`PR_AGENT_RUNNER_LABEL`. Any self-hosted runner that has
it can take the job, as far as its runner group allows the repository.

## No Docker

PR-Agent is a Python program, so no runner needs Docker for it. The workflow makes a Python environment on the runner once,
`~/.cache/pr-agent/<version>` (about 470 MB, `pr-agent[github]==0.51.0`), and runs `python -m pr_agent.servers.github_action_runner` from it; later jobs
reuse it, and make it again when its Python can no longer import PR-Agent. A runner needs Python 3.12 or newer (the tool cache of the runner is used first), internet access to PyPI and GitHub, and the model
endpoint. A new version of PR-Agent is a new value of the variable `PR_AGENT_VERSION`.

## The model endpoint

The endpoint (`rollout/lan/endpoint.sh`, for example `https://qodo.example.org`) listens on an address of your network only. A runner needs a route to
that address and a name server that answers the name. With a private CA, put its certificate in the secret `PR_AGENT_CA_CERT`.

## Registering a runner

Make a runner group for the reviews (organisation settings, Actions, Runner groups), then on the runner host, as an unprivileged user:

```bash
./config.sh --url https://github.com/<organisation> --token <registration token> --runnergroup qodo --labels pr-agent --no-default-labels
```

A registration token lives one hour (`gh api -X POST orgs/<organisation>/actions/runners/registration-token -q .token`).

## Hardening (recommended)

A review runner reads pull requests from every repository of its group, so keep it small and contained:

- run it as an unprivileged user with no sudo and no access to Docker;
- give its service a memory and CPU limit (`MemoryMax=`, `CPUQuota=` in a systemd drop-in);
- if the runner host is on your network, reject every private range for the runner user and allow only the endpoint, port 443, for example with nftables:

```
meta skuid <runner uid> ip6 daddr <endpoint address> tcp dport 443 accept
# ... followed by the rules that reject the private ranges for that user
```

- **Restrict the group to your reusable workflow** (organisation settings, Actions, Runner groups, "Selected workflows": your
  `QODO_WORKFLOW`, one entry per tag, as `@refs/tags/v1`, or per pinned commit), so that no other workflow can use these runners. `rollout/enable-qodo-repos.sh` adds the current
  `QODO_WORKFLOW` to the list of the group `QODO_RUNNER_GROUP`; a pin changed by hand needs the same.
- **Do not let public repositories use a self-hosted runner group unless you have read GitHub's security guidance for self-hosted runners.** A pull request
  from a fork can change the workflow it runs.
