# Food Fast API Contract (FastAPI backend)

This is the contract the React front end expects. The in-browser mock
(`frontend/src/api/mockApi.js`) implements the same behavior, and the real client
(`frontend/src/api/realApi.js`) calls these endpoints. When the backend is ready, set
`VITE_USE_MOCK_API=false` and the UI needs no other changes.

- Base path: `/api` (nginx proxies `/api/` to `127.0.0.1:8000`; **nginx forwards the full
  path, so FastAPI should mount its routes under the `/api` prefix**, e.g.
  `FastAPI(root_path="")` with `APIRouter(prefix="/api")`).
- Format: JSON, `camelCase` field names (use Pydantic `alias_generator=to_camel`).
- Auth: `Authorization: Bearer <JWT>` for driver and dispatcher endpoints.
- Errors: non-2xx responses return `{ "detail": "Human readable message" }`.
  The UI shows `detail` directly to the user.

## Order statuses

`Pending` → `Assigned` → `Picked Up` → `Out for Delivery` → `Delivered`

- `Pending`: just placed, not yet assigned by the routing engine. The customer-facing
  tracking endpoint reports this as `Received`.
- The backend moves `Pending` → `Assigned` automatically after auto-assignment.
- Drivers advance one step at a time with `PATCH /orders/{orderNumber}/status`.

## Public endpoints

### `GET /api/products`

Returns the catalog (20 items in the PoC).

```json
[
  {
    "id": 1,
    "name": "Roma Tomatoes",
    "category": "Produce",
    "description": "Firm, vine-ripened Roma tomatoes...",
    "unit": "25 lb case",
    "price": 28.5,
    "image": "https://.../roma-tomatoes.png"
  }
]
```

> The PoC front end currently generates placeholder SVG images locally and categories from
> `catalogData.js`. If the backend serves products, return an `image` URL (or data URI) and
> the UI will use it as-is.

### `POST /api/orders` (guest checkout, no auth)

Request:

```json
{
  "customer": { "name": "Jane Chef", "email": "jane@example.com", "phone": "404-555-0100" },
  "address": "123 Main St, Atlanta, GA 30303",
  "notes": "Rear loading dock",
  "items": [ { "productId": 1, "quantity": 2 }, { "productId": 20, "quantity": 1 } ]
}
```

Response `201`:

```json
{ "orderNumber": "FF-01006", "total": 98.0, "status": "Pending" }
```

Backend responsibilities: validate items and prices server-side (never trust client prices),
geocode the address, auto-assign a driver, and compute route order.

### `GET /api/orders/track?order_number=FF-01006&email=jane@example.com`

Both parameters must match. Return `404` with a generic message when they do not.

```json
{
  "orderNumber": "FF-01006",
  "status": "Assigned",
  "createdAt": "2026-12-08T15:04:05Z",
  "total": 98.0,
  "address": "123 Main St, Atlanta, GA 30303",
  "lines": [
    { "productId": 1, "name": "Roma Tomatoes", "unit": "25 lb case", "price": 28.5, "quantity": 2 }
  ],
  "driverName": "Marcus",
  "stopsAhead": 1
}
```

`driverName` (first name only) and `stopsAhead` may be `null` before assignment or after delivery.

## Auth

### `POST /api/auth/login`

```json
// request
{ "username": "driver1", "password": "password123" }
// response 200
{ "token": "<jwt>", "user": { "id": "d1", "username": "driver1", "name": "Marcus Johnson", "role": "driver" } }
```

`role` is `"driver"` or `"dispatcher"`. Return `401` for bad credentials.
Hash passwords (e.g. argon2/bcrypt) and use short-lived JWTs.

## Driver endpoints (role: `driver`)

### `GET /api/driver/tickets`

Returns the signed-in driver's tickets, with active stops sorted by `routePosition` and
delivered ones last.

```json
{
  "warehouse": { "name": "Food Fast Distribution Center", "lat": 33.749, "lng": -84.388 },
  "summary": { "stops": 2, "distanceKm": 18.4 },
  "tickets": [
    {
      "orderNumber": "FF-01000",
      "createdAt": "2026-12-08T14:40:00Z",
      "status": "Picked Up",
      "routePosition": 1,
      "customer": { "name": "Peachtree Bistro", "email": "...", "phone": "404-555-0111" },
      "address": "1180 Peachtree St NE, Atlanta, GA",
      "notes": "Use the rear loading dock.",
      "lat": 33.7866,
      "lng": -84.3831,
      "lines": [ { "productId": 1, "name": "Roma Tomatoes", "unit": "25 lb case", "price": 28.5, "quantity": 2 } ],
      "total": 190.5
    }
  ]
}
```

### `PATCH /api/orders/{orderNumber}/status`

Roles: `driver` (own orders only) or `dispatcher`.

```json
// request
{ "status": "Out for Delivery" }
// response 200: the updated ticket (same shape as a ticket above)
```

`403` if a driver updates an order that is not theirs; `400` for an invalid status.

## Dispatch endpoints (role: `dispatcher`)

### `GET /api/dispatch/board`

```json
{
  "warehouse": { "name": "...", "lat": 33.749, "lng": -84.388 },
  "counts": { "Pending": 0, "Assigned": 3, "Picked Up": 1, "Out for Delivery": 0, "Delivered": 1 },
  "drivers": [
    { "id": "d1", "name": "Marcus Johnson", "activeStops": 2, "delivered": 1,
      "route": { "stops": 2, "distanceKm": 18.4 } }
  ],
  "orders": [
    {
      "orderNumber": "FF-01000", "createdAt": "...", "status": "Picked Up",
      "customer": { "name": "...", "email": "...", "phone": "..." },
      "address": "...", "lat": 33.78, "lng": -84.38,
      "total": 190.5, "driverId": "d1", "driverName": "Marcus Johnson", "routePosition": 1
    }
  ]
}
```

The dashboard polls this endpoint every 5 seconds.

### `POST /api/dispatch/reoptimize`

Rebalances not-yet-picked-up orders across drivers and recomputes route order.
Response: `{ "ok": true }`.

## Routing notes (backend responsibility)

The PoC mock uses:

1. **Assignment:** give each unassigned order to the driver with the fewest active stops.
   Orders already `Picked Up` or `Out for Delivery` stay with their driver.
2. **Ordering:** nearest-neighbor from the warehouse using haversine distance, producing
   `routePosition` 1..N per driver.
3. **Geocoding:** the mock derives coordinates from a hash of the address. Replace with a real
   geocoder (e.g. AWS Location Service or Nominatim) in the backend.

The production backend can replace any of these with better algorithms as long as the response
shapes above are preserved.

## CORS / security notes

- Serve front end and API from the same origin (nginx does this), so CORS is not needed.
- Rate limit `POST /api/auth/login` and `GET /api/orders/track`.
- `GET /api/orders/track` should not reveal whether an order number exists when the email is wrong.
