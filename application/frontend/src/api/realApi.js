// Real API client. Talks to the FastAPI backend described in docs/api-contract.md.

const BASE = import.meta.env.VITE_API_BASE_URL || '/api';

async function request(path, { method = 'GET', body, token } = {}) {
  const headers = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`${BASE}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data.detail === 'string') message = data.detail;
    } catch {
      /* non-JSON error body */
    }
    const err = new Error(message);
    err.status = res.status;
    throw err;
  }
  return res.status === 204 ? null : res.json();
}

export const realApi = {
  getProducts: () => request('/products'),
  createOrder: (payload) => request('/orders', { method: 'POST', body: payload }),
  trackOrder: (orderNumber, email) =>
    request(`/orders/track?order_number=${encodeURIComponent(orderNumber)}&email=${encodeURIComponent(email)}`),
  login: (username, password) => request('/auth/login', { method: 'POST', body: { username, password } }),
  getMyTickets: (token) => request('/driver/tickets', { token }),
  updateOrderStatus: (token, orderNumber, status) =>
    request(`/orders/${encodeURIComponent(orderNumber)}/status`, { method: 'PATCH', body: { status }, token }),
  getDispatchBoard: (token) => request('/dispatch/board', { token }),
  reoptimizeRoutes: (token) => request('/dispatch/reoptimize', { method: 'POST', token }),
  resetDemo: async () => ({ ok: true }),
};
