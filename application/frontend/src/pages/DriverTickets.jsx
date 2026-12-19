import { useState } from 'react';
import { api, ORDER_STATUSES } from '../api/index.js';
import { useAuth } from '../context/AuthContext.jsx';
import usePolling from '../components/usePolling.js';
import StatusBadge from '../components/StatusBadge.jsx';
import RouteMap from '../components/RouteMap.jsx';
import { formatDateTime, formatPrice } from '../utils/format.js';

function nextStatus(status) {
  const idx = ORDER_STATUSES.indexOf(status);
  return idx >= 0 && idx < ORDER_STATUSES.length - 1 ? ORDER_STATUSES[idx + 1] : null;
}

function Ticket({ ticket, onAdvance, busy }) {
  const next = nextStatus(ticket.status);
  const done = ticket.status === 'Delivered';

  return (
    <article className={`card ticket ${done ? 'ticket-done' : ''}`}>
      <header className="ticket-head">
        <div className="ticket-stop">{done ? '✓' : ticket.routePosition}</div>
        <div className="ticket-title">
          <h3>{ticket.customer.name}</h3>
          <span className="muted">
            Order {ticket.orderNumber} · {formatDateTime(ticket.createdAt)}
          </span>
        </div>
        <StatusBadge status={ticket.status} />
      </header>

      <div className="ticket-grid">
        <div>
          <h4>Deliver to</h4>
          <p>{ticket.address}</p>
          <a className="btn btn-small btn-ghost" target="_blank" rel="noreferrer"
             href={`https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(ticket.address)}`}>
            Open in Maps ↗
          </a>
        </div>
        <div>
          <h4>Contact</h4>
          <p>
            <a href={`tel:${ticket.customer.phone}`}>{ticket.customer.phone}</a>
          </p>
          {ticket.notes && (
            <p className="ticket-notes">
              <strong>Notes:</strong> {ticket.notes}
            </p>
          )}
        </div>
      </div>

      <h4>Items</h4>
      <ul className="mini-list">
        {ticket.lines.map((l) => (
          <li key={l.productId}>
            <span>
              {l.quantity} × {l.name} <span className="muted">({l.unit})</span>
            </span>
          </li>
        ))}
      </ul>

      <footer className="ticket-foot">
        <span className="muted">Order value {formatPrice(ticket.total)}</span>
        {next && (
          <button className="btn btn-primary" disabled={busy} onClick={() => onAdvance(ticket.orderNumber, next)}>
            Mark as {next}
          </button>
        )}
      </footer>
    </article>
  );
}

export default function DriverTickets() {
  const { user, token } = useAuth();
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState('');
  const { data, error, loading, refresh } = usePolling(() => api.getMyTickets(token), 5000, [token]);

  const advance = async (orderNumber, status) => {
    setBusy(true);
    setActionError('');
    try {
      await api.updateOrderStatus(token, orderNumber, status);
      await refresh();
    } catch (e) {
      setActionError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const active = data?.tickets.filter((t) => t.status !== 'Delivered') ?? [];
  const completed = data?.tickets.filter((t) => t.status === 'Delivered') ?? [];

  const routes = data
    ? [
        {
          key: 'me',
          label: 'Your route',
          stops: active.map((t) => ({
            orderNumber: t.orderNumber,
            customerName: t.customer.name,
            address: t.address,
            lat: t.lat,
            lng: t.lng,
            position: t.routePosition,
            status: t.status,
          })),
        },
      ]
    : [];

  return (
    <>
      <div className="page-head">
        <div>
          <h1>My deliveries</h1>
          <p className="muted">Signed in as {user.name}</p>
        </div>
        {data && (
          <div className="stat-row">
            <div className="stat"><span className="stat-num">{data.summary.stops}</span><span>stops left</span></div>
            <div className="stat"><span className="stat-num">{data.summary.distanceKm}</span><span>km route</span></div>
            <div className="stat"><span className="stat-num">{completed.length}</span><span>delivered</span></div>
          </div>
        )}
      </div>

      {loading && <p className="muted">Loading your tickets…</p>}
      {error && <p className="alert alert-error">{error.message}</p>}
      {actionError && <p className="alert alert-error">{actionError}</p>}

      {data && active.length === 0 && (
        <div className="card empty-state">
          <h2>All caught up 🎉</h2>
          <p className="muted">No deliveries are waiting. New tickets will appear here automatically.</p>
        </div>
      )}

      {data && active.length > 0 && (
        <>
          <RouteMap warehouse={data.warehouse} routes={routes} height={300} />
          <h2 className="section-title">Route order (set by dispatch)</h2>
          <div className="ticket-list">
            {active.map((t) => (
              <Ticket key={t.orderNumber} ticket={t} onAdvance={advance} busy={busy} />
            ))}
          </div>
        </>
      )}

      {completed.length > 0 && (
        <>
          <h2 className="section-title">Completed</h2>
          <div className="ticket-list">
            {completed.map((t) => (
              <Ticket key={t.orderNumber} ticket={t} onAdvance={advance} busy={busy} />
            ))}
          </div>
        </>
      )}
    </>
  );
}
