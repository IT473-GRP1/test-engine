import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../lib/api.js';
import StatusBadge from '../components/StatusBadge.jsx';
import useReorder from '../components/useReorder.js';
import { Alert, Loading } from '../components/ui.jsx';
import { formatDateTime, formatDay, formatPrice } from '../utils/format.js';

export default function MyOrders() {
  const [orders, setOrders] = useState(null);
  const [error, setError] = useState('');
  const { reorder, busy, error: reorderError } = useReorder();

  useEffect(() => {
    api.myOrders().then(setOrders).catch((e) => setError(e.message));
  }, []);

  return (
    <>
      <h1>My orders</h1>
      <Alert>{error || reorderError}</Alert>
      {!orders && !error && <Loading>Loading your orders…</Loading>}
      {orders?.length === 0 && (
        <div className="empty-state">
          <p className="muted">You haven't placed any orders yet.</p>
          <Link to="/" className="btn btn-primary">Start shopping</Link>
        </div>
      )}
      {orders?.length > 0 && (
        <div className="card table-wrap">
          <table className="table">
            <thead>
              <tr><th>Order</th><th>Placed</th><th>Delivery</th><th>Items</th><th>Total</th><th>Status</th><th /></tr>
            </thead>
            <tbody>
              {orders.map((o) => (
                <tr key={o.orderNumber}>
                  <td><Link to={`/orders/${o.orderNumber}`}><strong>{o.orderNumber}</strong></Link></td>
                  <td>{formatDateTime(o.createdAt)}</td>
                  <td>{formatDay(o.delivery.date)}, {o.delivery.label}</td>
                  <td>{o.itemCount}</td>
                  <td>{formatPrice(o.total)}</td>
                  <td><StatusBadge status={o.status === 'Pending' ? 'Received' : o.status} /></td>
                  <td className="actions">
                    <button className="btn btn-small" disabled={busy === o.orderNumber} onClick={() => reorder(o.orderNumber)}>
                      {busy === o.orderNumber ? 'Adding…' : 'Reorder'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
