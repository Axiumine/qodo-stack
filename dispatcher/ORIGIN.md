# Where this dispatcher comes from

The files in this folder are a copy of the request dispatcher of [Axiworker](https://github.com/Axiumine/axiworker)
(`dispatcher/` of branch `dev`, commit `a31cff0`, copied on 2026-12-19), licensed AGPL-3.0-only like the original.
Only the part Qodo needs was copied: the server, the scheduler, the audit log, its tests and `schema.sql`.

From this commit on the copy is Qodo's own. It is installed by `rollout/setup-qodo.sh` to `/opt/qodo-dispatcher`, and nothing
of Axiworker is shared at run time: not the service, the port, the keys, the database or the folders.
Changes made here (for example the GPU wait and the queue order by repository) are not sent back unless someone chooses to.

Run its tests with `python3 -I -m unittest discover -s dispatcher/tests`.
