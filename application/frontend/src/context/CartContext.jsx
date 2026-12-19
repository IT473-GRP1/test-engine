import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../lib/api.js';
import { useAuth } from './AuthContext.jsx';

// The cart lives on the server (DynamoDB); the browser only remembers its id.
// A signed-in customer who started a cart as a guest keeps it: the API adopts it on first use.

const CartContext = createContext(null);
const STORAGE_KEY = 'foodfast.cartId.v1';

export function CartProvider({ children }) {
  const { user } = useAuth();
  const [cart, setCart] = useState(null);
  const [loading, setLoading] = useState(true);
  const cartIdRef = useRef(localStorage.getItem(STORAGE_KEY));
  const previousUser = useRef(user?.id ?? null);

  const remember = useCallback((next) => {
    cartIdRef.current = next?.cartId ?? null;
    if (cartIdRef.current) localStorage.setItem(STORAGE_KEY, cartIdRef.current);
    else localStorage.removeItem(STORAGE_KEY);
    setCart(next);
  }, []);

  const forget = useCallback(() => remember(null), [remember]);

  const refresh = useCallback(async () => {
    const id = cartIdRef.current;
    if (!id) {
      setCart(null);
      setLoading(false);
      return null;
    }
    try {
      const fresh = await api.getCart(id);
      if (fresh.status !== 'open') {
        forget();
        return null;
      }
      setCart(fresh);
      return fresh;
    } catch {
      // Expired, ordered elsewhere, or belongs to another account: start over.
      forget();
      return null;
    } finally {
      setLoading(false);
    }
  }, [forget]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // Signing out leaves the customer's cart with their account; signing in adopts a guest cart.
  useEffect(() => {
    const id = user?.id ?? null;
    if (previousUser.current && !id) forget();
    else if (id !== previousUser.current) refresh();
    previousUser.current = id;
  }, [user, forget, refresh]);

  const ensureCart = useCallback(async () => {
    if (cartIdRef.current) return cartIdRef.current;
    const created = await api.createCart();
    remember(created);
    return created.cartId;
  }, [remember]);

  // Runs a cart change; if the cart has gone (expired or already ordered) retries once on a new one.
  const mutate = useCallback(
    async (change) => {
      const id = await ensureCart();
      try {
        const next = await change(id);
        remember(next);
        return next;
      } catch (err) {
        if (err.status === 404 || err.status === 403 || (err.status === 409 && /already been ordered/.test(err.message))) {
          forget();
          const fresh = await ensureCart();
          const next = await change(fresh);
          remember(next);
          return next;
        }
        throw err;
      }
    },
    [ensureCart, remember, forget],
  );

  const addItem = useCallback((productId, quantity = 1) => mutate((id) => api.addToCart(id, productId, quantity)), [mutate]);
  const setQuantity = useCallback(
    (productId, quantity) => mutate((id) => api.setCartQuantity(id, productId, quantity)),
    [mutate],
  );
  const removeItem = useCallback((productId) => mutate((id) => api.removeFromCart(id, productId)), [mutate]);

  const value = useMemo(
    () => ({
      cart,
      cartId: cart?.cartId ?? null,
      lines: cart?.lines ?? [],
      count: cart?.itemCount ?? 0,
      subtotal: cart?.subtotal ?? 0,
      canCheckout: cart?.canCheckout ?? false,
      loading,
      addItem,
      setQuantity,
      removeItem,
      refresh,
      forget,
      replaceCart: remember, // replace the current cart (e.g. after reordering)
    }),
    [cart, loading, addItem, setQuantity, removeItem, refresh, forget, remember],
  );

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
}

export function useCart() {
  const ctx = useContext(CartContext);
  if (!ctx) throw new Error('useCart must be used inside <CartProvider>');
  return ctx;
}
