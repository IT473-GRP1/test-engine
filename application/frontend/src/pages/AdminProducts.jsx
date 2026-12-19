import { Fragment, useCallback, useEffect, useState } from 'react';
import { api } from '../lib/api.js';
import { Alert, Field, Loading } from '../components/ui.jsx';
import { rules, serverFieldErrors, validate } from '../lib/validation.js';
import { formatDateTime, formatPrice } from '../utils/format.js';
import { productImage } from '../utils/productImage.js';

const EMPTY = { name: '', category: '', description: '', unit: '', price: '', emoji: '', stockQuantity: '0', isActive: true };

const PRODUCT_RULES = {
  name: (v) => rules.shortText('Name')(v) ?? (v.trim().length < 2 ? 'Name must be at least 2 characters.' : null),
  category: (v) => (/^[A-Za-z][A-Za-z &-]{1,39}$/.test(v.trim()) ? null : 'Category must be 2-40 letters (spaces, & and - allowed).'),
  description: (v) => rules.required('Description')(v) ?? (v.length > 500 ? 'Description must be at most 500 characters.' : null) ?? (/[<>]/.test(v) ? "Description can't contain < or >." : null),
  unit: (v) => rules.required('Unit')(v) ?? (v.length > 40 ? 'Unit must be at most 40 characters.' : null),
  price: (v) => (/^\d{1,6}(\.\d{1,2})?$/.test(String(v).trim()) && Number(v) > 0 ? null : 'Price must be a positive amount like 24.99.'),
  emoji: (v) => (!v || [...v].length <= 4 ? null : 'Use a single emoji.'),
  stockQuantity: (v) => (v === undefined || /^\d{1,7}$/.test(String(v).trim()) ? null : 'Stock must be a whole number.'),
};

function productBody(form, { create }) {
  const body = {
    name: form.name.trim(), category: form.category.trim(), description: form.description.trim(),
    unit: form.unit.trim(), price: form.price.toString().trim(), emoji: form.emoji.trim() || null, isActive: form.isActive,
  };
  if (create) body.stockQuantity = Number(form.stockQuantity || 0);
  return body;
}

function ProductForm({ initial, create, onSave, onCancel }) {
  const [form, setForm] = useState(initial);
  const [errors, setErrors] = useState({});
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    const schema = create ? PRODUCT_RULES : { ...PRODUCT_RULES, stockQuantity: () => null };
    const found = validate(form, schema);
    setErrors(found);
    setError('');
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      await onSave(productBody(form, { create }));
      if (create) setForm(EMPTY);
    } catch (err) {
      setErrors(serverFieldErrors(err));
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="form" onSubmit={submit} noValidate>
      <div className="form-row form-row-3">
        <Field label="Name" name="name" value={form.name} onChange={set('name')} error={errors.name} maxLength={100} required />
        <Field label="Category" name="category" value={form.category} onChange={set('category')} error={errors.category}
               maxLength={40} list="categories" required />
        <Field label="Emoji" name="emoji" value={form.emoji ?? ''} onChange={set('emoji')} error={errors.emoji} maxLength={16} optional />
      </div>
      <Field as="textarea" label="Description" name="description" rows={2} value={form.description} onChange={set('description')}
             error={errors.description} maxLength={500} required />
      <div className="form-row form-row-3">
        <Field label="Unit" name="unit" value={form.unit} onChange={set('unit')} error={errors.unit} maxLength={40} placeholder="25 lb case" required />
        <Field label="Price ($)" name="price" inputMode="decimal" value={form.price} onChange={set('price')} error={errors.price} required />
        {create && (
          <Field label="Starting stock" name="stockQuantity" inputMode="numeric" value={form.stockQuantity}
                 onChange={set('stockQuantity')} error={errors.stockQuantity} />
        )}
      </div>
      <label className="check-label">
        <input type="checkbox" checked={form.isActive} onChange={set('isActive')} /> Show in the catalog
      </label>
      <Alert>{error}</Alert>
      <div className="button-row">
        <button className="btn btn-primary" disabled={busy}>{busy ? 'Saving…' : create ? 'Add product' : 'Save product'}</button>
        {onCancel && <button type="button" className="btn btn-ghost" onClick={onCancel}>Cancel</button>}
      </div>
    </form>
  );
}

