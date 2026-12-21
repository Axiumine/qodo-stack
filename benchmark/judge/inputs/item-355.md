# Judge input item-355

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-355.json. Use only this file and the rubric.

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


## File: 'app/admin/routes.py'

@@ -0,0 +1,97 @@
__new hunk__
1 +"""Organisation administration: list members, change roles, suspend and reinstate.
2 +
3 +Members of other organisations answer 404 like ids that do not exist, so the API does not reveal which ids are taken
4 +elsewhere.
5 +"""
6 +
7 +from datetime import datetime, timezone
8 +from typing import Literal
9 +
10 +from fastapi import APIRouter, Depends, HTTPException
11 +from pydantic import BaseModel
12 +from sqlalchemy import select
13 +from sqlalchemy.orm import Session
14 +
15 +from app.auth.deps import get_current_user, get_db, require_role
16 +from app.models import Member
17 +
18 +router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_role("admin"))])
19 +
20 +
21 +class MemberOut(BaseModel):
22 +    id: int
23 +    email: str
24 +    role: str
25 +    suspended: bool
26 +
27 +
28 +class RoleChange(BaseModel):
29 +    role: Literal["admin", "member"]
30 +
31 +
32 +def to_out(member: Member) -> MemberOut:
33 +    return MemberOut(id=member.id, email=member.email, role=member.role, suspended=member.suspended_at is not None)
34 +
35 +
36 +def load_member(db: Session, org_id: int, member_id: int) -> Member:
37 +    member = db.scalar(select(Member).where(Member.id == member_id, Member.org_id == org_id))
38 +    if member is None:
39 +        raise HTTPException(status_code=404, detail="member not found")
40 +    return member
41 +
42 +
43 +@router.get("/members")
44 +def list_members(
45 +    status: Literal["active", "suspended", "all"] = "active",
46 +    admin: Member = Depends(get_current_user),
47 +    db: Session = Depends(get_db),
48 +) -> list[MemberOut]:
49 +    query = select(Member).where(Member.org_id == admin.org_id).order_by(Member.email)
50 +    if status == "active":
51 +        query = query.where(Member.suspended_at == None)
52 +    elif status == "suspended":
53 +        query = query.where(Member.suspended_at.is_not(None))
54 +    return [to_out(member) for member in db.scalars(query)]
55 +
56 +
57 +@router.patch("/members/{member_id}/role")
58 +def change_role(
59 +    member_id: int,
60 +    body: RoleChange,
61 +    admin: Member = Depends(get_current_user),
62 +    db: Session = Depends(get_db),
63 +) -> MemberOut:
64 +    member = load_member(db, admin.org_id, member_id)
65 +    if member.id == admin.id and body.role != "admin":
66 +        raise HTTPException(status_code=409, detail="you cannot remove your own admin role")
67 +    member.role = body.role
68 +    db.commit()
69 +    return to_out(member)
70 +
71 +
72 +@router.post("/members/{member_id}/suspend")
73 +def suspend_member(
74 +    member_id: int,
75 +    admin: Member = Depends(get_current_user),
76 +    db: Session = Depends(get_db),
77 +) -> MemberOut:
78 +    member = load_member(db, admin.org_id, member_id)
79 +    if member.id == admin.id:
80 +        raise HTTPException(status_code=409, detail="you cannot suspend yourself")
81 +    if member.suspended_at is None:
82 +        member.suspended_at = datetime.now(timezone.utc)
83 +        db.commit()
84 +    return to_out(member)
85 +
86 +
87 +@router.post("/members/{member_id}/reinstate")
88 +def reinstate_member(
89 +    member_id: int,
90 +    admin: Member = Depends(get_current_user),
91 +    db: Session = Depends(get_db),
92 +) -> MemberOut:
93 +    member = load_member(db, admin.org_id, member_id)
94 +    if member.suspended_at is not None:
95 +        member.suspended_at = None
96 +        db.commit()
97 +    return to_out(member)


## File: 'app/auth/deps.py'

