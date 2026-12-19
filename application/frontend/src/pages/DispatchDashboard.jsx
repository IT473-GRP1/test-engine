import { useState } from 'react';
import { api, ORDER_STATUSES } from '../api/index.js';
import { useAuth } from '../context/AuthContext.jsx';
import usePolling from '../components/usePolling.js';
import StatusBadge from '../components/StatusBadge.jsx';
import RouteMap, { DRIVER_COLORS } from '../components/RouteMap.jsx';
import { formatDateTime, formatPrice } from '../utils/format.js';

const COLUMNS = ['Pending', ...ORDER_STATUSES];

export default function DispatchDashboard() {
  const { token } = useAuth();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const { data, error, loading, refresh } = usePolling(() => api.getDispatchBoard(token), 5000, [token]);

  const reoptimize = async () => {
    setBusy(true);
    setMessage('');
    try {
      await api.reoptimizeRoutes(token);
      await refresh();
      setMessage('Routes re-optimized.');
    } catch (e) {
      setMessage(e.message);
    } finally {
      setBusy(false);
    }
  };

  const resetDemo = async () => {
    await api.resetDemo();
    window.location.reload();
  };

  const routes = data
    ? data.drivers.map((d, idx) => ({
        key: d.id,
        label: d.name,
        color: DRIVER_COLORS[idx % DRIVER_COLORS.length],
        stops: data.orders
          .filter((o) => o.driverId === d.id && o.status !== 'Delivered' && o.routePosition)
          .sort((a, b) => a.routePosition - b.routePosition)
          .map((o) => ({
            orderNumber: o.orderNumber,
            customerName: o.customer.name,
            address: o.address,
            lat: o.lat,
            lng: o.lng,
            position: o.routePosition,
            status: o.status,
          })),
      }))
    : [];

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Dispatch dashboard</h1>
          <p className="muted">Auto-refreshes every 5 seconds. Routing and assignment are handled by the backend.</p>
        </div>
        <div className="button-row">
          <button className="btn btn-primary" onClick={reoptimize} disabled={busy}>
            {busy ? 'Working…' : '↻ Re-optimize routes'}
          </button>
          <button className="btn btn-ghost" onClick={refresh}>Refresh now</button>
        </div>
      </div>

      {message && <p className="alert alert-info">{message}</p>}
      {loading && <p className="muted">Loading dispatch board…</p>}
      {error && <p className="alert alert-error">{error.message}</p>}

      {data && (
        <>
          <section className="status-tiles" aria-label="Order status counts">
            {COLUMNS.map((s) => (
              <div key={s} className="status-tile">
                <span className="status-tile-num">{data.counts[s] ?? 0}</span>
                <StatusBadge status={s} />
              </div>
            ))}
          </section>

          <h2 className="section-title">Drivers</h2>
          <div className="driver-grid">
            {data.drivers.map((d, idx) => (
              <div key={d.id} className="card driver-card" style={{ borderTopColor: DRIVER_COLORS[idx % DRIVER_COLORS.length] }}>
                <h3>{d.name}</h3>
                <div className="driver-stats">
                  <span><strong>{d.activeStops}</strong> active</span>
                  <span><strong>{d.delivered}</strong> delivered</span>
                  <span><strong>{d.route.distanceKm}</strong> km</span>
                </div>
              </div>
            ))}
          </div>

          <h2 className="section-title">Live routes</h2>
          <RouteMap warehouse={data.warehouse} routes={routes} height={420} />

          <h2 className="section-title">All orders</h2>
          <div className="card table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Order</th>
                  <th>Placed</th>
                  <th>Customer</th>
                  <th>Address</th>
                  <th>Driver</th>
                  <th>Stop</th>
                  <th>Total</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {data.orders.map((o) => (
                  <tr key={o.orderNumber}>
                    <td><strong>{o.orderNumber}</strong></td>
                    <td>{formatDateTime(o.createdAt)}</td>
                    <td>{o.customer.name}</td>
                    <td>{o.address}</td>
                    <td>{o.driverName ?? <span className="muted">-</span>}</td>
                    <td>{o.routePosition ?? <span className="muted">-</span>}</td>
                    <td>{formatPrice(o.total)}</td>
                    <td><StatusBadge status={o.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <p className="muted reset-row">
            Demo tools: <button className="link-button" onClick={resetDemo}>Reset demo data</button>
          </p>
        </>
      )}
    </>
  );
}
