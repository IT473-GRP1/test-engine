import { Link, useLocation, useParams } from 'react-router-dom';
import { formatPrice } from '../utils/format.js';

export default function OrderConfirmation() {
  const { orderNumber } = useParams();
  const { state } = useLocation();

  return (
    <div className="confirmation card">
      <div className="confirmation-icon" aria-hidden="true">✅</div>
      <h1>Thank you! Your order is in.</h1>
      <p className="order-number">
        Order number: <strong>{orderNumber}</strong>
      </p>
      {state?.total != null && <p>Total: {formatPrice(state.total)}</p>}
      <p className="muted">
        Save your order number{state?.email ? ` - we'll also use ${state.email} to look it up` : ''}. You can
        follow your delivery any time on the tracking page.
      </p>
      <div className="button-row">
        <Link className="btn btn-primary" to={`/track?order=${encodeURIComponent(orderNumber)}${state?.email ? `&email=${encodeURIComponent(state.email)}` : ''}`}>
          Track this order
        </Link>
        <Link className="btn btn-ghost" to="/">Keep shopping</Link>
      </div>
    </div>
  );
}
