# Repository and pull request in the model address

PR-Agent 0.51.0 cannot send extra HTTP headers, and the dispatcher needs to know which repository a request is for (fair share between
repositories, per-repository numbers, later a queue order). So the workflow puts them into the address of the model:

    https://<host>/r/<owner>/<repo>/<pull request number>/v1/chat/completions

- nginx sends this path to the dispatcher (`rollout/lan/endpoint.sh` writes the vhost).
- The dispatcher (config key `source_paths: true`, set in `rollout/config.json`) takes the prefix out, so the model server sees `/v1/chat/completions`.
- Each repository becomes a client of its own (`ci:<owner>/<repo>`): the queue alternates between repositories, and
  `dispatcher_client_requests_total{client=...}` counts per repository, and `dispatcher_client_last_request_timestamp_seconds{client=...}` is when the repository last sent a request (the dashboard's table of the last request of each repository). The pull request number is only in the log line (`source=owner/repo#N`).
- Only completion paths are accepted under `/r/`; anything else there is a 404. The key is needed as always.
