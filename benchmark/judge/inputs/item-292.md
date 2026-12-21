# Judge input item-292

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-292.json. Use only this file and the rubric.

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


## File: 'docs/releasing.md'

@@ -2,4 +2,23 @@
__new hunk__
2  
3  1. Update `CHANGELOG.md` and the version in `package.json` on `main`.
4  2. Tag the commit: `git tag -a v1.4.2 -m v1.4.2 && git push origin v1.4.2`.
5 +3. Pushing the tag starts `.github/workflows/docker-publish.yml`, which builds and publishes the image to
6 +   `ghcr.io/<owner>/<repository>` (lower case). Nothing has to be built by hand any more.
7 +
8 +## Image tags
9 +
10 +| Release tag | Image tags |
11 +|---|---|
12 +| `v1.4.2`, the newest stable release | `1.4.2`, `1.4`, `latest` |
13 +| `v1.3.9`, a fix for an older line | `1.3.9`, `1.3` |
14 +| `v1.5.0-rc.1`, a pre-release | `1.5.0-rc.1` |
15 +
16 +The workflow refuses tags that do not point at a commit on `main` and tags that are not `v<major>.<minor>.<patch>`
17 +with an optional `-<pre-release>` suffix. Before pushing, it checks that the image runs as a non-root user and
18 +contains `dist/server.js`.
19 +
20 +The image is built in two stages: the first one installs every dependency and runs the build, the second one only
21 +receives `package.json`, the production dependencies and `dist/`. `.dockerignore` keeps `.git`, local `.env`
22 +files, keys and build output out of the build context.
23 +
24 +Run the tag tests with `bash scripts/image-tags.test.sh`.
__old hunk__
 
 1. Update `CHANGELOG.md` and the version in `package.json` on `main`.
 2. Tag the commit: `git tag -a v1.4.2 -m v1.4.2 && git push origin v1.4.2`.
-3. Build the image on the release host with `docker build -t shop:1.4.2 .` and push it to the registry.


## File: 'scripts/image-tags.sh'

