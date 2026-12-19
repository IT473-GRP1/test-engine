import { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useCart } from '../context/CartContext.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import { Alert, Loading } from '../components/ui.jsx';
import { formatPrice } from '../utils/format.js';
import { productImage } from '../utils/productImage.js';

const MAX_QTY = 99;

function CartRow({ line, onChange, busy }) {
  const max = Math.min(MAX_QTY, line.available);
  return (
    <li className={`cart-row ${line.problem ? 'cart-row-problem' : ''}`}>
      <img src={productImage(line)} alt="" className="cart-thumb" />
      <div className="cart-info">
        <strong>{line.name}</strong>
        <span className="muted">{formatPrice(line.price)} per {line.unit}</span>
        {line.problem && <span className="field-error">{line.problem}</span>}
      </div>
      <div className="qty">
        <button className="btn btn-small" disabled={busy} onClick={() => onChange(line.productId, line.quantity - 1)}
                aria-label={`Decrease quantity of ${line.name}`}>−</button>
        <span aria-live="polite">{line.quantity}</span>
        <button className="btn btn-small" disabled={busy || line.quantity >= max}
                onClick={() => onChange(line.productId, line.quantity + 1)}
                aria-label={`Increase quantity of ${line.name}`}>+</button>
      </div>
      <div className="cart-line-total">{formatPrice(line.lineTotal)}</div>
      <button className="link-button danger" disabled={busy} onClick={() => onChange(line.productId, 0)}
              aria-label={`Remove ${line.name}`}>Remove</button>
    </li>
  );
}

export default function Cart() {
  const { lines, subtotal, canCheckout, loading, setQuantity } = useCart();
  const { user } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const { state } = useLocation();
  const reordered = state?.reorderedFrom ? (
    <div className="alert alert-info">
      Your cart now has the items from order {state.reorderedFrom}.
      {state.skipped?.length > 0 && (
        <ul>
          {state.skipped.map((s) => <li key={s.productId}>{s.name}: {s.reason}</li>)}
        </ul>
      )}
    </div>
  ) : null;

  const change = async (productId, quantity) => {
    setBusy(true);
    setError('');
    try {
      await setQuantity(productId, Math.max(0, quantity));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  if (loading) return <Loading>Loading your cart…</Loading>;
  if (lines.length === 0) {
    return (
      <div className="empty-state">
        {reordered}
        <h1>Your cart is empty</h1>
        <p className="muted">Browse the catalog and add a few items to get started.</p>
        <Link to="/" className="btn btn-primary">Start shopping</Link>
      </div>
    );
  }

  const hasProblems = lines.some((l) => l.problem);

  return (
    <>
      <h1>Your cart</h1>
      {reordered}
      <Alert>{error}</Alert>
      {hasProblems && <Alert>Some items are no longer available in the quantity you chose. Update them to continue.</Alert>}
      <div className="two-col">
        <div className="card">
          <ul className="cart-list">
            {lines.map((line) => <CartRow key={line.productId} line={line} onChange={change} busy={busy} />)}
          </ul>
        </div>

        <aside className="card summary">
          <h2>Order summary</h2>
          <div className="summary-row"><span>Subtotal</span><span>{formatPrice(subtotal)}</span></div>
          <p className="muted small">Tax (7%), the $14.99 delivery fee and any discount code are added at checkout.</p>
          {canCheckout ? (
            <Link to="/checkout" className="btn btn-primary btn-block">
              {user ? 'Checkout' : 'Checkout as guest'}
            </Link>
          ) : (
            <button className="btn btn-primary btn-block" disabled>Checkout</button>
          )}
          {!user && <Link to="/login" state={{ from: '/checkout' }} className="btn btn-ghost btn-block">Sign in to checkout</Link>}
          <Link to="/" className="btn btn-ghost btn-block">Continue shopping</Link>
        </aside>
      </div>
    </>
  );
}
