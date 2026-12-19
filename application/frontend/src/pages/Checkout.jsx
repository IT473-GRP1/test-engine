import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api/index.js';
import { useCart } from '../context/CartContext.jsx';
import { formatPrice } from '../utils/format.js';

const EMPTY = { name: '', email: '', phone: '', address: '', notes: '' };

export default function Checkout() {
  const { items, subtotal, clear } = useCart();
  const navigate = useNavigate();
  const [form, setForm] = useState(EMPTY);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  if (items.length === 0) {
    return (
      <div className="empty-state">
        <h1>Nothing to check out</h1>
        <Link to="/" className="btn btn-primary">Back to the catalog</Link>
      </div>
    );
  }

  const update = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }));

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const result = await api.createOrder({
        customer: { name: form.name.trim(), email: form.email.trim(), phone: form.phone.trim() },
        address: form.address.trim(),
        notes: form.notes.trim(),
        items: items.map((i) => ({ productId: i.product.id, quantity: i.quantity })),
      });
      clear();
      navigate(`/order-confirmation/${result.orderNumber}`, {
        state: { email: form.email.trim(), total: result.total },
      });
    } catch (err) {
      setError(err.message || 'Something went wrong placing your order.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      <h1>Guest checkout</h1>
      <div className="two-col">
        <form className="card form" onSubmit={handleSubmit}>
          <h2>Delivery details</h2>

          <label>
            Full name
            <input className="input" required value={form.name} onChange={update('name')} autoComplete="name" />
          </label>

          <div className="form-row">
            <label>
              Email
              <input className="input" type="email" required value={form.email} onChange={update('email')} autoComplete="email" />
            </label>
            <label>
              Phone
              <input className="input" type="tel" required value={form.phone} onChange={update('phone')} autoComplete="tel" />
            </label>
          </div>

          <label>
            Delivery address
            <input
              className="input"
              required
              value={form.address}
              onChange={update('address')}
              placeholder="123 Main St, Atlanta, GA 30303"
              autoComplete="street-address"
            />
          </label>

          <label>
            Delivery notes <span className="muted">(optional)</span>
            <textarea className="input" rows={3} value={form.notes} onChange={update('notes')} placeholder="Loading dock, gate code, etc." />
          </label>

          <h2>Payment</h2>
          <div className="alert alert-info">
            Payment is mocked in this proof of concept. No card details are collected and nothing is charged.
          </div>

          {error && <p className="alert alert-error">{error}</p>}

          <button className="btn btn-primary btn-large" disabled={submitting}>
            {submitting ? 'Placing order…' : `Place order · ${formatPrice(subtotal)}`}
          </button>
        </form>

        <aside className="card summary">
          <h2>Your items</h2>
          <ul className="mini-list">
            {items.map(({ product, quantity }) => (
              <li key={product.id}>
                <span>
                  {quantity} × {product.name}
                </span>
                <span>{formatPrice(product.price * quantity)}</span>
              </li>
            ))}
          </ul>
          <div className="summary-row summary-total">
            <span>Total</span>
            <span>{formatPrice(subtotal)}</span>
          </div>
        </aside>
      </div>
    </>
  );
}
