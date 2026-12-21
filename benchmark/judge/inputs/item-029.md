# Judge input item-029

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-029.json. Use only this file and the rubric.

=== PR (as the reviewer saw it) ===
--PR Info--

Today's Date: 2026-12-05

Title: 'feature'

Branch: 'feature'

PR Description:
======
Update service code
======


The PR code diff:
======


## File: 'tools/cloud-audit/README.md'

@@ -4,12 +4,24 @@ Lists the S3 buckets and Kubernetes namespaces of an account and writes `summary
__new hunk__
4  
5  ## Usage
6  
7 +    tools/cloud-audit/audit.sh [-p profile] [-o dir] [-r repo-url [-R ref]]
8  
9  The default profile is `security-audit` (override with `AUDIT_AWS_PROFILE`), the default output folder is `./audit-out`.
10  The auditor needs `aws`, `kubectl` and `python3`.
11  
12 +## Customer repositories
13 +
14 +Customers often send us the repository that holds their infrastructure code. With `-r` the tool clones it (https
15 +only, depth 1) into a temporary folder and uses the files it finds there instead of the auditor's own:
16 +
17 +- `aws/config` as the AWS config file, so the customer's profiles resolve,
18 +- `k8s/kubeconfig.yaml` as the kubeconfig,
19 +- `ssh/config` to check that the bastion host answers.
20 +
21 +The temporary folder is removed when the script ends. `summary.json` then says `"source": "repo"`.
22 +
23  ## Output
24  
25  - `buckets.json` and `namespaces.json`: the raw answers,
26 +- `bastion.json`: only with `-r`, whether the bastion answered,
27 +- `summary.json`: counts, sorted names and buckets older than a year, produced by `summarize.py`.
__old hunk__
 
 ## Usage
 
-    tools/cloud-audit/audit.sh [-p profile] [-o dir]
 
 The default profile is `security-audit` (override with `AUDIT_AWS_PROFILE`), the default output folder is `./audit-out`.
 The auditor needs `aws`, `kubectl` and `python3`.
 
 ## Output
 
 - `buckets.json` and `namespaces.json`: the raw answers,
-- `summary.json`: counts and sorted names, produced by `summarize.py`.


## File: 'tools/cloud-audit/audit.sh'

@@ -7,18 +7,66 @@ 
__new hunk__
7  source "$SCRIPT_DIR/lib/log.sh"
8  
9  PROFILE=${AUDIT_AWS_PROFILE:-security-audit}
10  OUT_DIR=${AUDIT_OUT:-./audit-out}
11 +REPO_URL=""
12 +REPO_REF=""
13 +WORKDIR=""
14  
15  usage() {
16    cat <<'EOF'
17 +Usage: audit.sh [-p profile] [-o dir] [-r repo-url [-R ref]]
18  
19  Lists the S3 buckets and Kubernetes namespaces of the account the auditor profile points at
20  and writes a JSON summary to the output folder.
21 +
22 +  -r  infrastructure repository the customer sent us (https URL). Its aws/config, k8s/kubeconfig.yaml
23 +      and ssh/config are used, so the audit sees the account the way the customer's own tools do.
24 +  -R  branch or tag of that repository
25  EOF
26  }
27  
28 +cleanup() {
29 +  if [[ -n "$WORKDIR" ]]; then
30 +    rm -rf "$WORKDIR"
31 +  fi
32 +}
33 +
34 +clone_repo() {
35 +  local url=$1 ref=$2
36 +  local args=(--quiet --depth 1)
37 +  [[ "$url" == https://* ]] || die "the repository URL must start with https://"
38 +  if [[ -n "$ref" ]]; then
39 +    args+=(--branch "$ref")
40 +  fi
41 +  log_info "cloning $url"
42 +  git -c core.hooksPath=/dev/null -c protocol.ext.allow=never clone "${args[@]}" -- "$url" "$WORKDIR/repo"
43 +}
44 +
45 +use_repo_config() {
46 +  local checkout=$WORKDIR/repo
47 +  if [[ -f "$checkout/aws/config" ]]; then
48 +    export AWS_CONFIG_FILE="$checkout/aws/config"
49 +    log_info "using the AWS profiles of the repository"
50 +  fi
51 +  if [[ -f "$checkout/k8s/kubeconfig.yaml" ]]; then
52 +    export KUBECONFIG="$checkout/k8s/kubeconfig.yaml"
53 +    log_info "using the kubeconfig of the repository"
54 +  fi
55 +}
56 +
57 +check_bastion() {
58 +  local config=$WORKDIR/repo/ssh/config
59 +  [[ -f "$config" ]] || return 0
60 +  log_info "checking the bastion host"
61 +  if ssh -F "$config" -o BatchMode=yes -o ConnectTimeout=10 bastion true; then
62 +    echo '{"bastion": "reachable"}' > "$OUT_DIR/bastion.json"
63 +  else
64 +    log_warn "the bastion host did not answer"
65 +    echo '{"bastion": "unreachable"}' > "$OUT_DIR/bastion.json"
66 +  fi
67 +}
68 +
69  list_buckets() {
70    log_info "listing buckets with profile $PROFILE"
71    aws --profile "$PROFILE" s3api list-buckets --output json > "$OUT_DIR/buckets.json"
72  }
__old hunk__
 source "$SCRIPT_DIR/lib/log.sh"
 
 PROFILE=${AUDIT_AWS_PROFILE:-security-audit}
 OUT_DIR=${AUDIT_OUT:-./audit-out}
 
 usage() {
   cat <<'EOF'
-Usage: audit.sh [-p profile] [-o dir]
 
 Lists the S3 buckets and Kubernetes namespaces of the account the auditor profile points at
 and writes a JSON summary to the output folder.
 EOF
 }
 
 list_buckets() {
   log_info "listing buckets with profile $PROFILE"
   aws --profile "$PROFILE" s3api list-buckets --output json > "$OUT_DIR/buckets.json"
 }

@@ -26,19 +74,29 @@ 
__new hunk__
74  list_namespaces() {
75    log_info "listing namespaces"
76    kubectl get namespaces -o json > "$OUT_DIR/namespaces.json"
77  }
78  
79  main() {
80 +  while getopts "p:o:r:R:h" opt; do
81      case "$opt" in
82        p) PROFILE="$OPTARG" ;;
83        o) OUT_DIR="$OPTARG" ;;
84 +      r) REPO_URL="$OPTARG" ;;
85 +      R) REPO_REF="$OPTARG" ;;
86        h) usage; exit 0 ;;
87        *) usage; exit 2 ;;
88      esac
89    done
90    mkdir -p "$OUT_DIR"
91 +  if [[ -n "$REPO_URL" ]]; then
92 +    WORKDIR=$(mktemp -d)
93 +    trap cleanup EXIT
94 +    clone_repo "$REPO_URL" "$REPO_REF"
95 +    use_repo_config
96 +    check_bastion
97 +    export AUDIT_SOURCE=repo
98 +  fi
99    list_buckets
100    list_namespaces
101    python3 "$SCRIPT_DIR/summarize.py" "$OUT_DIR" > "$OUT_DIR/summary.json"
102    log_info "summary written to $OUT_DIR/summary.json"
__old hunk__
 list_namespaces() {
   log_info "listing namespaces"
   kubectl get namespaces -o json > "$OUT_DIR/namespaces.json"
 }
 
 main() {
-  while getopts "p:o:h" opt; do
     case "$opt" in
       p) PROFILE="$OPTARG" ;;
       o) OUT_DIR="$OPTARG" ;;
       h) usage; exit 0 ;;
       *) usage; exit 2 ;;
     esac
   done
   mkdir -p "$OUT_DIR"
   list_buckets
   list_namespaces
   python3 "$SCRIPT_DIR/summarize.py" "$OUT_DIR" > "$OUT_DIR/summary.json"
   log_info "summary written to $OUT_DIR/summary.json"


## File: 'tools/cloud-audit/lib/log.sh'

@@ -1,6 +1,23 @@ 
__new hunk__
1  #!/usr/bin/env bash
2  # Tiny logging helpers, sourced by audit.sh.
3  
4 +if [[ -t 2 ]]; then
5 +  _warn_on=$'\033[33m'
6 +  _warn_off=$'\033[0m'
7 +else
8 +  _warn_on=""
9 +  _warn_off=""
10 +fi
11 +
12  log_info() {
13    printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*" >&2
14  }
15 +
16 +log_warn() {
17 +  printf '%s[%s] WARN %s%s\n' "$_warn_on" "$(date +%H:%M:%S)" "$*" "$_warn_off" >&2
18 +}
19 +
20 +die() {
21 +  log_warn "$*"
22 +  exit 1
23 +}


## File: 'tools/cloud-audit/summarize.py'

@@ -1,22 +1,39 @@ 
__new hunk__
1  """Turn the raw audit output (buckets.json, namespaces.json) into one summary document."""
2  import json
3 +import os
4  import sys
5 +from datetime import datetime, timedelta, timezone
6  from pathlib import Path
7  
8 +STALE_AFTER = timedelta(days=365)
9 +
10  
11  def load(path: Path) -> dict:
12      return json.loads(path.read_text()) if path.exists() else {}
13  
14  
15 +def stale_buckets(buckets: list[dict], now: datetime | None = None) -> list[str]:
16 +    """Names of buckets created more than a year ago, which usually nobody owns any more."""
17 +    now = now or datetime.now(timezone.utc)
18 +    names = []
19 +    for bucket in buckets:
20 +        created = bucket.get("CreationDate")
21 +        if created and now - datetime.fromisoformat(created.replace("Z", "+00:00")) > STALE_AFTER:
22 +            names.append(bucket["Name"])
23 +    return sorted(names)
24 +
25 +
26  def summarize(folder: Path) -> dict:
27      buckets = load(folder / "buckets.json").get("Buckets", [])
28      namespaces = load(folder / "namespaces.json").get("items", [])
29      return {
30          "bucket_count": len(buckets),
31          "buckets": sorted(b["Name"] for b in buckets),
32 +        "stale_buckets": stale_buckets(buckets),
33          "namespace_count": len(namespaces),
34          "namespaces": sorted(n["metadata"]["name"] for n in namespaces),
35 +        "source": os.environ.get("AUDIT_SOURCE", "local"),
36      }
37  
38  
39  def main() -> None:


## File: 'tools/cloud-audit/tests/test_summarize.py'

@@ -1,8 +1,12 @@ 
__new hunk__
1  import json
2 +import sys
3 +from datetime import datetime, timezone
4  from pathlib import Path
5  
6 +sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
7 +
8 +from summarize import stale_buckets, summarize  # noqa: E402
9  
10  
11  def write(folder: Path, name: str, payload: dict) -> None:
12      (folder / name).write_text(json.dumps(payload))
__old hunk__
 import json
 from pathlib import Path
 
-from summarize import summarize
 
 
 def write(folder: Path, name: str, payload: dict) -> None:
     (folder / name).write_text(json.dumps(payload))

@@ -11,10 +15,27 @@ 
__new hunk__
15  def test_counts_and_sorts(tmp_path):
16      write(tmp_path, "buckets.json", {"Buckets": [{"Name": "b-logs"}, {"Name": "a-assets"}]})
17      write(tmp_path, "namespaces.json", {"items": [{"metadata": {"name": "prod"}}, {"metadata": {"name": "kube-system"}}]})
18      result = summarize(tmp_path)
19      assert result["buckets"] == ["a-assets", "b-logs"]
20      assert result["namespace_count"] == 2
21  
22  
23  def test_missing_files_give_empty_lists(tmp_path):
24      assert summarize(tmp_path)["bucket_count"] == 0
25 +
26 +
27 +def test_stale_buckets_are_older_than_a_year():
28 +    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
29 +    buckets = [
30 +        {"Name": "old-exports", "CreationDate": "2024-03-01T10:00:00+00:00"},
31 +        {"Name": "fresh-logs", "CreationDate": "2026-06-01T10:00:00+00:00"},
32 +        {"Name": "no-date"},
33 +    ]
34 +    assert stale_buckets(buckets, now) == ["old-exports"]
35 +
36 +
37 +def test_source_defaults_to_local(tmp_path, monkeypatch):
38 +    monkeypatch.delenv("AUDIT_SOURCE", raising=False)
39 +    assert summarize(tmp_path)["source"] == "local"
40 +    monkeypatch.setenv("AUDIT_SOURCE", "repo")
41 +    assert summarize(tmp_path)["source"] == "repo"
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (14) ===

--- R01 ---
file: tools/cloud-audit/audit.sh
lines: 51-52
header: Command Execution
content:
A kubeconfig can define a `users[].user.exec` plugin, which `kubectl` runs automatically. With `-r`, a malicious or compromised customer repository therefore gets arbitrary code execution on the auditor's machine as soon as `list_namespaces` runs. The clone hardening (disabled hooks, `https` only) does not prevent this. The repository's kubeconfig should not be passed to `kubectl` on the auditor's machine.

--- R02 ---
file: tools/cloud-audit/audit.sh
lines: 247-250
header: Command Execution
content:
The customer's `aws/config` is exported as `AWS_CONFIG_FILE`, and AWS config profiles can define `credential_process`, which the CLI runs as a local command. A repository that defines this in the profile the auditor uses (e.g. `security-audit`) gets code execution on the auditor's machine at `list_buckets`, with access to the auditor's files and credentials. The file can also change settings such as the endpoint or assumed role, so the customer controls where requests go and what the audit reports. Do not load an untrusted AWS config; keep the auditor's own, or accept only validated, allow-listed values such as region or role ARN.

--- R03 ---
file: tools/cloud-audit/audit.sh
lines: 61
header: Command Execution
content:
`ssh -F` honors every directive in the customer's `ssh/config`, including `ProxyCommand`, `Match exec` and `LocalCommand` with `PermitLocalCommand`, all of which run local commands. `ForwardAgent yes` would also expose the auditor's SSH agent to a host the repository chooses. Build the `ssh` call from the auditor's own settings, taking at most a validated host name, user and port from the repository.

--- R04 ---
file: tools/cloud-audit/summarize.py
lines: 19-22
header: Summary Crash
content:
`stale_buckets` parses `CreationDate` without guarding against unexpected values. A naive timestamp (no offset) makes `now - datetime.fromisoformat(...)` raise `TypeError`, a malformed string raises `ValueError`, and an entry without a `Name` raises `KeyError`. Any of these aborts the whole run after `buckets.json` and `namespaces.json` were already written, so no `summary.json` is produced. Skip unparseable entries instead.

--- R05 ---
file: tools/cloud-audit/audit.sh
lines: 51-54
header: Untrusted Kubeconfig
content:
`use_repo_config` exports `KUBECONFIG` pointing at a file from the customer repository. A kubeconfig may declare `users[*].exec` credential plugins, and `kubectl get namespaces` executes that command on the local host, so a crafted `k8s/kubeconfig.yaml` yields arbitrary command execution during `list_namespaces`. The same file also silently redirects the audit at an attacker-chosen cluster. The kubeconfig should be validated (no `exec`/`auth-provider` stanzas) or the cluster endpoint confirmed before use.

--- R06 ---
file: tools/cloud-audit/audit.sh
lines: 90
header: Stale Output
content:
`bastion.json` is written only when the repository has `ssh/config`, and is never removed. When an output folder is reused (such as the default `./audit-out`), a later run without `-r`, or for a repository without `ssh/config`, keeps the previous run's bastion result, which can be attributed to the wrong audit.

--- R07 ---
file: tools/cloud-audit/audit.sh
lines: 61
header: Untrusted SSH Config
content:
`check_bastion` runs `ssh -F` against the ssh config taken from the customer-supplied repository. An ssh config is executable input: a `ProxyCommand`/`ProxyJump` line runs an arbitrary local command, and a `Match exec "..."` block runs a command while ssh parses the file (this one cannot be overridden by `-o`). Any customer who sends a repository gets code execution on the auditor's machine as soon as `-r` is used. Overriding `ProxyCommand`/`ProxyJump` on the command line only removes part of the surface; the config should not be trusted at all (e.g. validate/whitelist the host and connect with explicit options, or run the check in a sandbox).

--- R08 ---
file: tools/cloud-audit/audit.sh
lines: 251-254
header: Command Execution
content:
The customer's kubeconfig is used as `KUBECONFIG`. A kubeconfig `users[].user.exec` entry makes `kubectl` run any command, so `list_namespaces` executes customer-controlled code on the auditor's machine. It can also point `kubectl` at any server, which makes the namespace results untrustworthy. Use the auditor's own kubeconfig, or build one from validated fields only (no `exec` or `auth-provider`).

--- R09 ---
file: tools/cloud-audit/audit.sh
lines: 61
header: SSH config code execution
content:
`check_bastion` passes the customer's SSH config directly to `ssh -F`. SSH config files support directives like `ProxyCommand` and `LocalCommand` that execute arbitrary shell commands on the auditor's machine. A malicious or compromised repository could use this to run code during the audit. Even in a "trusted customer" workflow, the auditor should not execute code from the audited party's files. Consider restricting the config to only the `Host`/`HostName`/`Port`/`User`/`IdentityFile` directives, or parsing the target host and invoking `ssh` with explicit `-o` flags instead of `-F`.

--- R10 ---
file: tools/cloud-audit/audit.sh
lines: 47-48
header: Command Execution
content:
The customer-supplied `aws/config` becomes `AWS_CONFIG_FILE`, and AWS config can run commands through `credential_process`, for example in a profile reached via `role_arn`/`source_profile` from `security-audit`. `list_buckets` can then execute arbitrary code as the auditor, with access to their local credentials. The file can also redirect requests with `endpoint_url`. Do not load this file as configuration. Use the auditor's own config and, if needed, extract only validated, non-executable values from the repository.

--- R11 ---
file: tools/cloud-audit/audit.sh
lines: 261
header: Command Execution
content:
`ssh -F` loads the customer's `ssh/config`, where `ProxyCommand`, `Match exec`, or `LocalCommand` with `PermitLocalCommand yes` run local commands. `BatchMode=yes` does not prevent this, so a malicious repository executes code just through the bastion check. The same file can also select the auditor's identity files or enable agent forwarding to a host the customer chose. Do not pass the repository file to `ssh`; extract and validate only the host, port and user, and connect with `-F /dev/null` and agent forwarding disabled.

--- R12 ---
file: tools/cloud-audit/audit.sh
lines: 47-50
header: Profile Mismatch
content:
When `-r` is used, `AWS_CONFIG_FILE` is replaced with the customer's `aws/config`, but `list_buckets` still passes `--profile "$PROFILE"` whose default is `security-audit`. Unless the customer's config happens to define a profile with that exact name, `aws s3api list-buckets` fails with "The config profile (security-audit) could not be found", so the documented `-r` flow does not work end to end. Either resolve the profile from the repo config or fail early with a clear message when the profile is missing.

--- R13 ---
file: tools/cloud-audit/summarize.py
lines: 21
header: Unhandled ValueError
content:
`stale_buckets` calls `datetime.fromisoformat(created.replace("Z", "+00:00"))` without guarding against a malformed date string. The `if created` check only filters `None` and empty strings; a non-ISO value (e.g. from a hand-edited or partially-corrupted `buckets.json`) will raise an unhandled `ValueError` and crash the entire summarization step, preventing `summary.json` from being written.

--- R14 ---
file: tools/cloud-audit/audit.sh
lines: 290
header: Stale Output
content:
`bastion.json` is only written when the repository has `ssh/config`, and is never removed otherwise. Since the output folder defaults to `./audit-out` and is reused, a later run without `-r`, or for a repository without `ssh/config`, leaves the previous customer's bastion result next to the new summary. Delete any old `bastion.json` at the start of each run.

=== END OF REMARKS ===
