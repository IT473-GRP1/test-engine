import { useState } from 'react';
import { useCart } from '../context/CartContext.jsx';
import { formatPrice } from '../utils/format.js';
import { productImage } from '../utils/productImage.js';

const LOW_STOCK = 10;

export default function ProductCard({ product, canBuy = true }) {
  const { addItem, lines } = useCart();
  const [state, setState] = useState('idle'); // idle | adding | added
  const [error, setError] = useState('');
  const inCart = lines.find((l) => l.productId === product.id)?.quantity ?? 0;
  const soldOut = !product.inStock;
  const atLimit = !soldOut && inCart >= product.available;

  const handleAdd = async () => {
    setError('');
    setState('adding');
    try {
      await addItem(product.id, 1);
      setState('added');
      setTimeout(() => setState('idle'), 1200);
    } catch (e) {
      setError(e.message);
      setState('idle');
    }
  };

  return (
    <article className={`product-card ${soldOut ? 'product-soldout' : ''}`}>
      <div className="product-image-wrap">
        <img src={productImage(product)} alt={product.name} className="product-image" loading="lazy" />
        {soldOut && <span className="stock-flag stock-out">Out of stock</span>}
        {!soldOut && product.available <= LOW_STOCK && (
          <span className="stock-flag stock-low">Only {product.available} left</span>
        )}
      </div>
      <div className="product-body">
        <span className="product-category">{product.category}</span>
        <h3 className="product-name">{product.name}</h3>
        <p className="product-desc">{product.description}</p>
        <div className="product-footer">
          <div>
            <div className="product-price">{formatPrice(product.price)}</div>
            <div className="product-unit">per {product.unit}</div>
          </div>
          {canBuy && (
            <button
              className={`btn ${state === 'added' ? 'btn-success' : 'btn-primary'}`}
              onClick={handleAdd}
              disabled={soldOut || atLimit || state === 'adding'}
              aria-label={soldOut ? `${product.name} is out of stock` : `Add ${product.name} to cart`}
            >
              {soldOut ? 'Out of stock' : atLimit ? 'All in cart' : state === 'added' ? '✓ Added' : state === 'adding' ? 'Adding…' : 'Add to cart'}
            </button>
          )}
        </div>
        {inCart > 0 && <small className="muted">{inCart} in your cart</small>}
        {error && <small className="field-error" role="alert">{error}</small>}
      </div>
    </article>
  );
}
