# Operating Rumbo

## Upgrade safely

1. Stop writes and take a verified PostgreSQL dump and a protected copy of the current deployment configuration. Retain the old image or commit. Keep the existing database password and signing key.
2. Before migrating an existing 0002 installation, put an independent Fernet key in DATA_KEYS. Generate one with the command below and save it outside Git. New local environments get one from init_env.py. Restrict the environment file to its owner.
3. Rehearse on an isolated copy. Apply migrations 0003 through 0008 together. The fourth migration is one-way. It encrypts the original values and copies the temporary-chat flag. Existing progress defaults to Spanish. Expect users to sign back in and opt in to AI and audio.
4. Check a test account, a saved note, a resumed test, both language tracks and a teacher invitation. Start the worker, verify /health/ready and keep the previous backup until recovery is proven.

~~~sh
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
~~~

The development fallback when DATA_KEYS is empty is derived from SECRET_KEY. Keep that key fixed. If a local installation already migrated with the fallback, obtain the development key using the command below in that installation, then follow the rotation steps before changing environments.

~~~sh
python manage.py shell -c 'import base64,hashlib; from django.conf import settings; print(base64.urlsafe_b64encode(hashlib.sha256(("rumbo-dev:"+settings.SECRET_KEY).encode()).digest()).decode())'
~~~

For rotation, stop writers, put the new key first in the comma-separated DATA_KEYS ring and keep the old keys after it. Run python manage.py rotate_fields. Test reads in a separate process with only the new key. Retain historical keys separately for the life of their backups. Rotate SECRET_KEY separately with a short OLD_SECRET_KEYS window or invalidate sessions immediately. Replace compromised API and webhook credentials at the provider, refresh the env file, recreate web and worker processes, then verify the old credential has been revoked.

## Accounts and roles

Django Users and Groups control roles. Teachers need study.teach. Support uses study.support. Use study.analytics for restricted aggregate reporting and study.moderate for marketplace decisions. Grant only the roles needed. Moderation currently includes course refund requests. Keep it separate from seller accounts. Only trusted administrators should have access to Django admin and identity verification.

Configure SMTP and a trusted SITE_URL before enabling registration. The worker sends expiring verification and reset links. A verified email is required for scheduled mail. For existing accounts, an operator can confirm email ownership and mark the Account verified in Admin. MFA users sign in on the normal studio page before visiting Django admin. If a user loses their authenticator, verify identity outside the application before an administrator resets MFA and revokes sessions. No automatic MFA bypass is provided.

Account data, enrollment, review and billing state share a dedicated Rumbo PostgreSQL database for transactional consistency. Give the web and worker roles only data and sequence privileges. Run schema changes under a separate migration role. Public account, enrollment and verification IDs are random UUIDs. The existing Django auth, operational metadata, lesson titles, progress summaries and some topics remain queryable. Use encrypted database volumes, encrypted snapshots, TLS and separate database roles. No direct cross-product database access is supported.

## Service settings

- Copy .env.example to private configuration only when creating a fresh environment. Inject settings from a secret manager in hosted environments. Set the FEATURES object with boolean flags. Billing and ads also accept an integer rollout percentage from 0 to 100. Assignment is stable per account. Registration is a global boolean. Turning off billing blocks new checkout and portal actions. Keep receiving verified lifecycle events and arrange customer support for existing subscriptions.
- For AI, first register models and rates in Admin, then enable AI under Settings. Audio is a separate permission. FREE_CALLS and PREMIUM_CALLS are daily ceilings below the per-user Profile ceiling. Use the Spanish profile for the cross-track limit. A nonempty Account daily USD cap overrides a higher personal limit. Costs are estimates. Set upstream provider limits as well. A request reserves input bytes plus output allowance. Failed or unmetered calls retain reservations for the day. Audio rates are USD per minute of input or thousand output characters.
- Live voice streams captions using Chat Completions or Responses. If a temporary error occurs before the first caption, a compatible fallback can take over. Speech starts after the reply is complete. Disable response buffering on /api/v1/live. For optional read-aloud feedback, configure AUDIO_KEY, AUDIO_REGION, AUDIO_RATE and a space-separated AUDIO_LOCALES list of tested varieties. Use original or licensed source text. Compare scores with native-speaker judgments across accents before enabling a locale. No storage of submitted audio is required.
- The worker schedules reminders and Monday reports after 09:00 in the configured server timezone. Set ALERT_EMAIL and test the route. Configure both NEWS_FEEDS and NEWS_RIGHTS with the exact operator-approved HTTPS URLs. Only their intersection is fetched. Keep rights evidence, permissible uses and expiry in a separate register. Remove expired sources and any unlicensed material. Keep outbound requests restricted to trusted hosts.
- VIDEO_ORIGIN must be an HTTPS host that accepts a random path per room. Require host-side admission controls. Participants can request a link from ten minutes before the booking until its end. Cancelled or revoked bookings rotate the room ID. External video access already granted must be terminated by that provider.
- The browser stores theme and interface preferences. Offline mode caches a public shell and stores lessons and cards under a separate passphrase. Clients retain one encrypted copy until erased locally. No payment, session or provider tokens are copied into it.

