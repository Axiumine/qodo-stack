# Judge input item-083

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-083.json. Use only this file and the rubric.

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


## File: 'packages/core/src/asn1/length.ts'

@@ -35,13 +35,21 @@ export function decodeLength(stream: ByteStream): number {
__new hunk__
35    // Ensure the encoded length can safely fit in a JS number.
36    if (byteCount > 6) {
37      throw new ASN1ParseError('length exceeds 6 byte limit');
38    }
39  
40    // Iterate over the bytes that encode the length.
41    let len = 0;
42    for (let i = 0; i < byteCount; i++) {
43 +    const byte = stream.getUint8();
44 +
45 +    // The first byte of a multi-byte length must not be zero; a leading zero
46 +    // means the length could have been encoded in fewer bytes (non-minimal).
47 +    if (i === 0 && byte === 0x00) {
48 +      throw new ASN1ParseError('non-minimal length encoding');
49 +    }
50 +
51 +    len = len * 256 + byte;
52    }
53  
54    // This is a valid ASN.1 length encoding, but we don't support it.
55    if (len === 0) {
__old hunk__
   // Ensure the encoded length can safely fit in a JS number.
   if (byteCount > 6) {
     throw new ASN1ParseError('length exceeds 6 byte limit');
   }
 
   // Iterate over the bytes that encode the length.
   let len = 0;
   for (let i = 0; i < byteCount; i++) {
-    len = len * 256 + stream.getUint8();
   }
 
   // This is a valid ASN.1 length encoding, but we don't support it.
   if (len === 0) {

@@ -48,7 +56,13 @@ export function decodeLength(stream: ByteStream): number {
__new hunk__
56      throw new ASN1ParseError('indefinite length encoding not supported');
57    }
58  
59 +  // Lengths less than 128 must use the short form; rejecting them here ensures
60 +  // the encoding is minimal (strict DER).
61 +  if (len < 128) {
62 +    throw new ASN1ParseError('non-minimal length encoding');
63 +  }
64 +
65    return len;
66  }
67  
68  // Translates the supplied value to a DER-encoded length.


## File: 'packages/core/src/asn1/obj.ts'

@@ -28,18 +28,27 @@ 
__new hunk__
28  export class ASN1Obj {
29    readonly tag: ASN1Tag;
30    readonly subs: ASN1Obj[];
31    readonly value: Buffer<ArrayBufferLike>;
32  
33    constructor(tag: ASN1Tag, value: Buffer<ArrayBufferLike>, subs: ASN1Obj[]) {
34      this.tag = tag;
35      this.value = value;
36      this.subs = subs;
37    }
38  
39    // Constructs an ASN.1 object from a Buffer of DER-encoded bytes.
40    public static parseBuffer(buf: Buffer<ArrayBuffer>): ASN1Obj {
41 +    const stream = new ByteStream(buf);
42 +    const obj = parseStream(stream);
43 +
44 +    // Ensure the entire buffer was consumed; trailing data after the top-level
45 +    // object indicates a malformed (or maliciously padded) encoding.
46 +    if (stream.position !== stream.length) {
47 +      throw new ASN1ParseError('invalid trailing data');
48 +    }
49 +
50 +    return obj;
51    }
52  
53    public toDER(): Buffer {
54      const valueStream = new ByteStream();
__old hunk__
 export class ASN1Obj {
   readonly tag: ASN1Tag;
   readonly subs: ASN1Obj[];
   readonly value: Buffer<ArrayBufferLike>;
 
   constructor(tag: ASN1Tag, value: Buffer<ArrayBufferLike>, subs: ASN1Obj[]) {
     this.tag = tag;
     this.value = value;
     this.subs = subs;
   }
 
   // Constructs an ASN.1 object from a Buffer of DER-encoded bytes.
   public static parseBuffer(buf: Buffer<ArrayBuffer>): ASN1Obj {
-    return parseStream(new ByteStream(buf));
   }
 
   public toDER(): Buffer {
     const valueStream = new ByteStream();

@@ -119,13 +128,22 @@ export class ASN1Obj {
__new hunk__
128  
129      return parseBitString(this.value);
130    }
131  }
132  
133  /////////////////////////////////////////////////////////////////////////////
134  // Internal stream parsing functions
135  
136 +// Maximum nesting depth for parsed ASN.1 objects. Bounds the mutual recursion
137 +// between parseStream and collectSubs so that deeply nested DER cannot exhaust
138 +// the call stack (denial of service).
139 +const MAX_DEPTH = 100;
140 +
141 +function parseStream(stream: ByteStream, depth = 0): ASN1Obj {
142 +  if (depth > MAX_DEPTH) {
143 +    throw new ASN1ParseError('maximum nesting depth exceeded');
144 +  }
145 +
146    // Parse tag, length, and value from stream
147    const tag = new ASN1Tag(stream.getUint8());
148    const len = decodeLength(stream);
149    const value = stream.slice(stream.position, len);
__old hunk__
 
     return parseBitString(this.value);
   }
 }
 
 /////////////////////////////////////////////////////////////////////////////
 // Internal stream parsing functions
 
-function parseStream(stream: ByteStream): ASN1Obj {
   // Parse tag, length, and value from stream
   const tag = new ASN1Tag(stream.getUint8());
   const len = decodeLength(stream);
   const value = stream.slice(stream.position, len);

@@ -132,18 +150,22 @@ function parseStream(stream: ByteStream): ASN1Obj {
__new hunk__
150  
151    const start = stream.position;
152  
153    let subs: ASN1Obj[] = [];
154    // If the object is constructed, parse its children. Sometimes, children
155    // are embedded in OCTESTRING objects, so we need to check those
156    // for children as well.
157    if (tag.constructed) {
158 +    subs = collectSubs(stream, len, depth);
159    } else if (tag.isOctetString()) {
160      // Attempt to parse children of OCTETSTRING objects. If anything fails,
161 +    // assume the object is not constructed and treat as primitive. This is
162 +    // intentional: it transparently unwraps DER content embedded in an OCTET
163 +    // STRING (e.g. X.509 extnValue, CMS eContent). The error is swallowed
164 +    // because a parse failure simply means the bytes are an opaque primitive
165 +    // value rather than a nested structure.
166      try {
167 +      subs = collectSubs(stream, len, depth);
168      } catch (e) {
169        // Fail silently and treat as primitive
170      }
171    }
__old hunk__
 
   const start = stream.position;
 
   let subs: ASN1Obj[] = [];
   // If the object is constructed, parse its children. Sometimes, children
   // are embedded in OCTESTRING objects, so we need to check those
   // for children as well.
   if (tag.constructed) {
-    subs = collectSubs(stream, len);
   } else if (tag.isOctetString()) {
     // Attempt to parse children of OCTETSTRING objects. If anything fails,
-    // assume the object is not constructed and treat as primitive.
     try {
-      subs = collectSubs(stream, len);
     } catch (e) {
       // Fail silently and treat as primitive
     }
   }

@@ -151,13 +173,17 @@ function parseStream(stream: ByteStream): ASN1Obj {
__new hunk__
173    // If there are no children, move stream cursor to the end of the object
174    if (subs.length === 0) {
175      stream.seek(start + len);
176    }
177  
178    return new ASN1Obj(tag, value, subs);
179  }
180  
181 +function collectSubs(
182 +  stream: ByteStream,
183 +  len: number,
184 +  depth: number
185 +): ASN1Obj[] {
186    // Calculate end of object content
187    const end = stream.position + len;
188  
189    // Make sure there are enough bytes left in the stream. This should never
__old hunk__
   // If there are no children, move stream cursor to the end of the object
   if (subs.length === 0) {
     stream.seek(start + len);
   }
 
   return new ASN1Obj(tag, value, subs);
 }
 
-function collectSubs(stream: ByteStream, len: number): ASN1Obj[] {
   // Calculate end of object content
   const end = stream.position + len;
 
   // Make sure there are enough bytes left in the stream. This should never

@@ -166,13 +192,13 @@ function collectSubs(stream: ByteStream, len: number): ASN1Obj[] {
__new hunk__
192    /* istanbul ignore if */
193    if (end > stream.length) {
194      throw new ASN1ParseError('invalid length');
195    }
196  
197    // Parse all children
198    const subs: ASN1Obj[] = [];
199    while (stream.position < end) {
200 +    subs.push(parseStream(stream, depth + 1));
201    }
202  
203    // When we're done parsing children, we should be at the end of the object
204    if (stream.position !== end) {
__old hunk__
   /* istanbul ignore if */
   if (end > stream.length) {
     throw new ASN1ParseError('invalid length');
   }
 
   // Parse all children
   const subs: ASN1Obj[] = [];
   while (stream.position < end) {
-    subs.push(parseStream(stream));
   }
 
   // When we're done parsing children, we should be at the end of the object
   if (stream.position !== end) {


## File: 'packages/core/src/asn1/parse.ts'

@@ -12,8 +12,10 @@ 
__new hunk__
12  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
13  See the License for the specific language governing permissions and
14  limitations under the License.
15  */
16 +import { ASN1ParseError } from './error';
17 +
18  const RE_TIME_SHORT_YEAR =
19    /^(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})(\.\d{3})?Z$/;
20  const RE_TIME_LONG_YEAR =
21    /^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})(\.\d{3})?Z$/;

@@ -85,26 +87,28 @@ 
__new hunk__
87  export function parseOID(buf: Buffer): string {
88    let pos = 0;
89    const end = buf.length;
90  
91    // Consume first byte which encodes the first two OID components
92    let n = buf[pos++];
93    const first = Math.floor(n / 40);
94    const second = n % 40;
95  
96    let oid = `${first}.${second}`;
97  
98 +  // Consume remaining bytes. Use a BigInt accumulator so that arcs which
99 +  // exceed 32 bits are not silently truncated (a truncated arc could be made
100 +  // to collide with a trusted OID).
101 +  let val = 0n;
102    for (; pos < end; ++pos) {
103      n = buf[pos];
104 +    val = (val << 7n) + BigInt(n & 0x7f);
105  
106      // If the left-most bit is NOT set, then this is the last byte in the
107      // sequence and we can add the value to the OID and reset the accumulator
108      if ((n & 0x80) === 0) {
109        oid += `.${val}`;
110 +      val = 0n;
111      }
112    }
113  
114    return oid;
__old hunk__
 export function parseOID(buf: Buffer): string {
   let pos = 0;
   const end = buf.length;
 
   // Consume first byte which encodes the first two OID components
   let n = buf[pos++];
   const first = Math.floor(n / 40);
   const second = n % 40;
 
   let oid = `${first}.${second}`;
 
-  // Consume remaining bytes
-  let val = 0;
   for (; pos < end; ++pos) {
     n = buf[pos];
-    val = (val << 7) + (n & 0x7f);
 
     // If the left-most bit is NOT set, then this is the last byte in the
     // sequence and we can add the value to the OID and reset the accumulator
     if ((n & 0x80) === 0) {
       oid += `.${val}`;
-      val = 0;
     }
   }
 
   return oid;

@@ -111,10 +115,23 @@ export function parseOID(buf: Buffer): string {
__new hunk__
115  }
116  
117  // Parse a boolean from the DER-encoded buffer
118  // https://learn.microsoft.com/en-us/windows/win32/seccertenroll/about-basic-types#boolean
119  export function parseBoolean(buf: Buffer): boolean {
120 +  // DER requires a BOOLEAN to be a single byte that is either 0x00 (false) or
121 +  // 0xff (true). Reject any other (non-canonical) encoding.
122 +  if (buf.length !== 1) {
123 +    throw new ASN1ParseError('invalid boolean');
124 +  }
125 +
126 +  switch (buf[0]) {
127 +    case 0x00:
128 +      return false;
129 +    case 0xff:
130 +      return true;
131 +    default:
132 +      throw new ASN1ParseError('invalid boolean');
133 +  }
134  }
135  
136  // Parse a bit string from the DER-encoded buffer
137  // https://learn.microsoft.com/en-us/windows/win32/seccertenroll/about-bit-string
__old hunk__
 }
 
 // Parse a boolean from the DER-encoded buffer
 // https://learn.microsoft.com/en-us/windows/win32/seccertenroll/about-basic-types#boolean
 export function parseBoolean(buf: Buffer): boolean {
-  return buf[0] !== 0;
 }
 
 // Parse a bit string from the DER-encoded buffer
 // https://learn.microsoft.com/en-us/windows/win32/seccertenroll/about-bit-string

@@ -121,8 +138,13 @@ 
__new hunk__
138  export function parseBitString(buf: Buffer): number[] {
139    // First byte tell us how many unused bits are in the last byte
140    const unused = buf[0];
141  
142 +  // The number of unused bits must be in the range 0-7.
143 +  if (unused > 7) {
144 +    throw new ASN1ParseError('invalid bit string');
145 +  }
146 +
147    const start = 1;
148    const end = buf.length;
149    const bits = [];
150  


## File: 'packages/oci/src/credentials.ts'

@@ -27,30 +27,9 @@ 
__new hunk__
27  type DockerConifg = {
28    auths?: { [registry: string]: { auth: string; identitytoken?: string } };
29    HttpHeaders?: { [key: string]: string };
30  };
31  
32  // Returns the credentials for a given registry by reading the Docker config
33  // file.
34  export const getRegistryCredentials = (imageName: string): Credentials => {
35    const { registry } = parseImageName(imageName);
__old hunk__
 type DockerConifg = {
   auths?: { [registry: string]: { auth: string; identitytoken?: string } };
   HttpHeaders?: { [key: string]: string };
 };
 
-// Well-known aliases for the Docker Hub registry. Docker stores Hub
-// credentials under a handful of different keys depending on how the user
-// authenticated, so they all need to canonicalize to the same host.
-const DOCKER_HUB_ALIASES = new Set([
-  'docker.io',
-  'index.docker.io',
-  'registry-1.docker.io',
-]);
-
-// Canonicalizes a registry hostname or a Docker config auth key to a
-// comparable host[:port] value by stripping any scheme/path and normalizing
-// the well-known Docker Hub aliases.
-const canonicalizeRegistry = (value: string): string => {
-  // Strip the scheme (e.g. "https://") if present.
-  let host = value.replace(/^https?:\/\//, '');
-  // Strip any path/query (everything after the first '/').
-  host = host.split('/')[0];
-
-  return DOCKER_HUB_ALIASES.has(host) ? 'docker.io' : host;
-};
-
 // Returns the credentials for a given registry by reading the Docker config
 // file.
 export const getRegistryCredentials = (imageName: string): Credentials => {
   const { registry } = parseImageName(imageName);

@@ -62,21 +41,17 @@ export const getRegistryCredentials = (imageName: string): Credentials => {
__new hunk__
41    } catch (err) {
42      throw new Error(`No credential file found at ${dockerConfigFile}`, {
43        cause: err,
44      });
45    }
46  
47    const dockerConfig: DockerConifg = JSON.parse(content);
48  
49 +  const credKey =
50 +    Object.keys(dockerConfig.auths || {}).find((key) =>
51 +      key.includes(registry)
52 +    ) || registry;
53 +  const creds = dockerConfig.auths?.[credKey];
54  
55    if (!creds) {
56      throw new Error(`No credentials found for registry ${registry}`);
57    }
__old hunk__
   } catch (err) {
     throw new Error(`No credential file found at ${dockerConfigFile}`, {
       cause: err,
     });
   }
 
   const dockerConfig: DockerConifg = JSON.parse(content);
 
-  // Select the credential whose registry canonicalizes to exactly the target
-  // registry. Exact (rather than substring) matching is required to avoid
-  // sending credentials configured for one registry to a different registry
-  // whose name happens to be a substring of the configured key.
-  const target = canonicalizeRegistry(registry);
-  const credKey = Object.keys(dockerConfig.auths || {}).find(
-    (key) => canonicalizeRegistry(key) === target
-  );
-  const creds = credKey ? dockerConfig.auths?.[credKey] : undefined;
 
   if (!creds) {
     throw new Error(`No credentials found for registry ${registry}`);
   }
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (4) ===

--- R01 ---
file: packages/oci/src/credentials.ts
lines: 49-53
header: Credential Leak
content:
Substring matching with `key.includes(registry)` can send one registry's credentials to another host. For example, pulling from `hcr.io` matches a stored `ghcr.io` key, and `example.com` matches `registry.example.com`. It can also pick `my-registry.io` over an exact `registry.io` entry, depending on key order. Removing the Docker Hub alias handling also means `registry-1.docker.io` no longer finds credentials stored under `https://index.docker.io/v1/`.

--- R02 ---
file: packages/oci/src/credentials.ts
lines: 49-53
header: Credential Leak
content:
Replacing exact host matching with `key.includes(registry)` can send one registry's credentials to another. For example, an image on `ghcr.io` matches a configured key `ghcr.io.example.com`, `registry.io` matches `myregistry.io`, and `localhost:500` matches `localhost:5000`. The first substring hit wins, even if an exact key appears later. Removing the Docker Hub alias handling also means a `registry-1.docker.io` lookup no longer finds credentials stored under `https://index.docker.io/v1/`.

--- R03 ---
file: packages/core/src/asn1/parse.ts
lines: 104
header: Denial of Service
content:
The `BigInt` accumulator in `parseOID` has no size limit. A crafted OID with a very long run of continuation bytes (high bit set) makes each shift copy an ever-growing number, so parsing time grows quadratically. If such an OID comes from untrusted DER, a large enough input can stall the process. Capping the arc size (128 bits still allows UUID-based arcs) avoids this.

--- R04 ---
file: packages/core/src/asn1/parse.ts
lines: 104
header: Denial of Service
content:
The `BigInt` accumulator in `parseOID` has no size limit. A crafted OID with a very long run of continuation bytes (high bit set) makes every shift copy an ever-growing number, so the cost is quadratic in the input length. If OIDs come from untrusted DER, a large input can block the thread. Reject arcs above a sane bit length.

=== END OF REMARKS ===
