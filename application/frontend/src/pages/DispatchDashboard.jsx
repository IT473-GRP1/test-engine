import { Fragment, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../lib/api.js';
import usePolling from '../components/usePolling.js';
import StatusBadge from '../components/StatusBadge.jsx';
import RouteMap, { DRIVER_COLORS } from '../components/RouteMap.jsx';
import { Alert, DayPicker, DeliveryWindowPicker, Field, Loading, useConfig } from '../components/ui.jsx';
import { rules } from '../lib/validation.js';
import { formatDateTime, formatDay, formatPrice, storeToday } from '../utils/format.js';

const STATUSES = ['Pending', 'Assigned', 'Picked Up', 'Out for Delivery', 'Delivered', 'Not Delivered', 'Cancelled'];
const FINAL = ['Delivered', 'Cancelled'];
// What the API allows for each action.
const ASSIGNABLE = ['Pending', 'Assigned'];
const RESCHEDULABLE = ['Pending', 'Assigned', 'Not Delivered'];

function OrderPanel({ order, drivers, onChanged }) {
  const [detail, setDetail] = useState(null);
  const [driverId, setDriverId] = useState(order.driverId ?? '');
  const [slot, setSlot] = useState({ date: '', windowStart: '' });
  const [reason, setReason] = useState('');
  const [message, setMessage] = useState({});
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.dispatchOrder(order.orderNumber).then(setDetail).catch((e) => setMessage({ kind: 'error', text: e.message }));
  }, [order.orderNumber, order.status, order.driverId]);

  const run = async (action, success) => {
    setBusy(true);
    setMessage({});
    try {
      await action();
      setMessage({ kind: 'info', text: success });
      onChanged();
    } catch (e) {
      setMessage({ kind: 'error', text: e.message });
    } finally {
      setBusy(false);
    }
  };

  const assign = () => run(() => api.assign(order.orderNumber, driverId === '' ? null : Number(driverId)),
    driverId === '' ? 'Order unassigned.' : 'Driver assigned.');
  const reschedule = () => run(() => api.reschedule(order.orderNumber, slot.date, slot.windowStart), 'Delivery rescheduled.');
  const cancel = () => {
    const text = reason.trim() || 'Cancelled by dispatch';
    const problem = rules.shortText('Reason')(text);
    if (problem) return setMessage({ kind: 'error', text: problem });
    if (!window.confirm(`Cancel order ${order.orderNumber}? Stock will be returned to inventory.`)) return;
    return run(() => api.dispatchCancel(order.orderNumber, text), 'Order cancelled.');
  };

  return (
    <div className="order-panel">
      <div className="panel-grid">
        <section>
          <h4>Customer</h4>
          <p>{order.customer.name}<br /><a href={`tel:${order.customer.phone}`}>{order.customer.phone}</a><br />{order.customer.email}</p>
          {order.notes && <p className="ticket-notes"><strong>Notes:</strong> {order.notes}</p>}
          {order.notDelivered && (
            <p className="alert alert-error">Not delivered: {order.notDelivered.reasonLabel}{order.notDelivered.note && ` - ${order.notDelivered.note}`}</p>
          )}
          {order.photos.filter((p) => p.url).map((p) => (
            <a key={p.id} href={p.url} target="_blank" rel="noreferrer" className="photo-strip"><img src={p.url} alt="Proof of delivery" /></a>
          ))}
        </section>

        {ASSIGNABLE.includes(order.status) && (
          <section>
            <h4>Driver</h4>
            <div className="inline-controls">
              <select className="input" value={driverId} onChange={(e) => setDriverId(e.target.value)} aria-label="Driver">
                <option value="">Unassigned</option>
                {drivers.filter((d) => d.isActive).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select>
              <button className="btn btn-small" disabled={busy || String(driverId) === String(order.driverId ?? '')} onClick={assign}>Save</button>
            </div>
          </section>
        )}

        {RESCHEDULABLE.includes(order.status) && (
          <section>
            <h4>Reschedule</h4>
            <DeliveryWindowPicker date={slot.date} windowStart={slot.windowStart}
                                  onChange={(date, windowStart) => setSlot({ date, windowStart })} />
            <button className="btn btn-small" disabled={busy || !slot.date} onClick={reschedule}>Move delivery</button>
          </section>
        )}

        {RESCHEDULABLE.includes(order.status) && (
          <section>
            <h4>Cancel order</h4>
            <Field label="Reason" name={`cancel-${order.orderNumber}`} value={reason} maxLength={200}
                   onChange={(e) => setReason(e.target.value)} placeholder="Customer called to cancel" />
            <button className="btn btn-small btn-danger" disabled={busy} onClick={cancel}>Cancel order</button>
          </section>
        )}
      </div>

      <Alert kind={message.kind}>{message.text}</Alert>

      <h4>History</h4>
      {!detail ? <Loading /> : (
        <ul className="history">
          {detail.history.map((h, i) => (
            <li key={i}>
              <span className="muted">{formatDateTime(h.at)}</span> {h.from ? `${h.from} → ` : ''}<strong>{h.to}</strong>
              {h.by && <> by {h.by}</>}{h.note && <> - {h.note}</>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function DispatchDashboard() {
  const config = useConfig();
  const today = storeToday(config?.timezone);
  const [day, setDay] = useState(today);
  const [filter, setFilter] = useState('all');
  const [openOrder, setOpenOrder] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState({});
  const { data, error, loading, refresh } = usePolling(() => api.board(day), 10000, [day]);
  const board = data?.date === day ? data : null;

  const reoptimize = async () => {
    setBusy(true);
    setMessage({});
    try {
      await api.reoptimize(day);
      await refresh();
      setMessage({ kind: 'info', text: 'Routes re-optimized: stops were regrouped so each driver has addresses close together.' });
    } catch (e) {
      setMessage({ kind: 'error', text: e.message });
    } finally {
      setBusy(false);
    }
  };

  const colorOf = (driverId) => {
    const idx = board?.drivers.findIndex((d) => d.id === driverId) ?? -1;
    return idx >= 0 ? DRIVER_COLORS[idx % DRIVER_COLORS.length] : undefined;
  };

  const routes = board
    ? board.drivers.map((d) => ({
        key: d.id,
        label: d.name,
        color: colorOf(d.id),
        stops: board.orders
          .filter((o) => o.driverId === d.id && o.routePosition && !FINAL.includes(o.status) && o.status !== 'Not Delivered')
          .sort((a, b) => a.routePosition - b.routePosition)
          .map((o) => ({ orderNumber: o.orderNumber, customerName: o.customer.name, address: o.address, lat: o.lat, lng: o.lng, position: o.routePosition, status: o.status })),
      }))
    : [];

  const orders = board?.orders.filter((o) => filter === 'all' || o.status === filter) ?? [];

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Dispatch</h1>
          <p className="muted">{formatDay(day)} · refreshes every 10 seconds</p>
          <DayPicker value={day} onChange={(d) => { setDay(d); setOpenOrder(null); }} today={today} />
        </div>
        <div className="button-row">
          <button className="btn btn-primary" onClick={reoptimize} disabled={busy}>{busy ? 'Working…' : '↻ Re-optimize routes'}</button>
          <button className="btn btn-ghost" onClick={refresh}>Refresh now</button>
          <Link className="btn btn-ghost" to="/dispatch/drivers">Manage drivers</Link>
        </div>
      </div>

      <Alert kind={message.kind}>{message.text}</Alert>
      {loading && <Loading>Loading dispatch board…</Loading>}
      <Alert>{error?.message}</Alert>

      {board && (
        <>
          <section className="status-tiles" aria-label="Order status counts">
            {STATUSES.map((s) => (
              <button key={s} className={`status-tile ${filter === s ? 'status-tile-active' : ''}`}
                      onClick={() => setFilter(filter === s ? 'all' : s)} aria-pressed={filter === s}>
                <span className="status-tile-num">{board.counts[s] ?? 0}</span>
                <StatusBadge status={s} />
              </button>
            ))}
          </section>

          <h2 className="section-title">Drivers</h2>
          {board.drivers.length === 0 && <p className="muted">No active drivers. <Link to="/dispatch/drivers">Add a driver</Link> to start assigning orders.</p>}
          <div className="driver-grid">
            {board.drivers.map((d) => (
              <div key={d.id} className="card driver-card" style={{ borderTopColor: colorOf(d.id) }}>
                <h3>{d.name} {!d.isActive && <span className="muted">(inactive)</span>}</h3>
                <div className="driver-stats">
                  <span><strong>{d.activeStops}</strong> active</span>
                  <span><strong>{d.delivered}</strong> delivered</span>
                  <span><strong>{d.route.distanceKm}</strong> km</span>
                </div>
              </div>
            ))}
          </div>

          <h2 className="section-title">Routes</h2>
          <RouteMap warehouse={board.warehouse} routes={routes} height={420} />

          <div className="section-head">
            <h2 className="section-title">Orders {filter !== 'all' && <>· {filter} <button className="link-button" onClick={() => setFilter('all')}>show all</button></>}</h2>
          </div>
          {orders.length === 0 ? <p className="muted">No orders.</p> : (
            <div className="card table-wrap">
              <table className="table">
                <thead>
                  <tr><th>Order</th><th>Window</th><th>Customer</th><th>Address</th><th>Driver</th><th>Stop</th><th>Total</th><th>Status</th><th /></tr>
                </thead>
                <tbody>
                  {orders.map((o) => (
                    <Fragment key={o.orderNumber}>
                      <tr className={openOrder === o.orderNumber ? 'row-open' : ''}>
                        <td><strong>{o.orderNumber}</strong></td>
                        <td>{o.delivery.label}</td>
                        <td>{o.customer.name}</td>
                        <td>{o.address}</td>
                        <td>{o.driverName ?? <span className="muted">-</span>}</td>
                        <td>{o.routePosition ?? <span className="muted">-</span>}</td>
                        <td>{formatPrice(o.total)}</td>
                        <td><StatusBadge status={o.status} /></td>
                        <td>
                          <button className="btn btn-small" aria-expanded={openOrder === o.orderNumber}
                                  onClick={() => setOpenOrder(openOrder === o.orderNumber ? null : o.orderNumber)}>
                            {openOrder === o.orderNumber ? 'Close' : 'Manage'}
                          </button>
                        </td>
                      </tr>
                      {openOrder === o.orderNumber && (
                        <tr className="panel-row">
                          <td colSpan={9}><OrderPanel order={o} drivers={board.drivers} onChanged={refresh} /></td>
                        </tr>
                      )}
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </>
  );
}
