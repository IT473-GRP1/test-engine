import { useState } from 'react';
import { useCart } from '../context/CartContext.jsx';
import { formatPrice } from '../utils/format.js';

export default function ProductCard({ product }) {
  const { addItem } = useCart();
  const [justAdded, setJustAdded] = useState(false);

  const handleAdd = () => {
    addItem(product, 1);
    setJustAdded(true);
    setTimeout(() => setJustAdded(false), 1200);
  };

  return (
    <article className="product-card">
      <img src={product.image} alt={product.name} className="product-image" loading="lazy" />
      <div className="product-body">
        <span className="product-category">{product.category}</span>
        <h3 className="product-name">{product.name}</h3>
        <p className="product-desc">{product.description}</p>
        <div className="product-footer">
          <div>
            <div className="product-price">{formatPrice(product.price)}</div>
            <div className="product-unit">per {product.unit}</div>
          </div>
          <button className={`btn ${justAdded ? 'btn-success' : 'btn-primary'}`} onClick={handleAdd}>
            {justAdded ? '✓ Added' : 'Add to cart'}
          </button>
        </div>
      </div>
    </article>
  );
}
