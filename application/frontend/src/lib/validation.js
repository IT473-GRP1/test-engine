// Client-side checks that mirror the API's rules, so people see problems before submitting.
// The API validates everything again; its field errors are shown the same way.

export const US_STATES = [
  'AL', 'AK', 'AZ', 'AR', 'CA', 'CO', 'CT', 'DE', 'DC', 'FL', 'GA', 'HI', 'ID', 'IL', 'IN', 'IA', 'KS',
  'KY', 'LA', 'ME', 'MD', 'MA', 'MI', 'MN', 'MS', 'MO', 'MT', 'NE', 'NV', 'NH', 'NJ', 'NM', 'NY', 'NC',
  'ND', 'OH', 'OK', 'OR', 'PA', 'RI', 'SC', 'SD', 'TN', 'TX', 'UT', 'VT', 'VA', 'WA', 'WV', 'WI', 'WY',
];

const NO_ANGLE = /[<>]/;
const CONTROL = /[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/;

function text(value, { label, min = 1, max, required = true, newlines = false }) {
  const v = (value ?? '').trim();
  if (!v) return required ? `${label} is required.` : null;
  if (v.length < min) return `${label} must be at least ${min} characters.`;
  if (max && v.length > max) return `${label} must be at most ${max} characters.`;
  if (NO_ANGLE.test(v)) return `${label} can't contain < or >.`;
  if (CONTROL.test(v) || (!newlines && /[\r\n]/.test(v))) return `${label} contains characters that aren't allowed.`;
  return null;
}

export const rules = {
  name: (v) => text(v, { label: 'Name', min: 2, max: 100 }) ?? (/[A-Za-z]/.test(v) ? null : 'Name must contain a letter.'),
  email: (v) => {
    const t = (v ?? '').trim();
    if (!t) return 'Email is required.';
    if (t.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(t)) return 'Enter a valid email address.';
    return null;
  },
  phone: (v) => {
    const t = (v ?? '').trim();
    if (!t) return 'Phone is required.';
    if (!/^[0-9()+.\- ]{10,20}$/.test(t)) return 'Phone must be a 10-digit US number, like 404-555-0100.';
    let digits = t.replace(/\D/g, '');
    if (digits.length === 11 && digits.startsWith('1')) digits = digits.slice(1);
    return digits.length === 10 && /^[2-9]\d{2}[2-9]/.test(digits) ? null : 'Phone must be a 10-digit US number, like 404-555-0100.';
  },
  optionalPhone: (v) => ((v ?? '').trim() ? rules.phone(v) : null),
  street: (v) =>
    text(v, { label: 'Street address', min: 3, max: 120 }) ??
    (/^[A-Za-z0-9 .,#'/-]+$/.test(v.trim()) ? null : "Street address may only contain letters, numbers, spaces and . , # ' / -") ??
    (/\d/.test(v) && /[A-Za-z]/.test(v) ? null : 'Street address must include a number and street name, like 123 Main St.'),
  unit: (v) =>
    (v ?? '').trim()
      ? (/^[A-Za-z0-9 .,#'/-]{1,40}$/.test(v.trim()) ? null : "Unit may only contain letters, numbers, spaces and . , # ' / - (up to 40).")
      : null,
  city: (v) =>
    text(v, { label: 'City', min: 2, max: 60 }) ??
    (/^[A-Za-z][A-Za-z .'-]{1,59}$/.test(v.trim()) ? null : 'City must be letters (spaces, periods, apostrophes and hyphens allowed).'),
  state: (v) => (US_STATES.includes(v) ? null : 'Choose a state.'),
  zip: (v) => (/^\d{5}(-\d{4})?$/.test((v ?? '').trim()) ? null : 'ZIP code must be 5 digits, like 30303.'),
  notes: (v) => text(v, { label: 'Notes', max: 500, required: false, newlines: true }),
  password: (v) => {
    if (!v || v.length < 8 || v.length > 128) return 'Password must be 8-128 characters.';
    return /[A-Za-z]/.test(v) && /\d/.test(v) ? null : 'Password must contain at least one letter and one number.';
  },
  username: (v) => (/^[A-Za-z0-9_.-]{3,40}$/.test((v ?? '').trim()) ? null : 'Username must be 3-40 letters, numbers, dots, dashes or underscores.'),
  discountCode: (v) => (!v?.trim() || /^[A-Za-z0-9-]{3,32}$/.test(v.trim()) ? null : 'Discount codes are 3-32 letters, numbers or hyphens.'),
  shortText: (label) => (v) => text(v, { label, max: 200 }),
  required: (label) => (v) => ((v ?? '').toString().trim() ? null : `${label} is required.`),
};

// Runs { field: ruleFn } over values; returns { field: message } for failures only.
export function validate(values, schema) {
  const errors = {};
  for (const [field, rule] of Object.entries(schema)) {
    const message = rule(values[field], values);
    if (message) errors[field] = message;
  }
  return errors;
}

// Server field paths ("address.zip", "customer.email") mapped onto a form's field names.
export function serverFieldErrors(err, mapping = {}) {
  const out = {};
  for (const [path, message] of Object.entries(err?.fieldErrors ?? {})) {
    const field = mapping[path] ?? path.split('.').pop();
    const label = field.replace(/([A-Z])/g, ' $1').replace(/^./, (c) => c.toUpperCase());
    out[field] ??= `${label} ${message}.`.replace('..', '.');
  }
  return out;
}

export const EMPTY_ADDRESS = { street: '', unit: '', city: '', state: 'GA', zip: '' };

export const addressRules = { street: rules.street, unit: rules.unit, city: rules.city, state: rules.state, zip: rules.zip };

export function addressBody(a) {
  return { street: a.street.trim(), unit: a.unit?.trim() || null, city: a.city.trim(), state: a.state, zip: a.zip.trim() };
}
