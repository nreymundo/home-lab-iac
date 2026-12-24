---
name: authentik-oidc-app-change
description: >-
  Decide and implement Authentik protection for a workload, choosing native
  OIDC or Traefik forward-auth, and trace the complete provider, application,
  secret, middleware, Kustomize, and runtime-login contract. Use when an app is
  being added to Authentik, moved to native OIDC, or protected by the existing
  Traefik gatekeeper. Proxy-only apps do not automatically need native OIDC
  provider credentials.
---

# Authentik Authentication Change

Use this workflow for the complete GitOps and runtime contract between an
Authentik-protected workload and the identity layer. Decide the authentication
mode before creating any provider or secret. This is a GitOps workflow: do not
patch live Kubernetes or Authentik objects when the repository is the source of
truth.

## Authentication-mode decision

Classify the requested app before editing:

| Mode | Use when | Required repository objects |
| --- | --- | --- |
| Native OIDC | The app owns the browser redirect, authorization-code exchange, token validation, session, user provisioning, or app-specific OIDC roles. | An Authentik OAuth2 provider and application, an Authentik-side `<app>-sso-secret`, and a replicated consumer Secret. |
| Traefik forward-auth | The app has no suitable native OIDC flow and should be protected at the ingress boundary. | The existing Authentik Gatekeeper proxy/outpost, the existing forward-auth middleware chain, and the app ingress annotation. No app-specific native OIDC credentials are implied. |
| Both | Only when the request explicitly requires two independent gates and the two flows are tested separately. | The complete native contract plus the complete ingress middleware contract; avoid accidental double redirects. |

Do not create `<app>-sso-secret`, native `CLIENT_ID`/`CLIENT_SECRET`
environment variables, or an OAuth2 provider merely because an app is
forward-auth protected. The shared Gatekeeper provider/application is the
proxy path. Conversely, do not assume a native OIDC client is protected by an
ingress middleware: the app's callback and token exchange still need their own
provider contract.

Record these decisions before editing:

- app capability and chosen mode;
- exact public hostname, workload namespace, app category, and ingress path;
- for native OIDC, exact issuer slug, callback URI(s), logout/device URI(s) if
  the app documents them, client-authentication method, scopes, and any role
  claim;
- for forward-auth, the ingress route and whether the app needs headers beyond
  the generic Authentik response headers;
- the Authentik access group and the user that must be placed in it;
- whether the app has an account-linking or auto-provisioning setting that
  makes email-based linking possible.

## Mandatory reference trace

Read the nearest subtree `AGENTS.md` files and a complete sibling before
editing. For a `utils` native-OIDC workload, use Karakeep unless a closer app
exists. For forward-auth, use the existing external-proxy ingress and the
Gatekeeper middleware chain.

### Native OIDC trace

1. Authentik source Secret:
   `kubernetes/infrastructure/security/authentik/install/<app>-sso-secret.sops.yaml`
2. Authentik HelmRelease environment and provider blueprint:
   `kubernetes/infrastructure/security/authentik/install/{helmrelease.yaml,blueprint-bootstrap-cm.yaml}`
3. Authentik install Kustomization inclusion.
4. Workload HelmRelease consumer in `kubernetes/apps/apps/<category>/<app>/`.

Before editing, write down the source Secret name and namespace, its
replication target, the Authentik HelmRelease environment names, the blueprint
provider/application IDs, and the exact workload `secretKeyRef`. Do not design
from only the provider or only the app consumer.

### Traefik forward-auth trace

Read all of the following, even when no new Authentik object is needed:

1. the workload ingress and its owning app Kustomization;
2. `kubernetes/infrastructure/networking/traefik/config/middlewares/gatekeeper-auth-chain.yaml`;
3. `kubernetes/infrastructure/security/authentik/config/middleware.yaml` and
   `outpost-callback-ingress.yaml`;
4. the owning Kustomizations and Flux paths for the Traefik and Authentik
   config layers.

The established generic chain is `default-headers`, `crowdsec-bouncer`, then
`authentik-auth`. The forward-auth endpoint is the Gatekeeper outpost service,
and the public callback prefix is `/outpost.goauthentik.io/`. Use a
service-specific middleware/chain only when the app needs a distinct response
header or other proven local behavior; copy the complete sibling chain rather
than making a partial variant.

## Required client-secret contract

This section applies **only** to native OIDC.

- The Authentik-side `<app>-sso-secret` is the one source of `CLIENT_ID` and
  `CLIENT_SECRET`.
- It lives in namespace `authentik`, is SOPS-encrypted, and has
  `replicator.v1.mittwald.de/replicate-to: <workload namespace>`.
- The Authentik HelmRelease reads it as `<APP>_CLIENT_ID` and
  `<APP>_CLIENT_SECRET`; the blueprint provider uses those `!Env` values.
