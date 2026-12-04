# MerQato Studio acceptance results

Tested 4 December 2026 in a private Cloud preview backed by the isolated Neon branch merqato-studio-acceptance and its private Neon Object Storage bucket. No public Vercel deployment was created.

| Check | Result |
|---|---|
| HTTP API | Seven acceptance tests passed against Neon PostgreSQL and Neon Object Storage. Coverage included unauthorized admin access, cross-origin writes, project ownership, team invitations, catalogue updates, revision conflicts, audit records, private uploads, video ranges, free checkout and GCash configuration. |
| Customer browser flow | Home, Tools and every other customer sidebar page opened. Chromium exercised customer registration, free checkout, all three editor launch URLs, the Guide, theme switching and project creation, editing and deletion. |
| Administrator browser flow | An administrator signed in, opened every admin tab, previewed, created, edited, reordered and deleted a catalogue entry, then uploaded, previewed and deleted an image and a video. |
| Responsive layouts | All artwork decoded and the marketplace had no horizontal overflow at 1920, 1440, 1024, 768, 430, 390 and 360 px. Navigation controls met a 44 px height. |
| Bangka Studio | Binturong, Tandikan and Pawikan rendered and responded to their primary editor controls. The test used Chromium software rendering and bypassed the Cloud proxy certificate warning in its disposable browser context. |
| Persistence and object delivery | An uploaded image and video survived an application restart and matched their original bytes. A production-mode check downloaded a private object through its signed URL. Replacement preserved the original asset URL. |
| Recovery | One recovery lifecycle test passed using intercepted SMTP delivery and real Neon records. The reset token was single-use, the old password failed, and previous sessions were revoked. |
| API error handling and standalone | An injected HTTP 502 HTML response displayed a Studio API error without parsing HTML as JSON. The generated standalone preview rendered with no API requests. |
| Build | The project build passed. The official Vercel Python builder produced the Flask runtime bundle, including the HTML, JavaScript, hero artwork and seed data. |
| Release packaging | The archive includes the source, migrations, environment template, installation guide, offline preview, API reference, tests, CI and Vercel configuration. |

## Pending production validation

- Configure a verified sender and test actual password-reset delivery. The preview has no live SMTP provider.
- Connect the intended GitHub repository and Vercel project, configure the production database and bucket, then run a protected staging smoke test before a public release.
- Checkout remains free during launch. The admin can manage future GCash settings and review prepared payment records. Live paid submissions and the Hermes provider are disabled.
- Vercel-routed uploads use a 3.9 MB per-file application limit. Larger managed media can be configured as an HTTPS media URL.
