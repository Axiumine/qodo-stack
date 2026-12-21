# Judge input item-309

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-309.json. Use only this file and the rubric.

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


## File: 'app/geo/distance.py'

@@ -0,0 +1,31 @@
__new hunk__
1 +"""Great-circle distances and search boxes on a spherical Earth (error below 0.5 %)."""
2 +import math
3 +
4 +EARTH_RADIUS_KM = 6371.0088
5 +
6 +
7 +def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
8 +    phi1, phi2 = math.radians(lat1), math.radians(lat2)
9 +    dphi = math.radians(lat2 - lat1)
10 +    dlmb = math.radians(lon2 - lon1)
11 +    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
12 +    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))
13 +
14 +
15 +def bounding_box(lat: float, lon: float, radius_km: float) -> tuple[float, float, list[tuple[float, float]]]:
16 +    """Latitude range and one or two longitude ranges that hold every point within radius_km of (lat, lon).
17 +
18 +    The box is larger than the circle; callers filter the candidates with haversine_km.
19 +    """
20 +    angular = radius_km / EARTH_RADIUS_KM
21 +    dlat = math.degrees(angular)
22 +    min_lat, max_lat = lat - dlat, lat + dlat
23 +    if min_lat <= -90 or max_lat >= 90:
24 +        return max(min_lat, -90.0), min(max_lat, 90.0), [(-180.0, 180.0)]
25 +    dlon = math.degrees(math.asin(math.sin(angular) / math.cos(math.radians(lat))))
26 +    min_lon, max_lon = lon - dlon, lon + dlon
27 +    if min_lon < -180:
28 +        return min_lat, max_lat, [(min_lon + 360, 180.0), (-180.0, max_lon)]
29 +    if max_lon > 180:
30 +        return min_lat, max_lat, [(min_lon, 180.0), (-180.0, max_lon - 360)]
31 +    return min_lat, max_lat, [(min_lon, max_lon)]


## File: 'app/stores/nearby.py'

@@ -0,0 +1,32 @@
__new hunk__
1 +"""Stores around a point, nearest first."""
2 +from sqlalchemy import text
3 +from sqlalchemy.orm import Session
4 +
5 +from app.geo.distance import bounding_box, haversine_km
6 +
7 +
8 +def nearby_stores(session: Session, lat: float, lon: float, radius_km: float, limit: int) -> list[dict]:
9 +    min_lat, max_lat, lon_ranges = bounding_box(lat, lon, radius_km)
10 +    params: dict[str, float] = {"min_lat": min_lat, "max_lat": max_lat}
11 +    lon_clauses = []
12 +    for i, (low, high) in enumerate(lon_ranges):
13 +        lon_clauses.append(f"lon BETWEEN :lon_low_{i} AND :lon_high_{i}")
14 +        params[f"lon_low_{i}"] = low
15 +        params[f"lon_high_{i}"] = high
16 +    rows = session.execute(
17 +        text(
18 +            "SELECT id, name, lat, lon FROM stores "
19 +            f"WHERE active AND lat BETWEEN :min_lat AND :max_lat AND ({' OR '.join(lon_clauses)})"
20 +        ),
21 +        params,
22 +    ).all()
23 +    found = []
24 +    for row in rows:
25 +        distance = haversine_km(lat, lon, float(row.lat), float(row.lon))
26 +        if distance <= radius_km:
27 +            found.append((distance, row.id, row.name))
28 +    found.sort()
29 +    return [
30 +        {"id": store_id, "name": name, "distance_km": round(distance, 2)}
31 +        for distance, store_id, name in found[:limit]
32 +    ]


## File: 'app/stores/routes.py'

@@ -1,9 +1,10 @@ 
__new hunk__
1 +from fastapi import APIRouter, Depends, Query
2  from sqlalchemy import text
3  from sqlalchemy.orm import Session
4  
5  from app.db import get_session
6 +from app.stores.nearby import nearby_stores
7  
8  router = APIRouter(prefix="/stores")
9  
10  
__old hunk__
-from fastapi import APIRouter, Depends
 from sqlalchemy import text
 from sqlalchemy.orm import Session
 
 from app.db import get_session
 
 router = APIRouter(prefix="/stores")
 
 

