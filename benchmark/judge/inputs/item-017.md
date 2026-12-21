# Judge input item-017

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-017.json. Use only this file and the rubric.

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


## File: 'src/_bentoml_impl/serde.py'

@@ -212,13 +212,15 @@ class MultipartSerde(JSONSerde):
__new hunk__
212                  if is_union_type(field_annotation):
213                      args = get_args(field_annotation)
214                      field_annotation = args[0]
215                  if is_list_type(field_annotation):
216                      data[k] = value
217                  elif len(value) >= 1:
218                      data[k] = value[0]
219              else:
220 +                v = form[k]
221 +                if isinstance(v, UploadFile):
222 +                    v = await v.read()
223                  try:
224                      data[k] = json.loads(v)
225                  except json.JSONDecodeError:
226                      data[k] = v
__old hunk__
                 if is_union_type(field_annotation):
                     args = get_args(field_annotation)
                     field_annotation = args[0]
                 if is_list_type(field_annotation):
                     data[k] = value
                 elif len(value) >= 1:
                     data[k] = value[0]
             else:
-                assert isinstance(v := form[k], str)
                 try:
                     data[k] = json.loads(v)
                 except json.JSONDecodeError:
                     data[k] = v


## File: 'src/_bentoml_impl/server/app.py'

@@ -291,13 +291,13 @@ class ServiceAppFactory(BaseAppFactory):
__new hunk__
291                      logger.info("Completed async startup hook: %s", name)
292                  else:
293                      logger.info("Completed startup hook: %s", name)
294          if deployment_url := os.getenv("BENTOCLOUD_DEPLOYMENT_URL"):
295              proxy = RemoteProxy(
296                  deployment_url, service=self.service, media_type="application/json"
297              )
298          else:
299 +            proxy = RemoteProxy("http://localhost:3000", service=self.service, app=app)
300          self._service_instance.__self_proxy__ = proxy  # type: ignore[attr-defined]
301          self._service_instance.to_async = proxy.to_async  # type: ignore[attr-defined]
302          self._service_instance.to_sync = proxy.to_sync  # type: ignore[attr-defined]
303          set_current_service(self._service_instance)
__old hunk__
                     logger.info("Completed async startup hook: %s", name)
                 else:
                     logger.info("Completed startup hook: %s", name)
         if deployment_url := os.getenv("BENTOCLOUD_DEPLOYMENT_URL"):
             proxy = RemoteProxy(
                 deployment_url, service=self.service, media_type="application/json"
             )
         else:
-            proxy = RemoteProxy("http://localhost:3000", service=self.service, app=app, media_type="application/json")
         self._service_instance.__self_proxy__ = proxy  # type: ignore[attr-defined]
         self._service_instance.to_async = proxy.to_async  # type: ignore[attr-defined]
         self._service_instance.to_sync = proxy.to_sync  # type: ignore[attr-defined]
         set_current_service(self._service_instance)

@@ -636,25 +636,18 @@ class ServiceAppFactory(BaseAppFactory):
__new hunk__
636          return resp
637  
638      async def api_endpoint(self, name: str, request: Request) -> Response:
639          from _bentoml_sdk.io_models import ARGS
640          from _bentoml_sdk.io_models import KWARGS
641          from _bentoml_sdk.io_models import IORootModel
642          from bentoml._internal.utils import get_original_func
643          from bentoml._internal.utils.http import set_cookies
644  
645          from ..serde import ALL_SERDE
646  
647          media_type = request.headers.get("Content-Type", "application/json")
648          media_type = media_type.split(";")[0].strip()
649  
650          method = self.service.apis[name]
651          func = getattr(self._service_instance, name).local
652          ctx = self.service.context
653          serde = ALL_SERDE.get(media_type, ALL_SERDE["application/json"])()
__old hunk__
         return resp
 
     async def api_endpoint(self, name: str, request: Request) -> Response:
         from _bentoml_sdk.io_models import ARGS
         from _bentoml_sdk.io_models import KWARGS
         from _bentoml_sdk.io_models import IORootModel
         from bentoml._internal.utils import get_original_func
         from bentoml._internal.utils.http import set_cookies
-        from http import HTTPStatus
 
         from ..serde import ALL_SERDE
 
         media_type = request.headers.get("Content-Type", "application/json")
         media_type = media_type.split(";")[0].strip()
 
-        if self.is_main and media_type == "application/vnd.bentoml+pickle":
-            raise BentoMLException(
-                "application/vnd.bentoml+pickle is not allowed in main server",
-                error_code=HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
-            )
-
         method = self.service.apis[name]
         func = getattr(self._service_instance, name).local
         ctx = self.service.context
         serde = ALL_SERDE.get(media_type, ALL_SERDE["application/json"])()


