import { useState } from 'react';
import { api } from '../lib/api.js';
import { useAuth } from '../context/AuthContext.jsx';
import usePolling from '../components/usePolling.js';
import StatusBadge from '../components/StatusBadge.jsx';
import RouteMap from '../components/RouteMap.jsx';
import { Alert, DayPicker, Field, Loading, useConfig } from '../components/ui.jsx';
import { formatDateTime, formatDay, storeToday } from '../utils/format.js';

const NEXT = { Assigned: 'Picked Up', 'Picked Up': 'Out for Delivery', 'Out for Delivery': 'Delivered' };
const IN_TRANSIT = ['Picked Up', 'Out for Delivery'];
const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp'];

function NotDeliveredForm({ ticket, reasons, onDone, onCancel }) {
  const [reason, setReason] = useState('');
  const [note, setNote] = useState('');
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    const found = {};
    if (!reason) found.reason = 'Choose a reason.';
    if (reason === 'other' && !note.trim()) found.note = 'Please describe what happened.';
    if (note.length > 500) found.note = 'Notes must be at most 500 characters.';
    if (/[<>]/.test(note)) found.note = "Notes can't contain < or >.";
    setErrors(found);
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      await api.notDelivered(ticket.orderNumber, reason, note.trim());
      onDone();
    } catch (err) {
      setErrors({ form: err.message });
      setBusy(false);
    }
  };

  return (
    <form className="form not-delivered-form" onSubmit={submit} noValidate>
      <Field as="select" label="Why couldn't it be delivered?" name={`reason-${ticket.orderNumber}`} value={reason}
             onChange={(e) => setReason(e.target.value)} error={errors.reason} required>
        <option value="">Choose a reason…</option>
        {reasons.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
      </Field>
      <Field as="textarea" label="Details" name={`note-${ticket.orderNumber}`} rows={2} value={note} maxLength={500}
             onChange={(e) => setNote(e.target.value)} error={errors.note} optional={reason !== 'other'} />
      <Alert>{errors.form}</Alert>
      <div className="button-row">
        <button className="btn btn-danger" disabled={busy}>{busy ? 'Saving…' : 'Mark not delivered'}</button>
        <button type="button" className="btn btn-ghost" onClick={onCancel}>Back</button>
      </div>
    </form>
  );
}

function PhotoUpload({ ticket, maxBytes, onDone }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const upload = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    setError('');
    if (!PHOTO_TYPES.includes(file.type)) return setError('Choose a JPEG, PNG or WebP photo.');
    if (maxBytes && file.size > maxBytes) return setError(`Photos must be under ${Math.round(maxBytes / 1048576)} MB.`);
    setBusy(true);
    try {
      await api.uploadPhoto(ticket.orderNumber, file);
      onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="photo-upload">
      <label className={`btn btn-ghost ${busy ? 'btn-disabled' : ''}`}>
        📷 {busy ? 'Uploading…' : ticket.photos.length ? 'Add another photo' : 'Proof of delivery photo'}
        <input type="file" accept={PHOTO_TYPES.join(',')} capture="environment" onChange={upload} disabled={busy} hidden />
      </label>
      {error && <small className="field-error" role="alert">{error}</small>}
    </div>
  );
}