@@ -0,0 +1,48 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Print the image tags for a release tag as GitHub step outputs, for example for v1.4.2:
3 +#   version=1.4.2
4 +#   tags=ghcr.io/acme/shop:1.4.2,ghcr.io/acme/shop:1.4,ghcr.io/acme/shop:latest
5 +# A pre-release (v1.5.0-rc.1) only gets its own tag. `latest` goes to the newest stable release only, so a fix
6 +# published for an older line (v1.3.9 after v1.4.0) does not move it back.
7 +#   usage: image-tags.sh <image> <git tag>    (run inside the repository, with its tags fetched)
8 +set -euo pipefail
9 +
10 +if [[ $# -ne 2 ]]; then
11 +  echo "usage: image-tags.sh <image> <git tag>" >&2
12 +  exit 2
13 +fi
14 +image=${1,,}
15 +ref=$2
16 +semver='^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-[0-9A-Za-z.-]+)?$'
17 +
18 +if [[ ! $image =~ ^[a-z0-9]+(([._/]|__|-+)[a-z0-9]+)*$ ]]; then
19 +  echo "not an image name: $image" >&2
20 +  exit 1
21 +fi
22 +if [[ ! $ref =~ $semver ]]; then
23 +  echo "not a release tag: $ref" >&2
24 +  exit 1
25 +fi
26 +major=${BASH_REMATCH[1]}
27 +minor=${BASH_REMATCH[2]}
28 +prerelease=${BASH_REMATCH[4]}
29 +version=${ref#v}
30 +
31 +tags="$image:$version"
32 +if [[ -z $prerelease ]]; then
33 +  tags+=",$image:$major.$minor"
34 +  all_tags=$(git tag --list 'v*' --sort=-v:refname)
35 +  newest=""
36 +  while IFS= read -r tag; do
37 +    if [[ $tag =~ $semver && -z ${BASH_REMATCH[4]} ]]; then
38 +      newest=$tag
39 +      break
40 +    fi
41 +  done <<<"$all_tags"
42 +  if [[ $newest == "$ref" ]]; then
43 +    tags+=",$image:latest"
44 +  fi
45 +fi
46 +
47 +printf 'version=%s\n' "$version"
48 +printf 'tags=%s\n' "$tags"


## File: 'scripts/image-tags.test.sh'

@@ -0,0 +1,45 @@
__new hunk__
1 +#!/usr/bin/env bash
2 +# Tests for image-tags.sh against a throw-away repository.
3 +#   bash scripts/image-tags.test.sh
4 +set -euo pipefail
5 +
6 +script=$(cd "$(dirname "$0")" && pwd)/image-tags.sh
7 +repo=$(mktemp -d)
8 +trap 'rm -rf "$repo"' EXIT
9 +git -C "$repo" init -q
10 +git -C "$repo" -c user.name=test -c user.email=test@example.com -c commit.gpgSign=false commit -q --allow-empty -m init
11 +for tag in v1.3.8 v1.4.0 v1.4.2 v1.10.0-rc.1 v1.3.9; do
12 +  git -C "$repo" -c tag.gpgSign=false tag "$tag"
13 +done
14 +
15 +failures=0
16 +expect() {
17 +  local want=$1 got
18 +  shift
19 +  if got=$(cd "$repo" && bash "$script" "$@" 2>&1); then
20 +    :
21 +  else
22 +    got="exit $? $got"
23 +  fi
24 +  if [[ $got != "$want" ]]; then
25 +    echo "FAIL: image-tags.sh $*" >&2
26 +    echo "  want: $want" >&2
27 +    echo "  got:  $got" >&2
28 +    failures=$((failures + 1))
29 +  fi
30 +}
31 +
32 +expect $'version=1.4.2\ntags=ghcr.io/acme/shop:1.4.2,ghcr.io/acme/shop:1.4,ghcr.io/acme/shop:latest' \
33 +  ghcr.io/Acme/Shop v1.4.2
34 +expect $'version=1.3.9\ntags=ghcr.io/acme/shop:1.3.9,ghcr.io/acme/shop:1.3' ghcr.io/acme/shop v1.3.9
35 +expect $'version=1.10.0-rc.1\ntags=ghcr.io/acme/shop:1.10.0-rc.1' ghcr.io/acme/shop v1.10.0-rc.1
36 +expect 'exit 1 not a release tag: release-7' ghcr.io/acme/shop release-7
37 +expect 'exit 1 not a release tag: v1.4' ghcr.io/acme/shop v1.4
38 +expect 'exit 1 not an image name: ghcr.io/acme/shop:edge' ghcr.io/acme/shop:edge v1.4.2
39 +expect 'exit 2 usage: image-tags.sh <image> <git tag>' ghcr.io/acme/shop
40 +
41 +if ((failures > 0)); then
42 +  echo "$failures test(s) failed" >&2
43 +  exit 1
44 +fi
45 +echo "image-tags: all tests passed"


## File: 'Dockerfile'

@@ -1,11 +1,20 @@ 
__new hunk__
1 +# syntax=docker/dockerfile:1
2 +FROM node:22-alpine AS build
3  WORKDIR /app
4  COPY package.json package-lock.json ./
5  RUN npm ci
6 +COPY . .
7 +RUN npm run build && npm prune --omit=dev
8 +
9 +FROM node:22-alpine
10 +ARG VERSION=dev
11 +LABEL org.opencontainers.image.version=$VERSION
12 +ENV NODE_ENV=production PORT=8080
13 +WORKDIR /app
14 +COPY --from=build /app/package.json ./
15 +COPY --from=build /app/node_modules ./node_modules
16 +COPY --from=build /app/dist ./dist
17 +USER node
18  EXPOSE 8080
19  HEALTHCHECK --interval=30s --timeout=3s CMD wget -qO- http://127.0.0.1:8080/healthz || exit 1
20  CMD ["node", "dist/server.js"]
__old hunk__
-FROM node:22-alpine
 WORKDIR /app
-ENV PORT=8080
 COPY package.json package-lock.json ./
 RUN npm ci
-COPY tsconfig.json ./
-COPY src ./src
-RUN npm run build
 EXPOSE 8080
 HEALTHCHECK --interval=30s --timeout=3s CMD wget -qO- http://127.0.0.1:8080/healthz || exit 1
 CMD ["node", "dist/server.js"]


## File: '.github/workflows/docker-publish.yml'

@@ -0,0 +1,70 @@
__new hunk__
1 +name: docker-publish
2 +
3 +on:
4 +  push:
5 +    tags: ['v*']
6 +
7 +permissions:
8 +  contents: read
9 +
10 +concurrency:
11 +  group: docker-publish-${{ github.ref }}
12 +  cancel-in-progress: false
13 +
14 +env:
15 +  IMAGE: ghcr.io/${{ github.repository }}
16 +
17 +jobs:
18 +  publish:
19 +    runs-on: ubuntu-latest
20 +    timeout-minutes: 30
21 +    permissions:
22 +      contents: read
23 +      packages: write
24 +    steps:
25 +      - uses: actions/checkout@v4
26 +        with:
27 +          fetch-depth: 0
28 +          persist-credentials: false
29 +
30 +      - name: The tag must point at a commit on main
31 +        run: git merge-base --is-ancestor "$GITHUB_SHA" origin/main
32 +
33 +      - name: Image tags
34 +        id: tags
35 +        env:
36 +          REF_NAME: ${{ github.ref_name }}
37 +        run: bash scripts/image-tags.sh "$IMAGE" "$REF_NAME" >> "$GITHUB_OUTPUT"
38 +
39 +      - uses: docker/setup-buildx-action@v3
40 +
41 +      - name: Build for the smoke test
42 +        uses: docker/build-push-action@v6
43 +        with:
44 +          context: .
45 +          load: true
46 +          tags: app:smoke
47 +          build-args: VERSION=${{ steps.tags.outputs.version }}
48 +          cache-from: type=gha
49 +          cache-to: type=gha,mode=max
50 +
51 +      - name: Smoke test
52 +        run: |
53 +          uid=$(docker run --rm --entrypoint id app:smoke -u)
54 +          test "$uid" != 0
55 +          docker run --rm --entrypoint node app:smoke -e "require('node:fs').accessSync('dist/server.js')"
56 +
57 +      - uses: docker/login-action@v3
58 +        with:
59 +          registry: ghcr.io
60 +          username: ${{ github.actor }}
61 +          password: ${{ secrets.GITHUB_TOKEN }}
62 +
63 +      - name: Push
64 +        uses: docker/build-push-action@v6
65 +        with:
66 +          context: .
67 +          push: true
68 +          tags: ${{ steps.tags.outputs.tags }}
69 +          build-args: VERSION=${{ steps.tags.outputs.version }}
70 +          cache-from: type=gha


## File: '.dockerignore'

@@ -0,0 +1,10 @@
__new hunk__
1 +.git
2 +.github
3 +.env
4 +.env.*
5 +*.pem
6 +node_modules
7 +dist
8 +coverage
9 +docs
10 +npm-debug.log*
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: .github/workflows/docker-publish.yml
lines: 63-70
header: Duplicate Build
content:
The image is built twice per release: once with `load: true` for the smoke test and again with `push: true`.
The second build only benefits from the GHA cache, which for a workflow that runs a handful of times a month
is frequently evicted (GitHub drops caches unused for 7 days) or missing on the first release. In that case
`npm ci` plus `npm run build` run twice, roughly doubling release time against the 30 minute timeout.
Reusing the already built and smoke-tested image (tag and `docker push` it after the smoke test) would avoid
the second full build.

--- R02 ---
file: .dockerignore
lines: 1-10
header: Incomplete Secret Exclusions
content:
The build context is copied wholesale into the build stage (`COPY . .`) and that layer is exported with
`cache-to: type=gha,mode=max`, so anything present in the working tree ends up persisted in the repository's
Actions cache. The ignore list only covers `.env*` and `*.pem`; other common secret files such as `*.key`,
`*.p12`, `id_rsa`, `credentials.json` or a `secrets/` directory would be cached (and readable by anyone with
repo access) if a developer has them checked out locally. This also contradicts the new `docs/releasing.md`
claim that keys are kept out of the build context. Note that excluding `.npmrc` needs care if the project
relies on it for registry configuration.

=== END OF REMARKS ===
