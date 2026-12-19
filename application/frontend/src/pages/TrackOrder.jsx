import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../api/index.js';
import StatusBadge from '../components/StatusBadge.jsx';
import { formatDateTime, formatPrice } from '../utils/format.js';

const STEPS = ['Received', 'Assigned', 'Picked Up', 'Out for Delivery', 'Delivered'];

export default function TrackOrder() {
  const [params] = useSearchParams();
  const [orderNumber, setOrderNumber] = useState(params.get('order') ?? '');
  const [email, setEmail] = useState(params.get('email') ?? '');
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const lookup = async (num = orderNumber, mail = email) => {
    setError('');
    setLoading(true);
    try {
      setResult(await api.trackOrder(num, mail));
    } catch (e) {
      setResult(null);
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  // Auto-lookup when arriving from the confirmation page
  useEffect(() => {
    if (params.get('order') && params.get('email')) lookup(params.get('order'), params.get('email'));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const currentStep = result ? STEPS.indexOf(result.status) : -1;

  return (
    <>
      <h1>Track your order</h1>
      <form
        className="card form inline-form"
        onSubmit={(e) => {
          e.preventDefault();
          lookup();
        }}
      >
        <label>
          Order number
          <input className="input" required value={orderNumber} onChange={(e) => setOrderNumber(e.target.value)} placeholder="FF-01001" />
        </label>
        <label>
          Email used at checkout
          <input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <button className="btn btn-primary" disabled={loading}>
          {loading ? 'Looking up…' : 'Track order'}
        </button>
      </form>

      {error && <p className="alert alert-error">{error}</p>}

      {result && (
        <div className="card tracking">
          <div className="tracking-head">
            <div>
              <h2>Order {result.orderNumber}</h2>
              <p className="muted">Placed {formatDateTime(result.createdAt)}</p>
            </div>
            <StatusBadge status={result.status} />
          </div>

          <ol className="stepper">
            {STEPS.map((s, i) => (
              <li key={s} className={i <= currentStep ? 'step step-done' : 'step'}>
                <span className="step-dot">{i < currentStep ? '✓' : i + 1}</span>
                <span className="step-label">{s}</span>
              </li>
            ))}
          </ol>

          {result.driverName && result.status !== 'Delivered' && (
            <p>
              Your driver is <strong>{result.driverName}</strong>
              {result.stopsAhead != null &&
                (result.stopsAhead === 0
                  ? ' - you are the next stop!'
                  : ` - ${result.stopsAhead} stop${result.stopsAhead === 1 ? '' : 's'} before yours.`)}
            </p>
          )}

          <p>
            <strong>Delivering to:</strong> {result.address}
          </p>

          <ul className="mini-list">
            {result.lines.map((l) => (
              <li key={l.productId}>
                <span>
                  {l.quantity} × {l.name} <span className="muted">({l.unit})</span>
                </span>
                <span>{formatPrice(l.price * l.quantity)}</span>
              </li>
            ))}
          </ul>
          <div className="summary-row summary-total">
            <span>Total</span>
            <span>{formatPrice(result.total)}</span>
          </div>
        </div>
      )}
    </>
  );
}
