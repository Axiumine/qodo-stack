# Judge input item-396

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-396.json. Use only this file and the rubric.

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


## File: 'app/api/admin_users.py'

@@ -1,12 +1,16 @@ 
__new hunk__
1  import logging
2 +from datetime import UTC, datetime
3  
4  from fastapi import APIRouter, Depends, HTTPException, status
5 +from pydantic import BaseModel
6  from sqlalchemy import select
7 +from sqlalchemy.exc import IntegrityError
8  
9 +from app.auth.permissions import active_roles, get_permissions, require_admin, require_scope
10 +from app.auth.scopes import ROLES, allows
11  from app.db import SessionLocal
12 +from app.models.user import User, UserRole
13  
14  logger = logging.getLogger(__name__)
15  router = APIRouter(prefix="/admin/users", tags=["admin"])
16  
__old hunk__
 import logging
 
 from fastapi import APIRouter, Depends, HTTPException, status
 from sqlalchemy import select
 
-from app.auth.permissions import require_admin
 from app.db import SessionLocal
-from app.models.user import User
 
 logger = logging.getLogger(__name__)
 router = APIRouter(prefix="/admin/users", tags=["admin"])
 

@@ -22,6 +26,61 @@ 
__new hunk__
26  def get_user(user_id: int, _: int = Depends(require_admin)) -> dict:
27      with SessionLocal() as session:
28          user = session.get(User, user_id)
29          if user is None:
30              raise HTTPException(status.HTTP_404_NOT_FOUND, "no such user")
31          return {"id": user.id, "email": user.email}
32 +
33 +
34 +class RoleChange(BaseModel):
35 +    role: str
36 +
37 +
38 +def checked_role(change: RoleChange) -> str:
39 +    if change.role not in ROLES:
40 +        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"unknown role {change.role}")
41 +    return change.role
42 +
43 +
44 +def guard_owner_role(role: str, actor: int) -> None:
45 +    if role == "owner" and not allows(get_permissions(actor), "owners:write"):
46 +        raise HTTPException(status.HTTP_403_FORBIDDEN, "only owners can change the owner role")
47 +
48 +
49 +@router.get("/{user_id}/roles")
50 +def list_roles(user_id: int, _: int = Depends(require_scope("roles:read"))) -> dict:
51 +    return {"user_id": user_id, "roles": active_roles(user_id)}
52 +
53 +
54 +@router.post("/{user_id}/roles", status_code=status.HTTP_201_CREATED)
55 +def grant_role(user_id: int, change: RoleChange, actor: int = Depends(require_scope("roles:write"))) -> dict:
56 +    role = checked_role(change)
57 +    guard_owner_role(role, actor)
58 +    with SessionLocal() as session:
59 +        if session.get(User, user_id) is None:
60 +            raise HTTPException(status.HTTP_404_NOT_FOUND, "no such user")
61 +        session.add(UserRole(user_id=user_id, role=role, granted_by=actor))
62 +        try:
63 +            session.commit()
64 +        except IntegrityError:
65 +            session.rollback()
66 +    logger.info("role %s granted to user %s by %s", role, user_id, actor)
67 +    return {"user_id": user_id, "roles": active_roles(user_id)}
68 +
69 +
70 +@router.delete("/{user_id}/roles/{role}")
71 +def revoke_role(user_id: int, role: str, actor: int = Depends(require_scope("roles:write"))) -> dict:
72 +    guard_owner_role(role, actor)
73 +    if role == "owner" and user_id == actor:
74 +        raise HTTPException(status.HTTP_409_CONFLICT, "owners cannot drop their own owner role")
75 +    with SessionLocal() as session:
76 +        current = session.scalar(
77 +            select(UserRole)
78 +            .where(UserRole.user_id == user_id, UserRole.role == role)
79 +            .where(UserRole.revoked_at.is_(None))
80 +        )
81 +        if current is None:
82 +            raise HTTPException(status.HTTP_404_NOT_FOUND, "role not granted")
83 +        current.revoked_at = datetime.now(UTC)
84 +        session.commit()
85 +    logger.info("role %s revoked from user %s by %s", role, user_id, actor)
86 +    return {"user_id": user_id, "roles": active_roles(user_id)}


