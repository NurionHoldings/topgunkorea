export const categoryTones = ["men", "women", "kids", "heritage", "accessories", "outlet", "new"] as const;

export type CategoryTone = (typeof categoryTones)[number];

const toneByHandle: Record<string, CategoryTone> = {
  men: "men",
  "new-arrivals-men": "men",
  "hoodies-sweatshirts": "men",
  underwear: "men",
  "leather-jackets": "men",
  "bomber-jackets": "men",
  "mens-varsity-jackets": "men",
  "racing-jackets": "men",
  "winter-jackets": "men",
  shorts: "men",
  jeans: "men",
  "t-shirts": "men",
  polos: "men",
  shirts: "men",
  jackets: "men",
  bottoms: "men",
  women: "women",
  "new-arrivals-woman": "women",
  "womens-tops": "women",
  "womens-jackets": "women",
  "womens-bomber-jackets": "women",
  "womens-racing-jackets": "women",
  "womens-long-coats": "women",
  "womens-leather-jackets": "women",
  kids: "kids",
  "new-arrivals-kids": "kids",
  "kids-jackets": "kids",
  "kids-tops": "kids",
  "kids-accessories": "kids",
  heritage: "heritage",
  "heritage-men": "heritage",
  "heritage-women": "heritage",
  "heritage-kids": "heritage",
  accessories: "accessories",
  "new-arrivals-accessories": "accessories",
  bags: "accessories",
  "coffee-mugs": "accessories",
  fragrance: "accessories",
  hats: "accessories",
  keychains: "accessories",
  "leather-care": "accessories",
  sunglasses: "accessories",
  "gift-sets": "accessories",
  outlet: "outlet",
  "outlet-men": "outlet",
  "2-for-1-tees": "outlet",
  "new-arrivals": "new",
};

const priority: CategoryTone[] = ["women", "men", "kids", "accessories", "heritage", "outlet", "new"];

export function toneForHandle(handle: string): CategoryTone | null {
  return toneByHandle[handle] ?? null;
}

export function toneForHandles(handles: string[]): CategoryTone | null {
  const found = new Set(handles.map((handle) => toneForHandle(handle)).filter((tone): tone is CategoryTone => tone != null));
  return priority.find((tone) => found.has(tone)) ?? null;
}
