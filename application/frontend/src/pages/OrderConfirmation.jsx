import { Link, useLocation, useParams } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import { InvoiceSummary } from '../components/ui.jsx';
import { formatDay } from '../utils/format.js';

export default function OrderConfirmation() {
  const { orderNumber } = useParams();
  const { state } = useLocation();
  const { user } = useAuth();
  const order = state?.order;
  const trackLink = `/track?order=${encodeURIComponent(orderNumber)}${order?.email ? `&email=${encodeURIComponent(order.email)}` : ''}`;

  return (
    <div className="confirmation card">
      <div className="confirmation-icon" aria-hidden="true">✅</div>
      <h1>Thank you! Your order is in.</h1>
      <p className="order-number">Order number: <strong>{orderNumber}</strong></p>
      {order && (
        <>
          <p>
            Delivery <strong>{formatDay(order.delivery.date)}</strong>, {order.delivery.label}.
          </p>
          <p className="muted">A confirmation email is on its way to {order.email}.</p>
          <div className="confirmation-invoice">
            <InvoiceSummary invoice={order.invoice} />
          </div>
        </>
      )}
      <p className="muted">Save your order number. You can follow your delivery any time on the tracking page.</p>
      <div className="button-row">
        <Link className="btn btn-primary" to={user?.role === 'customer' ? `/orders/${encodeURIComponent(orderNumber)}` : trackLink}>
          {user?.role === 'customer' ? 'View order' : 'Track this order'}
        </Link>
        <Link className="btn btn-ghost" to="/">Keep shopping</Link>
      </div>
    </div>
  );
}
