import { useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import { USE_MOCK_API } from '../api/index.js';

export default function DriverLogin() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  if (user) return <Navigate to={user.role === 'dispatcher' ? '/dispatch' : '/driver'} replace />;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const u = await login(username.trim(), password);
      const fallback = u.role === 'dispatcher' ? '/dispatch' : '/driver';
      navigate(location.state?.from ?? fallback, { replace: true });
    } catch (err) {
      setError(err.message || 'Login failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login-wrap">
      <form className="card form login-card" onSubmit={handleSubmit}>
        <h1>Driver &amp; dispatch login</h1>
        <p className="muted">Sign in to see your delivery tickets or the dispatch dashboard.</p>

        <label>
          Username
          <input className="input" required value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" autoFocus />
        </label>
        <label>
          Password
          <input className="input" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
        </label>

        {error && <p className="alert alert-error">{error}</p>}

        <button className="btn btn-primary btn-large" disabled={submitting}>
          {submitting ? 'Signing in…' : 'Sign in'}
        </button>

        {USE_MOCK_API && (
          <div className="alert alert-info demo-creds">
            <strong>Demo accounts</strong> (password <code>password123</code>):
            <ul>
              <li><code>driver1</code>, <code>driver2</code>, <code>driver3</code> - delivery drivers</li>
              <li><code>dispatcher</code> - dispatch dashboard</li>
            </ul>
          </div>
        )}
      </form>
    </div>
  );
}