- The workload consumes the replicated Secret by the same name with
  `secretKeyRef` and `CLIENT_ID` / `CLIENT_SECRET` keys.
- Do not store a second copy of client credentials in a workload-local SOPS
  Secret. Local secrets are only for workload-owned credentials, such as a
  session-signing secret.

For forward-auth, there is no native client-secret contract for the protected
app. The shared Gatekeeper proxy provider and outpost authenticate the browser;
the app receives only the headers deliberately exposed by its middleware.

## Native OIDC provider and application workflow

### Exact callback and issuer contract

Derive every URL from the app's actual configuration and the closest working
sibling. Never infer a callback from a rendered hostname or make a callback
wildcard convenient:

- the issuer is normally `https://sso.${CLUSTER_DOMAIN}/application/o/<application-slug>/`;
  its discovery document is at `.well-known/openid-configuration` relative to
  that issuer. Supply whichever form the app actually expects.
- every Authentik `redirect_uris[].url` uses `matching_mode: strict`;
- copy the complete callback path, scheme, host, port, trailing slash, casing,
  mobile scheme, and logout/device callback from the app's documented flow;
- register only callbacks the app actually sends. Do not register the issuer,
  home page, a wildcard, or a guessed callback as a substitute;
- verify that the app's configured redirect URI is byte-for-byte the same as
  the blueprint URI after `${CLUSTER_DOMAIN}` substitution.

Examples of the repository's exact-sibling style include Karakeep's
`https://keep.${CLUSTER_DOMAIN}/api/auth/callback/custom`, Komga's Spring
`{baseUrl}/{action}/oauth2/code/{registrationId}` contract, and Gitea's
`https://git.${CLUSTER_DOMAIN}/user/oauth2/Authentik/callback`. These are
examples to trace, not values to reuse for a different app.

### Provider/application pairing

Follow the closest working authorization-code confidential provider, but copy
all compatibility-sensitive fields from that sibling: authorization and
invalidation flows, signing/encryption settings, grant type, and
`client_authentication_method`. The provider must reference the client values
from `!Env <APP>_CLIENT_ID` and `!Env <APP>_CLIENT_SECRET`, and the application
must reference that exact provider with `provider: !KeyOf <provider-id>`.

Keep the pairing unambiguous:

- one intended provider and one application slug for the app;
- the blueprint `identifiers` and `!KeyOf` references must resolve to the same
  app, not merely have similar display names;
- the app's issuer slug, application slug, provider, secret name, and workload
  references must agree;
- do not create a second provider/application to work around a callback typo.

### Scopes and claims

Start with the minimum mappings the app requires: `openid`, `email`, and
`profile` are the established baseline for the native web apps here. Add a
custom scope mapping only when the app documents that it consumes it, and add
that mapping to the provider **and** to the app's requested scope list. A role
claim is not an access-control substitute.

For a custom role claim, perform a security review before adding it:

1. identify the exact claim name, accepted values, token (ID token or UserInfo),
   and app setting that consumes it;
2. derive values only from explicit Authentik group membership, with an
   allowlist and deterministic precedence (for example, admin before user);
3. return no privileged value when the user is in neither group, and do not
   derive privilege from email, display name, arbitrary attributes, or a
   client-supplied claim;
4. bind the same intended groups to the Authentik application policy so the
   group controls admission and the claim controls only the downstream app
   role;
5. test a permitted user, an ungrouped user, and a lower-privilege user without
   printing or copying tokens.

The Gitea, Immich, and LiteLLM blueprints are the local role-claim references.
Copy their explicit group checks and precedence shape only after confirming the
new app's expected claim contract. Homepage authorization must not be based on
Homepage claim behavior.

### Group policy binding

Create or reuse the named access group, set its intended membership, add
`AK_BLUEPRINT_USERNAME` where the sibling contract requires the bootstrap user,
and bind the group to the Authentik application with an ordered
`authentik_policies.policybinding`. The policy target must resolve to the
application slug. Do not rely on a role claim, a Homepage card, or an app-side
group check as the only Authentik admission control.

Treat a blueprint group's `attrs.users` as the complete desired membership:
reapplying the blueprint replaces that list rather than appending to it. Include
every intended member in the blueprint and do not assume an out-of-band group
addition will survive reconciliation.

### Dangerous email-account linking

Search the workload configuration for account-linking and auto-provisioning
settings before enabling native OIDC. Treat settings such as
`OAUTH_ALLOW_DANGEROUS_EMAIL_ACCOUNT_LINKING: "true"` as a security exception,
not as ordinary OIDC wiring:

- keep the default disabled unless the app cannot attach an existing account
  by a stable subject and the requirement is explicit;
- require one locally trusted Authentik issuer, verified email enforcement, an
  exact email claim mapping, and a review of collisions, reassignment, and
  account-takeover consequences;
