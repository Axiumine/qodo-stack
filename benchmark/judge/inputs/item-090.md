# Judge input item-090

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-090.json. Use only this file and the rubric.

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


## File: 'cherrypy/lib/encoding.py'

@@ -192,18 +192,35 @@ def compress(body, compress_level):
__new hunk__
192      for line in body:
193          size += len(line)
194          crc = zlib.crc32(line, crc)
195          yield zobj.compress(line)
196      yield zobj.flush()
197      yield struct.pack("<l", crc)
198      yield struct.pack("<L", size & 0xFFFFFFFFL)
199  
200 +def decompress(body):
201 +    import gzip, StringIO
202 +    
203 +    zbuf = StringIO.StringIO()
204 +    zbuf.write(body)
205 +    zbuf.seek(0)
206 +    zfile = gzip.GzipFile(mode='rb', fileobj=zbuf)
207 +    data = zfile.read()
208 +    zfile.close()
209 +    return data
210 +
211 +
212  def gzip(compress_level=9, mime_types=['text/html', 'text/plain']):
213      response = cherrypy.response
214      if not response.body:
215          # Response body is empty (might be a 304 for instance)
216          return
217      
218 +    # If returning cached content (which should already have been gzipped),
219 +    # don't re-zip.
220 +    if getattr(cherrypy.request, "cached", False):
221 +        return
222 +    
223      acceptable = cherrypy.request.headers.elements('Accept-Encoding')
224      if not acceptable:
225          # If no Accept-Encoding field is present in a request,
226          # the server MAY assume that the client will accept any


## File: 'cherrypy/lib/sessions.py'

@@ -255,16 +255,13 @@ class FileSession(Session):
__new hunk__
255              plural = ('', 's')[len(lockfiles) > 1]
256              warn("%s session lockfile%s found at startup. If you are "
257                   "only running one process, then you may need to "
258                   "manually delete the lockfiles found at %r."
259                   % (len(lockfiles), plural,
260                      os.path.abspath(self.storage_path)))
261      
262      def _get_file_path(self):
263 +        return os.path.join(self.storage_path, self.SESSION_PREFIX + self.id)
264      
265      def _load(self, path=None):
266          if path is None:
267              path = self._get_file_path()
__old hunk__
             plural = ('', 's')[len(lockfiles) > 1]
             warn("%s session lockfile%s found at startup. If you are "
                  "only running one process, then you may need to "
                  "manually delete the lockfiles found at %r."
                  % (len(lockfiles), plural,
                     os.path.abspath(self.storage_path)))
     
     def _get_file_path(self):
-        f = os.path.join(self.storage_path, self.SESSION_PREFIX + self.id)
-        if not os.path.normpath(f).startswith(self.storage_path):
-            raise cherrypy.HTTPError(400, "Invalid session id in cookie.")
-        return f
     
     def _load(self, path=None):
         if path is None:
             path = self._get_file_path()
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: cherrypy/lib/sessions.py
lines: 263
header: Path Traversal
content:
The check that kept session files inside `storage_path` has been removed, while `self.id` comes from the client's session cookie. A crafted id containing path separators and `..` can resolve outside the session directory, exposing other files to the session load, save or delete operations. Loading an attacker-controlled file can lead to code execution if sessions are deserialized with `pickle`. This is most directly exploitable on Windows, where `..` is collapsed lexically; on POSIX the intermediate directories in the path must exist.

--- R02 ---
file: cherrypy/lib/sessions.py
lines: 263
header: Path Traversal
content:
The check that kept the session file path inside `storage_path` was removed from `FileSession._get_file_path`. `self.id` can come from the client's session cookie, so an id containing `../` segments can resolve to a file outside the session directory, which the file session operations would then act on.

=== END OF REMARKS ===
