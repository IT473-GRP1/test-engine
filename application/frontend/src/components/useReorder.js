import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../lib/api.js';
import { useCart } from '../context/CartContext.jsx';

// Starts a new cart from a past order and opens it, noting anything that couldn't be added.
export default function useReorder() {
  const { replaceCart } = useCart();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState('');

  const reorder = async (orderNumber) => {
    setBusy(orderNumber);
    setError('');
    try {
      const { cart, skipped } = await api.reorder(orderNumber);
      replaceCart(cart);
      navigate('/cart', { state: { reorderedFrom: orderNumber, skipped } });
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  };

  return { reorder, busy, error };
}
