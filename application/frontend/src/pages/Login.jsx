import { useState } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { HOME_BY_ROLE, useAuth } from '../context/AuthContext.jsx';
import { Alert, Field } from '../components/ui.jsx';

export default function Login() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  if (user) return <Navigate to={HOME_BY_ROLE[user.role] ?? '/'} replace />;

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (username.trim().length < 3 || !password) {
      setError('Enter your email or username and your password.');
      return;
    }
    setError('');
    setSubmitting(true);
    try {
      const u = await login(username.trim(), password);
      const from = location.state?.from;
      const allowed = from && (u.role === 'customer' ? !from.startsWith('/d') && !from.startsWith('/admin') : true);
      navigate(allowed ? from : HOME_BY_ROLE[u.role] ?? '/', { replace: true });
    } catch (err) {
      setError(err.message || 'Sign in failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login-wrap">
      <form className="card form login-card" onSubmit={handleSubmit} noValidate>
        <h1>Sign in</h1>
        <p className="muted">Customers sign in with their email. Drivers and staff use their username.</p>
        <Field label="Email or username" name="username" value={username} maxLength={254}
               onChange={(e) => setUsername(e.target.value)} autoComplete="username" autoFocus required />
        <Field label="Password" name="password" type="password" value={password} maxLength={128}
               onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
        <Alert>{error}</Alert>
        <button className="btn btn-primary btn-large" disabled={submitting}>{submitting ? 'Signing in…' : 'Sign in'}</button>
        <p className="muted">
          New customer? <Link to="/signup" state={location.state}>Create an account</Link> - or just check out as a guest.
        </p>
        {import.meta.env.DEV && (
          <div className="alert alert-info demo-creds">
            <strong>Demo staff</strong> (after <code>python -m app.cli seed-demo</code>, password <code>password123</code>):
            <ul>
              <li><code>driver1</code>, <code>driver2</code>, <code>driver3</code> - drivers</li>
              <li><code>dispatcher</code> - dispatch · <code>admin</code> - admin</li>
            </ul>
          </div>
        )}
      </form>
    </div>
  );
}