## File: 'app/auth/permissions.py'

@@ -1,9 +1,13 @@ 
__new hunk__
1 +from collections.abc import Callable
2 +from functools import lru_cache
3 +
4  from fastapi import Depends, HTTPException, Request, status
5  from sqlalchemy import select
6  
7 +from app.auth.scopes import allows, scopes_for
8  from app.db import SessionLocal
9 +from app.models.user import UserRole
10  
11  
12  def get_current_user_id(request: Request) -> int:
13      user_id = getattr(request.state, "user_id", None)
__old hunk__
 from fastapi import Depends, HTTPException, Request, status
 from sqlalchemy import select
 
 from app.db import SessionLocal
-from app.models.user import User
 
 
 def get_current_user_id(request: Request) -> int:
     user_id = getattr(request.state, "user_id", None)

@@ -10,11 +14,31 @@ def get_current_user_id(request: Request) -> int:
__new hunk__
14      if user_id is None:
15          raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not signed in")
16      return user_id
17  
18  
19 +def active_roles(user_id: int) -> list[str]:
20      with SessionLocal() as session:
21 +        rows = session.scalars(
22 +            select(UserRole.role)
23 +            .where(UserRole.user_id == user_id)
24 +            .where(UserRole.revoked_at == None)
25 +            .order_by(UserRole.role)
26 +        )
27 +        return list(rows)
28 +
29 +
30 +@lru_cache(maxsize=4096)
31 +def get_permissions(user_id: int) -> frozenset[str]:
32 +    return scopes_for(active_roles(user_id))
33 +
34 +
35 +def require_scope(needed: str) -> Callable[[int], int]:
36 +    def dependency(user_id: int = Depends(get_current_user_id)) -> int:
37 +        if not allows(get_permissions(user_id), needed):
38 +            raise HTTPException(status.HTTP_403_FORBIDDEN, f"missing permission {needed}")
39 +        return user_id
40 +
41 +    return dependency
42 +
43 +
44 +require_admin = require_scope("users:write")
__old hunk__
     if user_id is None:
         raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not signed in")
     return user_id
 
 
-def require_admin(user_id: int = Depends(get_current_user_id)) -> int:
     with SessionLocal() as session:
-        is_admin = session.scalar(select(User.is_admin).where(User.id == user_id))
-    if not is_admin:
-        raise HTTPException(status.HTTP_403_FORBIDDEN, "admin only")
-    return user_id


## File: 'app/auth/scopes.py'

@@ -0,0 +1,33 @@
__new hunk__
1 +import re
2 +from collections.abc import Iterable
3 +from functools import lru_cache
4 +
5 +ROLES = ("owner", "admin", "billing", "support", "viewer")
6 +
7 +ROLE_SCOPES: dict[str, tuple[str, ...]] = {
8 +    "owner": ("*:*",),
9 +    "admin": ("users:*", "roles:*", "invoices:*", "tickets:*"),
10 +    "billing": ("invoices:*", "payments:read"),
11 +    "support": ("tickets:*", "users:read"),
12 +    "viewer": ("invoices:read", "tickets:read", "users:read"),
13 +}
14 +
15 +
16 +@lru_cache(maxsize=64)
17 +def compile_scope(pattern: str) -> re.Pattern[str]:
18 +    return re.compile(re.escape(pattern).replace(r"\*", "[^:]+"))
19 +
20 +
21 +def scope_matches(pattern: str, needed: str) -> bool:
22 +    return compile_scope(pattern).fullmatch(needed) is not None
23 +
24 +
25 +def scopes_for(roles: Iterable[str], extra: frozenset[str] = frozenset()) -> frozenset[str]:
26 +    granted = set(extra)
27 +    for role in roles:
28 +        granted.update(ROLE_SCOPES.get(role, ()))
29 +    return frozenset(granted)
30 +
31 +
32 +def allows(granted: frozenset[str], needed: str) -> bool:
33 +    return any(scope_matches(pattern, needed) for pattern in granted)


