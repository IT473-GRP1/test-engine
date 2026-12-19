# Food Fast API

Reference for the FastAPI backend in `application/backend`. The React app calls it through
`frontend/src/lib/api.js`. Interactive docs (OpenAPI) are at `/api/docs` on any running server.

## Conventions

- **Base path:** every route is under `/api`. nginx (and the Vite dev server) forward `/api/*`
  unchanged to `127.0.0.1:8000`.
- **JSON in camelCase.** Request bodies reject unknown fields, and leading or trailing spaces
  are trimmed from text.
- **Money** is returned as a number with 2 decimals (`28.5` means $28.50). Prices, totals,
  stock and discounts are always worked out on the server, never taken from the client.
- **Dates:** `deliveryDate` is `YYYY-MM-DD`. A delivery window is given by its start hour,
  `"HH:00"`. Timestamps are ISO 8601 in UTC.
- **Auth:** `Authorization: Bearer <token>`. Tokens last 120 minutes. Changing a password or
  deactivating an account signs out every existing token for that user.
- **Ids:** every database primary key is an auto-incrementing integer. Orders also have an
  order number, `FF-00001`, made from the id.

### Errors

Every error has a `detail` message that can be shown to the user as-is:

```json
{ "detail": "Large Shrimp 21/25 is out of stock." }
```

Validation errors (422) also list each failing field, using the camelCase path:

```json
{
  "detail": "ZIP code has an invalid format",
  "errors": [{ "field": "address.zip", "message": "has an invalid format" }]
}
```

| Status | Meaning |
| --- | --- |
| 400 | Request is well formed but not allowed, e.g. an expired discount code or a closed delivery window |
| 401 | Not signed in, or the token expired or was revoked |
| 403 | Signed in, but the role isn't allowed to do this |
| 404 | Not found, or not yours |
| 409 | Conflicts with the current state: out of stock, cart already ordered, wrong order status |
| 413 | Photo too large |
| 422 | A field failed validation |
| 429 | Too many attempts; wait and retry |
| 503 | A dependency (photo processing) is unavailable |

## Roles

| Role | How they get an account | Can |
| --- | --- | --- |
| guest | none | Browse, use a cart, check out, track an order with order number + email |
| `customer` | Signs up | Everything a guest can, plus a profile, saved address, order history, reorder and cancel |
| `driver` | Created by a dispatcher or admin | See their tickets, move deliveries forward, mark not delivered, upload proof photos |
| `dispatcher` | Created by an admin | Day board, routes, assign, reschedule, cancel, manage drivers |
| `admin` | Created by an admin, or with `app.cli create-user` | Everything a dispatcher can, plus staff accounts, products and inventory, and discount codes |

Staff accounts sign in with a username; customers sign in with their email address.

## Business rules

**Invoice.** The discount comes off the subtotal first. Tax is 7% of the discounted amount.
The $14.99 delivery fee is added last and is not taxed or discounted.

```text
taxable = subtotal − discount
tax     = round(taxable × 0.07, 2)        (half up)
total   = taxable + tax + 14.99
```

Example: $99.00 of goods with `WELCOME10` (10%) gives a discount of $9.90 and tax of $6.24, so
the total is $110.33.

**Discount codes** are either percent-off (at most 100) or a fixed amount (never more than the
subtotal). A code can have a start date, an expiry, a minimum subtotal and a usage limit. Codes
are not case-sensitive. Cancelling an order gives its use back.

**Delivery windows.** Deliveries are booked in one-hour windows, Monday to Saturday,
9:00 AM to 7:00 PM in `America/New_York` (the last window starts at 6 PM). A window must start at
least 2 hours from now, and no more than 14 days ahead.

**Inventory.** Placing an order locks the product rows, checks stock and takes the items out of
stock in one transaction, so two shoppers can't buy the last unit. Out-of-stock and hidden
products can't be added to carts or ordered. Every stock change is recorded with a reason.

**Carts and duplicate orders.** Carts are stored in DynamoDB and expire 7 days after their last
change. A cart becomes at most one order: `orders.cart_id` is unique, and the cart is marked as
ordered with a conditional write. Submitting the same cart again returns 409.

