# MerQato Studio HTTP API

The API uses the site's origin and receives JSON bodies unless a media route specifies raw bytes. A successful auth request sets an HttpOnly, SameSite=Lax session cookie. Production cookies are Secure and host-scoped. Send the cookie on later requests. POST, PUT and DELETE reject cross-site browser origins. Parameters marked id use UUIDs. The media API also accepts the compact UUID it returns.

Errors return a non-2xx status and a JSON object such as {"code":"authentication_required","error":"Sign in to continue."}. Routinely returned statuses are 400 for validation, 401 for authentication, 403 for permissions, 404 for missing records, 409 for conflict, 413 for request size, 415 for content type, 429 for rate limiting and 503 for unavailable dependencies. Lists support limit (1–100) and offset (0–100,000) unless the table specifies a configuration projection.

## Public and account endpoints

| Method | Route | Access | Request and response |
|---|---|---|---|
| GET | /api/health | Public | Database connectivity and configured storage mode. |
| GET | /api/auth | Public | Session user or null, and recovery availability. |
| POST | /api/auth | Public | action is login, register, forgot, reset or logout. Login and register take email and password. Forgot takes email. Reset takes token and a new password. Logout takes no additional fields. Passwords use 12–128 characters for registration and reset. |
| GET | /api/state | Public | Workspace configuration, revision, entitlement, admin flag and upload ceiling. Filters unpublished items, launch links and private payment details. |
| GET | /api/tools | Public | Ordered catalogue. Launch URLs are visible only for eligible products and accounts. |
| GET | /api/categories | Public | Application categories. |
| GET | /api/content | Public | Homepage sections. |
| GET | /api/navigation | Public | Published navigation order. |
| GET | /api/settings | Public | Site defaults and website metadata. |
| GET | /api/branding | Public | Accent, hero, logo and header text. |
| GET | /api/plans | Public | Free launch plan and customer-facing pricing. |
| GET, PUT | /api/preferences | Account | Personal theme (light or dark) and currency (PHP, USD or EUR). PUT requires both. |
| POST | /api/checkout | Account | Takes currency and grants the account the zero-cost launch entitlement. Repeated requests return the same order. |
| GET | /api/orders | Account | Account's activation orders. |
| GET, POST | /api/payments | Account | GET returns launch status and the account's review history. POST returns paid_checkout_disabled during free launch. |
| GET | /api/guide | Public | Custom topics with name, description and keys. The bundled Guide supplies the starter topics. |
| GET | /api/agents | Public | Agent catalogue and availability. |

## Workspace collection routes

GET on a collection lists records. POST creates one. PUT to /api/{collection}/{id} replaces supported fields. DELETE at that path removes the record. Successful JSON mutations return the saved row or {"ok":true}. Body fields are strings unless specified.

| Collection | Read access | Write access | Body fields and behavior |
|---|---|---|---|
| /api/projects | Owner | Owner | name, description, folder. |
| /api/automations | Owner | Owner | name, description. Workflow drafts. |
| /api/agents | Public | Admin | name, description, optional HTTPS url. |
| /api/integrations | Account | Admin | name, description, optional HTTPS url. Connection catalogue. |
| /api/models | Account | Admin | name, description, optional HTTPS url. Provider catalogue. Keep private credentials in the server's secret store. |
| /api/guide | Public | Admin | name, description, keys. |
| /api/skills | Admin | Admin | name, description. |

## Teams

- GET /api/teams lists the account's teams and the account's role. POST creates a team with name and description.
- GET /api/teams/{id} returns members to current members. PUT updates name and description for managers. DELETE requires the team owner.
- POST /api/teams/{id}/invitations accepts email and member or manager role and returns a shareable, single-use link. Managers can invite. The link expires after seven days.
- POST /api/teams/invitations/accept takes token and requires the invitee's account.
- PUT /api/teams/{id}/members/{memberId} takes role. DELETE removes the member. Both require a manager and protect the owner.

## Media

- POST /api/uploads?scope=workspace uploads to personal Storage. Use scope=library for the admin library. POST /api/storage and POST /api/media expose the same upload behavior for their respective areas. Send raw bytes, the file's image, video or PDF Content-Type, and percent-encoded X-Filename. The optional optimize=1 flag converts an eligible image only if the result is smaller.
- GET /api/storage lists the account's files. GET /api/media lists administrative library uploads.
- GET /api/media/{id} and GET /api/storage/{id} preview a permitted file. Add download=1 for an attachment. Workspace files require their owner. Only published media references are available to public readers. Production returns a short-lived object-storage redirect.
- PUT /api/media/{id} or /api/storage/{id} takes name. DELETE removes the record and its object. Referenced library media must be unlinked before deletion.
- POST /api/media/{id}/replacement replaces an admin media object's bytes using the same format. The existing public reference and display name are retained.
- Limits derive from server configuration. Vercel's request limit caps the application at 3.9 MB per upload. Supported media are JPEG, PNG, GIF, WebP, MP4, MOV and WebM. PDF files are allowed in Storage.

## Admin

| Method | Route | Behavior |
|---|---|---|
| GET, PUT | /api/admin/state | Full platform payload and revision. PUT takes revision and payload. Concurrent stale writes return 409. |
| GET | /api/users | Accounts, status and platform role. |
| PUT | /api/users/{id} | Takes role (admin or customer) and disabled boolean. Revokes existing sessions. |
| GET | /api/roles | Platform and team role vocabulary. |
| GET | /api/admin/orders | Activation orders across accounts. |
| GET | /api/admin/payments | Manual review queue. |
| GET | /api/admin/payments/{id}/proof | Download a permitted proof attachment for review. |
| PUT | /api/admin/payments/{id} | Takes status approved or rejected for a pending review. No paid access is granted during launch. |
| GET | /api/audit | Administrative changes with actor, target and timestamp. |

## Deployment checks

Use GET /api/health to check database reachability, then GET /api/state to verify migrations and seed data. The API tries the configured database. Only the separately generated standalone preview uses bundled content on its own.
