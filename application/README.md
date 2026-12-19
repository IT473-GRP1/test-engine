# Food Fast - E-commerce Proof of Concept

A proof-of-concept web store for a food distributor, **Food Fast**.

| Layer | Status | Tech |
| --- | --- | --- |
| Web front end | **Built** | React 19, Vite 8, React Router 7, Leaflet (JavaScript / HTML / CSS) |
| Backend API | Not built yet (contract documented) | Python 3.12, FastAPI |
| Database | Not ready yet | PostgreSQL on AWS RDS |
| Hosting | EC2, native install | Amazon Linux 2023, nginx, systemd |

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

```
.
├── frontend/            React + Vite app
│   ├── src/api/         mockApi.js, realApi.js, catalog data, switch (index.js)
│   ├── src/pages/       storefront, driver, and dispatch pages
│   ├── src/components/  layout, product card, map, route guard, polling hook
│   └── src/context/     cart and auth state
├── appspec.yml          AWS CodeDeploy application spec (lifecycle hooks)
├── deploy/
│   ├── codedeploy/      hook scripts: before_install, after_install, application_start, validate_service
│   ├── certs/           foodfast.crt + foodfast.key (committed, long-lived self-signed cert)
│   ├── nginx/           foodfast.conf (HTTPS, static files, /api proxy)
│   ├── systemd/         foodfast-api.service (for the future FastAPI backend)
│   └── scripts/         generate-self-signed-cert.sh, install-codedeploy-agent.sh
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

> **Production builds:** the build runs on the server during deployment. Until the backend is live,
> it uses the default (mock mode) to demo the PoC. To switch to the real API, create
> `/etc/foodfast/frontend.env` on the server containing `VITE_USE_MOCK_API=false` and redeploy.

## Deploying to EC2 with AWS CodeDeploy (GitHub source)

The instance is provisioned elsewhere (Amazon Linux 2023). CodeDeploy pulls this repository from
GitHub, unpacks it on the instance, and runs the hooks listed in [`appspec.yml`](appspec.yml):

| Hook | What it does |
| --- | --- |
| `BeforeInstall` | Installs nginx, rsync, and Node.js (official nodejs.org binary, pinned major in `deploy/codedeploy/common.sh`, SHA-256 verified) |
| *(file copy)* | CodeDeploy places the repo in `/opt/foodfast/release` |
| `AfterInstall` | Runs `npm ci && npm run build`, publishes `dist/` to `/var/www/foodfast`, installs the TLS cert and nginx config, runs `nginx -t` |
| `ApplicationStart` | Starts or reloads nginx |
| `ValidateService` | Checks `https://localhost/` and `/driver` return 200 and HTTP redirects to HTTPS. A failure fails the deployment |

CodeDeploy does **not** run a build step, which is why the React app is built on the instance.
Because the build runs there, the instance needs outbound internet access to `registry.npmjs.org`
and `nodejs.org`.

### One-time AWS setup

1. **Instance prerequisites.** Attach an IAM instance profile that lets the agent work with
   CodeDeploy (managed policy `AmazonEC2RoleforAWSCodeDeploy`), tag the instance (for example
   `App=foodfast`), and install the agent:
   `sudo ./deploy/scripts/install-codedeploy-agent.sh <region>` (this can go in EC2 user data in
   your provisioning project).
2. **Security group.** Open ports **80 and 443**.
3. **CodeDeploy application.** Create an application with the **EC2/On-premises** compute platform.
4. **Deployment group.** Target the instance by tag, attach a CodeDeploy service role
   (`AWSCodeDeployRole`), and enable **automatic rollback on deployment failure**.
5. **GitHub connection.** Authorize AWS CodeDeploy to access your GitHub account/organization and
   repository when creating a deployment.
6. **Deploy.** Create a deployment from the console or CLI, choosing the GitHub repository and a
   commit ID. For example:

   ```bash
   aws deploy create-deployment \
     --application-name foodfast \
     --deployment-group-name foodfast-prod \
     --github-location repository=<org>/<repo>,commitId=<sha>
   ```

CodeDeploy does not start deployments from GitHub pushes by itself. To deploy on every push,
trigger the `create-deployment` call from a GitHub Actions workflow (or use CodePipeline with a
GitHub source).

Then browse to `https://<ec2-host>/`. The browser will warn about the self-signed certificate
unless you trust it (see below).

### The committed self-signed certificate

The TLS certificate and private key live in [`deploy/certs/`](deploy/certs) and are installed by the
`AfterInstall` hook, so **every server presents the same certificate** as you scale out. It is valid
for 10 years (until Dec 2036).

- **Current SANs:** `foodfast.local`, `*.foodfast.local`, `localhost`, `127.0.0.1`. Browsers and
  clients only accept the certificate for names or IPs in its SAN list. If you will reach the site by
  a different hostname or IP (for example an EC2 DNS name or a load balancer name), regenerate it
  **before you commit and deploy for real**:

  ```bash
  ./deploy/scripts/generate-self-signed-cert.sh --force shop.example.internal 10.0.1.25
  ```

  The script refuses to overwrite an existing certificate without `--force`, because replacing it
  changes the certificate on every server and invalidates anything that trusted the old one.
- **Distributing trust:** give `deploy/certs/foodfast.crt` (the public part) to any client or server
  that should trust it, for example by adding it to the system trust store
  (`/etc/pki/ca-trust/source/anchors/` then `update-ca-trust`).
- **Security warning:** the private key (`foodfast.key`) is committed to the repository, so anyone
  with read access to the repo can impersonate the site. That is acceptable for a throwaway PoC with
  a private repo, but **do not reuse this key or certificate for anything real**. Keep the repo
  private, and move to AWS Certificate Manager (with a load balancer), Secrets Manager, or an issued
  certificate before handling real customer data.

### HTTPS with a real certificate (later)

Self-signed certificates are only for the PoC. Public CAs (including Let's Encrypt) will not issue
certificates for a bare IP or `ec2-*.amazonaws.com` name, so you need a domain. When you have one:

1. Point a DNS record at the instance.
2. Set `server_name your-domain.com;` in `deploy/nginx/foodfast.conf`.
3. Install certbot and run `sudo certbot --nginx -d your-domain.com`, or update the
   `ssl_certificate` and `ssl_certificate_key` paths to the issued certificate.

## Backend (future)

The backend is not part of this phase. Its contract is in [`docs/api-contract.md`](docs/api-contract.md).
Hosting expectations are already set up:

- nginx proxies `https://<host>/api/*` to `http://127.0.0.1:8000/api/*`
- `deploy/systemd/foodfast-api.service` runs `uvicorn app.main:app` from
  `/opt/foodfast/backend`, reading config (RDS `DATABASE_URL`, JWT secret) from
  `/etc/foodfast/api.env`

Amazon Linux 2023 ships Python 3.9 by default, so install 3.12 for the backend:

```bash
sudo dnf install -y python3.12 python3.12-pip
python3.12 -m venv /opt/foodfast/backend/.venv
```

To switch the front end over: build with `VITE_USE_MOCK_API=false`, deploy, and the UI will call
the real API with no code changes.

## Notes and limitations

- Mock data lives in the browser's `localStorage` (per browser, not shared between users).
- The route map loads OpenStreetMap tiles from the internet. The server and browsers need outbound
  access to `tile.openstreetmap.org`. OSM's tile policy is for light use, so use a tile provider for production.
- Product images are generated SVG placeholders, so replace them with real photos later.
- Auth in mock mode is for demonstration only. The real backend must hash passwords and issue JWTs.
