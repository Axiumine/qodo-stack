# Judge input item-428

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-428.json. Use only this file and the rubric.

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

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: tools/cloud-audit/audit.sh
lines: 47-50
header: Possible Bug
content:
With `-r`, the customer's `aws/config` is exported as `AWS_CONFIG_FILE`, but `list_buckets` still passes `--profile "$PROFILE"`, which defaults to `security-audit`. Unless the operator also passes `-p` with a profile that exists in the customer's config, the AWS CLI fails with "The config profile (security-audit) could not be found", so the documented `-r` flow does not work out of the box. Either pick a profile from the cloned config when none was given explicitly, or fail early with a clear message telling the operator to pass `-p`.

--- R02 ---
file: tools/cloud-audit/audit.sh
lines: 92
header: Unchecked mktemp
content:
If `mktemp -d` fails (e.g. `TMPDIR` unset/unwritable), `WORKDIR` becomes empty and the clone target degrades to `/repo`, producing a confusing failure instead of a clear error. The script also then registers a cleanup trap on an empty path.

--- R03 ---
file: tools/cloud-audit/audit.sh
lines: 94-98
header: Possible Bug
content:
The script clones a customer repository but does not check if the clone succeeds. If the clone fails, subsequent steps may fail due to missing files or directories, causing unhandled errors.

--- R04 ---
file: tools/cloud-audit/summarize.py
lines: 19-22
header: Possible Bug
content:
`stale_buckets` parses every `CreationDate` unconditionally. A single bucket whose date is malformed, or whose value is timezone-naive (no offset), raises `ValueError`/`TypeError` and aborts the whole summary, so `summary.json` is never written even though the rest of the audit succeeded. AWS normally returns an offset, so this only triggers on unexpected data, but the failure mode is total.

=== END OF REMARKS ===
