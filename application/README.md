# Food Fast: e-commerce proof of concept

A web store and delivery system for **Food Fast**, a wholesale food distributor.

| Part | Tech | Folder |
| --- | --- | --- |
| Web front end | React 19, Vite 8, React Router 7, Leaflet | `frontend/` |
| API | Python 3.15, FastAPI, SQLAlchemy 2, Alembic | `backend/` |
| Database | PostgreSQL 18 on RDS (orders, users, products, inventory) | `backend/migrations/` |
| Carts | DynamoDB | |
| Photo resizing | AWS Lambda (Python 3.14, Pillow) | `lambda/photo_resize/` |
| Email | Amazon SES | |
| Hosting | EC2 Auto Scaling behind an ALB, nginx, systemd; CloudFormation | `../cloudformation/` |

The API reference is [`docs/api-contract.md`](docs/api-contract.md).

## What it does

**Customers and guests**

- Catalog of 20 products with live stock. Out-of-stock items are marked and can't be added to
  a cart; items running low show how many are left.
- Cart stored on the server (DynamoDB), so it survives a refresh and follows a customer who
  signs in.
- Checkout as a guest or a customer, with:
  - a structured address;
  - a delivery date and a one-hour window (Mon–Sat, 9 AM–7 PM Eastern, at least 2 hours ahead);
  - a discount code;
  - an invoice: subtotal, discount, 7% tax and a $14.99 delivery fee.
- Order confirmation email (Amazon SES).
- Order tracking with an order number and email, including the delivery window, the driver, a
  not-delivered reason, and the proof-of-delivery photo.
