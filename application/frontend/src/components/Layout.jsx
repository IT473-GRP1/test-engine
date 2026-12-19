import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useCart } from '../context/CartContext.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import { USE_MOCK_API } from '../api/index.js';

export default function Layout() {
  const { count } = useCart();
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const portalPath = user?.role === 'dispatcher' ? '/dispatch' : user ? '/driver' : '/driver/login';

  return (
    <div className="app">
      {USE_MOCK_API && (
        <div className="demo-banner">Demo mode: using mock data. No real orders are placed.</div>
      )}
      <header className="site-header">
        <div className="container header-inner">
          <Link to="/" className="logo" aria-label="Food Fast home">
            <span className="logo-mark">⚡</span>
            <span>Food <strong>Fast</strong></span>
          </Link>
          <nav className="main-nav" aria-label="Main">
            <NavLink to="/" end>Shop</NavLink>
            <NavLink to="/track">Track Order</NavLink>
            <NavLink to={portalPath}>{user ? (user.role === 'dispatcher' ? 'Dispatch' : 'My Deliveries') : 'Driver Login'}</NavLink>
            {user && (
              <button
                className="link-button"
                onClick={() => {
                  logout();
                  navigate('/');
                }}
              >
                Log out
              </button>
            )}
            <NavLink to="/cart" className="cart-link">
              🛒 Cart
              {count > 0 && <span className="cart-badge">{count}</span>}
            </NavLink>
          </nav>
        </div>
      </header>

      <main className="container main">
        <Outlet />
      </main>

      <footer className="site-footer">
        <div className="container">
          <p>© {new Date().getFullYear()} Food Fast Distribution. Proof of concept - not a real store.</p>
        </div>
      </footer>
    </div>
  );
}
