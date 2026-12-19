import { Link, Route, Routes } from 'react-router-dom';
import Layout from './components/Layout.jsx';
import ProtectedRoute from './components/ProtectedRoute.jsx';
import Home from './pages/Home.jsx';
import Cart from './pages/Cart.jsx';
import Checkout from './pages/Checkout.jsx';
import OrderConfirmation from './pages/OrderConfirmation.jsx';
import TrackOrder from './pages/TrackOrder.jsx';
import DriverLogin from './pages/DriverLogin.jsx';
import DriverTickets from './pages/DriverTickets.jsx';
import DispatchDashboard from './pages/DispatchDashboard.jsx';

function NotFound() {
  return (
    <div className="empty-state">
      <h1>Page not found</h1>
      <Link to="/" className="btn btn-primary">Back to the store</Link>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="cart" element={<Cart />} />
        <Route path="checkout" element={<Checkout />} />
        <Route path="order-confirmation/:orderNumber" element={<OrderConfirmation />} />
        <Route path="track" element={<TrackOrder />} />
        <Route path="driver/login" element={<DriverLogin />} />
        <Route
          path="driver"
          element={
            <ProtectedRoute roles={['driver']}>
              <DriverTickets />
            </ProtectedRoute>
          }
        />
        <Route
          path="dispatch"
          element={
            <ProtectedRoute roles={['dispatcher']}>
              <DispatchDashboard />
            </ProtectedRoute>
          }
        />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