@@ -1,5 +1,5 @@ 
__new hunk__
1 +from collections.abc import Callable, Iterator
2  
3  from fastapi import Depends, Header, HTTPException
4  from sqlalchemy import select
5  from sqlalchemy.orm import Session
__old hunk__
-from collections.abc import Iterator
 
 from fastapi import Depends, Header, HTTPException
 from sqlalchemy import select
 from sqlalchemy.orm import Session

@@ -20,10 +20,21 @@ 
__new hunk__
20  def get_current_user(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> Member:
21      scheme, _, token = authorization.partition(" ")
22      if scheme.lower() != "bearer" or not token:
23          raise HTTPException(status_code=401, detail="missing bearer token")
24      member = db.scalar(
25          select(Member).join(ApiToken, ApiToken.member_id == Member.id).where(ApiToken.token_hash == hash_token(token))
26      )
27 +    if member is None or member.suspended_at is not None:
28          raise HTTPException(status_code=401, detail="invalid token")
29      return member
30 +
31 +
32 +def require_role(*roles: str) -> Callable[..., Member]:
33 +    """Dependency that lets the request through only for members holding one of the roles."""
34 +
35 +    def dependency(user: Member = Depends(get_current_user)) -> Member:
36 +        if user.role not in roles:
37 +            raise HTTPException(status_code=403, detail="insufficient role")
38 +        return user
39 +
40 +    return dependency
__old hunk__
 def get_current_user(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> Member:
     scheme, _, token = authorization.partition(" ")
     if scheme.lower() != "bearer" or not token:
         raise HTTPException(status_code=401, detail="missing bearer token")
     member = db.scalar(
         select(Member).join(ApiToken, ApiToken.member_id == Member.id).where(ApiToken.token_hash == hash_token(token))
     )
-    if member is None:
         raise HTTPException(status_code=401, detail="invalid token")
     return member


## File: 'app/main.py'

@@ -1,6 +1,8 @@ 
__new hunk__
1  from fastapi import FastAPI
2  
3 +from app.admin.routes import router as admin_router
4  from app.documents.routes import router as documents_router
5  
6  app = FastAPI(title="Workspace API")
7  app.include_router(documents_router)
8 +app.include_router(admin_router)


## File: 'app/models.py'

@@ -18,12 +18,13 @@ 
__new hunk__
18  class Member(Base):
19      __tablename__ = "members"
20  
21      id: Mapped[int] = mapped_column(primary_key=True)
22      org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
23      email: Mapped[str] = mapped_column(String(320), unique=True)
24      role: Mapped[str] = mapped_column(String(20), default="member")
25      created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
26 +    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
27  
28  
29  class ApiToken(Base):
30      __tablename__ = "api_tokens"


## File: 'tests/test_admin.py'

@@ -0,0 +1,94 @@
__new hunk__
1 +import pytest
2 +from fastapi.testclient import TestClient
3 +from sqlalchemy import create_engine
4 +from sqlalchemy.orm import sessionmaker
5 +from sqlalchemy.pool import StaticPool
6 +
7 +from app.auth.deps import get_db
8 +from app.main import app
9 +from app.models import ApiToken, Base, Member, Organization
10 +from app.security import hash_token
11 +
12 +
13 +@pytest.fixture()
14 +def db():
15 +    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
16 +    Base.metadata.create_all(engine)
17 +    session = sessionmaker(bind=engine)()
18 +    app.dependency_overrides[get_db] = lambda: session
19 +    yield session
20 +    app.dependency_overrides.clear()
21 +    session.close()
22 +    engine.dispose()
23 +
24 +
25 +@pytest.fixture()
26 +def people(db):
27 +    acme, other = Organization(name="Acme"), Organization(name="Other")
28 +    db.add_all([acme, other])
29 +    db.flush()
30 +    members = {
31 +        "admin": Member(org_id=acme.id, email="admin@acme.test", role="admin"),
32 +        "bob": Member(org_id=acme.id, email="bob@acme.test", role="member"),
33 +        "eve": Member(org_id=other.id, email="eve@other.test", role="admin"),
34 +    }
35 +    db.add_all(members.values())
36 +    db.flush()
37 +    db.add_all(ApiToken(member_id=m.id, token_hash=hash_token(f"{key}-token")) for key, m in members.items())
38 +    db.commit()
39 +    return members
40 +
41 +
42 +def auth(key):
43 +    return {"Authorization": f"Bearer {key}-token"}
44 +
45 +
46 +client = TestClient(app)
47 +
48 +
49 +def test_requires_a_token(people):
50 +    assert client.get("/admin/members").status_code == 401
51 +
52 +
53 +def test_requires_the_admin_role(people):
54 +    assert client.get("/admin/members", headers=auth("bob")).status_code == 403
55 +    assert client.post(f"/admin/members/{people['admin'].id}/suspend", headers=auth("bob")).status_code == 403
56 +    assert client.patch(f"/admin/members/{people['bob'].id}/role", json={"role": "admin"}, headers=auth("bob")).status_code == 403
57 +
58 +
59 +def test_lists_only_the_own_organisation(people):
60 +    response = client.get("/admin/members", headers=auth("admin"))
61 +    assert response.status_code == 200
62 +    assert [m["email"] for m in response.json()] == ["admin@acme.test", "bob@acme.test"]
63 +
64 +
65 +def test_members_of_other_organisations_are_not_found(people):
66 +    response = client.post(f"/admin/members/{people['eve'].id}/suspend", headers=auth("admin"))
67 +    assert response.status_code == 404
68 +
69 +
70 +def test_suspension_blocks_the_token_until_reinstated(people):
71 +    bob = people["bob"].id
72 +    assert client.post(f"/admin/members/{bob}/suspend", headers=auth("admin")).json()["suspended"] is True
73 +    assert client.get("/admin/members", headers=auth("bob")).status_code == 401
74 +    active = client.get("/admin/members", headers=auth("admin")).json()
75 +    suspended = client.get("/admin/members?status=suspended", headers=auth("admin")).json()
76 +    assert [m["email"] for m in active] == ["admin@acme.test"]
77 +    assert [m["email"] for m in suspended] == ["bob@acme.test"]
78 +    assert client.post(f"/admin/members/{bob}/reinstate", headers=auth("admin")).json()["suspended"] is False
79 +    assert client.get("/admin/members", headers=auth("bob")).status_code == 403
80 +
81 +
82 +def test_admins_cannot_lock_themselves_out(people):
83 +    me = people["admin"].id
84 +    assert client.post(f"/admin/members/{me}/suspend", headers=auth("admin")).status_code == 409
85 +    assert client.patch(f"/admin/members/{me}/role", json={"role": "member"}, headers=auth("admin")).status_code == 409
86 +
87 +
88 +def test_role_change(people):
89 +    response = client.patch(f"/admin/members/{people['bob'].id}/role", json={"role": "admin"}, headers=auth("admin"))
90 +    assert response.status_code == 200
91 +    assert response.json()["role"] == "admin"
92 +    assert client.get("/admin/members", headers=auth("bob")).status_code == 200
93 +    bad = client.patch(f"/admin/members/{people['bob'].id}/role", json={"role": "owner"}, headers=auth("admin"))
94 +    assert bad.status_code == 422


## File: 'migrations/0031_member_suspension.sql'

@@ -0,0 +1 @@
__new hunk__
1 +ALTER TABLE members ADD COLUMN suspended_at timestamptz;
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: tests/test_admin.py
lines: 20
header: Test Isolation
content:
The `db` fixture teardown calls `app.dependency_overrides.clear()`, which removes every override registered on the app, not just the `get_db` one set here. If another test module registers an override and these tests run in between, that override is silently dropped and later tests can fail or silently exercise the real dependency. Removing only the `get_db` override avoids the cross-test interference.

--- R02 ---
file: app/admin/routes.py
lines: 49-54
header: Unbounded Listing
content:
`GET /admin/members` selects every member of the organisation with no limit or pagination and serialises the whole result set in one response. For an organisation with a large membership this pulls the full member table into memory on a single request, and the endpoint is reachable by any admin (including via a simple loop or a crawler). Adding `limit`/`offset` (or cursor) parameters with a maximum page size would bound the query.

=== END OF REMARKS ===
