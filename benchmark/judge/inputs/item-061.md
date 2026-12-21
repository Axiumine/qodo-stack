# Judge input item-061

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-061.json. Use only this file and the rubric.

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


## File: 'packages/backend-defaults/src/entrypoints/urlReader/lib/GitlabUrlReader.ts'

@@ -26,14 +26,14 @@ 
__new hunk__
26  import { toError, NotFoundError, NotModifiedError } from '@backstage/errors';
27  import {
28    getGitLabFileFetchUrl,
29    getGitLabIntegrationRelativePath,
30    getGitLabRequestOptions,
31    GitLabIntegration,
32    ScmIntegrations,
33  } from '@backstage/integration';
34  import parseGitUrl from 'git-url-parse';
35 +import { trimEnd } from 'lodash';
36  import { Minimatch } from 'minimatch';
37  import { ReadUrlResponseFactory } from './ReadUrlResponseFactory';
38  import { ReaderFactory, ReadTreeResponseFactory } from './types';
39  
__old hunk__
 import { toError, NotFoundError, NotModifiedError } from '@backstage/errors';
 import {
   getGitLabFileFetchUrl,
   getGitLabIntegrationRelativePath,
   getGitLabRequestOptions,
   GitLabIntegration,
   ScmIntegrations,
 } from '@backstage/integration';
 import parseGitUrl from 'git-url-parse';
-import { trimEnd, trimStart } from 'lodash';
 import { Minimatch } from 'minimatch';
 import { ReadUrlResponseFactory } from './ReadUrlResponseFactory';
 import { ReaderFactory, ReadTreeResponseFactory } from './types';
 

