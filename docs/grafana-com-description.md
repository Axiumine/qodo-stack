Video: [Self-hosted AI code review: PR-Agent on your own GPU](https://youtu.be/_0xkkdR6cHc)

# Qodo reviews and models

Dashboard of the [Qodo stack](https://github.com/Axiumine/qodo-stack): pull request review with the open-source PR-Agent (Qodo) on local models, on your own GPU.

## What it shows

- Pull request reviews: how many, success rate, failures, queued jobs, wait for a runner, results by repository.
- Time per review: first model, loading and unloading, second model, queue; the reviews waiting and running now; the latest reviews with a link to each pull request.
- Models: requests, failures, backup share, tokens, time at the model, speed, problems.
- Model loading and GPU: which model is loaded, room in GPU memory, utilisation, power, temperature.
- Second check (optional): reviews checked, comments removed, time added, failures.

## It needs the Qodo stack

The metrics and tables come from the stack's own dispatcher, exporter, recorder and GitHub webhook receiver. The dashboard shows no data without them.

- Prometheus, scraping the webhook receiver, node_exporter on the model host and the NVIDIA DCGM exporter.
- The PostgreSQL database `qodo`, as a Grafana data source.

Installation from zero to a first review: [docs/INSTALL.md](https://github.com/Axiumine/qodo-stack/blob/main/docs/INSTALL.md).

## Import

Import the dashboard, choose the PostgreSQL data source when Grafana asks, then choose Prometheus and the GPU host at the top of the dashboard.

The screenshots come from a running installation. Cancelled runs are left out, and private names are blurred.
