import { lazy, Suspense } from 'react';
import { Link, Navigate, Route, Routes } from 'react-router-dom';
import Layout from './components/Layout.jsx';
import ProtectedRoute from './components/ProtectedRoute.jsx';
import Home from './pages/Home.jsx';
import Cart from './pages/Cart.jsx';
import Checkout from './pages/Checkout.jsx';
import OrderConfirmation from './pages/OrderConfirmation.jsx';
import TrackOrder from './pages/TrackOrder.jsx';
import Login from './pages/Login.jsx';
import Signup from './pages/Signup.jsx';
import Account from './pages/Account.jsx';
import MyOrders from './pages/MyOrders.jsx';
import MyOrderDetail from './pages/MyOrderDetail.jsx';

// Staff screens load on demand, so shoppers don't download the map or admin code.
const DriverTickets = lazy(() => import('./pages/DriverTickets.jsx'));
const DispatchDashboard = lazy(() => import('./pages/DispatchDashboard.jsx'));
const Drivers = lazy(() => import('./pages/Drivers.jsx'));
const AdminProducts = lazy(() => import('./pages/AdminProducts.jsx'));
const AdminDiscounts = lazy(() => import('./pages/AdminDiscounts.jsx'));
const AdminStaff = lazy(() => import('./pages/AdminStaff.jsx'));

function NotFound() {
  return (
    <div className="empty-state">
      <h1>Page not found</h1>
      <Link to="/" className="btn btn-primary">Back to the store</Link>
    </div>
  );
}

const only = (roles, element) => (
  <ProtectedRoute roles={roles}>
    <Suspense fallback={<p className="muted">Loading…</p>}>{element}</Suspense>
  </ProtectedRoute>
);

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="cart" element={<Cart />} />
        <Route path="checkout" element={<Checkout />} />
        <Route path="order-confirmation/:orderNumber" element={<OrderConfirmation />} />
        <Route path="track" element={<TrackOrder />} />
        <Route path="login" element={<Login />} />
        <Route path="driver/login" element={<Navigate to="/login" replace />} />
        <Route path="signup" element={<Signup />} />

        <Route path="account" element={only(['customer'], <Account />)} />
        <Route path="orders" element={only(['customer'], <MyOrders />)} />
        <Route path="orders/:orderNumber" element={only(['customer'], <MyOrderDetail />)} />

        <Route path="driver" element={only(['driver'], <DriverTickets />)} />

        <Route path="dispatch" element={only(['dispatcher', 'admin'], <DispatchDashboard />)} />
        <Route path="dispatch/drivers" element={only(['dispatcher', 'admin'], <Drivers />)} />

        <Route path="admin" element={<Navigate to="/admin/products" replace />} />
        <Route path="admin/products" element={only(['admin'], <AdminProducts />)} />
        <Route path="admin/discounts" element={only(['admin'], <AdminDiscounts />)} />
        <Route path="admin/staff" element={only(['admin'], <AdminStaff />)} />

        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
