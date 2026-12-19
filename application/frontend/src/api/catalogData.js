import { placeholderImage } from '../utils/placeholderImage.js';

// 20 placeholder catalog items for the Food Fast proof of concept.
const RAW_PRODUCTS = [
  { id: 1, name: 'Roma Tomatoes', category: 'Produce', emoji: '🍅', unit: '25 lb case', price: 28.5, description: 'Firm, vine-ripened Roma tomatoes, ideal for sauces and slicing.' },
  { id: 2, name: 'Yellow Onions', category: 'Produce', emoji: '🧅', unit: '50 lb sack', price: 24.0, description: 'All-purpose yellow onions with a long shelf life.' },
  { id: 3, name: 'Baby Spinach', category: 'Produce', emoji: '🥬', unit: '4 lb tub', price: 16.75, description: 'Pre-washed baby spinach, ready to serve.' },
  { id: 4, name: 'Russet Potatoes', category: 'Produce', emoji: '🥔', unit: '50 lb sack', price: 31.0, description: 'Large baking potatoes, perfect for fries and roasting.' },
  { id: 5, name: 'Whole Milk', category: 'Dairy', emoji: '🥛', unit: '4 x 1 gal', price: 18.9, description: 'Fresh whole milk from regional dairies.' },
  { id: 6, name: 'Cheddar Block', category: 'Dairy', emoji: '🧀', unit: '10 lb block', price: 42.0, description: 'Sharp cheddar cheese block, aged 9 months.' },
  { id: 7, name: 'Large Eggs', category: 'Dairy', emoji: '🥚', unit: '15 dozen', price: 46.25, description: 'Grade A large white eggs.' },
  { id: 8, name: 'Salted Butter', category: 'Dairy', emoji: '🧈', unit: '36 x 1 lb', price: 98.0, description: 'Creamy salted butter, individually wrapped pounds.' },
  { id: 9, name: 'Chicken Breast', category: 'Meat & Poultry', emoji: '🍗', unit: '40 lb case', price: 112.0, description: 'Boneless, skinless chicken breast, fresh-packed.' },
  { id: 10, name: 'Ground Beef 80/20', category: 'Meat & Poultry', emoji: '🥩', unit: '10 lb chub', price: 54.5, description: 'Fresh ground beef, 80% lean.' },
  { id: 11, name: 'Atlantic Salmon Fillets', category: 'Seafood', emoji: '🐟', unit: '10 lb box', price: 129.0, description: 'Skin-on Atlantic salmon fillets, pin-bone out.' },
  { id: 12, name: 'Large Shrimp 21/25', category: 'Seafood', emoji: '🦐', unit: '5 lb bag', price: 74.0, description: 'Peeled and deveined large shrimp, frozen.' },
  { id: 13, name: 'Burger Buns', category: 'Bakery', emoji: '🍞', unit: '96 count', price: 32.0, description: 'Soft sesame-seed hamburger buns.' },
  { id: 14, name: 'Sourdough Loaves', category: 'Bakery', emoji: '🥖', unit: '12 loaves', price: 38.0, description: 'Par-baked artisan sourdough loaves.' },
  { id: 15, name: 'Long Grain Rice', category: 'Dry Goods', emoji: '🍚', unit: '50 lb bag', price: 39.5, description: 'Premium long grain white rice.' },
  { id: 16, name: 'Penne Pasta', category: 'Dry Goods', emoji: '🍝', unit: '20 lb case', price: 27.0, description: 'Durum wheat penne rigate.' },
  { id: 17, name: 'Olive Oil', category: 'Dry Goods', emoji: '🫒', unit: '3 L tin', price: 34.75, description: 'Extra virgin olive oil, cold pressed.' },
  { id: 18, name: 'French Fries', category: 'Frozen', emoji: '🍟', unit: '6 x 5 lb', price: 44.0, description: 'Crinkle-cut frozen fries, oven or fryer ready.' },
  { id: 19, name: 'Vanilla Ice Cream', category: 'Frozen', emoji: '🍨', unit: '3 gal tub', price: 36.5, description: 'Rich vanilla ice cream for scooping.' },
  { id: 20, name: 'Orange Juice', category: 'Beverages', emoji: '🍊', unit: '12 x 64 oz', price: 41.0, description: '100% not-from-concentrate orange juice.' },
];

export const PRODUCTS = RAW_PRODUCTS.map((p) => ({
  ...p,
  image: placeholderImage({ emoji: p.emoji, category: p.category, label: p.name }),
}));

export const CATEGORIES = ['All', ...new Set(RAW_PRODUCTS.map((p) => p.category))];
