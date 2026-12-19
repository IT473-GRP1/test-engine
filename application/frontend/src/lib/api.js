// Client for the Food Fast API (see application/documentation/api-contract.md).
// The signed-in user's token is attached automatically once AuthContext calls setToken().

const BASE = import.meta.env.VITE_API_BASE_URL || '/api';

let authToken = null;
let onUnauthorized = () => {};

export function setToken(token) {
  authToken = token;
}

export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn;
}

export class ApiError extends Error {
  constructor(status, message, fieldErrors = {}) {
    super(message);
    this.status = status;
    // { "address.zip": "must be a 5-digit ZIP" } from 422 responses
    this.fieldErrors = fieldErrors;
  }
}

function query(params) {
  const entries = Object.entries(params ?? {}).filter(([, v]) => v !== undefined && v !== null && v !== '');
  return entries.length ? `?${new URLSearchParams(entries)}` : '';
}

async function request(path, { method = 'GET', body, params, form } = {}) {
  const headers = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (authToken) headers.Authorization = `Bearer ${authToken}`;

  let res;
  try {
    res = await fetch(`${BASE}${path}${query(params)}`, {
      method,
      headers,
      body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
    });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    const fieldErrors = {};
    try {
      const data = await res.json();
      if (typeof data.detail === 'string') message = data.detail;
      for (const e of data.errors ?? []) fieldErrors[e.field] ??= e.message;
    } catch {
      /* non-JSON error body */
    }
    if (res.status === 401 && authToken) onUnauthorized();
    throw new ApiError(res.status, message, fieldErrors);
  }
  return res.status === 204 ? null : res.json();
}

const enc = encodeURIComponent;

export const api = {
  // public
  config: () => request('/config'),
  products: (params) => request('/products', { params }),
  deliveryWindows: () => request('/delivery-windows'),

  // auth and account
  signup: (body) => request('/auth/signup', { method: 'POST', body }),
  login: (username, password) => request('/auth/login', { method: 'POST', body: { username, password } }),
  me: () => request('/auth/me'),
  account: () => request('/account'),
  updateAccount: (body) => request('/account', { method: 'PATCH', body }),
  changePassword: (currentPassword, newPassword) =>
    request('/account/password', { method: 'POST', body: { currentPassword, newPassword } }),
  closeAccount: (password) => request('/account', { method: 'DELETE', body: { password } }),
  myOrders: () => request('/account/orders'),
  myOrder: (n) => request(`/account/orders/${enc(n)}`),
  reorder: (n) => request(`/account/orders/${enc(n)}/reorder`, { method: 'POST' }),
  cancelMyOrder: (n, reason) => request(`/account/orders/${enc(n)}/cancel`, { method: 'POST', body: { reason } }),

  // cart and checkout
  createCart: () => request('/carts', { method: 'POST' }),
  getCart: (id) => request(`/carts/${enc(id)}`),
  addToCart: (id, productId, quantity = 1) =>
    request(`/carts/${enc(id)}/items`, { method: 'POST', body: { productId, quantity } }),
  setCartQuantity: (id, productId, quantity) =>
    request(`/carts/${enc(id)}/items/${productId}`, { method: 'PUT', body: { quantity } }),
  removeFromCart: (id, productId) => request(`/carts/${enc(id)}/items/${productId}`, { method: 'DELETE' }),
  quote: (cartId, discountCode) => request('/checkout/quote', { method: 'POST', body: { cartId, discountCode: discountCode || null } }),
  placeOrder: (body) => request('/orders', { method: 'POST', body }),
  track: (orderNumber, email) => request('/orders/track', { params: { order_number: orderNumber, email } }),

  // drivers
  tickets: (day) => request('/driver/tickets', { params: { day } }),
  setStatus: (n, status) => request(`/orders/${enc(n)}/status`, { method: 'PATCH', body: { status } }),
  notDelivered: (n, reason, note) =>
    request(`/orders/${enc(n)}/not-delivered`, { method: 'POST', body: { reason, note: note || null } }),
  uploadPhoto: (n, file) => {
    const form = new FormData();
    form.append('photo', file);
    return request(`/orders/${enc(n)}/photos`, { method: 'POST', form });
  },

  // dispatch
  board: (day) => request('/dispatch/board', { params: { day } }),
  reoptimize: (day) => request('/dispatch/reoptimize', { method: 'POST', params: { day } }),
  dispatchOrder: (n) => request(`/dispatch/orders/${enc(n)}`),
  assign: (n, driverId) => request(`/dispatch/orders/${enc(n)}/assign`, { method: 'POST', body: { driverId } }),
  reschedule: (n, deliveryDate, windowStart) =>
    request(`/dispatch/orders/${enc(n)}/reschedule`, { method: 'POST', body: { deliveryDate, windowStart } }),
  dispatchCancel: (n, reason) => request(`/dispatch/orders/${enc(n)}/cancel`, { method: 'POST', body: { reason } }),
  drivers: () => request('/dispatch/drivers'),
  createDriver: (body) => request('/dispatch/drivers', { method: 'POST', body }),
  updateDriver: (id, body) => request(`/dispatch/drivers/${id}`, { method: 'PATCH', body }),

  // admin
  users: (params) => request('/admin/users', { params }),
  createStaff: (body) => request('/admin/users', { method: 'POST', body }),
  updateUser: (id, body) => request(`/admin/users/${id}`, { method: 'PATCH', body }),
  adminProducts: () => request('/admin/products'),
  createProduct: (body) => request('/admin/products', { method: 'POST', body }),
  updateProduct: (id, body) => request(`/admin/products/${id}`, { method: 'PATCH', body }),
  adjustStock: (id, delta, reason) => request(`/admin/products/${id}/stock`, { method: 'POST', body: { delta, reason } }),
  stockHistory: (id) => request(`/admin/products/${id}/adjustments`),
  discounts: () => request('/admin/discount-codes'),
  createDiscount: (body) => request('/admin/discount-codes', { method: 'POST', body }),
  updateDiscount: (id, body) => request(`/admin/discount-codes/${id}`, { method: 'PATCH', body }),
};

// Cached once per page load: tax rate, delivery fee, not-delivered reasons, upload limit.
let configPromise = null;
export function getConfig() {
  configPromise ??= api.config().catch((e) => {
    configPromise = null;
    throw e;
  });
  return configPromise;
}
