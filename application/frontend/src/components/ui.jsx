import { useEffect, useState } from 'react';
import { api, getConfig } from '../lib/api.js';
import { US_STATES } from '../lib/validation.js';
import { formatPercent, formatPrice } from '../utils/format.js';

// Labelled input with its validation message. Pass `as="select"` or `as="textarea"` for those.
export function Field({ label, error, hint, as: Tag = 'input', id, children, optional, className = '', ...props }) {
  const fieldId = id ?? `f-${props.name}`;
  return (
    <label htmlFor={fieldId} className={className}>
      <span>
        {label} {optional && <span className="muted">(optional)</span>}
      </span>
      <Tag
        id={fieldId}
        className={`input ${error ? 'input-invalid' : ''}`}
        aria-invalid={error ? 'true' : undefined}
        aria-describedby={error ? `${fieldId}-err` : undefined}
        {...props}
      >
        {children}
      </Tag>
      {hint && !error && <small className="muted">{hint}</small>}
      {error && (
        <small id={`${fieldId}-err`} className="field-error">
          {error}
        </small>
      )}
    </label>
  );
}

export function Alert({ kind = 'error', children }) {
  if (!children) return null;
  return (
    <p className={`alert alert-${kind}`} role={kind === 'error' ? 'alert' : 'status'}>
      {children}
    </p>
  );
}

// Street / unit / city / state / ZIP inputs bound to an address object.
export function AddressFields({ value, onChange, errors = {}, prefix = '' }) {
  const set = (field) => (e) => onChange({ ...value, [field]: e.target.value });
  return (
    <>
      <div className="form-row form-row-wide">
        <Field label="Street address" name={`${prefix}street`} value={value.street} onChange={set('street')}
               error={errors.street} autoComplete="address-line1" maxLength={120} placeholder="123 Main St" required />
        <Field label="Unit / suite" name={`${prefix}unit`} value={value.unit ?? ''} onChange={set('unit')}
               error={errors.unit} autoComplete="address-line2" maxLength={40} optional />
      </div>
      <div className="form-row form-row-3">
        <Field label="City" name={`${prefix}city`} value={value.city} onChange={set('city')} error={errors.city}
               autoComplete="address-level2" maxLength={60} required />
        <Field as="select" label="State" name={`${prefix}state`} value={value.state} onChange={set('state')}
               error={errors.state} autoComplete="address-level1">
          {US_STATES.map((s) => <option key={s} value={s}>{s}</option>)}
        </Field>
        <Field label="ZIP code" name={`${prefix}zip`} value={value.zip} onChange={set('zip')} error={errors.zip}
               autoComplete="postal-code" inputMode="numeric" maxLength={10} placeholder="30303" required />
      </div>
    </>
  );
}

// Subtotal, discount, tax and delivery fee, as calculated by the API.
export function InvoiceSummary({ invoice }) {
  if (!invoice) return null;
  return (
    <div className="invoice">
      <div className="summary-row"><span>Subtotal</span><span>{formatPrice(invoice.subtotal)}</span></div>
      {invoice.discountAmount > 0 && (
        <div className="summary-row discount-row">
          <span>Discount {invoice.discountCode && <code>{invoice.discountCode}</code>}</span>
          <span>−{formatPrice(invoice.discountAmount)}</span>
        </div>
      )}
      <div className="summary-row"><span>Tax ({formatPercent(invoice.taxRate)})</span><span>{formatPrice(invoice.taxAmount)}</span></div>
      <div className="summary-row"><span>Delivery fee</span><span>{formatPrice(invoice.deliveryFee)}</span></div>
      <div className="summary-row summary-total"><span>Total</span><span>{formatPrice(invoice.total)}</span></div>
    </div>
  );
}

// Loads bookable delivery days and lets the user pick a day and a one-hour window.
export function DeliveryWindowPicker({ date, windowStart, onChange, errors = {} }) {
  const [days, setDays] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.deliveryWindows()
      .then((d) => {
        setDays(d);
        if (d.length && !d.some((x) => x.date === date)) onChange(d[0].date, d[0].windows[0].start);
      })
      .catch((e) => setError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (error) return <Alert>{error}</Alert>;
  if (!days) return <p className="muted">Loading delivery times…</p>;
  if (!days.length) return <Alert>No delivery times are available right now.</Alert>;

  const day = days.find((d) => d.date === date) ?? days[0];
  return (
    <div className="window-picker">
      <Field as="select" label="Delivery date" name="deliveryDate" value={day.date} error={errors.deliveryDate}
             onChange={(e) => {
               const next = days.find((d) => d.date === e.target.value);
               onChange(next.date, next.windows[0].start);
             }}>
        {days.map((d) => <option key={d.date} value={d.date}>{d.label}</option>)}
      </Field>
      <fieldset className="window-grid">
        <legend>Delivery window <span className="muted">(Mon–Sat, 9 AM–7 PM Eastern)</span></legend>
        {day.windows.map((w) => (
          <label key={w.start} className={`window-option ${windowStart === w.start ? 'window-selected' : ''}`}>
            <input type="radio" name="windowStart" value={w.start} checked={windowStart === w.start}
                   onChange={() => onChange(day.date, w.start)} />
            {w.label}
          </label>
        ))}
      </fieldset>
      {errors.windowStart && <small className="field-error">{errors.windowStart}</small>}
    </div>
  );
}

export function Loading({ children = 'Loading…' }) {
  return <p className="muted" role="status">{children}</p>;
}

// Day selector for staff pages: previous / today / next plus a date input.
export function DayPicker({ value, onChange, today }) {
  const shift = (n) => {
    const [y, m, d] = value.split('-').map(Number);
    onChange(new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10));
  };
  return (
    <div className="day-picker" role="group" aria-label="Choose day">
      <button type="button" className="btn btn-small btn-ghost" onClick={() => shift(-1)} aria-label="Previous day">‹</button>
      <input type="date" className="input" value={value} required aria-label="Day"
             onChange={(e) => e.target.value && onChange(e.target.value)} />
      <button type="button" className="btn btn-small btn-ghost" onClick={() => shift(1)} aria-label="Next day">›</button>
      {value !== today && <button type="button" className="btn btn-small" onClick={() => onChange(today)}>Today</button>}
    </div>
  );
}

// Loads /api/config once (tax rate, delivery fee, not-delivered reasons, photo size limit).
export function useConfig() {
  const [config, setConfig] = useState(null);
  useEffect(() => {
    getConfig().then(setConfig).catch(() => {});
  }, []);
  return config;
}