## File: 'src/_bentoml_sdk/method.py'

@@ -8,8 +8,9 @@ 
__new hunk__
8  import attrs
9  import pydantic
10  
11  from bentoml._internal.service.openapi import SUCCESS_DESCRIPTION
12 +from bentoml._internal.service.openapi.specification import Encoding
13  from bentoml._internal.service.openapi.specification import MediaType
14  from bentoml._internal.service.openapi.specification import Schema
15  from bentoml._internal.utils import dict_filter_none
16  

@@ -200,15 +201,24 @@ class APIMethod(t.Generic[P, R]):
__new hunk__
201                  self.input_spec.model_json_schema(
202                      ref_template=REF_TEMPLATE, mode="serialization"
203                  ),
204                  [attr.name for attr in Schema.__attrs_attrs__],
205              ),
206              {},
207              max_depth=1,
208          )
209 +        encoding: dict[str, Encoding] = {}
210 +        if self.input_spec.mime_type() == "multipart/form-data":
211 +            for field in self.input_spec.model_fields:
212 +                if field not in self.input_spec.multipart_fields:
213 +                    encoding[field] = Encoding(contentType="application/json")
214  
215          return {
216 +            "content": {
217 +                self.input_spec.mime_type(): MediaType(
218 +                    schema=Schema(**input), encoding=encoding or None
219 +                )
220 +            },
221          }
222  
223      def openapi_response(self) -> dict[str, t.Any]:
224          from .service.openapi import REF_TEMPLATE
__old hunk__
                 self.input_spec.model_json_schema(
                     ref_template=REF_TEMPLATE, mode="serialization"
                 ),
                 [attr.name for attr in Schema.__attrs_attrs__],
             ),
             {},
             max_depth=1,
         )
 
         return {
-            "content": {self.input_spec.mime_type(): MediaType(schema=Schema(**input))},
         }
 
     def openapi_response(self) -> dict[str, t.Any]:
         from .service.openapi import REF_TEMPLATE
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (6) ===

--- R01 ---
file: src/_bentoml_impl/serde.py
lines: 225
header: Unhandled Exception
content:
`await v.read()` returns bytes, and `json.loads` on bytes that cannot be decoded (e.g. a binary file uploaded for a non-list, non-file field) raises `UnicodeDecodeError`. This is not caught by `except json.JSONDecodeError`, so the request fails with an unhandled error instead of passing the raw value on to validation.

--- R02 ---
file: src/_bentoml_impl/server/app.py
lines: 648
header: Remote Code Execution
content:
The check that rejected `application/vnd.bentoml+pickle` on the main server was removed. The serde is still chosen from the client-controlled `Content-Type` header, so anyone who can reach an API endpoint can send a crafted pickle payload and have it deserialized, which allows arbitrary code execution. Restore the guard, and make sure internal calls to the main server do not rely on pickle.

--- R03 ---
file: src/_bentoml_impl/server/app.py
lines: 648-650
header: Unsafe Deserialization
content:
The check that rejected `application/vnd.bentoml+pickle` on the main server has been removed. The serde is chosen from the client's `Content-Type` header, so any client that can reach the main server can select the pickle serde and send a crafted payload. Unpickling it can execute arbitrary code.

--- R04 ---
file: src/_bentoml_impl/server/app.py
lines: 299
header: Serialization Change
content:
Dropping `media_type="application/json"` makes the local self proxy use the `RemoteProxy` default, while the `BENTOCLOUD_DEPLOYMENT_URL` branch still uses JSON. If that default is pickle, as the guard removal suggests, self calls depend on the main server accepting pickle and would be rejected once the guard is restored.

--- R05 ---
file: src/_bentoml_impl/server/app.py
lines: 299
header: Behavior Change
content:
The local self-proxy no longer passes `media_type="application/json"`, while the `BENTOCLOUD_DEPLOYMENT_URL` branch still does. Local `to_async`/`to_sync` and self-proxy calls now use `RemoteProxy`'s default serialization. If that default is pickle, these calls behave differently from deployed ones and depend on the server accepting pickle payloads.

--- R06 ---
file: src/_bentoml_impl/serde.py
lines: 223-226
header: Unhandled Exception
content:
An uploaded part for a non-file field is now read as `bytes` and passed to `json.loads`. If the content is not decodable text (for example, a binary file sent to such a field), `json.loads` raises `UnicodeDecodeError`, which `except json.JSONDecodeError` does not catch. The request then fails during parsing instead of passing the raw value on to validation.

=== END OF REMARKS ===
