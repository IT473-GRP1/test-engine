# Food Fast - E-commerce Proof of Concept

A proof-of-concept web store for a food distributor, **Food Fast**.

| Layer | Status | Tech |
| --- | --- | --- |
| Web front end | **Built** | React 19, Vite 8, React Router 7, Leaflet (JavaScript / HTML / CSS) |
| Backend API | Not built yet (contract documented) | Python 3.12, FastAPI |
| Database | Provisioned, not connected yet | PostgreSQL 18 on AWS RDS |
| Hosting | EC2 Auto Scaling behind an ALB (CloudFormation) | Amazon Linux 2023, nginx, systemd |

The front end runs today against an **in-browser mock API**, so the whole experience can be
demoed without a backend. When the FastAPI service exists, flip one environment variable.

## What's in the front end

**Customer storefront**
- Catalog of 20 placeholder items with generated images and visible prices, category filters, and search
- Cart (persisted in the browser) and **guest checkout** (name, email, phone, address, notes)
- Mocked payment (nothing is charged)
- Order confirmation with an order number, and an order tracking page (order number + email)

**Drivers and dispatch**
- Driver login (`/driver/login`) and a delivery ticket page (`/driver`) with stops in route order,
  customer contact info, items, notes, a map, and one-tap status updates
  (Assigned → Picked Up → Out for Delivery → Delivered)
- Dispatch dashboard (`/dispatch`): status counts, per-driver load, live route map, all-orders table,
  and a **Re-optimize routes** button. It polls every 5 seconds.
- Order assignment and routing are a **backend responsibility**. The mock implements simple
  load-balancing plus nearest-neighbor routing so the UI is realistic.

### Demo accounts (mock mode)

Password for all accounts is `password123`.

| Username | Role |
| --- | --- |
| `driver1`, `driver2`, `driver3` | Delivery driver |
| `dispatcher` | Dispatch dashboard |

Tip: place a guest order, then log in as `dispatcher` in another tab to watch it get assigned.
"Reset demo data" at the bottom of the dispatch page restores the seed data.

## Repository layout

This folder lives at `application/` in the test-engine repo. The AWS infrastructure is in
`../cloudformation/`.

```
application/
├── frontend/            React + Vite app
│   ├── src/api/         mockApi.js, realApi.js, catalog data, switch (index.js)
│   ├── src/pages/       storefront, driver, and dispatch pages
│   ├── src/components/  layout, product card, map, route guard, polling hook
│   └── src/context/     cart and auth state
├── deploy/
│   └── systemd/         foodfast-api.service (for the future FastAPI backend)
└── docs/api-contract.md Endpoints the FastAPI backend must implement
```

## Local development

Requirements: **Node.js LTS** (22.12+ works; `.nvmrc` tracks the latest LTS) and npm.

```bash
cd frontend
nvm use            # optional, picks up the latest LTS
npm install
npm run dev        # http://localhost:5173
```

Other commands: `npm run build` (outputs `frontend/dist/`) and `npm run preview`.

### Mock API vs. real backend

Configured with environment variables (see `frontend/.env.example`):

| Variable | Default | Meaning |
| --- | --- | --- |
| `VITE_USE_MOCK_API` | `true` | `false` makes the app call the FastAPI backend |
| `VITE_API_BASE_URL` | `/api` | Base path for the real API |

`npm run dev` proxies `/api` to `http://localhost:8000`, so a local FastAPI server works with
`VITE_USE_MOCK_API=false npm run dev`. These variables are read **at build time**.

> **Production builds:** the build runs on each server during deployment. It uses mock mode
> until the backend is live. To switch to the real API, set the `UseMockApi` parameter of the
> ALB stack to `false` (see below).

## Deploying to AWS

Everything is provisioned by the CloudFormation templates in `../cloudformation/` (us-east-2).
Deploy the stacks in this order:

| Stack | Template | What it creates |
| --- | --- | --- |
| `CS-TestApp-VPC-Stack` | `cs-testapp-vpc.yaml` | VPC, public and private subnets, security groups, RDS subnet group |
| `CS-TestApp-S3-Stack` | `cs-testapp-s3.yaml` | Delivery and Orders buckets |
| `CS-TestApp-DynamoDB-Stack` | `cs-testapp-dynamodb.yaml` | Cart table |
| `CS-TestApp-DB-Stack` | `cs-testapp-db.yaml` | PostgreSQL on RDS (not used by the app yet) |
| `CS-TestApp-ALB-Stack` | `cs-testapp-alb.yaml` | Load balancer, Auto Scaling Group, and the app servers |