- Customer accounts: sign up, profile and saved address, password change, order history,
  **reorder** (a new cart limited to what's in stock now), and cancelling an order before pickup.
- Every form field is checked in the browser and again by the API.
- A cart can only become one order, so double-clicking or resubmitting can't create a
  duplicate.

**Drivers** (`/driver`)

- The day's stops in route order on a map.
- One-tap status steps: Picked Up → Out for Delivery → Delivered.
- **Not delivered**, with a reason (and details for "Other"). The customer is emailed.
- **Proof-of-delivery photo** from the phone camera, resized by a Lambda function.

**Dispatchers** (`/dispatch`)

- Day board: counts per status, driver load and distance, a route map, and all orders.
- **Re-optimize routes**: regroups the day's stops so each driver gets addresses close together.
- Per order: history, reassign, reschedule, cancel (stock is returned).
- Manage drivers: add, reset password, deactivate (their stops move to other drivers).

**Admins** (`/admin/...`)

- Staff accounts.
- Products and inventory: add and edit products, adjust stock with a reason, stock history.
- Discount codes: percent or amount off, with optional start, expiry, minimum order and usage
  limit.

## Repository layout

```text
application/
├── backend/                 FastAPI app
│   ├── app/                 routers/ (HTTP), services/ (business rules), models.py, schemas/
│   ├── migrations/          Alembic: 0001 schema, 0002 seed products
│   ├── tests/               pytest (Postgres + moto)
│   ├── scripts/             setup-dev.sh, local-db.sh, local-aws.sh
│   ├── requirements.txt     pinned with hashes (server); requirements-dev.txt adds test tools
│   └── pyproject.toml
├── frontend/                React app (src/lib/api.js is the API client)
├── lambda/photo_resize/     handler.py, tests, build.sh (packages Pillow for Lambda)
└── docs/api-contract.md
```

## Local development

You need `python3` (any version from 3.9, only to bootstrap uv), Node.js 22.12+ and npm. Nothing
is installed system-wide. Python 3.15, uv, PostgreSQL and a DynamoDB stand-in all go into
`backend/.tools` and `backend/.venv`.

```bash
cd backend
scripts/setup-dev.sh                     # once: uv, Python 3.15, Postgres binaries, .venv, .env
scripts/local-db.sh start                # PostgreSQL on localhost:54329
scripts/local-aws.sh start               # DynamoDB stand-in (moto) on localhost:54330, creates the cart table
.venv/bin/python -m app.cli migrate      # create tables and the 20 products
.venv/bin/python -m app.cli seed-demo    # demo staff and discount codes (below)
.venv/bin/uvicorn app.main:app --reload --port 8000
```

In another terminal:

```bash
cd frontend
npm install
npm run dev                              # http://localhost:5173 (proxies /api to :8000)
```

Locally, emails are printed by the API instead of sent. Photos are saved under
`backend/.tools/photos` and are not resized. Settings are in `backend/.env`; see `.env.example`.

**Demo data** (`seed-demo`). The password for every account is `password123`.

| Username | Role |
| --- | --- |
| `driver1`, `driver2`, `driver3` | Driver |
| `dispatcher` | Dispatcher |
| `admin` | Admin |

Discount codes: `WELCOME10` (10% off) and `SAVE5` ($5 off orders of $50 or more). Large Shrimp
starts out of stock and Atlantic Salmon has only 8 units, so you can see both stock states.

### Tests

```bash
cd backend && .venv/bin/python -m pytest          # starts its own throwaway Postgres; AWS is mocked
cd backend && .venv/bin/python -m pytest ../lambda/photo_resize/tests
cd frontend && npm run build
```

**Other commands:** `scripts/local-db.sh stop|status|reset`, `scripts/local-aws.sh stop`,
`python -m app.cli create-user admin <username> <email> "<Full Name>"` (prompts for a password),
and `python -m app.cli send-emails`.

## Deploying to AWS

CloudFormation templates are in `../cloudformation/` (us-east-2). Deploy in this order:

| Stack | Template | Creates |
| --- | --- | --- |
| `CS-TestApp-VPC-Stack` | `cs-testapp-vpc.yaml` | VPC, subnets, security groups, RDS subnet group |
| `CS-TestApp-S3-Stack` | `cs-testapp-s3.yaml` | Delivery bucket (photos) and Orders bucket |
| `CS-TestApp-DynamoDB-Stack` | `cs-testapp-dynamodb.yaml` | Cart table |
| `CS-TestApp-DB-Stack` | `cs-testapp-db.yaml` | PostgreSQL on RDS; password in Secrets Manager |
| `CS-TestApp-Lambda-Stack` | `cs-testapp-lambda.yaml` | Photo-resize function |
| `CS-TestApp-ALB-Stack` | `cs-testapp-alb.yaml` | Load balancer, Auto Scaling Group, the app, token signing secret |

### Photo-resize Lambda

The function needs Pillow, which can't be written inline in a template, so build a zip and
upload it once. Build it again only when `handler.py` or `requirements.txt` changes:

```bash
cd lambda/photo_resize
./build.sh s3://<a bucket you own in us-east-2>/lambda
# prints CodeS3Bucket=... and CodeS3Key=lambda/photo-resize-<hash>.zip
```

Create or update `CS-TestApp-Lambda-Stack` with those two parameters. Lambda doesn't offer a
Python 3.15 runtime yet, so the function runs on `python3.14`.

### How a deployment works

CodePipeline updates `CS-TestApp-ALB-Stack` with the new source zip (`ArtifactBucket` and
`ArtifactKey`). The Auto Scaling Group replaces instances one at a time. Each new instance:

1. Installs Node.js, nginx and uv. uv installs a standalone Python 3.15.
2. Downloads the source zip.
3. Installs the API's pinned, hash-checked packages (`backend/requirements.txt`).
4. Runs database migrations. An advisory lock makes instances take turns.
5. Builds the React app.
6. Starts `foodfast-api` (uvicorn on 127.0.0.1:8000, as the `foodfast` user) and waits for
   `/api/health`.
7. Publishes the build to nginx and signals CloudFormation. If any step fails, the rolling
   update stops and rolls back.

The API reads its settings from `/etc/foodfast/api.env`, which the template writes:

- the DB endpoint and secret ARN;
- the cart table, the Delivery bucket and the Lambda name;
- the JWT secret ARN;
- the SES sender.

It fetches the database password from Secrets Manager. It fetches it again automatically when
RDS rotates the password.

### ALB stack parameters for the app

| Parameter | Default | Meaning |
| --- | --- | --- |
| `EmailSender` | *(empty)* | e.g. `Food Fast <orders@example.com>`. Empty means emails are only logged. |
| `SesIdentity` | *(empty)* | Address or domain to register in SES (an address gets a verification email) |
| `AppBaseUrl` | *(empty)* | Site URL for email links; defaults to the load balancer address |
| `SeedDemoUsers` | `false` | `true` creates the demo staff with password `password123`. Class demos only. |
| `PhotoResizeFunctionName` | `cs-testapp-photo-resize` | Must match the Lambda stack |
| `DbStackName` | `CS-TestApp-DB-Stack` | Where the database endpoint and secret come from |
| `HealthCheckPath` | `/api/health` | 200 only when the API can reach the database |
| `CertificateArn` | *(empty)* | ACM certificate for HTTPS; HTTP then redirects to HTTPS |

**First admin account.** With `SeedDemoUsers=false`, open a shell on an instance with Session
Manager and run:

```bash
sudo runuser -u foodfast -- bash -c 'cd /opt/cs-testapp/current/application/backend && set -a && source /etc/foodfast/api.env && .venv/bin/python -m app.cli create-user admin <username> <email> "<Full Name>"'
```

**SES sandbox.** New SES accounts can only send to verified addresses. Verify the test
recipients too, or request production access in the SES console.

### Troubleshooting an instance

Open a shell with Session Manager. The `ShellAccess` output of the ALB stack lists the
instances.

| What | Where |
| --- | --- |
| Deploy log | `/var/log/cfn-init-cmd.log` |
| API log | `journalctl -u foodfast-api` |
| nginx | `/var/log/nginx/` |
| API health | `curl localhost:8000/api/health` |
| Photo-resize log | CloudWatch log group `/aws/lambda/cs-testapp-photo-resize` |

## Notes and limitations

- **Geocoding is simulated.** Coordinates are derived from a hash of the address, within about
  15 km of the warehouse. Routes are therefore realistic in shape but not real. Swap in a
  geocoder in `backend/app/services/geocode.py`.
- **Payment is mocked.** No card details are collected.
- **Rate limits** (sign-in, sign-up, tracking) are counted in memory per API process. With
  several instances the real limit is higher than configured.
- **Map tiles** come from OpenStreetMap. Their tile policy is for light use; use a commercial
  tile provider for production.
- **Product images** are generated placeholders unless a product has an `imageUrl`.
