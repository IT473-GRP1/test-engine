import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useCart } from '../context/CartContext.jsx';
import { useAuth } from '../context/AuthContext.jsx';

const NAV_BY_ROLE = {
  guest: [['/', 'Shop', true], ['/track', 'Track Order']],
  customer: [['/', 'Shop', true], ['/orders', 'My Orders'], ['/account', 'Account']],
  driver: [['/driver', 'My Deliveries']],
  dispatcher: [['/dispatch', 'Dispatch', true], ['/dispatch/drivers', 'Drivers']],
  admin: [['/dispatch', 'Dispatch', true], ['/dispatch/drivers', 'Drivers'], ['/admin/products', 'Products'],
          ['/admin/discounts', 'Discounts'], ['/admin/staff', 'Staff']],
};

export default function Layout() {
  const { count } = useCart();
  const { user, logout, expired, dismissExpired } = useAuth();
  const navigate = useNavigate();
  const role = user?.role ?? 'guest';
  const shopper = role === 'guest' || role === 'customer';

  return (
    <div className="app">
      <a className="skip-link" href="#main">Skip to content</a>
      <header className="site-header">
        <div className="container header-inner">
          <Link to="/" className="logo" aria-label="Food Fast home">
            <span className="logo-mark">⚡</span>
            <span>Food <strong>Fast</strong></span>
          </Link>
          <nav className="main-nav" aria-label="Main">
            {NAV_BY_ROLE[role].map(([to, label, end]) => (
              <NavLink key={to} to={to} end={end}>{label}</NavLink>
            ))}
            {user ? (
              <button className="link-button" onClick={() => { logout(); navigate('/'); }}>
                Sign out{role !== 'customer' && ` (${user.username ?? user.name})`}
              </button>
            ) : (
              <NavLink to="/login">Sign in</NavLink>
            )}
            {shopper && (
              <NavLink to="/cart" className="cart-link" aria-label={`Cart, ${count} items`}>
                🛒 Cart
                {count > 0 && <span className="cart-badge">{count}</span>}
              </NavLink>
            )}
          </nav>
        </div>
      </header>

      {expired && (
        <div className="session-banner" role="alert">
          Your session expired. <Link to="/login" onClick={dismissExpired}>Sign in again</Link>
          <button className="link-button" onClick={dismissExpired} aria-label="Dismiss">✕</button>
        </div>
      )}

      <main id="main" className="container main">
        <Outlet />
      </main>

      <footer className="site-footer">
        <div className="container">
          <p>© {new Date().getFullYear()} Food Fast Distribution. Proof of concept - payment is not collected.</p>
        </div>
      </footer>
    </div>
  );
}
