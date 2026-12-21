# Judge input item-079

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-079.json. Use only this file and the rubric.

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


## File: '.github/workflows/publish.yml'

@@ -0,0 +1,50 @@
__new hunk__
1 +name: Publish to npm
2 +
3 +on:
4 +  push:
5 +    tags:
6 +      - 'v*'
7 +
8 +permissions:
9 +  contents: write   # needed to create the GitHub release
10 +  id-token: write    # needed for npm trusted publishing (OIDC)
11 +
12 +jobs:
13 +  publish:
14 +    runs-on: ubuntu-latest
15 +    # If you set an "Environment name" on the npm trusted publisher page,
16 +    # uncomment the line below and use the same name. This lets you add a
17 +    # required-reviewer gate in repo Settings > Environments if you want
18 +    # one last manual "approve" click before publish actually runs.
19 +    # environment: npm-publish
20 +
21 +    steps:
22 +      - name: Checkout
23 +        uses: actions/checkout@v4
24 +
25 +      - name: Setup Node
26 +        uses: actions/setup-node@v4
27 +        with:
28 +          node-version: 24
29 +          registry-url: 'https://registry.npmjs.org'
30 +          cache: 'npm'
31 +
32 +      - name: Install dependencies
33 +        run: npm ci
34 +
35 +      - name: Type check
36 +        run: npm run typecheck --if-present
37 +
38 +      - name: Run tests
39 +        run: npm test --if-present
40 +
41 +      - name: Build
42 +        run: npm run build --if-present
43 +
44 +      - name: Publish to npm
45 +        run: npm publish
46 +
47 +      - name: Create GitHub Release
48 +        uses: softprops/action-gh-release@v2
49 +        with:
50 +          generate_release_notes: true


## File: 'src/xmlparser/OrderedObjParser.js'

@@ -82,12 +82,13 @@ export default class OrderedObjParser {
__new hunk__
82      this.isItStopNode = isItStopNode;
83      this.replaceEntitiesValue = replaceEntitiesValue;
84      this.readStopNodeData = readStopNodeData;
85      this.saveTextToParentTag = saveTextToParentTag;
86      this.addChild = addChild;
87      this.ignoreAttributesFn = getIgnoreAttributesFn(this.options.ignoreAttributes)
88      this.entityExpansionCount = 0;
89      this.currentExpandedLength = 0;
90 +    this.doctypefound = false;
91      let namedEntities = { ...XML };
92      if (this.options.entityDecoder) {
93        this.entityDecoder = this.options.entityDecoder
94      } else {

@@ -284,17 +285,18 @@ 
__new hunk__
285  const parseXml = function (xmlData) {
286    xmlData = xmlData.replace(/\r\n?/g, "\n"); //TODO: remove this line
287    const xmlObj = new xmlNode('!xml');
288    let currentNode = xmlObj;
289    let textData = "";
290  
291    // Reset matcher for new document
292    this.matcher.reset();
293    this.entityDecoder.reset();
294  
295    // Reset entity expansion counters for this document
296    this.entityExpansionCount = 0;
297    this.currentExpandedLength = 0;
298 +  this.doctypefound = false;
299    const options = this.options;
300    const docTypeReader = new DocTypeReader(options.processEntities);
301    const xmlLen = xmlData.length;
302    for (let i = 0; i < xmlLen; i++) {//for each char in XML data

@@ -373,12 +375,14 @@ const parseXml = function (xmlData) {
__new hunk__
375  
376            textData = this.saveTextToParentTag(textData, currentNode, this.readonlyMatcher);
377  
378            currentNode.add(options.commentPropName, [{ [options.textNodeName]: comment }]);
379          }
380          i = endIndex;
381        } else if (c1 === 33
382          && xmlData.charCodeAt(i + 2) === 68) { //'!D'
383 +        if (this.doctypefound) throw new Error("Multiple DOCTYPE declarations found.");
384 +        this.doctypefound = true;
385          const result = docTypeReader.readDocType(xmlData, i);
386          this.entityDecoder.addInputEntities(result.entities);
387          i = result.i;
388        } else if (c1 === 33
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (3) ===

--- R01 ---
file: .github/workflows/publish.yml
lines: 44-45
header: Version Mismatch
content:
Nothing checks that the pushed `v*` tag matches the version in `package.json`. If a tag such as `v5.1.0` is pushed without bumping the file, and the file's version is still unpublished, npm publishes that other version while the GitHub release is labeled `v5.1.0`. A published npm version cannot be reused, so this is hard to undo.

--- R02 ---
file: .github/workflows/publish.yml
lines: 41-42
header: Version Mismatch
content:
Nothing checks that the pushed tag matches the `version` in `package.json`. If someone tags `v1.3.0` while `package.json` holds a different, not yet published version, `npm publish` releases that other version and the GitHub release is created under the wrong tag.

--- R03 ---
file: .github/workflows/publish.yml
lines: 45
header: Prerelease Publishing
content:
The `v*` filter also matches prerelease tags such as `v2.0.0-beta.1`. npm 11, used with Node 24, refuses to publish a prerelease version without an explicit `--tag`, so this step fails for such releases. The GitHub release step should also set `prerelease` for these tags.

=== END OF REMARKS ===
