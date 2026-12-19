import { useEffect, useMemo, useState } from 'react';
import { api } from '../api/index.js';
import { CATEGORIES } from '../api/catalogData.js';
import ProductCard from '../components/ProductCard.jsx';

export default function Home() {
  const [products, setProducts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [category, setCategory] = useState('All');
  const [query, setQuery] = useState('');

  useEffect(() => {
    api
      .getProducts()
      .then(setProducts)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return products.filter(
      (p) =>
        (category === 'All' || p.category === category) &&
        (!q || p.name.toLowerCase().includes(q) || p.description.toLowerCase().includes(q)),
    );
  }, [products, category, query]);

  return (
    <>
      <section className="hero">
        <div>
          <h1>Fresh food. Delivered fast.</h1>
          <p>
            Wholesale produce, dairy, proteins, and pantry staples for restaurants, cafes, and
            caterers. No account needed - check out as a guest in under a minute.
          </p>
        </div>
        <div className="hero-art" aria-hidden="true">🥕🍅🧀🍞</div>
      </section>

      <section aria-labelledby="catalog-heading">
        <div className="catalog-toolbar">
          <h2 id="catalog-heading">Catalog</h2>
          <input
            type="search"
            className="input search"
            placeholder="Search products…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Search products"
          />
        </div>

        <div className="chips" role="tablist" aria-label="Categories">
          {CATEGORIES.map((c) => (
            <button
              key={c}
              role="tab"
              aria-selected={category === c}
              className={`chip ${category === c ? 'chip-active' : ''}`}
              onClick={() => setCategory(c)}
            >
              {c}
            </button>
          ))}
        </div>

        {loading && <p className="muted">Loading catalog…</p>}
        {error && <p className="alert alert-error">{error}</p>}
        {!loading && !error && visible.length === 0 && <p className="muted">No products match your search.</p>}

        <div className="product-grid">
          {visible.map((p) => (
            <ProductCard key={p.id} product={p} />
          ))}
        </div>
      </section>
    </>
  );
}