## File: 'app/models/user.py'

@@ -1,5 +1,7 @@ 
__new hunk__
1 +from datetime import datetime
2 +
3 +from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, Text, func, text
4  from sqlalchemy.orm import Mapped, mapped_column
5  
6  from app.db import Base
7  
__old hunk__
-from sqlalchemy import BigInteger, Boolean, Text
 from sqlalchemy.orm import Mapped, mapped_column
 
 from app.db import Base
 

@@ -7,6 +9,27 @@ 
__new hunk__
9  class User(Base):
10      __tablename__ = "users"
11  
12      id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
13      email: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
14      is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
15 +
16 +
17 +class UserRole(Base):
18 +    __tablename__ = "user_roles"
19 +    __table_args__ = (
20 +        Index(
21 +            "user_roles_active_uq",
22 +            "user_id",
23 +            "role",
24 +            unique=True,
25 +            postgresql_where=text("revoked_at IS NULL"),
26 +            sqlite_where=text("revoked_at IS NULL"),
27 +        ),
28 +    )
29 +
30 +    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
31 +    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
32 +    role: Mapped[str] = mapped_column(Text, nullable=False)
33 +    granted_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
34 +    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
35 +    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


## File: 'tests/test_permissions.py'

@@ -0,0 +1,67 @@
__new hunk__
1 +from datetime import UTC, datetime
2 +
3 +import pytest
4 +from fastapi import HTTPException
5 +
6 +from app.auth import permissions
7 +from app.auth.scopes import allows, scope_matches, scopes_for
8 +from app.db import Base, SessionLocal
9 +from app.models.user import User, UserRole
10 +
11 +TABLES = [User.__table__, UserRole.__table__]
12 +
13 +
14 +@pytest.fixture(autouse=True)
15 +def fresh_db():
16 +    with SessionLocal() as session:
17 +        bind = session.get_bind()
18 +    Base.metadata.create_all(bind, tables=TABLES)
19 +    permissions.get_permissions.cache_clear()
20 +    yield
21 +    Base.metadata.drop_all(bind, tables=TABLES)
22 +
23 +
24 +def add_role(user_id, role, revoked=False):
25 +    with SessionLocal() as session:
26 +        row = UserRole(user_id=user_id, role=role)
27 +        if revoked:
28 +            row.revoked_at = datetime.now(UTC)
29 +        session.add(row)
30 +        session.commit()
31 +
32 +
33 +def test_wildcards_match_one_segment_only():
34 +    assert scope_matches("invoices:*", "invoices:read")
35 +    assert not scope_matches("invoices:*", "invoices")
36 +    assert not scope_matches("invoices:*", "xinvoices:read")
37 +    assert not scope_matches("invoices:read", "invoices:read:all")
38 +    assert scope_matches("*:*", "tickets:write")
39 +
40 +
41 +def test_scopes_for_unknown_role_grants_nothing():
42 +    assert scopes_for(["intruder"]) == frozenset()
43 +    assert scopes_for([], frozenset({"tickets:read"})) == frozenset({"tickets:read"})
44 +
45 +
46 +def test_billing_can_read_payments_but_not_manage_users():
47 +    granted = scopes_for(["billing"])
48 +    assert allows(granted, "payments:read")
49 +    assert allows(granted, "invoices:write")
50 +    assert not allows(granted, "users:write")
51 +
52 +
53 +def test_permissions_ignore_revoked_roles():
54 +    add_role(7, "support")
55 +    add_role(7, "admin", revoked=True)
56 +    granted = permissions.get_permissions(7)
57 +    assert allows(granted, "tickets:write")
58 +    assert not allows(granted, "roles:write")
59 +
60 +
61 +def test_require_scope_refuses_a_user_without_the_scope():
62 +    add_role(8, "viewer")
63 +    check = permissions.require_scope("invoices:write")
64 +    with pytest.raises(HTTPException) as caught:
65 +        check(user_id=8)
66 +    assert caught.value.status_code == 403
67 +    assert permissions.require_scope("invoices:read")(user_id=8) == 8


