import { useCallback, useEffect, useState } from 'react';
import { api } from '../lib/api.js';
import { Alert, Field, Loading } from '../components/ui.jsx';
import { rules, serverFieldErrors, validate } from '../lib/validation.js';
import { formatDateTime, formatPrice } from '../utils/format.js';

const EMPTY = { code: '', description: '', kind: 'percent', value: '', minSubtotal: '0', startsAt: '', expiresAt: '', maxUses: '', isActive: true };
const MONEY = /^\d{1,6}(\.\d{1,2})?$/;

const RULES = {
  code: (v) => (v.trim() ? rules.discountCode(v) : 'Code is required.'),
  description: (v) => (v.length > 200 ? 'Description must be at most 200 characters.' : /[<>]/.test(v) ? "Description can't contain < or >." : null),
  value: (v, all) => {
    if (!MONEY.test(v.trim()) || Number(v) <= 0) return 'Value must be a positive number.';
    return all.kind === 'percent' && Number(v) > 100 ? "A percent discount can't be more than 100." : null;
  },
  minSubtotal: (v) => (MONEY.test(String(v).trim()) ? null : 'Minimum order must be an amount like 50 or 0.'),
  maxUses: (v) => (!v || (/^\d{1,7}$/.test(v.trim()) && Number(v) >= 1) ? null : 'Usage limit must be a whole number of at least 1.'),
  expiresAt: (v, all) => (v && all.startsAt && new Date(v) <= new Date(all.startsAt) ? 'Expiry must be after the start.' : null),
};

// <input type="datetime-local"> gives local time without a zone; the API wants an ISO timestamp with one.
const toIso = (local) => (local ? new Date(local).toISOString() : null);

function describe(c) {
  const amount = c.kind === 'percent' ? `${c.value}% off` : `${formatPrice(c.value)} off`;
  return c.minSubtotal > 0 ? `${amount} orders of ${formatPrice(c.minSubtotal)}+` : amount;
}

function status(c) {
  const now = Date.now();
  if (!c.isActive) return 'Off';
  if (c.expiresAt && new Date(c.expiresAt) <= now) return 'Expired';
  if (c.startsAt && new Date(c.startsAt) > now) return 'Scheduled';
  if (c.maxUses && c.timesUsed >= c.maxUses) return 'Used up';
  return 'Live';
}

function CreateForm({ onCreated }) {
  const [form, setForm] = useState(EMPTY);
  const [errors, setErrors] = useState({});
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    const found = validate(form, RULES);
    setErrors(found);
    setError('');
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      await api.createDiscount({
        code: form.code.trim().toUpperCase(),
        description: form.description.trim(),
        kind: form.kind,
        value: form.value.trim(),
        minSubtotal: String(form.minSubtotal).trim() || '0',
        startsAt: toIso(form.startsAt),
        expiresAt: toIso(form.expiresAt),
        maxUses: form.maxUses ? Number(form.maxUses) : null,
        isActive: form.isActive,
      });
      setForm(EMPTY);
      onCreated();
    } catch (err) {
      setErrors(serverFieldErrors(err));
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="card form" onSubmit={submit} noValidate>
      <h2>New discount code</h2>
      <div className="form-row form-row-3">
        <Field label="Code" name="code" value={form.code} onChange={set('code')} error={errors.code} maxLength={32}
               placeholder="SPRING-15" autoComplete="off" required />
        <Field as="select" label="Type" name="kind" value={form.kind} onChange={set('kind')}>
          <option value="percent">Percent off</option>
          <option value="amount">Dollar amount off</option>
        </Field>
        <Field label={form.kind === 'percent' ? 'Percent' : 'Amount ($)'} name="value" inputMode="decimal" value={form.value}
               onChange={set('value')} error={errors.value} required />
      </div>
      <Field label="Description" name="description" value={form.description} onChange={set('description')}
             error={errors.description} maxLength={200} optional />
      <div className="form-row form-row-3">
        <Field label="Minimum order ($)" name="minSubtotal" inputMode="decimal" value={form.minSubtotal} onChange={set('minSubtotal')} error={errors.minSubtotal} />
        <Field label="Starts" name="startsAt" type="datetime-local" value={form.startsAt} onChange={set('startsAt')} optional />
        <Field label="Expires" name="expiresAt" type="datetime-local" value={form.expiresAt} onChange={set('expiresAt')} error={errors.expiresAt} optional />
      </div>
      <div className="form-row">
        <Field label="Usage limit" name="maxUses" inputMode="numeric" value={form.maxUses} onChange={set('maxUses')}
               error={errors.maxUses} optional hint="Total number of orders that can use it." />
        <label className="check-label"><input type="checkbox" checked={form.isActive} onChange={set('isActive')} /> Active</label>
      </div>
      <Alert>{error}</Alert>
      <button className="btn btn-primary" disabled={busy}>{busy ? 'Saving…' : 'Create code'}</button>
    </form>
  );
}

export default function AdminDiscounts() {
  const [codes, setCodes] = useState(null);
  const [error, setError] = useState('');
  const load = useCallback(() => api.discounts().then(setCodes).catch((e) => setError(e.message)), []);
  useEffect(() => { load(); }, [load]);

  const toggle = async (c) => {
    setError('');
    try {
      await api.updateDiscount(c.id, { isActive: !c.isActive });
      load();
    } catch (e) {
      setError(e.message);
    }
  };

  return (
    <>
      <h1>Discount codes</h1>
      <p className="muted">Discounts come off the subtotal before 7% tax. The delivery fee is never discounted.</p>
      <Alert>{error}</Alert>
      <div className="stack">
        <CreateForm onCreated={load} />
        {!codes ? <Loading /> : (
          <div className="card table-wrap">
            <table className="table">
              <thead><tr><th>Code</th><th>Discount</th><th>Valid</th><th>Used</th><th>Status</th><th /></tr></thead>
              <tbody>
                {codes.length === 0 && <tr><td colSpan={6} className="muted">No discount codes yet.</td></tr>}
                {codes.map((c) => (
                  <tr key={c.id} className={status(c) === 'Live' ? '' : 'row-muted'}>
                    <td><code>{c.code}</code>{c.description && <><br /><span className="muted">{c.description}</span></>}</td>
                    <td>{describe(c)}</td>
                    <td>{c.startsAt ? formatDateTime(c.startsAt) : 'Now'} – {c.expiresAt ? formatDateTime(c.expiresAt) : 'no expiry'}</td>
                    <td>{c.timesUsed}{c.maxUses ? ` / ${c.maxUses}` : ''}</td>
                    <td>{status(c)}</td>
                    <td><button className="btn btn-small btn-ghost" onClick={() => toggle(c)}>{c.isActive ? 'Turn off' : 'Turn on'}</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}
