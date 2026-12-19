import { api } from '../lib/api.js';
import StaffManager from '../components/StaffManager.jsx';

const listStaff = async () => (await api.users()).filter((u) => u.role !== 'customer');

export default function AdminStaff() {
  return (
    <StaffManager
      title="Staff accounts"
      intro="Drivers deliver orders, dispatchers manage deliveries and routes, and admins manage staff, products and discount codes."
      roles={['driver', 'dispatcher', 'admin']}
      list={listStaff}
      create={api.createStaff}
      update={api.updateUser}
    />
  );
}
