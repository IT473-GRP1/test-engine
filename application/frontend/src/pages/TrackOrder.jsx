import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../lib/api.js';
import OrderProgress from '../components/OrderProgress.jsx';
import OrderLines from '../components/OrderLines.jsx';
import { Alert, Field, InvoiceSummary } from '../components/ui.jsx';
import { rules, validate } from '../lib/validation.js';

const ORDER_NUMBER = /^FF-\d{5,10}$/i;

export default function TrackOrder() {
  const [params] = useSearchParams();
  const [orderNumber, setOrderNumber] = useState(params.get('order') ?? '');
  const [email, setEmail] = useState(params.get('email') ?? '');
  const [errors, setErrors] = useState({});
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const lookup = async (num = orderNumber, mail = email) => {
    const found = validate({ num, mail }, {
      num: (v) => (ORDER_NUMBER.test(v.trim()) ? null : 'Order numbers look like FF-00001.'),
      mail: rules.email,
    });
    setErrors(found);
    if (Object.keys(found).length) return;
    setError('');
    setLoading(true);
    try {
      setResult(await api.track(num.trim().toUpperCase(), mail.trim()));
    } catch (e) {
      setResult(null);
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (params.get('order') && params.get('email')) lookup(params.get('order'), params.get('email'));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <>
      <h1>Track your order</h1>
      <form className="card form inline-form" noValidate onSubmit={(e) => { e.preventDefault(); lookup(); }}>
        <Field label="Order number" name="orderNumber" value={orderNumber} error={errors.num} maxLength={20}
               onChange={(e) => setOrderNumber(e.target.value)} placeholder="FF-00001" required />
        <Field label="Email used at checkout" name="email" type="email" value={email} error={errors.mail} maxLength={254}
               onChange={(e) => setEmail(e.target.value)} required />
        <button className="btn btn-primary" disabled={loading}>{loading ? 'Looking up…' : 'Track order'}</button>
      </form>

      <Alert>{error}</Alert>

      {result && (
        <div className="card tracking">
          <OrderProgress order={result} photoUrl={result.photoUrl} />
          <p><strong>Delivering to:</strong> {result.address}</p>
          <OrderLines lines={result.lines} />
          <InvoiceSummary invoice={result.invoice} />
        </div>
      )}
    </>
  );
}