**Routing.** New orders are assigned to an active driver straight away. The order goes to the
driver whose stops for that day are closest, provided that driver still has room. Each driver's
stops are ordered by delivery window, then nearest-neighbour with 2-opt improvement within each
window. **Re-optimize** regroups all of a day's not-yet-picked-up stops into geographic clusters
of similar size, one per driver. Orders already picked up stay with their driver. Coordinates
are currently generated from the address (fake geocoding); a real geocoder can replace
`app/services/geocode.py`.

### Order statuses

```text
Pending → Assigned → Picked Up → Out for Delivery → Delivered
                         └──────────┴──→ Not Delivered → (rescheduled) → Pending
Pending / Assigned / Not Delivered → Cancelled
```

Customers see `Pending` as `Received`. Drivers move their own orders forward one step at a time.
Dispatchers can set any of those forward steps.

## Public

| Method and path | Notes |
| --- | --- |
| `GET /api/health` | `{"ok": true}` when the API can reach the database. Used by the load balancer. |
| `GET /api/config` | `taxRate`, `deliveryFee`, `timezone`, `maxLineQuantity`, `maxPhotoBytes`, `notDeliveredReasons` (`[{value, label}]`) |
| `GET /api/products?category=&q=` | Active products. Each has `inStock` and `available` (units in stock). |
| `GET /api/products/{id}` | One active product |
| `GET /api/delivery-windows` | Bookable days and windows (below) |

```json
// GET /api/products (one item)
{ "id": 12, "name": "Large Shrimp 21/25", "category": "Seafood", "description": "...",
  "unit": "5 lb bag", "price": 74.0, "emoji": "🦐", "image": null,
  "inStock": false, "available": 0 }

// GET /api/delivery-windows (one day)
{ "date": "2026-12-21", "label": "Mon Dec 21",
  "windows": [{ "start": "09:00", "end": "10:00", "label": "9:00 AM - 10:00 AM" }] }
```

## Sign up and sign in

| Method and path | Body | Returns |
| --- | --- | --- |
| `POST /api/auth/signup` | `fullName`, `email`, `phone`, `password` | 201 `{token, user}`, a customer |
| `POST /api/auth/login` | `username` (staff username or customer email), `password` | `{token, user}` |
| `GET /api/auth/me` | | Current user with saved `address` |

`user` is `{id, username, name, email, phone, role, isActive}`. Passwords are 8 to 128
characters with at least one letter and one number. Phone numbers must be 10-digit US numbers
and are returned as `404-555-0100`. Sign-in is limited to 10 attempts a minute and sign-up to 20
an hour, per IP address.

## Customer account (role `customer`)

| Method and path | Body | Notes |
| --- | --- | --- |
| `GET /api/account` | | Profile and saved address |
| `PATCH /api/account` | any of `fullName`, `email`, `phone`, `address` | `address: null` removes the saved address |
| `POST /api/account/password` | `currentPassword`, `newPassword` | Returns a new `{token}`; other sessions are signed out |
| `DELETE /api/account` | `password` | Deactivates the account; orders are kept |
| `GET /api/account/orders` | | Newest first: `orderNumber`, `createdAt`, `status`, `total`, `itemCount`, `delivery`, `canCancel` |
| `GET /api/account/orders/{n}` | | Full order: `lines`, `invoice`, `address`, `notes`, `notDelivered`, `photos`, `driverName` |
| `POST /api/account/orders/{n}/reorder` | | 201 `{cart, skipped}`: a new cart with the order's items, limited to what is in stock now |
| `POST /api/account/orders/{n}/cancel` | `reason` (optional) | Only while `Pending` or `Assigned`. Items go back into stock. |

`address` is `{street, unit, city, state, zip}`. `state` is a two-letter code and `zip` is
`30303` or `30303-1234`.

## Carts and checkout (guests and customers)

A cart is identified by `cartId` (a UUID). Anyone holding a guest cart's id can use it. When a
signed-in customer uses a guest cart, the cart becomes theirs; after that, only they can open it.

| Method and path | Body | Returns |
| --- | --- | --- |
| `POST /api/carts` | | 201 cart |
| `GET /api/carts/{cartId}` | | cart |
| `POST /api/carts/{cartId}/items` | `productId`, `quantity` (1-99, default 1) | cart. Adds to the quantity already there. |
| `PUT /api/carts/{cartId}/items/{productId}` | `quantity` (0-99) | cart. Sets the quantity; 0 removes the item. |
| `DELETE /api/carts/{cartId}/items/{productId}` | | cart |
| `DELETE /api/carts/{cartId}/items` | | cart, emptied |
| `POST /api/checkout/quote` | `cartId`, `discountCode` (optional) | invoice preview; 400 if the code can't be used |

