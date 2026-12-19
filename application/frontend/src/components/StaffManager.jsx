import { useCallback, useEffect, useState } from 'react';
import { useAuth } from '../context/AuthContext.jsx';
import { Alert, Field, Loading } from './ui.jsx';
import { rules, serverFieldErrors, validate } from '../lib/validation.js';

const EMPTY = { role: 'driver', username: '', fullName: '', email: '', phone: '', password: '' };
const RULES = { username: rules.username, fullName: rules.name, email: rules.email, phone: rules.optionalPhone, password: rules.password };

function CreateForm({ roles, onCreate }) {
  const [form, setForm] = useState({ ...EMPTY, role: roles[0] });
  const [errors, setErrors] = useState({});
  const [message, setMessage] = useState({});
  const [busy, setBusy] = useState(false);
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    const found = validate(form, RULES);
    setErrors(found);
    setMessage({});
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      const body = { username: form.username.trim(), fullName: form.fullName.trim(), email: form.email.trim(),
                     phone: form.phone.trim() || null, password: form.password };
      if (roles.length > 1) body.role = form.role;
      const created = await onCreate(body);
      setForm({ ...EMPTY, role: form.role });
      setMessage({ kind: 'info', text: `Created ${created.role} account "${created.username}".` });
    } catch (err) {
      setErrors(serverFieldErrors(err));
      setMessage({ kind: 'error', text: err.message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="card form" onSubmit={submit} noValidate>
      <h2>Add {roles.length > 1 ? 'a staff member' : 'a driver'}</h2>
      <div className="form-row form-row-3">
        {roles.length > 1 && (
          <Field as="select" label="Role" name="role" value={form.role} onChange={set('role')}>
            {roles.map((r) => <option key={r} value={r}>{r}</option>)}
          </Field>
        )}
        <Field label="Username" name="username" value={form.username} onChange={set('username')} error={errors.username}
               maxLength={40} autoComplete="off" required />
        <Field label="Full name" name="fullName" value={form.fullName} onChange={set('fullName')} error={errors.fullName} maxLength={100} required />
      </div>
      <div className="form-row form-row-3">
        <Field label="Email" name="email" type="email" value={form.email} onChange={set('email')} error={errors.email} maxLength={254} required />
        <Field label="Phone" name="phone" type="tel" value={form.phone} onChange={set('phone')} error={errors.phone} maxLength={20} optional />
        <Field label="Temporary password" name="password" type="password" value={form.password} onChange={set('password')}
               error={errors.password} maxLength={128} autoComplete="new-password" hint="8+ characters, a letter and a number." required />
      </div>
      <Alert kind={message.kind}>{message.text}</Alert>
      <button className="btn btn-primary" disabled={busy}>{busy ? 'Creating…' : 'Create account'}</button>
    </form>
  );
}

function StaffRow({ person, isSelf, onUpdate }) {
  const [resetting, setResetting] = useState(false);
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const update = async (body, confirmText) => {
    if (confirmText && !window.confirm(confirmText)) return;
    setBusy(true);
    setError('');
    try {
      await onUpdate(person.id, body);
      setResetting(false);
      setPassword('');
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const resetPassword = (e) => {
    e.preventDefault();
    const problem = rules.password(password);
    if (problem) return setError(problem);
    update({ password });
  };

  return (
    <tr className={person.isActive ? '' : 'row-muted'}>
      <td><strong>{person.name}</strong>{isSelf && <span className="muted"> (you)</span>}</td>
      <td><code>{person.username}</code></td>
      <td>{person.role}</td>
      <td>{person.email}<br /><span className="muted">{person.phone}</span></td>
      <td>{person.isActive ? 'Active' : 'Inactive'}</td>
      <td className="actions">
        {resetting ? (
          <form onSubmit={resetPassword} className="inline-controls" noValidate>
            <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)}
                   placeholder="New password" aria-label={`New password for ${person.name}`} autoComplete="new-password" maxLength={128} />
            <button className="btn btn-small" disabled={busy}>Save</button>
            <button type="button" className="btn btn-small btn-ghost" onClick={() => setResetting(false)}>✕</button>
          </form>
        ) : (
          <div className="button-row">
            <button className="btn btn-small btn-ghost" onClick={() => setResetting(true)}>Reset password</button>
            {!isSelf && (person.isActive ? (
              <button className="btn btn-small btn-ghost danger-text" disabled={busy}
                      onClick={() => update({ isActive: false }, `Deactivate ${person.name}? They'll be signed out${person.role === 'driver' ? ' and their upcoming stops reassigned' : ''}.`)}>
                Deactivate
              </button>
            ) : (
              <button className="btn btn-small" disabled={busy} onClick={() => update({ isActive: true })}>Reactivate</button>
            ))}
          </div>
        )}
        {error && <small className="field-error" role="alert">{error}</small>}
      </td>
    </tr>
  );
}

// List, create, deactivate and reset passwords for staff accounts.
export default function StaffManager({ title, intro, roles, list, create, update }) {
  const { user } = useAuth();
  const [people, setPeople] = useState(null);
  const [error, setError] = useState('');

  const load = useCallback(() => list().then(setPeople).catch((e) => setError(e.message)), [list]);
  useEffect(() => { load(); }, [load]);

  return (
    <>
      <h1>{title}</h1>
      <p className="muted">{intro}</p>
      <Alert>{error}</Alert>
      <div className="stack">
        <CreateForm roles={roles} onCreate={async (body) => { const c = await create(body); load(); return c; }} />
        {!people ? <Loading /> : (
          <div className="card table-wrap">
            <table className="table">
              <thead><tr><th>Name</th><th>Username</th><th>Role</th><th>Contact</th><th>Status</th><th /></tr></thead>
              <tbody>
                {people.map((p) => (
                  <StaffRow key={p.id} person={p} isSelf={p.id === user?.id}
                            onUpdate={async (id, body) => { await update(id, body); await load(); }} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}
