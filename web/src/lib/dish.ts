import type { Dish, Line } from "./api";

/** Dishes with a photo of that same dish. Everything else shows its name instead. */
const photos: Record<string, string> = {
  "Mysore Masala Dosa": "dosa",
  "Masala Dosa": "masaladosa",
  "Medu Vada": "vada",
  "Idli Sambar": "idli",
  "Pav Bhaji": "pavbhaji",
  "Paneer Butter Masala": "paneer",
  "Butter Chicken": "butterchicken",
  "Veg Dum Biryani": "vegbiryani",
  "Hyderabadi Chicken Biryani": "biryani",
  "Veg Thali": "thali",
  "Chocolate Brownie": "brownie",
  "Egg Fried Rice": "friedrice",
  "Veg Hakka Noodles": "noodles",
  "Gulab Jamun": "gulab",
  "Bhel Puri": "chaat",
  "Rava Upma": "upma",
  "Prawn Curry": "prawn",
  "Grilled Chicken Bowl": "chickenbowl",
  "Aloo Paratha": "alooparatha",
  "Chettinad Chicken": "chettinad",
  "Chicken Kathi Roll": "kathiroll",
  "Chole Bhature": "chole",
  Dabeli: "dabeli",
  "Dal Makhani": "dalmakhani",
  "Egg Biryani": "eggbiryani",
  "Jeera Rice": "jeerarice",
  "Kadai Paneer": "kadaipaneer",
  "Kung Pao Chicken": "kungpao",
  "Lemon Rice": "lemonrice",
  "Mutton Biryani": "muttonbiryani",
  "Pani Puri": "panipuri",
  "Peanut Chikki": "chikki",
  "Quinoa Salad": "quinoa",
  Rasmalai: "rasmalai",
  "Rogan Josh": "roganjosh",
  "Vada Pav": "vadapav",
};
const rank = Object.keys(photos);

export const base = (d: Dish) => d.name.replace(/\s*\(.*\)/, "");
export const size = (d: Dish) => d.name.match(/\((.+)\)/)?.[1] ?? "";
export const short = (d: Dish) => base(d)[0] + base(d).slice(1).toLowerCase();
export const photo = (d: Dish) =>
  photos[base(d)] ? `/photos/${photos[base(d)]}.jpg` : null;
/** Lower is a better choice for a large photo. */
export const photoRank = (d: Dish) => {
  const i = rank.indexOf(base(d));
  return i < 0 ? 99 : i;
};

export const inr = (n: number) => "₹" + n.toLocaleString("en-IN");
export const km = (n: number) => n.toFixed(1) + " km";
export const words = (a: string) => a.replaceAll("_", " ");
export const heat = (d: Dish) =>
  ["No heat", "Mild", "Gentle heat", "Medium hot", "Spicy", "Very spicy"][
    d.spice_level
  ];
export const diet = (d: Dish) =>
  d.veg_type === "veg"
    ? d.jain_friendly
      ? "Vegetarian, Jain-friendly"
      : "Vegetarian"
    : d.veg_type === "egg"
      ? "Contains egg"
      : "Non-vegetarian";
export const allergens = (d: Dish) =>
  d.allergens.length
    ? "Contains " + d.allergens.map(words).join(", ")
    : "No allergens listed. Ask the kitchen.";

/** Keep the first of each dish, whichever kitchen it comes from. */
export function distinct(rows: Dish[]) {
  const seen = new Set<string>();
  return rows.filter((d) => !seen.has(base(d)) && seen.add(base(d)));
}

export const clock = (seconds: number) =>
  new Date(seconds * 1000)
    .toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" })
    .toLowerCase();

/** Split a bag into one list per kitchen, in the order they were added. */
export function byKitchen(lines: Line[]) {
  const ids = [...new Set(lines.map((d) => d.restaurant_id))];
  return ids.map((id) => {
    const own = lines.filter((d) => d.restaurant_id === id);
    return {
      id,
      name: own[0].restaurant,
      lines: own,
      eta: Math.max(...own.map((d) => d.eta)),
      total: own.reduce((n, d) => n + d.price * d.quantity, 0),
    };
  });
}