Adding an out-of-stock item, or more than is in stock, returns 409. Each cart line includes
`available` and a `problem` message if the product went out of stock after it was added. A cart
with a problem has `canCheckout: false`.

```json
// cart
{ "cartId": "cd6460a5-...", "status": "open", "orderNumber": null, "itemCount": 2, "subtotal": 33.5,
  "canCheckout": true,
  "lines": [{ "productId": 3, "name": "Baby Spinach", "unit": "4 lb tub", "price": 16.75, "quantity": 2,
              "lineTotal": 33.5, "available": 30, "problem": null, "category": "Produce", "emoji": "🥬", "image": null }] }

// invoice
{ "subtotal": 99.0, "discountCode": "WELCOME10", "discountAmount": 9.9, "taxableAmount": 89.1,
  "taxRate": 0.07, "taxAmount": 6.24, "deliveryFee": 14.99, "total": 110.33 }
```

### `POST /api/orders`: place an order

Guests and customers only; staff get 403.

```json
{
  "cartId": "cd6460a5-c1cc-40e2-974b-8e3ac9101ad1",
  "customer": { "name": "Pat Guest", "email": "pat@example.com", "phone": "404-555-0199" },
  "address": { "street": "250 Peachtree St NW", "unit": "Suite 400", "city": "Atlanta", "state": "GA", "zip": "30303" },
  "notes": "Loading dock on Baker St",
  "deliveryDate": "2026-12-21",
  "windowStart": "11:00",
  "discountCode": "WELCOME10"
}
```

Returns 201:

```json
{ "orderNumber": "FF-00001", "status": "Assigned", "total": 110.33, "email": "pat@example.com",
  "invoice": { "...": "as above" },
  "delivery": { "date": "2026-12-21", "windowStart": "11:00", "windowEnd": "12:00", "label": "11:00 AM - 12:00 PM" } }
```

Failures: 409 if the cart was already ordered or an item is short; 400 for a bad window or code.
A confirmation email is queued in the same transaction and sent by the email worker, through
Amazon SES in AWS or written to the log locally. Failed sends retry after 1, 2, 4 and 8 minutes.

### `GET /api/orders/track?order_number=FF-00001&email=pat@example.com`

Public. Both values must match; otherwise the response is the same 404 either way, so it can't be
used to find order numbers. Limited to 20 lookups a minute per IP. Returns `orderNumber`,
`status` (with `Pending` shown as `Received`), `createdAt`, `address`, `lines`, `invoice`,
`delivery`, `driverName` (first name, while active), `stopsAhead`, `notDelivered`,
`deliveredAt` and `photoUrl`.

## Drivers (role `driver`)

| Method and path | Body | Notes |
| --- | --- | --- |
| `GET /api/driver/tickets?day=YYYY-MM-DD` | | Defaults to today. Returns `{date, warehouse, summary: {stops, distanceKm}, tickets}`. Active stops come first in route order, then not delivered, then delivered. |
| `PATCH /api/orders/{n}/status` | `status` | The next step only: Assigned → Picked Up → Out for Delivery → Delivered |
| `POST /api/orders/{n}/not-delivered` | `reason`, `note` | Only from Picked Up or Out for Delivery. `note` is required when `reason` is `other`. The customer gets an email. |
| `POST /api/orders/{n}/photos` | multipart field `photo` | Proof of delivery once Out for Delivery or Delivered. JPEG, PNG or WebP, 10 MB max. Returns 201 `{id, status, uploadedAt, url}`. |
| `GET /api/orders/{n}/photos` | | Photos for the order |

Drivers can only act on orders assigned to them (403 otherwise). Not-delivered reasons:
`customer_unavailable`, `business_closed`, `address_not_found`, `access_issue`, `refused`,
`damaged`, `out_of_time`, `other`.

A ticket is `{orderNumber, createdAt, status, routePosition, customer: {name, email, phone},
address, notes, lat, lng, lines, total, delivery, notDelivered, photos}`.

