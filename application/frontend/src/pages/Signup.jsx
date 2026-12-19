import { useState } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import { Alert, Field } from '../components/ui.jsx';
import { rules, serverFieldErrors, validate } from '../lib/validation.js';

const RULES = {
  fullName: rules.name,
  email: rules.email,
  phone: rules.phone,
  password: rules.password,
  confirm: (v, all) => (v === all.password ? null : "Passwords don't match."),
};

export default function Signup() {
  const { user, signup } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({ fullName: '', email: '', phone: '', password: '', confirm: '' });
  const [errors, setErrors] = useState({});
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  if (user) return <Navigate to="/" replace />;

  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }));

  const handleSubmit = async (e) => {
    e.preventDefault();
    const found = validate(form, RULES);
    setErrors(found);
    setError('');
    if (Object.keys(found).length) return;
    setSubmitting(true);
    try {
      await signup({ fullName: form.fullName.trim(), email: form.email.trim(), phone: form.phone.trim(), password: form.password });
      navigate(location.state?.from ?? '/', { replace: true });
    } catch (err) {
      setErrors(serverFieldErrors(err));
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login-wrap">
      <form className="card form login-card" onSubmit={handleSubmit} noValidate>
        <h1>Create an account</h1>
        <p className="muted">Save your delivery address, see past orders and reorder in one click.</p>
        <Field label="Full name" name="fullName" value={form.fullName} onChange={set('fullName')} error={errors.fullName}
               autoComplete="name" maxLength={100} required />
        <Field label="Email" name="email" type="email" value={form.email} onChange={set('email')} error={errors.email}
               autoComplete="email" maxLength={254} required />
        <Field label="Phone" name="phone" type="tel" value={form.phone} onChange={set('phone')} error={errors.phone}
               autoComplete="tel" maxLength={20} placeholder="404-555-0100" required />
        <Field label="Password" name="password" type="password" value={form.password} onChange={set('password')}
               error={errors.password} autoComplete="new-password" maxLength={128}
               hint="At least 8 characters, with a letter and a number." required />
        <Field label="Confirm password" name="confirm" type="password" value={form.confirm} onChange={set('confirm')}
               error={errors.confirm} autoComplete="new-password" maxLength={128} required />
        <Alert>{error}</Alert>
        <button className="btn btn-primary btn-large" disabled={submitting}>{submitting ? 'Creating account…' : 'Create account'}</button>
        <p className="muted">Already have an account? <Link to="/login" state={location.state}>Sign in</Link></p>
      </form>
    </div>
  );
}
