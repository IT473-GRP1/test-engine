import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../lib/api.js';
import { useAuth } from '../context/AuthContext.jsx';
import { AddressFields, Alert, Field, Loading } from '../components/ui.jsx';
import { addressBody, addressRules, EMPTY_ADDRESS, rules, serverFieldErrors, validate } from '../lib/validation.js';

function Profile({ account, onSaved }) {
  const [form, setForm] = useState({ fullName: account.name, email: account.email, phone: account.phone ?? '' });
  const [address, setAddress] = useState(account.address ? { ...EMPTY_ADDRESS, ...account.address, unit: account.address.unit ?? '' } : EMPTY_ADDRESS);
  const [hasAddress, setHasAddress] = useState(Boolean(account.address));
  const [errors, setErrors] = useState({});
  const [message, setMessage] = useState({});
  const [busy, setBusy] = useState(false);
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }));

  const save = async (e) => {
    e.preventDefault();
    const found = {
      ...validate(form, { fullName: rules.name, email: rules.email, phone: rules.phone }),
      ...(hasAddress ? validate(address, addressRules) : {}),
    };
    setErrors(found);
    setMessage({});
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      const updated = await api.updateAccount({
        fullName: form.fullName.trim(),
        email: form.email.trim(),
        phone: form.phone.trim(),
        address: hasAddress ? addressBody(address) : null,
      });
      onSaved(updated);
      setMessage({ kind: 'info', text: 'Your details were saved.' });
    } catch (err) {
      setErrors(serverFieldErrors(err));
      setMessage({ kind: 'error', text: err.message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="card form" onSubmit={save} noValidate>
      <h2>Profile</h2>
      <Field label="Full name" name="fullName" value={form.fullName} onChange={set('fullName')} error={errors.fullName}
             autoComplete="name" maxLength={100} required />
      <div className="form-row">
        <Field label="Email" name="email" type="email" value={form.email} onChange={set('email')} error={errors.email}
               autoComplete="email" maxLength={254} required />
        <Field label="Phone" name="phone" type="tel" value={form.phone} onChange={set('phone')} error={errors.phone}
               autoComplete="tel" maxLength={20} required />
      </div>
      <h3>Saved delivery address</h3>
      <label className="check-label">
        <input type="checkbox" checked={hasAddress} onChange={(e) => setHasAddress(e.target.checked)} />
        Use a saved address at checkout
      </label>
      {hasAddress && <AddressFields value={address} onChange={setAddress} errors={errors} />}
      <Alert kind={message.kind}>{message.text}</Alert>
      <button className="btn btn-primary" disabled={busy}>{busy ? 'Saving…' : 'Save changes'}</button>
    </form>
  );
}

function PasswordForm() {
  const { replaceToken } = useAuth();
  const [form, setForm] = useState({ current: '', next: '', confirm: '' });
  const [errors, setErrors] = useState({});
  const [message, setMessage] = useState({});
  const [busy, setBusy] = useState(false);
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }));

  const save = async (e) => {
    e.preventDefault();
    const found = validate(form, {
      current: rules.required('Current password'),
      next: rules.password,
      confirm: (v, all) => (v === all.next ? null : "Passwords don't match."),
    });
    setErrors(found);
    setMessage({});
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      const { token } = await api.changePassword(form.current, form.next);
      replaceToken(token);
      setForm({ current: '', next: '', confirm: '' });
      setMessage({ kind: 'info', text: 'Password changed. Other devices have been signed out.' });
    } catch (err) {
      setMessage({ kind: 'error', text: err.message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="card form" onSubmit={save} noValidate>
      <h2>Change password</h2>
      <Field label="Current password" name="current" type="password" value={form.current} onChange={set('current')}
             error={errors.current} autoComplete="current-password" maxLength={128} />
      <Field label="New password" name="next" type="password" value={form.next} onChange={set('next')} error={errors.next}
             autoComplete="new-password" maxLength={128} hint="At least 8 characters, with a letter and a number." />
      <Field label="Confirm new password" name="confirm" type="password" value={form.confirm} onChange={set('confirm')}
             error={errors.confirm} autoComplete="new-password" maxLength={128} />
      <Alert kind={message.kind}>{message.text}</Alert>
      <button className="btn btn-primary" disabled={busy}>{busy ? 'Saving…' : 'Change password'}</button>
    </form>
  );
}

function CloseAccount() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const close = async (e) => {
    e.preventDefault();
    if (!password) return setError('Enter your password to confirm.');
    setBusy(true);
    try {
      await api.closeAccount(password);
      logout();
      navigate('/', { replace: true });
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  return (
    <div className="card form">
      <h2>Close account</h2>
      <p className="muted">Your past orders are kept for our records, but you won't be able to sign in again.</p>
      {!open ? (
        <button className="btn btn-ghost danger-text" onClick={() => setOpen(true)}>Close my account…</button>
      ) : (
        <form className="form" onSubmit={close} noValidate>
          <Field label="Password" name="closePassword" type="password" value={password} error={error}
                 onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" maxLength={128} />
          <div className="button-row">
            <button className="btn btn-danger" disabled={busy}>{busy ? 'Closing…' : 'Close account'}</button>
            <button type="button" className="btn btn-ghost" onClick={() => setOpen(false)}>Cancel</button>
          </div>
        </form>
      )}
    </div>
  );
}

export default function Account() {
  const { updateUser } = useAuth();
  const [account, setAccount] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.account().then(setAccount).catch((e) => setError(e.message));
  }, []);

  if (error) return <Alert>{error}</Alert>;
  if (!account) return <Loading>Loading your account…</Loading>;

  return (
    <>
      <h1>My account</h1>
      <div className="stack">
        <Profile account={account} onSaved={(a) => { setAccount(a); updateUser(a); }} />
        <PasswordForm />
        <CloseAccount />
      </div>
    </>
  );
}
