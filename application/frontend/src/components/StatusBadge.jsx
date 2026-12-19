const CLASS_BY_STATUS = {
  Pending: 'status-pending',
  Received: 'status-pending',
  Assigned: 'status-assigned',
  'Picked Up': 'status-picked',
  'Out for Delivery': 'status-out',
  Delivered: 'status-delivered',
};

export default function StatusBadge({ status }) {
  return <span className={`status-badge ${CLASS_BY_STATUS[status] ?? ''}`}>{status}</span>;
}