- confirm that Authentik is the only accepted provider for the app and that the
  access policy still limits who can log in;
- record why the exception is needed in an ADR or issue. If it is only for
  first-login bootstrap, define the sign-up/linking window and revert it after
  bootstrap;
- never enable this setting merely because `email` is a normal OIDC scope.

Karakeep's first-login exception is tracked in
[#1968](https://github.com/nreymundo/home-lab-iac/issues/1968). It is not a
template for enabling email-based account linking elsewhere.

For a parameterized callback or icon URL, copy the exact matching sibling
expression. Do not infer DNS labels from a rendered domain. For custom icons,
the established host pattern is:

```yaml
icon: "https://assets.web.${CLUSTER_DOMAIN}/icons/<app>.svg"
```

## Forward-auth workflow

Forward-auth protects the ingress and does not turn the application into an
OIDC client. For a proxy-only app:

1. annotate the app's Ingress or generated Ingress with the existing
   `traefik-gatekeeper-auth-chain@kubernetescrd` when the generic chain is the
   matching sibling;
2. confirm that the chain is included by the Traefik config Kustomization and
   contains, in order, default headers, CrowdSec, and the Authentik forward-auth
   middleware;
3. confirm `authentik-auth` forwards to
   `http://ak-outpost-gatekeeper-proxy.authentik.svc.cluster.local:9000/outpost.goauthentik.io/auth/traefik`,
   trusts the forwarded headers, preserves the location header, and exposes
   only the response headers the app needs;
4. confirm the existing wildcard callback Ingress routes
   `<app>.lan.${CLUSTER_DOMAIN}/outpost.goauthentik.io/` to the Gatekeeper
   outpost and uses the non-authenticated `traefik-default-chain@kubernetescrd`
   so the callback cannot loop back through Gatekeeper;
5. if a special app-specific chain is required, add its middleware and chain in
   their owning config Kustomizations and copy a complete sibling. Do not add a
   native provider secret unless the app also has an independently requested
   native OIDC flow.

Do not put the Gatekeeper callback path behind the Gatekeeper forward-auth
middleware itself. Do not replace the shared proxy provider/application with a
native provider per proxy-only app. If an ingress already has a native app
login, decide explicitly whether the middleware is redundant or intentionally a
second boundary before changing either route.

## Inclusion, ordering, and secrets

For native OIDC, verify the source Secret appears in the Authentik install
inventory, not in the consumer inventory. The workload references the replica
created by kube-replicator. For forward-auth, verify any new middleware or chain
appears in its owning Authentik or Traefik config inventory and the app references
the intended chain.

Use the `flux-kustomize-safety-check` skill to trace leaf-to-parent inclusion and
the actual Flux dependencies. App reconciliation does not gate on Authentik or
kube-replicator readiness; verify the provider and replica independently. Check
for opposite-direction replication before changing ordering, as with Camofox.

This workflow never exposes secret values. Use `kubernetes-sops-secret-lifecycle`
for Secret creation and edits (including MAC-protected metadata), rotation, and
non-disclosing verification. Never print or fetch live Secret data.

## Validation and actual login/callback proof

Static validation must prove the complete selected branch:

- native: source Secret namespace and `replicate-to` annotation, install
  Kustomization entry, matching HelmRelease environment names, matching
  `!Env` blueprint references, provider/application pairing, strict callback
  URI, minimal scopes, group policy binding, workload `secretKeyRef`, and no
  duplicate client credentials in a workload-local Secret;
- forward-auth: app ingress annotation, chain inclusion and order, exact
  forward-auth service address, response headers, callback Ingress prefix and
  non-looping chain, and no invented native provider Secret;
- both: prove each list independently and check for redirect loops or two
  competing session owners.

Use `flux-kustomize-safety-check` for static validation of the affected workload,
production parent, and Authentik or Traefik paths. Pass all intended changed
paths to the hooks, observing the SOPS skill's staging precautions.

Rendering does not prove login works. With authorized live access and an
authorized test account for each required case, use a private browser session.
Record only status and sanitized URL facts; omit query strings and credentials.

### Native OIDC test

1. Open the app's login URL and confirm it redirects to the exact Authentik
   application slug.
2. In browser network details, confirm the authorization request has the exact
   registered `redirect_uri`, `client_id`, `response_type=code`, the expected
   minimal scopes, and state/nonce. Do not copy authorization codes, tokens, or
   cookies into a ticket or log.
3. Authenticate as a user in the bound group and confirm the callback returns
   to the app without `invalid_redirect_uri`, provider mismatch, or a loop, and
   that the app creates or resumes the intended session.
4. Test an ungrouped user and confirm Authentik denies access before the app
   session is created. If a role claim exists, test the permitted role and the
   lower/no-role case without displaying the token.
5. If account linking is enabled, test the approved verified-email scenario and
   verify that an unrelated or unverified email cannot attach to the account.

### Traefik forward-auth test

1. In a private session, request the protected app without an Authentik cookie
   and confirm the response redirects through the Gatekeeper outpost rather
   than to a nonexistent native provider.
2. Complete Authentik login and confirm the browser returns through the app
   host's `/outpost.goauthentik.io/` callback prefix and then reaches the app.
3. Confirm the callback is not itself challenged by Gatekeeper, the request is
   not redirected repeatedly, and only the intended Authentik response headers
   reach the app.
4. Log out or clear the session and repeat the unauthenticated request. Test a
   user that should be denied by the configured Authentik policy when the proxy
   application has such a restriction.

Use `flux get kustomizations`, `flux get helmreleases -A`, and metadata-only
Secret checks to establish rollout state. Do not use live reconciliation as
validation and do not fetch Secret data. Report live login/callback validation
as unperformed when cluster access or the required test account is unavailable.

## Group naming conventions

New Authentik group names use lowercase words separated by hyphens (for example,
`continuwuity-users`) per `REVIEW_GUIDELINES.md`. Do not rename existing groups
unless an explicit migration is requested. Group names are case-sensitive and
must match exactly between the blueprint group definition, the policy binding,
and any role claim expression.

## Trusted proxies and forwarded headers

When an app sits behind Traefik and needs to trust forwarded headers
(`X-Forwarded-For`, `X-Forwarded-Proto`, `X-Forwarded-Host`):

1. Observe what the closest sibling actually configures and copy that pattern.
   The mechanism varies by app: Authentik itself uses
   `AUTHENTIK_LISTEN__TRUSTED_PROXY_IPS: "10.0.0.0/8"` (a broad CIDR), Onwatch
   uses `ONWATCH_TRUSTED_PROXY_CIDRS: 10.42.0.0/16` (the pod CIDR), and
   SparkyFitness uses `SPARKY_FITNESS_TRUSTED_PROXY_HOPS: '2'` (a hop count
   rather than a CIDR). Do not assume a universal fixed service IP or CIDR —
   match the sibling's actual mechanism and scope. Never use `0.0.0.0/0` or
   `*`.
2. For external-proxy entries, the T3 Code pattern defines a custom Middleware
   that sets `X-Forwarded-Proto: https` explicitly. Use this pattern when the
   backend needs scheme awareness.
3. Verify the app's redirect URI construction uses the forwarded host and
   proto, not the internal service address. A misconfigured trusted proxy
   causes OIDC callback URL mismatches.

## Application cleanup and handoff

When retiring an app's Authentik integration, follow
`k8s-app-migration-removal` for the overall workflow. Before removing anything,
check **both** sides of the contract:

1. **Application side**: the workload consumer `secretKeyRef` in the app's
   HelmRelease (removed with the workload).
2. **Authentik side** — check ALL of:
   - The Authentik HelmRelease `env` `secretKeyRefs` referencing the app's
     SSO Secret in `kubernetes/infrastructure/security/authentik/install/helmrelease.yaml`.
   - The blueprint provider and application entries in
     `blueprint-bootstrap-cm.yaml`.
   - Policy bindings and group references tied to the app.
   - For forward-auth proxy cases: middleware chains and outpost configuration
     that reference the app.

The Authentik-specific cleanup order is:

1. Remove the workload consumer `secretKeyRef` (happens with the workload
   removal).
2. Remove the Authentik HelmRelease `env` entries referencing the app's SSO
   Secret.
3. Remove the blueprint provider and application entries from
   `blueprint-bootstrap-cm.yaml`.
4. Remove the `<app>-sso-secret.sops.yaml` source Secret and its
   `install/kustomization.yaml` entry.
5. Remove the access group and policy binding if no other app shares them.
6. For forward-auth only apps, no app-specific Authentik objects need removal —
   the shared Gatekeeper chain is not app-specific. Do NOT remove the shared
   Gatekeeper provider, outpost, or middleware chain.

**Do not assume removing blueprint entries deletes live Authentik objects.**
Blueprint reapplication manages the fields it declares; removing an entry from
the blueprint does not automatically delete the corresponding live provider,
application, or group.

Hand off to `kubernetes-sops-secret-lifecycle` for safe removal of the SOPS
Secret source. Never delete a replicated Secret directly — remove the source
and let the replicator clean up the replica.

## Stop conditions

Stop and ask the parent orchestrator when the requested callback is unknown,
the app requires a role claim whose semantics are undocumented, dangerous email
linking is proposed without an explicit security review, the shared Gatekeeper
contract would need to change, or an Age recipient / `.sops.yaml` rule change is
being suggested. Do not paper over an incomplete contract with a wildcard URI,
copied credentials, a second provider, or a live patch.