@@ -10,4 +11,15 @@ router = APIRouter(prefix="/stores")
__new hunk__
11  @router.get("")
12  def list_stores(session: Session = Depends(get_session)) -> list[dict]:
13      rows = session.execute(text("SELECT id, name, lat, lon FROM stores WHERE active ORDER BY name")).all()
14      return [{"id": row.id, "name": row.name, "lat": row.lat, "lon": row.lon} for row in rows]
15 +
16 +
17 +@router.get("/nearby")
18 +def stores_nearby(
19 +    lat: float = Query(ge=-90, le=90),
20 +    lon: float = Query(ge=-180, le=180),
21 +    radius_km: float = Query(default=10, gt=0, le=100),
22 +    limit: int = Query(default=20, ge=1, le=50),
23 +    session: Session = Depends(get_session),
24 +) -> list[dict]:
25 +    return nearby_stores(session, lat, lon, radius_km, limit)


## File: 'tests/test_geo.py'

@@ -0,0 +1,82 @@
__new hunk__
1 +import math
2 +from types import SimpleNamespace
3 +
4 +import pytest
5 +
6 +from app.geo.distance import EARTH_RADIUS_KM, bounding_box, haversine_km
7 +from app.stores.nearby import nearby_stores
8 +
9 +
10 +def destination(lat, lon, bearing_deg, distance_km):
11 +    """Point reached from (lat, lon) after distance_km on the given initial bearing."""
12 +    angular = distance_km / EARTH_RADIUS_KM
13 +    phi1, lmb1, theta = math.radians(lat), math.radians(lon), math.radians(bearing_deg)
14 +    phi2 = math.asin(math.sin(phi1) * math.cos(angular) + math.cos(phi1) * math.sin(angular) * math.cos(theta))
15 +    lmb2 = lmb1 + math.atan2(
16 +        math.sin(theta) * math.sin(angular) * math.cos(phi1),
17 +        math.cos(angular) - math.sin(phi1) * math.sin(phi2),
18 +    )
19 +    return math.degrees(phi2), (math.degrees(lmb2) + 540) % 360 - 180
20 +
21 +
22 +def in_box(box, lat, lon):
23 +    min_lat, max_lat, lon_ranges = box
24 +    return min_lat <= lat <= max_lat and any(low <= lon <= high for low, high in lon_ranges)
25 +
26 +
27 +def test_known_distances():
28 +    assert math.isclose(haversine_km(41.9028, 12.4964, 45.4642, 9.1900), 477.3, rel_tol=2e-3)
29 +    assert haversine_km(45.0, 7.0, 45.0, 7.0) == 0.0
30 +    assert math.isclose(haversine_km(0.0, 0.0, 0.0, 180.0), math.pi * EARTH_RADIUS_KM, rel_tol=1e-9)
31 +
32 +
33 +@pytest.mark.parametrize(
34 +    "lat, lon",
35 +    [(45.07, 7.69), (-33.87, 151.21), (64.0, 179.9), (-16.5, -179.95), (88.9, 20.0), (-89.5, 0.0), (0.0, 0.0)],
36 +)
37 +@pytest.mark.parametrize("radius_km", [0.5, 10.0, 100.0])
38 +def test_the_box_holds_every_point_on_the_circle(lat, lon, radius_km):
39 +    box = bounding_box(lat, lon, radius_km)
40 +    for bearing in range(0, 360, 5):
41 +        point = destination(lat, lon, bearing, radius_km * 0.999)
42 +        assert in_box(box, *point), (bearing, point, box)
43 +
44 +
45 +def test_the_box_is_split_at_the_antimeridian():
46 +    _, _, lon_ranges = bounding_box(-16.5, -179.95, 10.0)
47 +    assert len(lon_ranges) == 2
48 +    assert lon_ranges[0][1] == 180.0 and lon_ranges[1][0] == -180.0
49 +
50 +
51 +class FakeSession:
52 +    def __init__(self, stores):
53 +        self.stores = stores
54 +        self.calls = []
55 +
56 +    def execute(self, statement, params):
57 +        self.calls.append((str(statement), params))
58 +        return SimpleNamespace(all=lambda: self.stores)
59 +
60 +
61 +def test_nearby_filters_the_box_corners_and_sorts_by_distance():
62 +    origin = (45.0, 7.0)
63 +    north = destination(*origin, 0, 4.0)
64 +    corner = destination(*origin, 45, 13.0)
65 +    east = destination(*origin, 90, 1.5)
66 +    session = FakeSession([
67 +        SimpleNamespace(id=1, name="North", lat=north[0], lon=north[1]),
68 +        SimpleNamespace(id=2, name="Corner", lat=corner[0], lon=corner[1]),
69 +        SimpleNamespace(id=3, name="East", lat=east[0], lon=east[1]),
70 +    ])
71 +    result = nearby_stores(session, *origin, radius_km=10.0, limit=20)
72 +    assert [store["name"] for store in result] == ["East", "North"]
73 +    assert result[0]["distance_km"] == pytest.approx(1.5, abs=0.01)
74 +    assert set(session.calls[0][1]) == {"min_lat", "max_lat", "lon_low_0", "lon_high_0"}
75 +
76 +
77 +def test_nearby_applies_the_limit_after_sorting():
78 +    origin = (45.0, 7.0)
79 +    stores = [SimpleNamespace(id=i, name=f"S{i}", lat=p[0], lon=p[1])
80 +              for i, p in enumerate((destination(*origin, 10 * i, 9.0 - i) for i in range(5)), start=1)]
81 +    result = nearby_stores(FakeSession(stores), *origin, radius_km=10.0, limit=2)
82 +    assert [store["id"] for store in result] == [5, 4]