## Comparing graders

Run `python manage.py benchmark_tutor --account demo --models 1 2 --task assessment` with a dedicated test account and the model IDs from Admin. The default preview reports the number of calls without sending anything. Add `--run` for a metered comparison using the account's AI consent, limits and selected learning language. Use `--task correction` to compare practice grading. The five fixed cases include matched language variants, an unrelated answer and a partial response. They use the actual grading rubric. Output includes score differences, errors, median latency and estimated spend when available. Run this on staging to keep synthetic usage out of live reports. The sample is a regression check. It cannot establish fairness or CEFR validity.

## Cookie preferences

The signed, HTTP-only rumbo_choices cookie remembers browser choices for 180 days. Its version, signature, category availability and account preferences must match. A previous visitor’s opt-in cannot authorize a different account. Increment CONSENT_VERSION in config/settings.py when the purposes or wording materially change. Current-version consent is required both when recording eligibility and when preparing learning reports. Existing activity defaults to excluded. Withdrawal removes report eligibility from previously marked activity. Operational counts and billing records remain separate.

Sign-in, CSRF protection, the choice cookie and explicit settings or offline downloads are the only browser storage used. There are no optional tracking cookies to remove. The poster text is provided directly by the operator. Do not introduce any third-party storage without integrating its consent and cleanup first.

## Commercial and legal gates

Keep registration, billing and advertising off during a private evaluation. Fill OPERATOR, CONTACT, PROVIDER_NOTICE, MERCHANT and TERMS after qualified review. Resolve consumer rights, cancellation and withdrawal, tax registration, marketplace reporting, seller eligibility, identity checks, licensing and disputes. Review processor agreements, international transfers, audio retention, consent withdrawal, cookie use, backup expiry, minors and data subject requests. Verify deletion and financial retention requirements. Review app-store policies separately if a native client is commissioned.

There are no default prices or revenue share. The current adapter assumes hosted Stripe Checkout, a portal and Connect destination charges. Use test credentials and a separate webhook signing secret. Set STRIPE_KEY, STRIPE_WEBHOOK_SECRET, an approved recurring PREMIUM_PRICE ID, an explicit allowlist in CURRENCIES and an approved COMMISSION_BPS. Restrict currencies to those with supported minor-unit handling. Catalog prices are integers in minor units. Review every seller and listing. Enable Stripe Tax and the portal, verify tax-inclusive prices and seller agreements, and decide who is merchant of record before enabling any paid listing.

Send invoice.paid, checkout.session.completed, checkout.session.async_payment_succeeded, checkout.session.expired, account.updated, customer.subscription.created, customer.subscription.updated, customer.subscription.deleted, charge.refunded, charge.dispute.created and charge.dispute.closed events to /api/v1/stripe. Verify Connect event routing and signing secret configuration with your provider. This adapter currently accepts one signing secret. Paid invoices are counted once by invoice ID and payment date. They never grant access. Subscription events control access. Reconcile all gross amounts, taxes, partial refunds and disputes externally. Use a dedicated provider project for this application. Rehearse checkout failures, cancellation, refund, duplicate events, late events, seller deactivation and chargebacks before public use.

## Environments and delivery

The local Compose project is intended for development. Hosted environments use deploy.yml and an existing PostgreSQL service. Prepare different DNS names, databases, SMTP senders, ports, credentials, backup repositories and provider projects. Set RUMBO_ENV to staging or production, HTTPS to 1, SITE_URL to the HTTPS origin, ALLOWED_HOSTS to explicit hostnames including 127.0.0.1 for health checks and TRUSTED_ORIGINS to the trusted browser origins. DATABASE_URL must use PostgreSQL with sslmode=verify-full and a trusted CA. Use separate database migration credentials at deploy time. Configure the reverse proxy to discard client forwarding headers, supply trusted X-Forwarded-Proto and limit request size, concurrency and sign-in rates. The web service binds to loopback. Review the HSTS subdomains and preload warnings with the domain owner before enabling either setting.

For a centrally managed secret file, have the secret manager project a private JSON object outside the repository. Export RUMBO_SECRET_PATH in the deployment shell with the absolute path. The deployment script adds deploy.secrets.yml, which mounts it read-only for web and worker. Mounts must be readable by the image’s unprivileged user. For other orchestrators set RUMBO_SECRETS_FILE to the mounted path inside the container. Restart the services after rotation.

Use separate files per environment. Include RUMBO_ENV, SECRET_KEY, DATA_KEYS and DATABASE_URL as strings. Optional keys are OLD_SECRET_KEYS, AI_KEY, AI_EXTRA_PROVIDERS, OPENAI_API_KEY, MISTRAL_API_KEY, AUDIO_KEY, STRIPE_KEY, STRIPE_WEBHOOK_SECRET and EMAIL_HOST_PASSWORD. When using the file, omit all these credentials from the environment, including the env file passed to Compose. A mismatched environment, duplicate inline credentials or missing required values stop startup. The independent monitor needs its own SMTP configuration. Keep its credentials separate. With no projection configured the existing environment variables still work.

