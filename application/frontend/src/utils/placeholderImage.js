// Generates a self-contained SVG data URI to use as a product placeholder image.
// No external requests, so it works offline and behind any firewall.

export const CATEGORY_STYLES = {
  Produce: { bg: '#d9f0d3', fg: '#2f7d4f' },
  Dairy: { bg: '#fff4d6', fg: '#b8860b' },
  'Meat & Poultry': { bg: '#fde0dc', fg: '#b3402f' },
  Seafood: { bg: '#d8ecf7', fg: '#2b6f95' },
  Bakery: { bg: '#f6e4cc', fg: '#9a6130' },
  'Dry Goods': { bg: '#efe8d8', fg: '#6b5b3a' },
  Frozen: { bg: '#e0ecfb', fg: '#3a62a3' },
  Beverages: { bg: '#e9e0f5', fg: '#6a4a9c' },
};

export function placeholderImage({ emoji, category, label }) {
  const style = CATEGORY_STYLES[category] ?? { bg: '#eeeeee', fg: '#555555' };
  const safeLabel = String(label).replace(/[<>&"']/g, '');
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="400" height="300" viewBox="0 0 400 300">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="${style.bg}"/>
      <stop offset="1" stop-color="#ffffff"/>
    </linearGradient>
  </defs>
  <rect width="400" height="300" fill="url(#g)"/>
  <circle cx="200" cy="130" r="82" fill="#ffffff" fill-opacity="0.75"/>
  <text x="200" y="158" font-size="88" text-anchor="middle">${emoji}</text>
  <text x="200" y="262" font-family="Helvetica, Arial, sans-serif" font-size="22" font-weight="700" fill="${style.fg}" text-anchor="middle">${safeLabel}</text>
</svg>`;
  return `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(svg)}`;
}