function Ticket({ ticket, reasons, maxBytes, onAdvance, onChanged, busy }) {
  const [showNotDelivered, setShowNotDelivered] = useState(false);
  const next = NEXT[ticket.status];
  const finished = ticket.status === 'Delivered' || ticket.status === 'Not Delivered';
  const canPhoto = ticket.status === 'Out for Delivery' || ticket.status === 'Delivered';

  return (
    <article className={`card ticket ${finished ? 'ticket-done' : ''}`}>
      <header className="ticket-head">
        <div className="ticket-stop">{ticket.status === 'Delivered' ? '✓' : ticket.status === 'Not Delivered' ? '!' : ticket.routePosition}</div>
        <div className="ticket-title">
          <h3>{ticket.customer.name}</h3>
          <span className="muted">Order {ticket.orderNumber} · window {ticket.delivery.label}</span>
        </div>
        <StatusBadge status={ticket.status} />
      </header>

      <div className="ticket-grid">
        <div>
          <h4>Deliver to</h4>
          <p>{ticket.address}</p>
          <a className="btn btn-small btn-ghost" target="_blank" rel="noreferrer"
             href={`https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(ticket.address)}`}>Open in Maps ↗</a>
        </div>
        <div>
          <h4>Contact</h4>
          <p><a href={`tel:${ticket.customer.phone}`}>{ticket.customer.phone}</a></p>
          {ticket.notes && <p className="ticket-notes"><strong>Notes:</strong> {ticket.notes}</p>}
        </div>
      </div>

      <h4>Items</h4>
      <ul className="mini-list">
        {ticket.lines.map((l) => (
          <li key={l.productId}><span>{l.quantity} × {l.name} <span className="muted">({l.unit})</span></span></li>
        ))}
      </ul>

      {ticket.notDelivered && (
        <p className="alert alert-error">
          Not delivered: {ticket.notDelivered.reasonLabel}{ticket.notDelivered.note && ` - ${ticket.notDelivered.note}`}
        </p>
      )}

      {ticket.photos.length > 0 && (
        <div className="photo-strip">
          {ticket.photos.map((p) => (
            p.url
              ? <a key={p.id} href={p.url} target="_blank" rel="noreferrer"><img src={p.url} alt={`Proof photo ${formatDateTime(p.uploadedAt)}`} /></a>
              : <span key={p.id} className="photo-pending">{p.status === 'failed' ? 'Photo failed' : 'Processing…'}</span>
          ))}
        </div>
      )}

      {showNotDelivered ? (
        <NotDeliveredForm ticket={ticket} reasons={reasons} onCancel={() => setShowNotDelivered(false)}
                          onDone={() => { setShowNotDelivered(false); onChanged(); }} />
      ) : (
        <footer className="ticket-foot">
          {canPhoto && <PhotoUpload ticket={ticket} maxBytes={maxBytes} onDone={onChanged} />}
          <div className="button-row">
            {IN_TRANSIT.includes(ticket.status) && reasons.length > 0 && (
              <button className="btn btn-ghost danger-text" disabled={busy} onClick={() => setShowNotDelivered(true)}>Not delivered…</button>
            )}
            {next && (
              <button className="btn btn-primary" disabled={busy} onClick={() => onAdvance(ticket.orderNumber, next)}>
                Mark as {next}
              </button>
            )}
          </div>
        </footer>
      )}
    </article>
  );
}

export default function DriverTickets() {
  const { user } = useAuth();
  const config = useConfig();
  const today = storeToday(config?.timezone);
  const [day, setDay] = useState(today);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState('');
  const { data, error, loading, refresh } = usePolling(() => api.tickets(day), 15000, [day]);

  const advance = async (orderNumber, status) => {
    if (status === 'Delivered' && !window.confirm(`Mark order ${orderNumber} as delivered?`)) return;
    setBusy(true);
    setActionError('');
    try {
      await api.setStatus(orderNumber, status);
      await refresh();
    } catch (e) {
      setActionError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const tickets = data?.date === day ? data.tickets : [];
  const active = tickets.filter((t) => NEXT[t.status]);
  const finished = tickets.filter((t) => !NEXT[t.status]);
  const ticketProps = { reasons: config?.notDeliveredReasons ?? [], maxBytes: config?.maxPhotoBytes, onAdvance: advance, onChanged: refresh, busy };

  const routes = data
    ? [{
        key: 'me',
        label: 'Your route',
        stops: active.filter((t) => t.routePosition).map((t) => ({
          orderNumber: t.orderNumber, customerName: t.customer.name, address: t.address,
          lat: t.lat, lng: t.lng, position: t.routePosition, status: t.status,
        })),
      }]
    : [];

  return (
    <>
      <div className="page-head">
        <div>
          <h1>My deliveries</h1>
          <p className="muted">Signed in as {user.name} · {formatDay(day)}</p>
          <DayPicker value={day} onChange={setDay} today={today} />
        </div>
        {data && (
          <div className="stat-row">
            <div className="stat"><span className="stat-num">{data.summary.stops}</span><span>stops left</span></div>
            <div className="stat"><span className="stat-num">{data.summary.distanceKm}</span><span>km route</span></div>
            <div className="stat"><span className="stat-num">{finished.filter((t) => t.status === 'Delivered').length}</span><span>delivered</span></div>
          </div>
        )}
      </div>

      {loading && <Loading>Loading your tickets…</Loading>}
      <Alert>{error?.message}</Alert>
      <Alert>{actionError}</Alert>

      {data && active.length === 0 && (
        <div className="card empty-state">
          <h2>All caught up 🎉</h2>
          <p className="muted">No deliveries are waiting for this day. New tickets appear here automatically.</p>
        </div>
      )}

      {data && active.length > 0 && (
        <>
          <RouteMap warehouse={data.warehouse} routes={routes} height={300} />
          <h2 className="section-title">Route order (stops are grouped by delivery window)</h2>
          <div className="ticket-list">
            {active.map((t) => <Ticket key={t.orderNumber} ticket={t} {...ticketProps} />)}
          </div>
        </>
      )}

      {finished.length > 0 && (
        <>
          <h2 className="section-title">Finished</h2>
          <div className="ticket-list">
            {finished.map((t) => <Ticket key={t.orderNumber} ticket={t} {...ticketProps} />)}
          </div>
        </>
      )}
    </>
  );
}
