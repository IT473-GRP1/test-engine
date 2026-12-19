// In-browser mock of the Food Fast FastAPI backend.
// It implements the contract described in docs/api-contract.md so the UI can be
// demoed without a server. State is persisted to localStorage so a page refresh
// does not wipe the demo.

import { PRODUCTS } from './catalogData.js';

const STORAGE_KEY = 'foodfast.mock.v1';
const LATENCY_MS = 250;

// Warehouse / depot location (Atlanta, GA - mocked)
export const WAREHOUSE = { name: 'Food Fast Distribution Center', lat: 33.749, lng: -84.388 };

export const ORDER_STATUSES = ['Assigned', 'Picked Up', 'Out for Delivery', 'Delivered'];

const DEMO_USERS = [
  { id: 'd1', username: 'driver1', password: 'password123', name: 'Marcus Johnson', role: 'driver' },
  { id: 'd2', username: 'driver2', password: 'password123', name: 'Priya Patel', role: 'driver' },
  { id: 'd3', username: 'driver3', password: 'password123', name: 'Luis Ramirez', role: 'driver' },
  { id: 'x1', username: 'dispatcher', password: 'password123', name: 'Dana Whitfield', role: 'dispatcher' },
];

const DEMO_STOPS = [
  { customer: 'Peachtree Bistro', address: '1180 Peachtree St NE, Atlanta, GA', phone: '404-555-0111', email: 'orders@peachtreebistro.example', lat: 33.7866, lng: -84.3831, items: [[1, 2], [9, 1], [6, 1]] },
  { customer: 'Midtown Deli', address: '75 14th St NE, Atlanta, GA', phone: '404-555-0142', email: 'buyer@midtowndeli.example', lat: 33.7873, lng: -84.3866, items: [[13, 2], [7, 1]] },
  { customer: 'Decatur Diner', address: '120 E Ponce de Leon Ave, Decatur, GA', phone: '404-555-0177', email: 'chef@decaturdiner.example', lat: 33.7745, lng: -84.2963, items: [[4, 2], [10, 2], [18, 1]] },
  { customer: 'Buckhead Grill', address: '3130 Piedmont Rd NE, Atlanta, GA', phone: '404-555-0190', email: 'kitchen@buckheadgrill.example', lat: 33.8396, lng: -84.3727, items: [[11, 1], [12, 1], [17, 1]] },
  { customer: 'Sandy Springs Cafe', address: '6100 Roswell Rd, Sandy Springs, GA', phone: '770-555-0124', email: 'hello@sscafe.example', lat: 33.9304, lng: -84.3733, items: [[3, 3], [5, 2]] },
];

// ---------- helpers ----------

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function haversineKm(a, b) {
  const R = 6371;
  const toRad = (d) => (d * Math.PI) / 180;
  const dLat = toRad(b.lat - a.lat);
  const dLng = toRad(b.lng - a.lng);
  const h =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(a.lat)) * Math.cos(toRad(b.lat)) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

// Mocked geocoder: deterministic pseudo-random coordinates around the warehouse,
// derived from a hash of the address string.
function mockGeocode(address) {
  let h = 2166136261;
  for (let i = 0; i < address.length; i++) {
    h ^= address.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  const rand1 = ((h >>> 0) % 10000) / 10000;
  const rand2 = (((h >>> 0) / 10000) % 10000) / 10000;
  return {
    lat: WAREHOUSE.lat + (rand1 - 0.5) * 0.28,
    lng: WAREHOUSE.lng + (rand2 - 0.5) * 0.28,
  };
}

function buildLines(itemPairs) {
  return itemPairs.map(([productId, quantity]) => {
    const p = PRODUCTS.find((x) => x.id === productId);
    return { productId, name: p.name, unit: p.unit, price: p.price, quantity };
  });
}

function orderTotal(lines) {
  return Math.round(lines.reduce((s, l) => s + l.price * l.quantity, 0) * 100) / 100;
}

function makeOrderNumber(state) {
  state.counter += 1;
  return `FF-${String(state.counter).padStart(5, '0')}`;
}

// ---------- state ----------

function seedState() {
  const state = { counter: 1000, orders: [], tokens: {} };
  DEMO_STOPS.forEach((s, i) => {
    const lines = buildLines(s.items);
    state.orders.push({
      orderNumber: makeOrderNumber(state),
      createdAt: new Date(Date.now() - (i + 1) * 20 * 60000).toISOString(),
      customer: { name: s.customer, email: s.email, phone: s.phone },
      address: s.address,
      notes: i === 0 ? 'Use the rear loading dock.' : '',
      lat: s.lat,
      lng: s.lng,
      lines,
      total: orderTotal(lines),
      status: 'Pending',
      driverId: null,
      routePosition: null,
    });
  });
  assignAndRoute(state);
  // Make the demo a little more interesting
  const first = state.orders[0];
  if (first) first.status = 'Picked Up';
  return state;
}

function loadState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) return JSON.parse(raw);
  } catch {
    /* ignore */
  }
  const s = seedState();
  saveState(s);
  return s;
}