Build and test the same image on staging before promoting its digest. The repository workflow builds and scans the image but does not publish to a registry or access a VPS. Run the deployment script from a checked-out revision on the target host with RUMBO_IMAGE set to the approved digest reference and ENV_FILE set to an absolute private file. The script checks the configuration, runs deployment checks, prints the migration plan and takes a backup on production before stopping writes. Block incoming writes for the whole production backup and migration window. This is a maintenance-window deployment. A failed migration leaves services stopped for recovery.

~~~sh
scripts/deploy.sh staging
scripts/deploy.sh production
~~~

For a code-only rollback run `python manage.py verify_release` from the candidate image against a restored copy first. It rejects pending or unknown study migrations and checks decryption of a small sample without printing any learner data. Before a forward upgrade only, the deployment script uses `--before-migrate` to allow pending migrations and then runs the full check before starting services. Sampling cannot prove every field can be read. For older images without the command verify compatibility on an isolated copy. Once verified, restore the previous image digest and validated env file and recreate the services. For incompatible schema changes, stop traffic and workers, preserve the failed database, restore the pre-release backup into a clean database, select the matching keys, repoint the old image and reconcile any writes and provider events since the snapshot. Test a login and decrypt a known canary record before reopening traffic. Never reverse the encryption migration in place.

## Monitoring and recovery

The Service status link opens /health/status as a web page. Clients requesting JSON receive only the component flags. Use /health/live for process health and /health/ready for the database and a worker heartbeat within five minutes.

For alerts independent of the job queue, run `python -m study.monitor` in the tested image on a separate host. Give it only SITE_URL (public HTTPS origin), RUMBO_ENV, FROM_EMAIL, ALERT_EMAIL, EMAIL_HOST, EMAIL_PORT and optional EMAIL_HOST_USER and EMAIL_HOST_PASSWORD. Use an SMTP server with STARTTLS. The monitor needs no application or database keys. Alternatively enable the monitoring profile in deploy.yml by setting COMPOSE_PROFILES=monitoring before deployment. A monitor sharing the application host cannot detect total loss of that host.

The monitor samples every minute, sends after two consecutive failures and repeats at most hourly until recovery. Recovery triggers one notification. A restart resets the in-memory counters. In staging, stop the worker for seven minutes and verify the missing heartbeat notification and subsequent recovery. Verify delivery through the intended inbox. The worker also queues alerts for five AI failures within ten minutes, failed jobs and reaching 80% of a daily AI budget. Monitor SMTP failures, repeated HTTP 5xx responses and backup age separately.

Hosted environments emit JSON request traces by default. Set REQUEST_TRACING=0 to disable or REQUEST_TRACING=1 to test locally. Match X-Request-ID to the trace field to correlate HTTP requests with AI calls. Streaming HTTP timing covers the response headers. Provider timing includes stream consumption. Keep credentials, cookies, request bodies and query strings out of proxy logs. Limit report access to trusted staff. The analytics API suppresses small learning groups and uses opt-in activity. The split-half statistic needs at least 20 tests. It is descriptive and cannot establish CEFR validity.

Target one hour of potential data loss and four hours to recover. These are proposed objectives. Measure them on the target infrastructure. Use a protected, initialized offsite restic repository per environment, RESTIC_REPOSITORY, RESTIC_PASSWORD_FILE and libpq variables for the source database. Keep backup credentials separate from front-end processes. Schedule scripts/backup.sh hourly. It streams a custom-format dump into restic, checks the repository and keeps hourly, daily, weekly and monthly snapshots. Schedule supervised restic prune separately after checking retention and recovery obligations. Keep an immutable copy and protect the key vault independently.

Run scripts/drill.sh monthly against an isolated PostgreSQL instance selected by DRILL_HOST with a drill-only role. It restores to a fresh temporary database, checks row counts and drops it on exit. Also run a full isolated application recovery using matching field keys, test accounts, decryption, classes, and worker checks with all outbound traffic disabled. Record dates, elapsed time, last usable backup, missing records and corrective actions. No offsite drill has been certified by this change.

## Reuse and API boundaries

The versioned schema is at /api/v1/openapi.json. Browser operations use session authentication and a CSRF header. Existing /api routes remain compatible. The future administrator integration uses GET /api/v1/summary with optional from, to and language filters and study.analytics permission. Reads are audited. It returns aggregates without a customer roster or direct DB credentials.

Keep identity stores, product data, pricing and deployments independent. Good candidates for shared, versioned packages are the rollout function, privacy-safe metrics, provider routing interfaces, notification retries, theme tokens and CI templates. Extract them when a second project can run the same contract tests. Keep progress scoring, enrollment consent, tax handling, content rights and provider payloads product-specific. Avoid shared runtime secrets and cross-database foreign keys.