## File: 'docs/api/stores.md'

@@ -0,0 +1,19 @@
__new hunk__
1 +# Stores API
2 +
3 +## GET /stores
4 +
5 +All active stores, ordered by name.
6 +
7 +## GET /stores/nearby
8 +
9 +Active stores within a radius of a point, nearest first.
10 +
11 +| Parameter | Type | Default | Notes |
12 +|---|---|---|---|
13 +| `lat` | number | required | -90 to 90 |
14 +| `lon` | number | required | -180 to 180 |
15 +| `radius_km` | number | 10 | more than 0, at most 100 |
16 +| `limit` | integer | 20 | 1 to 50 |
17 +
18 +Each item is `{"id", "name", "distance_km"}`; `distance_km` is the great-circle distance rounded to 10 m.
19 +Searches near the poles and across the 180th meridian are supported.
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: tests/test_geo.py
lines: 56-58
header: Test Gap
content:
`FakeSession.execute` records the statement but never runs it, so the SQL produced by `nearby_stores` is never validated. In particular, the antimeridian branch that emits two `lon BETWEEN` clauses joined with `OR` is not exercised by any test (both nearby tests use the origin 45, 7, which yields a single range), so a malformed or wrongly parenthesised query in that path would still pass CI. Adding a case with a longitude near ±180, or an integration test against a real session, would cover it.

--- R02 ---
file: app/stores/nearby.py
lines: 16-22
header: Unbounded Query
content:
The candidate query has no `LIMIT` and no ordering, so every active store inside the bounding box is fetched and then distance-filtered in Python. `radius_km` is allowed up to 100 (a box of roughly 30,000 km²), so on a large `stores` table a single request can pull tens of thousands of rows and run `haversine_km` for each one, even though only `limit` (max 50) results are ever returned. The query also relies on usable indexes for the `lat`/`lon` range predicates; without them this is a full table scan per request. Consider pushing a distance bound or a candidate cap into SQL rather than filtering entirely in application code.

=== END OF REMARKS ===
