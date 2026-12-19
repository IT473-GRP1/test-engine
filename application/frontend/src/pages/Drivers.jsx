import { api } from '../lib/api.js';
import StaffManager from '../components/StaffManager.jsx';

export default function Drivers() {
  return (
    <StaffManager
      title="Drivers"
      intro="Add drivers, reset their passwords, or deactivate them. Deactivating a driver hands their upcoming stops to other drivers."
      roles={['driver']}
      list={api.drivers}
      create={api.createDriver}
      update={api.updateDriver}
    />
  );
}
