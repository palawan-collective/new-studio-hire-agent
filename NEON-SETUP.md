# Neon configuration

Use project solitary-cake-21635890 in the existing Singapore organization. Obtain credentials through the Neon connection settings or a secret injection mechanism. Put the pooled URL in DATABASE_URL and the direct URL in DATABASE_URL_UNPOOLED. Do not place either value in committed files.

Use an isolated branch for migrations and acceptance tests. The migration user must be able to create the studio schema. Use a separate least-privilege runtime role for the application. Grant that role USAGE on studio, CRUD on studio tables, and USAGE and SELECT on studio sequences. Grant only connection privileges for the intended database and configure default privileges for new objects under the migration role.

Run python server.py migrate with the direct URL, then verify GET /api/health and the acceptance suite. No schema migration runs during application startup or the Vercel build.

## Object storage

The project region supports Neon Object Storage. Provision a private bucket on each intended branch and generate a credential limited to storage read and write. Map Neon's AWS_ENDPOINT_URL_S3, AWS_REGION, AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY to the corresponding S3 variables in .env.example. Set S3_ADDRESSING_STYLE to path, and keep the credential out of source and build artifacts.
