# Web backlog and acceptance checks

This map covers the 42 web and infrastructure issues. #27 is the separate Android project. The references describe what the branch provides and what a reviewer should still check. No paid integration or production launch is enabled by default.

## Learning

| Issue | What to exercise | Remaining verification or limits |
|---|---|---|
| #1 | Switch Spanish and Hebrew in Settings. Each track keeps separate preferences, scores, XP, reviews, tests, tutor context and notes. Run the legacy upgrade test. | Hebrew is a starter pack. The full Spanish vocabulary collection and conjugations remain Spanish-specific. |
| #2 | Lessons offers Pre-A1 through C2, ordered sublevels, objectives, suggested prerequisites, guided practice, explanations and progress. | Educator sign-off and full coverage against CEFR descriptors are pending. Suggested prerequisites can be skipped. |
| #3 | Tests use their own bank with five Spanish task families per band, randomized forms, separate guided and production tasks, 30-day repeat controls and optional blind grading. The grading benchmark includes matched variants. | The smaller Hebrew set has one family per band. A sample is needed to evaluate equivalent difficulty, bias, reliability and cut scores. Scores are unofficial. |
| #4 | Trainers → Listening accepts short read-aloud recordings for approved Azure locales. It reports low-scoring phonemes, fluency, optional provider prosody and signal-based cues for the longest pause, syllable emphasis and final pitch trend when alignment permits. It declines uncertain clips. | No ratings inferred from transcripts. Validate each dialect on real recordings. Emphasis and pitch are descriptive estimates. |
| #5 | Use the profile icon to test the microphone. Conversation → Live voice sends a spoken turn, renders streamed captions, supports interruption and speaks completed replies. | Chat Completions and Responses both support streaming captions. Voice uses push-to-talk. Speech starts after a complete turn. Actual device latency is unverified. |
| #6 | Trainers offers 16 Spanish verbs in five tenses, 48 original examples with audio and translations, personal decks and two-column Anki text import/export. | The phrase trainer is independent of the inherited dictionary. Confirm rights for that separate dataset under #29 before distribution. Binary Anki packages are unsupported. |
| #7 | Today uses the remaining XP goal to suggest a session length. It prioritizes due work, untested skills and gaps to the target, with time and focus overrides. Deck grades schedule reviews from ten minutes to a year. | Time is estimated in five-minute blocks. |
| #8 | Listening includes original regional dialogues, transcript, usage notes, comprehension and playback speed. | Device and configured voices vary. The built-in voice uses Latin American Spanish, Spanish from Spain or Hebrew. |
| #9 | Generated practice receives source lessons, shows reference IDs and has an encrypted six-hour account and language cache. Memory use requires confirmation. | Reference IDs identify context supplied to the model. They do not prove every generated assertion. Review the grammar material with a qualified teacher. |
| #10 | Watchdog reserves estimated spend, honors both budget caps, tracks audio, routes backups and reports quality ratings, cost and latency per language and task. | User ratings are observational. Run benchmark_tutor for fixed comparison cases. External evaluation and real provider results remain pending. |
| #11 | Daily goals, weekly calendar, opt-in streaks, milestones, summaries, email reminders, offline lesson downloads and exports. | Verify email delivery on the deployment. |

## Teaching and commerce

| Issue | What to exercise | Remaining verification or limits |
|---|---|---|
| #12 | Classes → Manage. Invitations disclose the scope before opt-in. Test acceptance, assignments, feedback, progress and revocation as separate users. | Teachers and the owner can see shared progress. No chat or private note access. |
| #13 | Studio saves private, immutable, numbered revisions, multi-week exercises, CEFR objectives, scripts, transcripts and answer checks. Preview, assign or request publication. | Spoken scripts use synthesis. Recorded teacher media and richer assessment formats are future work. |
| #14 | Moderated listings, free enrollments, hosted payment, onboarding, commission, entitlement, refund and dispute handling, rights and seller analytics. | Requires an approved merchant model, split, currencies, tax policy, seller terms, consumer process and Stripe sandbox validation. No merchant is assumed. |
| #15 | Operations reports consented engagement, previous period retention, cohorts, conversions, cancellations, completions, skill scores and paired progress, test reliability, AI, course sales, paid subscription invoices and worker health. | Estimates reflect observed activity. Subscription totals and cancellation counts apply across languages. Financial reconciliation remains external. |
| #22 | Free and premium AI caps, hosted subscription checkout, cancellation through the portal and opt-in text sponsorship. | Enable only with approved pricing and tax setup. Subscription refunds require provider handling. |
| #34 | Customer invoices, promotion codes, referral attribution, order validation, rate limits, webhook replay checks and moderator refunds on course purchases. | No referral payouts. Verify fraud rules, chargebacks, renewal and refund operations with the provider. |
| #37 | Timezone-aware availability, seat and overlap checks, booking, cancellation, reminder jobs and scoped meeting links. | Configure a trusted HTTPS meeting host. A room link can be forwarded. Configure host-side authentication, lobby and session termination before use. |
| #38 | Admin verifies bios. Course completion permits one review per learner and course. Moderators handle publication, reports and appeals. | Verification evidence and moderation SLAs require operators. Blocked reviews can be appealed from the enrolled course. |
| #39 | School owners set seats, create classes and scope teachers. School reports count active members and sum XP. | Owner access is disclosed at invitation. |
| #40 | All revision exercises must be answered correctly. The completion link serves printable HTML and JSON with a random verification ID, date and non-accreditation notice. | Public verification omits learner names. Revoking an assignment or refunding access invalidates the associated link. |
| #41 | Trainers → Download lessons and review offline. Download the current pack and up to 500 personal cards, unlock with a passphrase and sync with a signed-in session. | One offline copy per browser. The server keeps newer conflicting edits. Teacher and paid materials are excluded. |
| #42 | Teachers can request an editable AI draft with their own rights-cleared prompt, review, approve and save a private version. | AI output needs human review. Draft generation consumes the teacher’s quota. |