function saveState(s) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(s));
  } catch {
    /* ignore */
  }
}

// ---------- routing & assignment (backend responsibility, mocked) ----------

// Assign every non-delivered order to the driver with the lightest load, then
// order each driver's stops by nearest-neighbor starting at the warehouse.
function assignAndRoute(state) {
  const drivers = DEMO_USERS.filter((u) => u.role === 'driver');
  const active = state.orders.filter((o) => o.status !== 'Delivered');

  const load = Object.fromEntries(drivers.map((d) => [d.id, 0]));
  // Keep existing assignments for orders already in progress
  active.forEach((o) => {
    if (o.driverId && o.status !== 'Pending' && o.status !== 'Assigned') load[o.driverId] += 1;
  });
  active
    .filter((o) => !o.driverId || o.status === 'Pending' || o.status === 'Assigned')
    .forEach((o) => {
      const driverId = Object.keys(load).sort((a, b) => load[a] - load[b])[0];
      o.driverId = driverId;
      if (o.status === 'Pending') o.status = 'Assigned';
      load[driverId] += 1;
    });

  drivers.forEach((d) => {
    const remaining = active.filter((o) => o.driverId === d.id);
    let current = WAREHOUSE;
    let position = 1;
    while (remaining.length) {
      let bestIdx = 0;
      let bestDist = Infinity;
      remaining.forEach((o, idx) => {
        const dist = haversineKm(current, o);
        if (dist < bestDist) {
          bestDist = dist;
          bestIdx = idx;
        }
      });
      const [next] = remaining.splice(bestIdx, 1);
      next.routePosition = position++;
      current = next;
    }
  });
}

function publicUser(u) {
  return { id: u.id, username: u.username, name: u.name, role: u.role };
}

function requireUser(state, token, roles) {
  const userId = state.tokens[token];
  const user = DEMO_USERS.find((u) => u.id === userId);
  if (!user) throw httpError(401, 'Not authenticated');
  if (roles && !roles.includes(user.role)) throw httpError(403, 'Not authorized');
  return user;
}

function httpError(status, message) {
  const e = new Error(message);
  e.status = status;
  return e;
}

function routeSummary(state, driverId) {
  const stops = state.orders
    .filter((o) => o.driverId === driverId && o.status !== 'Delivered')
    .sort((a, b) => a.routePosition - b.routePosition);
  let km = 0;
  let current = WAREHOUSE;
  stops.forEach((s) => {
    km += haversineKm(current, s);
    current = s;
  });
  return { stops: stops.length, distanceKm: Math.round(km * 10) / 10 };
}

// ---------- public API (mirrors docs/api-contract.md) ----------