function StockPanel({ product, onSaved }) {
  const [delta, setDelta] = useState('');
  const [reason, setReason] = useState('');
  const [errors, setErrors] = useState({});
  const [history, setHistory] = useState(null);
  const [busy, setBusy] = useState(false);

  const loadHistory = useCallback(() => api.stockHistory(product.id).then(setHistory).catch(() => setHistory([])), [product.id]);
  useEffect(() => { loadHistory(); }, [loadHistory]);

  const submit = async (e) => {
    e.preventDefault();
    const found = validate({ delta, reason }, {
      delta: (v) => (/^-?\d{1,7}$/.test(v.trim()) && Number(v) !== 0 ? null : 'Enter a whole number like 24 or -3 (not 0).'),
      reason: rules.shortText('Reason'),
    });
    if (!found.delta && product.stockQuantity + Number(delta) < 0) found.delta = `Only ${product.stockQuantity} in stock.`;
    setErrors(found);
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      await api.adjustStock(product.id, Number(delta), reason.trim());
      setDelta('');
      setReason('');
      onSaved();
      loadHistory();
    } catch (err) {
      setErrors({ form: err.message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="panel-grid">
      <form className="form" onSubmit={submit} noValidate>
        <h4>Adjust stock (now {product.stockQuantity})</h4>
        <div className="form-row">
          <Field label="Change" name={`delta-${product.id}`} inputMode="numeric" value={delta} error={errors.delta}
                 onChange={(e) => setDelta(e.target.value)} placeholder="+24 or -3" hint="Positive adds stock, negative removes it." />
          <Field label="Reason" name={`reason-${product.id}`} value={reason} error={errors.reason} maxLength={200}
                 onChange={(e) => setReason(e.target.value)} placeholder="Supplier delivery" />
        </div>
        <Alert>{errors.form}</Alert>
        <button className="btn btn-small btn-primary" disabled={busy}>{busy ? 'Saving…' : 'Apply'}</button>
      </form>
      <div>
        <h4>Recent changes</h4>
        {!history ? <Loading /> : history.length === 0 ? <p className="muted">No changes yet.</p> : (
          <ul className="history">
            {history.slice(0, 12).map((h) => (
              <li key={h.id}>
                <span className="muted">{formatDateTime(h.at)}</span> <strong>{h.delta > 0 ? `+${h.delta}` : h.delta}</strong> {h.reason}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

export default function AdminProducts() {
  const [products, setProducts] = useState(null);
  const [error, setError] = useState('');
  const [open, setOpen] = useState(null); // { id, mode: 'edit' | 'stock' }
  const [adding, setAdding] = useState(false);

  const load = useCallback(() => api.adminProducts().then(setProducts).catch((e) => setError(e.message)), []);
  useEffect(() => { load(); }, [load]);

  const toggle = (id, mode) => setOpen(open?.id === id && open.mode === mode ? null : { id, mode });
  const categories = [...new Set((products ?? []).map((p) => p.category))];

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Products &amp; inventory</h1>
          <p className="muted">Out-of-stock products stay in the catalog but can't be added to carts.</p>
        </div>
        <button className="btn btn-primary" onClick={() => setAdding(!adding)}>{adding ? 'Close' : '+ New product'}</button>
      </div>
      <datalist id="categories">{categories.map((c) => <option key={c} value={c} />)}</datalist>
      <Alert>{error}</Alert>
      {adding && (
        <div className="card">
          <h2>New product</h2>
          <ProductForm initial={EMPTY} create onSave={async (body) => { await api.createProduct(body); setAdding(false); load(); }} />
        </div>
      )}
      {!products ? <Loading /> : (
        <div className="card table-wrap">
          <table className="table">
            <thead><tr><th /><th>Product</th><th>Category</th><th>Price</th><th>Stock</th><th>Catalog</th><th /></tr></thead>
            <tbody>
              {products.map((p) => (
                <Fragment key={p.id}>
                  <tr className={p.isActive ? '' : 'row-muted'}>
                    <td><img src={productImage(p)} alt="" className="table-thumb" /></td>
                    <td><strong>{p.name}</strong><br /><span className="muted">#{p.id} · {p.unit}</span></td>
                    <td>{p.category}</td>
                    <td>{formatPrice(p.price)}</td>
                    <td className={p.stockQuantity === 0 ? 'danger-text' : p.stockQuantity <= 10 ? 'warn-text' : ''}>
                      <strong>{p.stockQuantity}</strong>{p.stockQuantity === 0 && ' · out'}
                    </td>
                    <td>{p.isActive ? 'Shown' : 'Hidden'}</td>
                    <td className="actions">
                      <div className="button-row">
                        <button className="btn btn-small" onClick={() => toggle(p.id, 'stock')}>Stock</button>
                        <button className="btn btn-small btn-ghost" onClick={() => toggle(p.id, 'edit')}>Edit</button>
                      </div>
                    </td>
                  </tr>
                  {open?.id === p.id && (
                    <tr className="panel-row">
                      <td colSpan={7}>
                        {open.mode === 'stock' ? <StockPanel product={p} onSaved={load} /> : (
                          <ProductForm
                            initial={{ ...p, emoji: p.emoji ?? '', price: p.price.toFixed(2) }}
                            onCancel={() => setOpen(null)}
                            onSave={async (body) => { await api.updateProduct(p.id, body); setOpen(null); load(); }}
                          />
                        )}
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
