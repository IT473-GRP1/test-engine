import { placeholderImage } from './placeholderImage.js';

// Products without an uploaded image get a generated placeholder (emoji on the category color).
export function productImage(p) {
  return p.image || placeholderImage({ emoji: p.emoji || '📦', category: p.category, label: p.name });
}
