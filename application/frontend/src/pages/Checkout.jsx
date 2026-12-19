import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../lib/api.js';
import { useAuth } from '../context/AuthContext.jsx';
import { useCart } from '../context/CartContext.jsx';
import { AddressFields, Alert, DeliveryWindowPicker, Field, InvoiceSummary, Loading } from '../components/ui.jsx';
import { addressBody, addressRules, EMPTY_ADDRESS, rules, serverFieldErrors, validate } from '../lib/validation.js';
import { formatPrice } from '../utils/format.js';

const CONTACT_RULES = { name: rules.name, email: rules.email, phone: rules.phone, notes: rules.notes };

export default function Checkout() {
  const { user } = useAuth();
  const { cartId, lines, canCheckout, loading, refresh, forget } = useCart();
  const navigate = useNavigate();
  const isCustomer = user?.role === 'customer';

  const [form, setForm] = useState({ name: '', email: '', phone: '', notes: '' });
  const [address, setAddress] = useState(EMPTY_ADDRESS);
  const [slot, setSlot] = useState({ date: '', windowStart: '' });
  const [saveAddress, setSaveAddress] = useState(true);
  const [codeInput, setCodeInput] = useState('');
  const [appliedCode, setAppliedCode] = useState(null);
  const [invoice, setInvoice] = useState(null);
  const [codeMessage, setCodeMessage] = useState('');
  const [errors, setErrors] = useState({});
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Prefill from the customer's account.
  useEffect(() => {
    if (!isCustomer) return;
    api.account().then((a) => {
      setForm((f) => ({ ...f, name: a.name ?? '', email: a.email ?? '', phone: a.phone ?? '' }));
      if (a.address) setAddress({ ...EMPTY_ADDRESS, ...a.address, unit: a.address.unit ?? '' });
    }).catch(() => {});
  }, [isCustomer]);

  const loadQuote = useCallback(async (code) => {
    if (!cartId) return null;
    const q = await api.quote(cartId, code);
    setInvoice(q);
    return q;
  }, [cartId]);

  // Re-price whenever the cart changes.
  useEffect(() => {
    loadQuote(appliedCode).catch((e) => {
      if (appliedCode) {
        setAppliedCode(null);
        setCodeMessage(e.message);
        loadQuote(null).catch(() => {});
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadQuote, lines]);

  if (user && !isCustomer) {
    return <Alert>Staff accounts can't place orders. Sign out to order as a guest.</Alert>;
  }
  if (loading) return <Loading>Loading your cart…</Loading>;
  if (lines.length === 0) {
    return (
      <div className="empty-state">
        <h1>Nothing to check out</h1>
        <Link to="/" className="btn btn-primary">Back to the catalog</Link>
      </div>
    );
  }

  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }));

  const applyCode = async () => {
    setCodeMessage('');
    const code = codeInput.trim().toUpperCase();
    const problem = rules.discountCode(code);
    if (problem) return setErrors((x) => ({ ...x, discountCode: problem }));
    setErrors((x) => ({ ...x, discountCode: undefined }));
    if (!code) {
      setAppliedCode(null);
      return loadQuote(null);
    }
    try {
      const q = await loadQuote(code);
      setAppliedCode(code);
      setCodeMessage(`Code applied: you save ${formatPrice(q.discountAmount)}.`);
    } catch (e) {
      setErrors((x) => ({ ...x, discountCode: e.message }));
    }
  };

  const removeCode = () => {
    setAppliedCode(null);
    setCodeInput('');
    setCodeMessage('');
    loadQuote(null).catch(() => {});
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    const found = {
      ...validate(form, CONTACT_RULES),
      ...validate(address, addressRules),
      ...(slot.date && slot.windowStart ? {} : { windowStart: 'Choose a delivery window.' }),
    };
    setErrors(found);
    if (Object.keys(found).length) {
      setError('Please fix the highlighted fields.');
      return;
    }
    setSubmitting(true);
    try {
      const result = await api.placeOrder({
        cartId,
        customer: { name: form.name.trim(), email: form.email.trim(), phone: form.phone.trim() },
        address: addressBody(address),
        notes: form.notes.trim(),
        deliveryDate: slot.date,
        windowStart: slot.windowStart,
        discountCode: appliedCode,
      });
      if (isCustomer && saveAddress) api.updateAccount({ address: addressBody(address) }).catch(() => {});
      forget();
      navigate(`/order-confirmation/${result.orderNumber}`, { replace: true, state: { order: result } });
    } catch (err) {
      setErrors(serverFieldErrors(err));
      setError(err.message);
      if (err.status === 409) refresh();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      <h1>{isCustomer ? 'Checkout' : 'Guest checkout'}</h1>
      {!user && (
        <p className="muted">
          Have an account? <Link to="/login" state={{ from: '/checkout' }}>Sign in</Link> to use your saved address.
        </p>
      )}
      <div className="two-col">
        <form className="card form" onSubmit={handleSubmit} noValidate>
          <h2>Contact</h2>
          <Field label="Full name" name="name" value={form.name} onChange={set('name')} error={errors.name}
                 autoComplete="name" maxLength={100} required />
          <div className="form-row">
            <Field label="Email" name="email" type="email" value={form.email} onChange={set('email')} error={errors.email}
                   autoComplete="email" maxLength={254} required hint="We'll send your order confirmation here." />
            <Field label="Phone" name="phone" type="tel" value={form.phone} onChange={set('phone')} error={errors.phone}
                   autoComplete="tel" maxLength={20} placeholder="404-555-0100" required />
          </div>

          <h2>Delivery address</h2>
          <AddressFields value={address} onChange={setAddress} errors={errors} />
          {isCustomer && (
            <label className="check-label">
              <input type="checkbox" checked={saveAddress} onChange={(e) => setSaveAddress(e.target.checked)} />
              Save this address to my account
            </label>
          )}
          <Field as="textarea" label="Delivery notes" name="notes" rows={3} value={form.notes} onChange={set('notes')}
                 error={errors.notes} maxLength={500} optional placeholder="Loading dock, gate code, etc." />

          <h2>Delivery time</h2>
          <DeliveryWindowPicker date={slot.date} windowStart={slot.windowStart} errors={errors}
                                onChange={(date, windowStart) => setSlot({ date, windowStart })} />

          <h2>Payment</h2>
          <div className="alert alert-info">
            Payment is mocked in this proof of concept. No card details are collected and nothing is charged.
          </div>

          <Alert>{error}</Alert>

          <button className="btn btn-primary btn-large" disabled={submitting || !canCheckout}>
            {submitting ? 'Placing order…' : `Place order · ${formatPrice(invoice?.total ?? 0)}`}
          </button>
        </form>

        <aside className="card summary">
          <h2>Your items</h2>
          <ul className="mini-list">
            {lines.map((l) => (
              <li key={l.productId}>
                <span>{l.quantity} × {l.name}</span>
                <span>{formatPrice(l.lineTotal)}</span>
              </li>
            ))}
          </ul>

          <div className="discount-box">
            {appliedCode ? (
              <p className="discount-applied">
                <code>{appliedCode}</code> applied{' '}
                <button type="button" className="link-button" onClick={removeCode}>Remove</button>
              </p>
            ) : (
              <div className="discount-form">
                <Field label="Discount code" name="discountCode" value={codeInput} error={errors.discountCode}
                       onChange={(e) => setCodeInput(e.target.value)} maxLength={32} autoComplete="off"
                       onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); applyCode(); } }} />
                <button type="button" className="btn btn-ghost" onClick={applyCode}>Apply</button>
              </div>
            )}
            {codeMessage && <small className={appliedCode ? 'muted' : 'field-error'}>{codeMessage}</small>}
          </div>

          {invoice ? <InvoiceSummary invoice={invoice} /> : <Loading>Calculating total…</Loading>}
        </aside>
      </div>
    </>
  );
}
