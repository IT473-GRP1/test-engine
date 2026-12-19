"""Fixed vocabularies shared by the models, schemas and services."""

ROLES = ("customer", "driver", "dispatcher", "admin")
STAFF_ROLES = ("driver", "dispatcher", "admin")

PENDING = "Pending"
ASSIGNED = "Assigned"
PICKED_UP = "Picked Up"
OUT_FOR_DELIVERY = "Out for Delivery"
DELIVERED = "Delivered"
NOT_DELIVERED = "Not Delivered"
CANCELLED = "Cancelled"

ORDER_STATUSES = (PENDING, ASSIGNED, PICKED_UP, OUT_FOR_DELIVERY, DELIVERED, NOT_DELIVERED, CANCELLED)

# Orders still waiting to be delivered (they appear on routes).
ACTIVE_STATUSES = (PENDING, ASSIGNED, PICKED_UP, OUT_FOR_DELIVERY)
# Orders whose items are on a truck: they stay with their driver when routes are rebalanced.
IN_TRANSIT_STATUSES = (PICKED_UP, OUT_FOR_DELIVERY)
FINAL_STATUSES = (DELIVERED, CANCELLED)

# The one-step-forward moves a driver can make (Not Delivered has its own endpoint).
DRIVER_NEXT_STATUS = {ASSIGNED: PICKED_UP, PICKED_UP: OUT_FOR_DELIVERY, OUT_FOR_DELIVERY: DELIVERED}

NOT_DELIVERED_REASONS = {
    "customer_unavailable": "Customer not available",
    "business_closed": "Business closed",
    "address_not_found": "Address not found",
    "access_issue": "Could not access the delivery location",
    "refused": "Customer refused the delivery",
    "damaged": "Items damaged",
    "out_of_time": "Ran out of time on the route",
    "other": "Other",
}

DISCOUNT_KINDS = ("percent", "amount")

US_STATES = frozenset(
    "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ "
    "NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split()
)