**Photos in AWS.** The API stores the original under `tmp/proof-photos/<order>/<id>.<ext>` in
the Delivery bucket. It then invokes the photo-resize Lambda function asynchronously, which
writes `proof-photos/<order>/<id>.jpg`: the photo turned upright, no more than 1280 px on its
longest side, with EXIF and GPS data removed. Until that file exists the photo's `status` is
`processing` and `url` is null. After that, `url` is a presigned link that is valid for 5
minutes. A photo that isn't processed within 15 minutes is marked `failed`. Locally, with no
bucket configured, photos are saved under `PHOTO_LOCAL_DIR` and returned as data URLs.

## Dispatch (roles `dispatcher` and `admin`)

| Method and path | Body | Notes |
| --- | --- | --- |
| `GET /api/dispatch/board?day=` | | `{date, warehouse, counts, drivers, orders}`. `counts` is per status; each driver has `activeStops`, `delivered` and `route: {stops, distanceKm}`. |
| `POST /api/dispatch/reoptimize?day=` | | Rebalances the day's not-yet-picked-up stops |
| `GET /api/dispatch/orders/{n}` | | Order with `invoice` and `history` (`[{at, from, to, by, note}]`) |
| `POST /api/dispatch/orders/{n}/assign` | `driverId` (or `null` to unassign) | Pending or Assigned orders only |
| `POST /api/dispatch/orders/{n}/reschedule` | `deliveryDate`, `windowStart` | Pending, Assigned or Not Delivered. Clears the not-delivered reason and assigns the order again. |
| `POST /api/dispatch/orders/{n}/cancel` | `reason` | Pending, Assigned or Not Delivered. Items go back into stock. |
| `PATCH /api/orders/{n}/status` | `status` | Dispatchers may set any forward step |
| `GET /api/dispatch/drivers` | | All drivers |
| `POST /api/dispatch/drivers` | `username`, `email`, `fullName`, `phone`, `password` | 201 driver |
| `PATCH /api/dispatch/drivers/{id}` | any of `fullName`, `email`, `phone`, `isActive`, `password` | Deactivating a driver hands their Pending and Assigned stops to other drivers. It's refused while they have orders picked up. |

## Admin (role `admin`)

| Method and path | Body | Notes |
| --- | --- | --- |
| `GET /api/admin/users?role=&q=` | | Up to 500 users |
| `POST /api/admin/users` | `role` (`driver`, `dispatcher` or `admin`), `username`, `email`, `fullName`, `phone`, `password` | 201 |
| `PATCH /api/admin/users/{id}` | any of `fullName`, `email`, `phone`, `isActive`, `password` | Admins can't deactivate themselves |
| `GET /api/admin/products` | | All products, including hidden ones, with `stockQuantity`, `isActive` and `updatedAt` |
| `POST /api/admin/products` | `name`, `category`, `description`, `unit`, `price`, `emoji`, `imageUrl`, `stockQuantity`, `isActive` | 201. Names must be unique (ignoring case). |
| `PATCH /api/admin/products/{id}` | any of the above except `stockQuantity` | |
| `POST /api/admin/products/{id}/stock` | `delta` (non-zero integer), `reason` | Adds or removes stock. Stock can't go below 0. |
| `GET /api/admin/products/{id}/adjustments` | | Last 200 stock changes |
| `GET /api/admin/discount-codes` | | |
| `POST /api/admin/discount-codes` | `code`, `description`, `kind` (`percent` or `amount`), `value`, `minSubtotal`, `startsAt`, `expiresAt`, `maxUses`, `isActive` | 201. Codes are 3-32 letters, numbers or hyphens, and are stored in upper case. |
| `PATCH /api/admin/discount-codes/{id}` | any field except `code` | |

## Data stores

| Store | Holds |
| --- | --- |
| PostgreSQL (RDS, `CS-TestApp-DB-Stack`) | `users`, `products`, `inventory_adjustments`, `discount_codes`, `orders`, `order_lines`, `order_events`, `delivery_photos`, `email_outbox`. The schema is managed by Alembic (`backend/migrations`). |
| DynamoDB (`CS-TestApp-DynamoDB-Stack`) | Carts. Key `cartID` + `itemID`: one `META` item (status, owner, order number, expiry) plus one `P#<productId>` item per line. `expiresAt` is the TTL attribute. |
| S3 Delivery bucket (`CS-TestApp-S3-Stack`) | Proof-of-delivery photos |
| Secrets Manager | The RDS master password (rotated by RDS) and the token signing key |