export const mockApi = {
  async getProducts() {
    await sleep(LATENCY_MS);
    return PRODUCTS;
  },

  async createOrder({ customer, address, notes, items }) {
    await sleep(LATENCY_MS);
    const state = loadState();
    if (!items?.length) throw httpError(400, 'Cart is empty');
    const lines = buildLines(items.map((i) => [i.productId, i.quantity]));
    const coords = mockGeocode(address);
    const order = {
      orderNumber: makeOrderNumber(state),
      createdAt: new Date().toISOString(),
      customer,
      address,
      notes: notes || '',
      lat: coords.lat,
      lng: coords.lng,
      lines,
      total: orderTotal(lines),
      status: 'Pending',
      driverId: null,
      routePosition: null,
    };
    state.orders.push(order);
    assignAndRoute(state);
    saveState(state);
    return { orderNumber: order.orderNumber, total: order.total, status: order.status };
  },

  async trackOrder(orderNumber, email) {
    await sleep(LATENCY_MS);
    const state = loadState();
    const order = state.orders.find(
      (o) =>
        o.orderNumber.toLowerCase() === orderNumber.trim().toLowerCase() &&
        o.customer.email.toLowerCase() === email.trim().toLowerCase(),
    );
    if (!order) throw httpError(404, 'No order found for that order number and email.');
    const driver = DEMO_USERS.find((u) => u.id === order.driverId);
    return {
      orderNumber: order.orderNumber,
      status: order.status === 'Pending' ? 'Received' : order.status,
      createdAt: order.createdAt,
      total: order.total,
      lines: order.lines,
      address: order.address,
      driverName: driver ? driver.name.split(' ')[0] : null,
      stopsAhead:
        order.routePosition && order.status !== 'Delivered' ? order.routePosition - 1 : null,
    };
  },

  async login(username, password) {
    await sleep(LATENCY_MS);
    const state = loadState();
    const user = DEMO_USERS.find((u) => u.username === username && u.password === password);
    if (!user) throw httpError(401, 'Invalid username or password');
    const token = `mock-${user.id}-${Math.random().toString(36).slice(2)}`;
    state.tokens[token] = user.id;
    saveState(state);
    return { token, user: publicUser(user) };
  },

  async getMyTickets(token) {
    await sleep(LATENCY_MS);
    const state = loadState();
    const user = requireUser(state, token, ['driver']);
    const tickets = state.orders
      .filter((o) => o.driverId === user.id)
      .sort((a, b) => {
        const aDone = a.status === 'Delivered' ? 1 : 0;
        const bDone = b.status === 'Delivered' ? 1 : 0;
        return aDone - bDone || (a.routePosition ?? 999) - (b.routePosition ?? 999);
      });
    return { warehouse: WAREHOUSE, tickets, summary: routeSummary(state, user.id) };
  },

  async updateOrderStatus(token, orderNumber, status) {
    await sleep(LATENCY_MS);
    const state = loadState();
    const user = requireUser(state, token, ['driver', 'dispatcher']);
    const order = state.orders.find((o) => o.orderNumber === orderNumber);
    if (!order) throw httpError(404, 'Order not found');
    if (user.role === 'driver' && order.driverId !== user.id) throw httpError(403, 'Not your order');
    if (!ORDER_STATUSES.includes(status)) throw httpError(400, 'Invalid status');
    order.status = status;
    if (status === 'Delivered') order.routePosition = null;
    assignAndRoute(state);
    saveState(state);
    return order;
  },

  async getDispatchBoard(token) {
    await sleep(LATENCY_MS);
    const state = loadState();
    requireUser(state, token, ['dispatcher']);
    const drivers = DEMO_USERS.filter((u) => u.role === 'driver').map((d) => {
      const mine = state.orders.filter((o) => o.driverId === d.id);
      return {
        id: d.id,
        name: d.name,
        activeStops: mine.filter((o) => o.status !== 'Delivered').length,
        delivered: mine.filter((o) => o.status === 'Delivered').length,
        route: routeSummary(state, d.id),
      };
    });
    const orders = [...state.orders]
      .sort((a, b) => (a.createdAt < b.createdAt ? 1 : -1))
      .map((o) => ({
        ...o,
        driverName: DEMO_USERS.find((u) => u.id === o.driverId)?.name ?? null,
      }));
    const counts = Object.fromEntries(
      ['Pending', ...ORDER_STATUSES].map((s) => [s, orders.filter((o) => o.status === s).length]),
    );
    return { warehouse: WAREHOUSE, drivers, orders, counts };
  },

  async reoptimizeRoutes(token) {
    await sleep(LATENCY_MS);
    const state = loadState();
    requireUser(state, token, ['dispatcher']);
    // Reset not-yet-picked-up orders so they get rebalanced across drivers
    state.orders.forEach((o) => {
      if (o.status === 'Assigned') {
        o.driverId = null;
        o.status = 'Pending';
      }
    });
    assignAndRoute(state);
    saveState(state);
    return { ok: true };
  },

  async resetDemo() {
    localStorage.removeItem(STORAGE_KEY);
    return { ok: true };
  },
};
