## PR Reviewer Guide 🔍

Here are some key observations to aid the review process:

### ⚠️ Risk checks: 2 finding(s) detected

- **Risky shapes (2):** `Removed Python function` in `app/api/backups.py`, `Removed Python function` in `app/backup/export.py`

### ⏱️ Estimated effort to review: 3 🔵🔵🔵⚪⚪

### 🧪 PR contains tests

### 🔒 Security concerns

**Pickle deserialization of untrusted input:**
 load_snapshot in app/backup/restore.py calls pickle.loads on bytes retrieved from a user-uploaded S3 object (via restore_from_upload). Pickle deserialization can execute arbitrary Python code, so a malicious actor who can upload a file to the workspace import prefix can achieve remote code execution on the server. The fix is to replace pickle with a safe serialization format (e.g. JSON, msgpack, or CBOR) or to use a restricted Unpickler that only permits the Snapshot class.

### ⚡ Recommended focus areas for review

#### 
**Pickle RCE**

load_snapshot calls pickle.loads on data fetched from user-uploaded S3 objects. A malicious workspace admin can upload a crafted pickle payload to their import prefix and trigger arbitrary code execution on the server during restore. This is a remote code execution vulnerability because the deserialized data is fully attacker-controlled.



**Missing comment cleanup**

apply_snapshot deletes existing documents before re-inserting them, but does not delete existing comments. On a second restore into the same workspace, old comments remain alongside the new ones, producing duplicates and orphaned rows that reference deleted documents.

**Suggested fix**

```text
session.execute("DELETE FROM documents WHERE workspace_id = %s", (workspace_id,))
session.execute("DELETE FROM comments WHERE workspace_id = %s", (workspace_id,))
```



