# Judge input item-089

Judge every remark below with the rules in judge/RUBRIC.md and write judge/verdicts/item-089.json. Use only this file and the rubric.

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


## File: 'src/Sulu/Bundle/SecurityBundle/Resources/config/single_sign_on.php'

@@ -12,8 +12,9 @@ 
__new hunk__
12  use Sulu\Bundle\SecurityBundle\SingleSignOn\Adapter\OpenId\OpenIdSingleSignOnAdapterFactory;
13  use Sulu\Bundle\SecurityBundle\SingleSignOn\SingleSignOnAdapterFactory;
14  use Sulu\Bundle\SecurityBundle\SingleSignOn\SingleSignOnAdapterProvider;
15  use Sulu\Bundle\SecurityBundle\SingleSignOn\SingleSignOnLoginRequestSubscriber;
16 +use Sulu\Bundle\SecurityBundle\SingleSignOn\SingleSignOnLoginSuccessSubscriber;
17  use Sulu\Bundle\SecurityBundle\SingleSignOn\SingleSignOnTokenExtractor;
18  use Sulu\Bundle\SecurityBundle\SingleSignOn\SingleSignOnTokenHandler;
19  use Symfony\Component\DependencyInjection\Loader\Configurator\ContainerConfigurator;
20  

@@ -25,15 +26,18 @@ 
__new hunk__
26  return static function(ContainerConfigurator $container) {
27      $services = $container->services();
28  
29      $services->set('sulu_security.open_id_login_subscriber', SingleSignOnLoginRequestSubscriber::class)
30          ->args([
31              new Reference('sulu_security.single_sign_provider'),
32              new Reference('router'),
33              new Reference('sulu.repository.user'),
34          ])
35          ->tag('kernel.event_subscriber');
36  
37 +    $services->set('sulu_security.single_sign_on_login_success_subscriber', SingleSignOnLoginSuccessSubscriber::class)
38 +        ->tag('kernel.event_subscriber');
39 +
40      $services->set('sulu_security.single_sign_on_adapter_factory_open_id', OpenIdSingleSignOnAdapterFactory::class)
41          ->args([
42              new Reference('http_client'),
43              new Reference('sulu_security.user_repository'),


## File: 'src/Sulu/Bundle/SecurityBundle/SingleSignOn/SingleSignOnLoginSuccessSubscriber.php'

@@ -0,0 +1,48 @@
__new hunk__
1 +<?php
2 +
3 +/*
4 + * This file is part of Sulu.
5 + *
6 + * (c) Sulu GmbH
7 + *
8 + * This source file is subject to the MIT license that is bundled
9 + * with this source code in the file LICENSE.
10 + */
11 +
12 +namespace Sulu\Bundle\SecurityBundle\SingleSignOn;
13 +
14 +use Symfony\Component\EventDispatcher\EventSubscriberInterface;
15 +use Symfony\Component\HttpFoundation\RedirectResponse;
16 +use Symfony\Component\Security\Http\Event\LoginSuccessEvent;
17 +
18 +/**
19 + * @final
20 + *
21 + * @internal
22 + *
23 + * @experimental
24 + */
25 +class SingleSignOnLoginSuccessSubscriber implements EventSubscriberInterface
26 +{
27 +    public static function getSubscribedEvents(): array
28 +    {
29 +        return [
30 +            LoginSuccessEvent::class => ['onLoginSuccess', 0],
31 +        ];
32 +    }
33 +
34 +    public function onLoginSuccess(LoginSuccessEvent $event): void
35 +    {
36 +        $request = $event->getRequest();
37 +
38 +        if ('sulu_admin' !== $request->attributes->get('_route')) {
39 +            return;
40 +        }
41 +
42 +        if (!$request->query->has('code') || !$request->query->has('state')) {
43 +            return;
44 +        }
45 +
46 +        $event->setResponse(new RedirectResponse($request->getPathInfo()));
47 +    }
48 +}


## File: 'src/Sulu/Component/Content/SmartContent/QueryBuilder.php'

@@ -287,13 +287,13 @@ class QueryBuilder extends ContentQueryBuilder
__new hunk__
287  
288          $property = new TranslatedProperty(
289              $structure->getProperty('audience_targeting_groups'),
290              $locale,
291              $this->languageNamespace,
292              'excerpt'
293          );
294  
295 +        return 'page.[' . $property->getName() . '] = ' . $targetGroupId;
296      }
297  
298      private function buildSegmentKey($webspaceKey, $segmentKey, $locale)
299      {
__old hunk__
 
         $property = new TranslatedProperty(
             $structure->getProperty('audience_targeting_groups'),
             $locale,
             $this->languageNamespace,
             'excerpt'
         );
 
-        return 'page.[' . $property->getName() . '] = ' . (int) $targetGroupId;
     }
 
     private function buildSegmentKey($webspaceKey, $segmentKey, $locale)
     {

@@ -328,13 +328,13 @@ class QueryBuilder extends ContentQueryBuilder
__new hunk__
328              $property = new TranslatedProperty(
329                  $structure->getProperty('tags'),
330                  $languageCode,
331                  $this->languageNamespace,
332                  'excerpt'
333              );
334  
335              foreach ($tags as $tag) {
336 +                $sql2Where[] = 'page.[' . $property->getName() . '] = ' . $tag;
337              }
338  
339              if (\count($sql2Where) > 0) {
340                  return '(' . \implode(' ' . \strtoupper($operator) . ' ', $sql2Where) . ')';
__old hunk__
             $property = new TranslatedProperty(
                 $structure->getProperty('tags'),
                 $languageCode,
                 $this->languageNamespace,
                 'excerpt'
             );
 
             foreach ($tags as $tag) {
-                $sql2Where[] = 'page.[' . $property->getName() . '] = ' . (int) $tag;
             }
 
             if (\count($sql2Where) > 0) {
                 return '(' . \implode(' ' . \strtoupper($operator) . ' ', $sql2Where) . ')';

@@ -374,13 +374,13 @@ class QueryBuilder extends ContentQueryBuilder
__new hunk__
374          if ($structure->hasProperty('categories')) {
375              $property = new TranslatedProperty(
376                  $structure->getProperty('categories'),
377                  $languageCode,
378                  $this->languageNamespace,
379                  'excerpt'
380              );
381              foreach ($categories as $category) {
382 +                $sql2Where[] = 'page.[' . $property->getName() . '] = ' . $category;
383              }
384  
385              if (\count($sql2Where) > 0) {
386                  return '(' . \implode(' ' . \strtoupper($operator) . ' ', $sql2Where) . ')';
__old hunk__
         if ($structure->hasProperty('categories')) {
             $property = new TranslatedProperty(
                 $structure->getProperty('categories'),
                 $languageCode,
                 $this->languageNamespace,
                 'excerpt'
             );
             foreach ($categories as $category) {
-                $sql2Where[] = 'page.[' . $property->getName() . '] = ' . (int) $category;
             }
 
             if (\count($sql2Where) > 0) {
                 return '(' . \implode(' ' . \strtoupper($operator) . ' ', $sql2Where) . ')';
======


Response (should be a valid YAML, and nothing else):
```yaml
=== END OF PR ===

=== REMARKS TO JUDGE (8) ===

--- R01 ---
file: src/Sulu/Component/Content/SmartContent/QueryBuilder.php
lines: 382
header: SQL Injection
content:
`$category` is now concatenated into the query without the `(int)` cast. A crafted category value, for example from a request-driven category filter, can inject extra JCR-SQL2 conditions, and a non-numeric value breaks the query.

--- R02 ---
file: src/Sulu/Component/Content/SmartContent/QueryBuilder.php
lines: 295
header: Query Injection
content:
`$targetGroupId` lost its `(int)` cast and is inserted raw into the query. A non-numeric or empty value produces an invalid or manipulated audience targeting condition.

--- R03 ---
file: src/Sulu/Component/Content/SmartContent/QueryBuilder.php
lines: 295
header: SQL Injection
content:
`$targetGroupId` is now appended to the query without the `(int)` cast. If the target group value can be influenced by the client or is not strictly numeric, it can alter the query condition or make the query invalid.

--- R04 ---
file: src/Sulu/Component/Content/SmartContent/QueryBuilder.php
lines: 382
header: Query Injection
content:
`$category` is now concatenated into the JCR-SQL2 condition without the `(int)` cast. A crafted or non-numeric category value can alter the filter logic or cause a query syntax error.

--- R05 ---
file: src/Sulu/Component/Content/SmartContent/QueryBuilder.php
lines: 336
header: SQL Injection
content:
The `(int)` cast was removed, so `$tag` is concatenated unquoted into the JCR-SQL2 condition. If tag values come from request input or stored filter config, a value such as `0 OR ...` changes the query logic and can bypass other filters. A non-numeric value also produces an invalid query.

--- R06 ---
file: src/Sulu/Component/Content/SmartContent/QueryBuilder.php
lines: 336
header: Query Injection
content:
The `(int)` cast was removed, so `$tag` is concatenated unescaped into the JCR-SQL2 condition. A non-numeric value breaks the query, and if it can come from request or filter input, something like `1 OR ...` changes which pages are returned.

--- R07 ---
file: src/Sulu/Bundle/SecurityBundle/SingleSignOn/SingleSignOnLoginSuccessSubscriber.php
lines: 46
header: Wrong Redirect
content:
`getPathInfo()` excludes the base URL. When the application is served from a subdirectory or with the front controller in the URL (e.g. `/sub/admin/`), the redirect after SSO login drops that prefix and sends the user to a wrong URL.

--- R08 ---
file: src/Sulu/Bundle/SecurityBundle/SingleSignOn/SingleSignOnLoginSuccessSubscriber.php
lines: 46
header: Wrong Redirect
content:
`getPathInfo()` excludes the base URL. When the application is served from a subdirectory or through a front controller path (e.g. `/subdir/admin/` or `/index.php/admin/`), the redirect after SSO login drops that prefix and sends the user to the wrong URL.

=== END OF REMARKS ===
