import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api } from '../lib/api.js';
import OrderProgress from '../components/OrderProgress.jsx';
import OrderLines from '../components/OrderLines.jsx';
import useReorder from '../components/useReorder.js';
import { Alert, Field, InvoiceSummary, Loading } from '../components/ui.jsx';
import { rules } from '../lib/validation.js';

export default function MyOrderDetail() {
  const { orderNumber } = useParams();
  const [order, setOrder] = useState(null);
  const [error, setError] = useState('');
  const [cancelling, setCancelling] = useState(false);
  const [reason, setReason] = useState('');
  const [reasonError, setReasonError] = useState('');
  const [busy, setBusy] = useState(false);
  const { reorder, busy: reordering, error: reorderError } = useReorder();

  useEffect(() => {
    api.myOrder(orderNumber).then(setOrder).catch((e) => setError(e.message));
  }, [orderNumber]);

  const cancel = async (e) => {
    e.preventDefault();
    const problem = rules.shortText('Reason')(reason || 'Changed my mind');
    setReasonError(problem ?? '');
    if (problem) return;
    setBusy(true);
    try {
      setOrder(await api.cancelMyOrder(orderNumber, reason.trim() || 'Changed my mind'));
      setCancelling(false);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  if (error && !order) return <Alert>{error}</Alert>;
  if (!order) return <Loading>Loading order…</Loading>;

  return (
    <>
      <p><Link to="/orders">← All orders</Link></p>
      <Alert>{error || reorderError}</Alert>
      <div className="two-col">
        <div className="card tracking">
          <OrderProgress order={order} photoUrl={order.photos?.find((p) => p.url)?.url} />
          <p><strong>Delivering to:</strong> {order.address}</p>
          {order.notes && <p><strong>Notes:</strong> {order.notes}</p>}
          <OrderLines lines={order.lines} />
        </div>
        <aside className="card summary">
          <h2>Invoice</h2>
          <InvoiceSummary invoice={order.invoice} />
          <button className="btn btn-primary btn-block" disabled={reordering === orderNumber} onClick={() => reorder(orderNumber)}>
            {reordering === orderNumber ? 'Adding to cart…' : 'Reorder these items'}
          </button>
          {order.canCancel && !cancelling && (
            <button className="btn btn-ghost btn-block danger-text" onClick={() => setCancelling(true)}>Cancel order</button>
          )}
          {cancelling && (
            <form className="form" onSubmit={cancel} noValidate>
              <Field label="Reason" name="reason" value={reason} onChange={(e) => setReason(e.target.value)} error={reasonError}
                     maxLength={200} optional placeholder="Changed my mind" />
              <div className="button-row">
                <button className="btn btn-danger" disabled={busy}>{busy ? 'Cancelling…' : 'Confirm cancel'}</button>
                <button type="button" className="btn btn-ghost" onClick={() => setCancelling(false)}>Keep order</button>
              </div>
            </form>
          )}
        </aside>
      </div>
    </>
  );
}
