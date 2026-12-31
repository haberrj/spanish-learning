# Security policy

Report suspected security issues privately through GitHub private vulnerability reporting when enabled, or directly to the installation operator. Avoid public issues containing personal data, tokens, recordings or demonstrations against a live service. Include the affected revision, impact and a minimal local reproduction with synthetic data. The maintainer should acknowledge within two business days.

Review dependency and secret alerts weekly and on every release. Immediately revoke leaked credentials, preserve the minimum incident evidence, assess affected users and involve the operator and privacy lead. Target containment of critical findings within 24 hours, a fix within 72 hours, high severity fixes within 7 days, medium within 30 and low within 90. Record an owner, compensating controls and an expiry for any exception. Confirm the fix on staging and add a regression test.

## Threat model

| Boundary and risk | Controls on this branch | Operator checks |
|---|---|---|
| Browser to Django, account takeover and session abuse | CSRF tokens, HttpOnly sessions, TOTP replay checks, credential change and revocation, short-lived email links, throttles | Isolate admin, enforce TLS, strip spoofed proxy headers and rate-limit at the edge. Restrict SMTP and prevent mail forwarding. |
| Learner to another user or school | Account, track, class membership and revision filters. Revocation checks, enrollment verification, teacher permission and aggregate report roles | Test separate teachers, owners and learners. A signed-in owner can see consented school progress. Never grant Django admin to teachers as a shortcut. |
| External text, files, prompt content and injection | React escaping, CSP, ORM parameters, limited file size, PCM checks, plain TSV, source allowlist, structured provider output and separate blind grading | Enforce body and time limits before Django. Disable open egress. Only approve public feed origins and trusted provider endpoints. Generated text is untrusted. |
| Provider access, identity and cost | Optional AI and audio consent, curated routes, budget reservations, per-call metadata, encrypted saved content and no persistent raw recordings | Restrict outgoing destinations via a firewall, validate provider agreements and deletion, set provider-side caps and avoid logging payloads. |
| Marketplace and payment fraud | Hosted pages, server-selected pricing, signed webhook timestamps, event deduplication, status checks, revocation on refund and disputes | Verify provider event ordering, delayed payments, jurisdiction, receipts and refunds in a test account. Reconcile balances independently. |
| Storage, insiders and recovery | Authenticated field encryption, separate key ring, independent product DB, backup and drill scripts | Protect keys separately, use full-volume encryption, private networking, restricted roles, restore rehearsals and access reviews. |
| Browser offline storage and shared links | User-chosen passphrase, authenticated encryption, random IDs, scoped download and version checks | Clear offline data on shared machines. Revocation cannot recall copies already downloaded. Meeting URLs require provider-side admission controls. |

These controls cover selected OWASP ASVS and API authorization, validation, session, cryptography and configuration risks. No independent audit or penetration test is implied. Before launch, commission a separate review with written scope, staging targets, synthetic identities, permission to test and an incident contact. Retest findings and record the results without committing sensitive evidence.