## Accounts, operations and launch

| Issue | What to exercise | Remaining verification or limits |
|---|---|---|
| #16 | Optional registration, single-use email links, password reset, TOTP, session invalidation, login throttling and secure cookies. | Test SMTP and recovery with a non-production account. Keep a separate administrator recovery procedure. |
| #17 | Dedicated product database, opaque public account and classroom IDs, authenticated encryption of sensitive fields and key rotation. Hosted settings require verified database TLS. | Deploy encrypted storage and least-privilege roles. Legacy internal numeric IDs remain on scoped APIs. |
| #18 | Notice, opt-ins and withdrawal, cross-language export, erasure, retention jobs, consent-based classroom access. | Legal review, transfer assessment, contracts, retention periods, consent wording and financial record handling remain open. |
| #19 | See the threat model, authorization, CSRF, headers, upload checks, secret isolation and regression tests. | Independent assessment and complete ASVS mapping remain open. |
| #20 | CI runs SAST, dependency and image checks, secret detection and a CycloneDX SBOM. Dependabot and disclosure policy included. | Hosted scans run in Actions. Ongoing triage and independently authorized penetration testing remain. |
| #21 | Encrypted offsite backup, retention and clean-database drill scripts. | Configure the offsite repository, schedule and verify a recovery drill with actual keys. |
| #23 | Redacted HTTP and AI traces, aggregate timings, HTML and JSON status, worker heartbeat, queue alerts and an independent HTTPS monitor with recovery notifications. | Configure SMTP, run the monitor outside the application host and confirm delivery on staging. No production service was activated. |
| #24 | Persistent jobs for rights-approved feeds, reminders, reports, cleanup and monitoring with leases, retries and deduplication. | Configure source rights and mail credentials. Delivery is at least once. |
| #25 | CI, dual-database upgrade checks, browser and load tests, staged deployment script and rollback instructions. | No live deployment was requested. The target host, image registry and restore test remain external. |
| #26 | Light, dark and system theme applied before rendering. Browser checks cover persistence, contrast, overflow and screenshots. | A pixel comparison checks theme switching and restoration. Human approval of visual baselines is pending. |
| #28 | English UI with partial Spanish and Hebrew interface translations, RTL layout, language selection and help tour. | Complete translation of deeper screens and native-language review are pending. |
| #29 | Public landing and information pages with operator, privacy, terms, contact and licensing hooks. | Supply approved details. The included text is a draft for a private installation. |
| #30 | Platform helpers isolate audit, rollout, throttling and queue primitives. See the reuse decision in operations. | No cross-product data joins or changes to other repositories. |
| #31 | Development Compose, isolated hosted settings, stable rollout percentages, environment-bound secret file mounts, forward migration and rollback checks in CI. | Configure separate secret projections and hosts before deployment. No credentials were provisioned. |
| #32 | Versioned URLs, validated OpenAPI 3.1 contracts for 70 paths, compatibility tests, transactional messages, retries and delivery counts. | Some nested response objects remain extensible. Delivery counts cover SMTP handoff. Downstream bounce tracking requires provider configuration. |
| #33 | Help includes a guided tour, private tickets, moderator summaries, votes, announcements and a change note. | Assign support and moderation roles. |
| #35 | CI checks keyboard navigation, skip links, page titles, named controls and landmarks in Chromium’s accessibility tree, plus axe-core across twelve web routes in two themes and five narrow-screen routes. | Manual screen-reader testing remains. Android checks are outside this change. |
| #36 | Restricted, read-only, audited aggregate summary API for future integration. | Provide a dedicated least-privilege identity before connecting a control centre. |
| #43 | The first-visit dialog offers equal accept and reject buttons with optional categories unchecked. Review the signed choice in the footer or account settings. Tests cover invalid cookies, versions, withdrawal, mobile and keyboard use. | Sponsorship appears only when enabled. No third-party advertising cookies are used. Legal review remains in #18. |
