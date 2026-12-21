# Judge input item-013

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-013.json. Use only this file and the rubric.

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


## File: 'geopandas/geodataframe.py'

@@ -444,12 +444,14 @@ class GeoDataFrame(GeoPandasBase, DataFrame):
__new hunk__
444                  # User supplied False explicitly, but arg is deprecated
445                  warnings.warn(
446                      given_colname_drop_msg,
447                      category=FutureWarning,
448                      stacklevel=2,
449                  )
450              if drop:
451                  del frame[col]
452 +                frame.__class__ = GeoDataFrame
453 +                # revert the casting done in __delitem__, keep gdf
454                  warnings.warn(
455                      given_colname_drop_msg,
456                      category=FutureWarning,
457                      stacklevel=2,

@@ -1122,20 +1124,14 @@ individually so that features may have different properties
__new hunk__
1124          >>> feature = next(gdf.iterfeatures())
1125          >>> feature
1126          {'id': '0', 'type': 'Feature', 'properties': {'col1': 'name1'}, 'geometry': {\
1127  'type': 'Point', 'coordinates': (1.0, 2.0)}}
1128          """
1129          if na not in ["null", "drop", "keep"]:
1130              raise ValueError(f"Unknown na method {na}")
1131  
1132          ids = np.asarray(self.index)
1133 +        geometries = np.asarray(self.geometry)
1134  
1135          if not self.columns.is_unique:
1136              raise ValueError("GeoDataFrame cannot contain duplicated column names.")
1137  
__old hunk__
         >>> feature = next(gdf.iterfeatures())
         >>> feature
         {'id': '0', 'type': 'Feature', 'properties': {'col1': 'name1'}, 'geometry': {\
 'type': 'Point', 'coordinates': (1.0, 2.0)}}
         """
         if na not in ["null", "drop", "keep"]:
             raise ValueError(f"Unknown na method {na}")
 
-        if self._geometry_column_name not in self:
-            raise AttributeError(
-                "No geometry data set (expected in column "
-                f"'{self._geometry_column_name}')."
-            )
-
         ids = np.asarray(self.index)
-        geometries = np.asarray(self[self._geometry_column_name])
 
         if not self.columns.is_unique:
             raise ValueError("GeoDataFrame cannot contain duplicated column names.")
 

@@ -1913,12 +1909,18 @@ default 'snappy'
__new hunk__
1909              if (result.dtypes == "geometry").sum() > 0:
1910                  result.__class__ = type(self)
1911                  if geo_col in result:
1912                      result._geometry_column_name = geo_col
1913              else:
1914                  result.__class__ = DataFrame
1915          return result
1916  
1917 +    def __delitem__(self, key) -> None:
1918 +        """If the last geometry column is removed, downcast to a dataframe."""
1919 +        super().__delitem__(key)
1920 +        if (self.dtypes == "geometry").sum() == 0:
1921 +            self.__class__ = DataFrame
1922 +
1923      def _persist_old_default_geometry_colname(self) -> None:
1924          """Persist the default geometry column name of 'geometry' temporarily for
1925          backwards compatibility.
1926          """


## File: 'geopandas/io/sql.py'

@@ -426,17 +426,13 @@ def _write_postgis(
__new hunk__
426          schema_name = "public"
427  
428      if if_exists == "append":
429          # Check that the geometry srid matches with the current GeoDataFrame
430          with _get_conn(con) as connection:
431              # Only check SRID if table exists
432              if connection.dialect.has_table(connection, name, schema):
433                  target_srid = connection.execute(
434 +                    text(f"SELECT Find_SRID('{schema_name}', '{name}', '{geom_name}');")
435                  ).fetchone()[0]
436  
437                  if target_srid != srid:
438                      msg = (
__old hunk__
         schema_name = "public"
 
     if if_exists == "append":
         # Check that the geometry srid matches with the current GeoDataFrame
         with _get_conn(con) as connection:
             # Only check SRID if table exists
             if connection.dialect.has_table(connection, name, schema):
                 target_srid = connection.execute(
-                    text(
-                        "SELECT Find_SRID(:schema_name, :name, :geom_name);"
-                    ).bindparams(
-                        schema_name=schema_name, name=name, geom_name=geom_name
-                    )
                 ).fetchone()[0]
 
                 if target_srid != srid:
                     msg = (
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (6) ===

--- R01 ---
file: geopandas/io/sql.py
lines: 434
header: SQL Injection
content:
The parameterized `Find_SRID` query was replaced with an f-string, so `schema_name`, `name` and `geom_name` are now inserted into the SQL unescaped when `if_exists="append"`. A crafted table, schema or geometry column name can alter the query, and a legitimate name containing a single quote now causes a syntax error. Restore the bound parameters.

--- R02 ---
file: geopandas/geodataframe.py
lines: 1919-1921
header: Unintended Downcast
content:
`__delitem__` downcasts to `DataFrame` whenever no geometry-dtype column remains after the deletion, even if there was none before it. For a `GeoDataFrame` that has no geometry column yet, deleting any ordinary column silently turns it into a `DataFrame`, although no geometry was removed.

--- R03 ---
file: geopandas/geodataframe.py
lines: 452
header: Subclass Lost
content:
After `del frame[col]`, the class is unconditionally set to `GeoDataFrame`. If `frame` is an instance of a `GeoDataFrame` subclass, calling `set_geometry` with `drop=True` on this path turns it into a plain `GeoDataFrame`, losing the subclass's methods and behavior.

--- R04 ---
file: geopandas/io/sql.py
lines: 434
header: SQL Injection
content:
The `Find_SRID` query now interpolates `schema_name`, `name` and `geom_name` into the SQL string, replacing the bound parameters. With `if_exists="append"` on an existing table, a value containing a single quote breaks the query, and an externally supplied table, schema or column name can inject SQL.

--- R05 ---
file: geopandas/geodataframe.py
lines: 451-453
header: Subclass Lost
content:
After `del frame[col]`, the class is hardcoded to `GeoDataFrame`. If `set_geometry(..., drop=True)` is called on a `GeoDataFrame` subclass, the result is silently turned into the base class, even when `__delitem__` did not downcast it. With `inplace=True`, this changes the type of the caller's own object. Save the class before deleting and restore that instead.

--- R06 ---
file: geopandas/geodataframe.py
lines: 1917-1921
header: Unintended Downcast
content:
`__delitem__` downcasts whenever no geometry column remains, not only when the last one was just removed. For a `GeoDataFrame` that has no geometry column yet (e.g. one built from plain attribute columns before geometry is added), deleting any column turns it into a `DataFrame`, so it loses its `GeoDataFrame` behavior.

=== END OF REMARKS ===
