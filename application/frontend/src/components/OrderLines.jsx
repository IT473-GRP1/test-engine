import { formatPrice } from '../utils/format.js';

export default function OrderLines({ lines }) {
  return (
    <ul className="mini-list">
      {lines.map((l) => (
        <li key={l.productId}>
          <span>{l.quantity} × {l.name} <span className="muted">({l.unit})</span></span>
          <span>{formatPrice(l.lineTotal ?? l.price * l.quantity)}</span>
        </li>
      ))}
    </ul>
  );
}