## File: 'migrations/0042_user_roles.sql'

@@ -0,0 +1,15 @@
__new hunk__
1 +-- Role-based permissions replace the users.is_admin flag (kept until the next release for rollback).
2 +-- Every current admin had full rights, so each becomes an owner; owners delegate the narrower roles.
3 +CREATE TABLE user_roles (
4 +    id          bigserial PRIMARY KEY,
5 +    user_id     bigint      NOT NULL REFERENCES users (id) ON DELETE CASCADE,
6 +    role        text        NOT NULL CHECK (role IN ('owner', 'admin', 'billing', 'support', 'viewer')),
7 +    granted_by  bigint      REFERENCES users (id) ON DELETE SET NULL,
8 +    granted_at  timestamptz NOT NULL DEFAULT now(),
9 +    revoked_at  timestamptz
10 +);
11 +
12 +CREATE UNIQUE INDEX user_roles_active_uq ON user_roles (user_id, role) WHERE revoked_at IS NULL;
13 +
14 +INSERT INTO user_roles (user_id, role)
15 +SELECT id, 'owner' FROM users WHERE is_admin;
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (5) ===

--- R01 ---
file: app/auth/permissions.py
lines: 30-32
header: Stale Permissions
content:
`get_permissions` is wrapped in `lru_cache` keyed only on `user_id` and is never invalidated. After `revoke_role` sets `revoked_at`, or after a role is granted, every subsequent request keeps serving the previously cached scope set until the process restarts or the 4096-entry LRU evicts that user. Concretely: an admin revokes a support agent's role (the endpoint returns 200 and logs the revocation), but that agent still passes `require_scope("tickets:write")` for the lifetime of the worker. This also makes `guard_owner_role` in the admin endpoints operate on stale data. Drop the cache, or use a short-TTL cache and clear/invalidate it on every grant/revoke (note that clearing only helps within a single process, so a multi-worker deployment needs a shared invalidation signal).

--- R02 ---
file: app/api/admin_users.py
lines: 71-72
header: Missing Validation
content:
`revoke_role` takes `role` straight from the URL path and never runs it through `checked_role`, unlike `grant_role`. An unknown role (e.g. `DELETE /admin/users/7/roles/intruder`) returns 404 "role not granted" instead of the 422 "unknown role" that the same input produces on the grant side, which makes client-side error handling inconsistent and hides typos behind a not-found response.

--- R03 ---
file: app/api/admin_users.py
lines: 61-66
header: Possible Bug
content:
When granting a role that already exists for the user, the endpoint catches IntegrityError and rolls back but still logs success and returns response, leading to silent failure or incorrect state.

--- R04 ---
file: app/api/admin_users.py
lines: 62-65
header: Swallowed Error
content:
`grant_role` catches `IntegrityError`, rolls back, and then falls through to the success path: it logs "role granted" and returns 201 with the current role list. A duplicate grant (the partial unique index `user_roles_active_uq` fires) is therefore indistinguishable from a real grant, and any other integrity failure — e.g. the target user being deleted between the `session.get` check and the commit, which trips the `users.id` foreign key — is silently reported as success too. Re-raise as a conflict so the caller sees what happened.

--- R05 ---
file: app/models/user.py
lines: 32
header: Schema Drift
content:
The migration adds `CHECK (role IN ('owner', 'admin', 'billing', 'support', 'viewer'))` but the ORM model declares `role` as plain `Text` with no constraint. Any environment that builds the schema from metadata (the new test fixture does exactly this via `Base.metadata.create_all`) will accept role strings the production database rejects, so a bad write is only caught in production, and the tests never exercise the constraint.

=== END OF REMARKS ===
