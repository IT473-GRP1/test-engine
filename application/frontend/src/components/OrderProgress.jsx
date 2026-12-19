import StatusBadge from './StatusBadge.jsx';
import { formatDateTime, formatDay } from '../utils/format.js';

const STEPS = ['Received', 'Assigned', 'Picked Up', 'Out for Delivery', 'Delivered'];
const display = (status) => (status === 'Pending' ? 'Received' : status);

// Status stepper plus delivery window, driver, not-delivered reason and proof photo.
export default function OrderProgress({ order, photoUrl }) {
  const status = display(order.status);
  const current = STEPS.indexOf(status);
  return (
    <>
      <div className="tracking-head">
        <div>
          <h2>Order {order.orderNumber}</h2>
          <p className="muted">Placed {formatDateTime(order.createdAt)}</p>
        </div>
        <StatusBadge status={status} />
      </div>

      {current >= 0 && (
        <ol className="stepper">
          {STEPS.map((s, i) => (
            <li key={s} className={i <= current ? 'step step-done' : 'step'}>
              <span className="step-dot">{i < current || status === 'Delivered' ? '✓' : i + 1}</span>
              <span className="step-label">{s}</span>
            </li>
          ))}
        </ol>
      )}

      {status === 'Cancelled' && <p className="alert alert-error">This order was cancelled.</p>}
      {status === 'Not Delivered' && order.notDelivered && (
        <div className="alert alert-error">
          <strong>We couldn't deliver this order:</strong> {order.notDelivered.reasonLabel}
          {order.notDelivered.note && <> - {order.notDelivered.note}</>}
          <br />Our dispatch team will contact you to arrange a new delivery time.
        </div>
      )}

      <p>
        <strong>Delivery window:</strong> {formatDay(order.delivery.date)}, {order.delivery.label}
      </p>
      {order.driverName && (
        <p>
          Your driver is <strong>{order.driverName}</strong>
          {order.stopsAhead != null &&
            (order.stopsAhead === 0
              ? ' - you are the next stop!'
              : ` - ${order.stopsAhead} stop${order.stopsAhead === 1 ? '' : 's'} before yours.`)}
        </p>
      )}
      {order.deliveredAt && <p><strong>Delivered:</strong> {formatDateTime(order.deliveredAt)}</p>}
      {photoUrl && (
        <figure className="proof-photo">
          <img src={photoUrl} alt="Proof of delivery" />
          <figcaption className="muted">Proof of delivery</figcaption>
        </figure>
      )}
    </>
  );
}
