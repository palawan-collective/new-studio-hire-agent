# MerQato Studio

MerQato Studio is the workspace and catalogue for the Bangka editors. The server uses Flask, PostgreSQL and S3-compatible object storage. The existing tropical interface, crimson accent and original Binturong, Tandikan and Pawikan artwork are included.

## Start locally

1. Install Python 3.12 or 3.13 and create a virtual environment.
2. Install dependencies and copy the configuration template.

   ~~~sh
   python -m venv .venv
   . .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env
   ~~~

3. Set STUDIO_ENV to development and configure the PostgreSQL URLs in .env. For Neon, use a pooled URL for DATABASE_URL and a direct URL for DATABASE_URL_UNPOOLED. Use a dedicated development branch.
4. Run the migration, create an administrator with the interactive prompt, and launch.

   ~~~sh
   python server.py migrate
   python server.py admin
   python server.py
   ~~~

5. Visit http://127.0.0.1:8781. Sign in to see Admin in the sidebar. Customers can register from the sign-in dialog.

On Windows, activate the environment from .venv\Scripts and run START-STUDIO.bat after configuration and migration.

Run python build.py to validate the production entry point and generate preview.html. Open that file directly for the read-only standalone preview. The standalone file and assets directory must sit together. The connected workspace always uses its API.

## Storage and authentication

Development can keep bytes in data/objects if no S3 bucket is configured. Set the S3 variables to test the production code path. Production requires a private S3-compatible bucket. Store keys with the hosting provider and grant the app only object read, create and delete access for its bucket. Downloads use short-lived signed URLs in production. The preview streams emulated S3 objects through the app.

Vercel uploads are capped at 3.9 MB per request. The standalone Python server accepts up to 100 MB by default. Compress larger videos ahead of upload or deliver them through a managed HTTPS media URL. Media files are validated; PDF workspace downloads are served as attachments.

Set the exact HTTPS origin in PUBLIC_ORIGIN for each production deployment that accepts writes. Password recovery requires an SMTP service with implicit TLS and a verified sender. Admin team invitations create a shareable, expiring link tied to the invitee's account email. The invite link must be sent by the team manager.

On Vercel Preview, the app also permits the exact HTTPS hosts in VERCEL_URL and VERCEL_BRANCH_URL. If PUBLIC_ORIGIN is unset, it uses the deployment URL as its origin. This lets Git-backed previews accept sign-in and uploads while Production still requires an explicitly configured PUBLIC_ORIGIN. Request host headers and unrelated Vercel domains do not become trusted origins.

## Launch controls

The launch entitlement costs zero and duplicate activation returns the original order. PHP is the default display currency, with USD and EUR options. Customer catalogue states reflect publication status. Administrators can prepare future prices, a GCash QR and payment instructions under Checkout. Payment submissions are disabled during free launch. The built-in Guide works from editable instructions without a provider. The Hermes transport is prepared for a later integration and inactive during launch.

The SQL migration creates the studio schema. It leaves legacy public.records intact and can import existing homepage text and theme values during the initial seed. Legacy anonymous projects, uploads, orders and accountless records require ownership mapping before they can be imported safely. An earlier server's local media paths need access to its original objects before migration.

## Prepare GitHub and Vercel

The source includes a GitHub acceptance workflow and Flask deployment configuration for Singapore. Keep deployment protection enabled while validating on a private environment.

1. Create or select the intended GitHub repository. Review the source archive and commit it without .env or data/.
2. Import that repository into Vercel as a Flask project. Add server variables for each environment, with a separate Neon branch and private object bucket for staging.
3. Apply migrations using the direct database URL in a trusted shell. Create the first admin there. The build step does not migrate or seed a live database.
4. Run python build.py and the tests below, then check the protected Vercel deployment with its own database, bucket, and SMTP settings before publishing.

## Run the acceptance checks

Start a disposable Studio instance with an administrator. Set STUDIO_TEST_ADMIN_EMAIL and STUDIO_TEST_ADMIN_PASSWORD in your shell, then run these commands.

~~~sh
python tests/acceptance.py
npm install --no-save playwright
npx playwright install chromium
node tests/browser.cjs
~~~

The tests default to port 3000. Set STUDIO_TEST_URL for a different address. Use STUDIO_CHROMIUM to use a preinstalled Chromium binary. The HTTP suite writes temporary test records and briefly edits the catalogue. Use a branch dedicated to testing.

For recovery-token coverage, run python tests/recovery.py with an isolated database configured. The test intercepts outgoing email and verifies the real token, password change and session revocation. To smoke-test the separately hosted Bangka applications, run node tests/editors.cjs after installing Playwright.