@@ -118,27 +118,16 @@ export class GitlabUrlReader implements UrlReaderService {
__new hunk__
118  
119    async readTree(
120      url: string,
121      options?: UrlReaderServiceReadTreeOptions,
122    ): Promise<UrlReaderServiceReadTreeResponse> {
123      const { etag, signal, token } = options ?? {};
124      const { ref, full_name, filepath } = parseGitUrl(url);
125  
126 +    const repoFullName = this.validateAndStripGitLabRelativePath(
127 +      `/${full_name}`,
128      );
129  
130      // Use GitLab API to get the default branch
131      // encodeURIComponent is required for GitLab API
132      // https://docs.gitlab.com/ee/api/README.html#namespaced-path-encoding
133      const projectGitlabResponse = await this.integration.fetch(
__old hunk__
 
   async readTree(
     url: string,
     options?: UrlReaderServiceReadTreeOptions,
   ): Promise<UrlReaderServiceReadTreeResponse> {
     const { etag, signal, token } = options ?? {};
     const { ref, full_name, filepath } = parseGitUrl(url);
 
-    let repoFullName = full_name;
-
-    const relativePath = getGitLabIntegrationRelativePath(
-      this.integration.config,
     );
 
-    // Considering self hosted gitlab with relative
-    // assuming '/gitlab' is the relative path
-    // from: /gitlab/repo/project
-    // to: repo/project
-    if (relativePath) {
-      const rectifiedRelativePath = `${trimStart(relativePath, '/')}/`;
-      repoFullName = full_name.replace(rectifiedRelativePath, '');
-    }
-
     // Use GitLab API to get the default branch
     // encodeURIComponent is required for GitLab API
     // https://docs.gitlab.com/ee/api/README.html#namespaced-path-encoding
     const projectGitlabResponse = await this.integration.fetch(

@@ -321,12 +310,13 @@ export class GitlabUrlReader implements UrlReaderService {
__new hunk__
310    }
311  
312    private async getGitlabFetchUrl(
313      target: string,
314      token?: string,
315    ): Promise<string> {
316      // If the target is for a job artifact then go down that path
317      const targetUrl = new URL(target);
318 +    this.validateAndStripGitLabRelativePath(targetUrl.pathname);
319      if (targetUrl.pathname.includes('/-/jobs/artifacts/')) {
320        return this.getGitlabArtifactFetchUrl(targetUrl).then(value =>
321          value.toString(),
322        );

@@ -342,24 +332,17 @@ export class GitlabUrlReader implements UrlReaderService {
__new hunk__
332    private getGitlabArtifactFetchUrl(target: URL): Promise<URL> {
333      if (!target.pathname.includes('/-/jobs/artifacts/')) {
334        throw new Error('Unable to process url as an GitLab artifact');
335      }
336      try {
337        const [namespaceAndProject, ref] =
338          target.pathname.split('/-/jobs/artifacts/');
339  
340        const relativePath = getGitLabIntegrationRelativePath(
341          this.integration.config,
342        );
343 +      const projectPath =
344 +        this.validateAndStripGitLabRelativePath(namespaceAndProject);
345  
346        const newUrl = new URL(target);
347        newUrl.pathname = `${relativePath}/api/v4/projects/${encodeURIComponent(
348          projectPath,
__old hunk__
   private getGitlabArtifactFetchUrl(target: URL): Promise<URL> {
     if (!target.pathname.includes('/-/jobs/artifacts/')) {
       throw new Error('Unable to process url as an GitLab artifact');
     }
     try {
       const [namespaceAndProject, ref] =
         target.pathname.split('/-/jobs/artifacts/');
 
-      // Extract project path directly instead of making API call
       const relativePath = getGitLabIntegrationRelativePath(
         this.integration.config,
       );
-
-      let projectPath = namespaceAndProject;
-      // Check relative path exist and remove it
-      if (relativePath) {
-        projectPath = trimStart(projectPath, relativePath);
-      }
-      // Trim an initial / if it exists
-      projectPath = projectPath.replace(/^\//, '');
 
       const newUrl = new URL(target);
       newUrl.pathname = `${relativePath}/api/v4/projects/${encodeURIComponent(
         projectPath,

@@ -366,9 +349,27 @@ export class GitlabUrlReader implements UrlReaderService {
__new hunk__
349        )}/jobs/artifacts/${ref}`;
350        return Promise.resolve(newUrl);
351      } catch (e) {
352        throw new Error(
353          `Unable to translate GitLab artifact URL: ${target}, ${e}`,
354        );
355      }
356    }
357 +
358 +  private validateAndStripGitLabRelativePath(pathname: string): string {
359 +    const relativePath = getGitLabIntegrationRelativePath(
360 +      this.integration.config,
361 +    );
362 +    if (!relativePath) {
363 +      return pathname.replace(/^\//, '');
364 +    }
365 +
366 +    const relativePathPrefix = `${relativePath}/`;
367 +    if (!pathname.startsWith(relativePathPrefix)) {
368 +      throw new Error(
369 +        `Failed to read GitLab URL from ${pathname}. Url path must start with ${relativePathPrefix}.`,
370 +      );
371 +    }
372 +
373 +    return pathname.slice(relativePathPrefix.length);
374 +  }
375  }


## File: 'packages/integration/src/gitlab/core.ts'

@@ -126,15 +126,20 @@ export function extractProjectPath(
__new hunk__
126      );
127    }
128  
129    let repo = url.pathname.split('/-/blob/')[0].split('/blob/')[0];
130  
131    // Get gitlab relative path
132    const relativePath = getGitLabIntegrationRelativePath(config);
133  
134 +  // Check relative path exists and remove it if it's the case.
135    if (relativePath) {
136 +    if (!repo.startsWith(`${relativePath}/`)) {
137 +      throw new Error(
138 +        `Failed extracting project path from ${url.pathname}. Url path must start with ${relativePath}/.`,
139 +      );
140 +    }
141 +    repo = repo.slice(relativePath.length);
142    }
143  
144    // Remove leading slash
145    return repo.replace(/^\//, '');
__old hunk__
     );
   }
 
   let repo = url.pathname.split('/-/blob/')[0].split('/blob/')[0];
 
   // Get gitlab relative path
   const relativePath = getGitLabIntegrationRelativePath(config);
 
-  // Check relative path exist and replace it if it's the case.
   if (relativePath) {
-    repo = repo.replace(relativePath, '');
   }
 
   // Remove leading slash
   return repo.replace(/^\//, '');


## File: 'plugins/auth-backend-module-oidc-provider/src/authenticator.ts'

@@ -59,12 +59,10 @@ 
__new hunk__
59  export const oidcAuthenticator = createOAuthAuthenticator({
60    defaultProfileTransform: async (
61      input: OAuthAuthenticatorResult<OidcAuthResult>,
62    ) => ({
63      profile: {
64 +      email: input.fullProfile.userinfo.email,
65        picture: input.fullProfile.userinfo.picture,
66        displayName: input.fullProfile.userinfo.name,
67      },
68    }),
__old hunk__
 export const oidcAuthenticator = createOAuthAuthenticator({
   defaultProfileTransform: async (
     input: OAuthAuthenticatorResult<OidcAuthResult>,
   ) => ({
     profile: {
-      ...(input.fullProfile.userinfo.email_verified === true && {
-        email: input.fullProfile.userinfo.email,
-      }),
       picture: input.fullProfile.userinfo.picture,
       displayName: input.fullProfile.userinfo.name,
     },
   }),
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (2) ===

--- R01 ---
file: plugins/auth-backend-module-oidc-provider/src/authenticator.ts
lines: 64
header: Unverified Email
content:
The `email_verified === true` guard was removed, so the profile now carries `userinfo.email` even when the provider reports it as unverified or omits the claim. If users can set an arbitrary email at the IdP and an email-based sign-in resolver is configured, someone can set another user's address and sign in as that user.

--- R02 ---
file: plugins/auth-backend-module-oidc-provider/src/authenticator.ts
lines: 64
header: Unverified Email
content:
The `email_verified === true` guard was removed, so the profile now carries the email even when the provider reports it as unverified or omits the claim. With a provider that lets users set an arbitrary email, a sign-in resolver that matches users by profile email would let an attacker sign in as another user.

=== END OF REMARKS ===
