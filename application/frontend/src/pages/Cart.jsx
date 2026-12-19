import { Link } from 'react-router-dom';
import { useCart } from '../context/CartContext.jsx';
import { formatPrice } from '../utils/format.js';

export default function Cart() {
  const { items, subtotal, setQuantity, removeItem } = useCart();

  if (items.length === 0) {
    return (
      <div className="empty-state">
        <h1>Your cart is empty</h1>
        <p className="muted">Browse the catalog and add a few items to get started.</p>
        <Link to="/" className="btn btn-primary">Start shopping</Link>
      </div>
    );
  }

  return (
    <>
      <h1>Your cart</h1>
      <div className="two-col">
        <div className="card">
          <ul className="cart-list">
            {items.map(({ product, quantity }) => (
              <li key={product.id} className="cart-row">
                <img src={product.image} alt="" className="cart-thumb" />
                <div className="cart-info">
                  <strong>{product.name}</strong>
                  <span className="muted">
                    {formatPrice(product.price)} per {product.unit}
                  </span>
                </div>
                <div className="qty">
                  <button
                    className="btn btn-small"
                    onClick={() => setQuantity(product.id, quantity - 1)}
                    aria-label={`Decrease quantity of ${product.name}`}
                  >
                    −
                  </button>
                  <span aria-live="polite">{quantity}</span>
                  <button
                    className="btn btn-small"
                    onClick={() => setQuantity(product.id, quantity + 1)}
                    aria-label={`Increase quantity of ${product.name}`}
                  >
                    +
                  </button>
                </div>
                <div className="cart-line-total">{formatPrice(product.price * quantity)}</div>
                <button
                  className="link-button danger"
                  onClick={() => removeItem(product.id)}
                  aria-label={`Remove ${product.name}`}
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
        </div>

        <aside className="card summary">
          <h2>Order summary</h2>
          <div className="summary-row">
            <span>Subtotal</span>
            <span>{formatPrice(subtotal)}</span>
          </div>
          <div className="summary-row">
            <span>Delivery</span>
            <span>Free</span>
          </div>
          <div className="summary-row summary-total">
            <span>Total</span>
            <span>{formatPrice(subtotal)}</span>
          </div>
          <Link to="/checkout" className="btn btn-primary btn-block">
            Checkout as guest
          </Link>
          <Link to="/" className="btn btn-ghost btn-block">Continue shopping</Link>
        </aside>
      </div>
    </>
  );
}