### How a deployment works

CodePipeline takes the repository from GitHub and updates `CS-TestApp-ALB-Stack`, passing the
source zip's location as the `ArtifactBucket` and `ArtifactKey` parameters. That changes the
launch template, so the Auto Scaling Group replaces instances one at a time. Each new instance:

1. Installs Node.js (dnf package), nginx, and rsync, and starts nginx.
2. Downloads the source zip from the pipeline's S3 bucket.
3. Runs `npm ci && npm run build` in `application/frontend`.
4. Copies `dist/` to `/var/www/foodfast` and reloads nginx.
5. Signals CloudFormation. If any step fails, the rolling update stops and rolls back.

nginx listens on port 3000 (`AppPort`) for load balancer traffic. It serves the React build,
falls back to `index.html` so client-side routes like `/cart` work on refresh, and sends
`/api/` to `127.0.0.1:8000`. Its configuration is written by the ALB template, not stored here.
The load balancer health check requests `/`.

Instances are in public subnets with a public IP for outbound access (npm, the pipeline bucket,
CloudFormation). Inbound traffic is allowed from the load balancer only.

### ALB stack parameters that affect the app

| Parameter | Default | Meaning |
| --- | --- | --- |
| `AppSubdir` | `application/frontend` | Folder in the repo that holds the front end's `package.json` |
| `UseMockApi` | `true` | `false` builds the front end against the real API at `/api` |
| `NodeMajorVersion` | `22` | Node.js major version installed with dnf (`22` or `24`) |
| `CertificateArn` | *(empty)* | ACM certificate for HTTPS on the load balancer |
| `AppPort` | `3000` | Port nginx listens on. Must match `AppPort` in the VPC stack |

Browse to the `AppURL` output of the ALB stack.

### HTTPS

The load balancer handles HTTPS, so the servers only speak plain HTTP. Without a certificate the
site is served over HTTP. To turn on HTTPS you need a domain: request a certificate for it in
AWS Certificate Manager (us-east-2), point the domain at the load balancer, and set
`CertificateArn`. The load balancer then listens on 443 and redirects HTTP to HTTPS.

### Troubleshooting an instance

Open a shell with Session Manager (EC2 console > Connect > Session Manager, or the command in
the stack's `ShellAccess` output). The deploy log is in `/var/log/cfn-init-cmd.log` and
`/var/log/cfn-init.log`. nginx logs are in `/var/log/nginx/`.

## Backend (future)

The backend is not part of this phase. Its contract is in [`docs/api-contract.md`](docs/api-contract.md).
Already in place:

- nginx sends `/api/*` to `http://127.0.0.1:8000/api/*` (until the backend runs, those requests
  return 502)
- `deploy/systemd/foodfast-api.service` runs `uvicorn app.main:app` from
  `/opt/foodfast/backend`, reading config (RDS `DATABASE_URL`, JWT secret) from
  `/etc/foodfast/api.env`
- The RDS database, and security groups that let the app servers reach it on port 5432

Still to add to the ALB template when the backend is built:

- Install Python 3.12 (Amazon Linux 2023 ships 3.9), create the virtualenv, and install the
  backend's dependencies:

  ```bash
  sudo dnf install -y python3.12 python3.12-pip
  python3.12 -m venv /opt/foodfast/backend/.venv
  ```

- Import the DB stack's endpoint and secret ARN, allow the instance role
  `secretsmanager:GetSecretValue` on that secret, and write `/etc/foodfast/api.env`
- Install and start `foodfast-api.service`

Then set `UseMockApi` to `false` and the UI will call the real API with no code changes.

## Notes and limitations

- Mock data lives in the browser's `localStorage` (per browser, not shared between users).
- The route map loads OpenStreetMap tiles from the internet. The server and browsers need outbound
  access to `tile.openstreetmap.org`. OSM's tile policy is for light use, so use a tile provider for production.
- Product images are generated SVG placeholders, so replace them with real photos later.
- Auth in mock mode is for demonstration only. The real backend must hash passwords and issue JWTs.
