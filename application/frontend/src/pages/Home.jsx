import { useEffect, useMemo, useState } from 'react';
import { api } from '../lib/api.js';
import { useAuth } from '../context/AuthContext.jsx';
import ProductCard from '../components/ProductCard.jsx';
import { Alert, Loading } from '../components/ui.jsx';

export default function Home() {
  const { user } = useAuth();
  const [products, setProducts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [category, setCategory] = useState('All');
  const [query, setQuery] = useState('');
  const [hideSoldOut, setHideSoldOut] = useState(false);
  const canBuy = !user || user.role === 'customer';

  useEffect(() => {
    api.products()
      .then(setProducts)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const categories = useMemo(() => ['All', ...new Set(products.map((p) => p.category))], [products]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return products.filter(
      (p) =>
        (category === 'All' || p.category === category) &&
        (!hideSoldOut || p.inStock) &&
        (!q || p.name.toLowerCase().includes(q) || p.description.toLowerCase().includes(q)),
    );
  }, [products, category, query, hideSoldOut]);

  return (
    <>
      <section className="hero">
        <div>
          <h1>Fresh food. Delivered fast.</h1>
          <p>
            Wholesale produce, dairy, proteins, and pantry staples for restaurants, cafes, and caterers. Order as a
            guest or create an account to save your address and reorder in one click.
          </p>
        </div>
        <div className="hero-art" aria-hidden="true">🥕🍅🧀🍞</div>
      </section>

      {!canBuy && <Alert kind="info">You're signed in as staff, so you can browse but not order.</Alert>}

      <section aria-labelledby="catalog-heading">
        <div className="catalog-toolbar">
          <h2 id="catalog-heading">Catalog</h2>
          <label className="check-label">
            <input type="checkbox" checked={hideSoldOut} onChange={(e) => setHideSoldOut(e.target.checked)} />
            Hide out of stock
          </label>
          <input type="search" className="input search" placeholder="Search products…" value={query} maxLength={100}
                 onChange={(e) => setQuery(e.target.value)} aria-label="Search products" />
        </div>

        <div className="chips" role="tablist" aria-label="Categories">
          {categories.map((c) => (
            <button key={c} role="tab" aria-selected={category === c}
                    className={`chip ${category === c ? 'chip-active' : ''}`} onClick={() => setCategory(c)}>
              {c}
            </button>
          ))}
        </div>

        {loading && <Loading>Loading catalog…</Loading>}
        <Alert>{error}</Alert>
        {!loading && !error && visible.length === 0 && <p className="muted">No products match your search.</p>}

        <div className="product-grid">
          {visible.map((p) => <ProductCard key={p.id} product={p} canBuy={canBuy} />)}
        </div>
      </section>
    </>
  );
}
