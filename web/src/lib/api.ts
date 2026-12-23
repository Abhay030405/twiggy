export type Dish = {
  id: string;
  name: string;
  restaurant: string;
  restaurant_id: string;
  cuisine: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  eta: number;
  distance_km: number;
  rating: number;
};
export type Line = Dish & { quantity: number };
export type Address = {
  city: string;
  line: string;
  area: string;
  pincode: string;
  lat: number;
  lng: number;
};
/** What is left to do before the server accepts an order. */
export type Needs =
  | "SIGN_IN_REQUIRED"
  | "ADDRESS_REQUIRED"
  | "PREFERENCES_REQUIRED";
export type AssistantLimits = { hourly: number; daily: number; maximum: number };
export type Profile = {
  assistant_limits?: AssistantLimits;
  city: string;
  diet: string;
  allergens: string[];
  budget: number;
};
export type Cart = {
  kitchens?: { restaurant_id: string; restaurant: string; total: number; eta: number }[];
  lines: Line[];
  total: number;
  eta: number;
  over_budget: boolean;
  deliver_to: string;
};
export type Quote = {
  confirmation_id: string;
  total: number;
  expires_at: number;
  requires_high_value_ack: boolean;
  first_yes?: string;
};
export type Stage =
  | "PLACED"
  | "ACCEPTED"
  | "PREPARING"
  | "OUT_FOR_DELIVERY"
  | "DELIVERED";
export type Order = {
  order_id: string;
  status: Stage | "CANCELLED";
  total: number;
  eta: number;
  lines: Line[];
  deliver_to: string;
  timeline: Record<Stage, number>;
  payment?: "PAID" | "REFUNDED";
  /** Orders placed by the same confirmation at other kitchens. */
  also?: { order_id: string; restaurant: string; total: number; eta: number }[];
};
export type Route = {
  order_id: string;
  restaurant: string;
  kitchen: [number, number];
  home: [number, number];
  distance_km: number;
  leaves: number;
  arrives: number;
  cancelled: boolean;
};
export type Member = {
  name: string;
  you: boolean;
  host: boolean;
  lines: Line[];
  subtotal: number;
  blocked: string[];
};
export type GroupOrder = {
  id: string;
  join_code: string;
  restaurant: string | null;
  status: "open" | "locked" | "ordered";
  members: Member[];
  total: number;
  eta: number;
  is_host: boolean;
  /** Only the host receives this. */
  deliver_to: string | null;
  expires_at: number;
  quote: Quote | null;
  order: null | { order_id: string; status: string; total: number };
};
export type ServerState = {
  approval_pending?: boolean;
  assistant_paused_until?: number | null;
  profile: Profile;
  cart: Cart;
  quote: Quote | null;
  order: Order | null;
  /** Every delivery from the latest checkout. */
  orders?: Order[];
  group: GroupOrder | null;
  email: string | null;
  address: Address | null;
  needs: Needs | null;
  /** Dishes in the bag that no longer fit the saved diet or allergies. */
  conflicts: string[];
};
export type Kitchen = {
  id: string;
  name: string;
  cuisine: string;
  rating: number;
  distance_km: number;
  is_open: boolean;
  open_hours: string;
};
export type Match = {
  kind: string;
  label: string;
  state: "ok" | "miss" | "blocked" | "unknown";
  note: string;
};
export type Option = { dish: Dish; match: Match[]; why: string };
export type Table = {
  pick: Option | null;
  others: Option[];
  asks: string[];
  title?: string;
  why?: string;
  left_out?: string | null;
};
export type MealPlan = {
  restaurant: string;
  items: { dish: Dish; quantity: number; people: string[] }[];
  total: number;
  per_person: number;
  eta: number;
  unlisted: string[];
  size: number;
  /** Set when the bag already holds something else. */
  replaces?: boolean;
};
export type Comparison = {
  dish: Dish;
  others: Dish[];
  compared: number;
  saving: number;
};
export type Spending = {
  month: string;
  total: number;
  orders: number;
  average: number;
  budget: number;
  over_budget: number;
  top_dish: string | null;
};
export type Reply = { message: string; action: string; table?: Table };

const messages: Record<string, string> = {
  DIFFERENT_RESTAURANT: "That dish comes from another kitchen.",
  TOO_MANY_KITCHENS: "A bag can hold up to 3 kitchens.",
  SIGN_IN_REQUIRED: "Sign in or create an account first.",
  ADDRESS_REQUIRED: "Add your delivery address first.",
  PREFERENCES_REQUIRED: "Confirm your diet and allergies first.",
  CART_CHANGED: "Your bag changed while you were deciding. Check it again.",
  PREVIEW_EXPIRED: "That price was held for 5 minutes and has run out.",
  TOO_LATE: "The kitchen has started, so this order can’t be cancelled now.",
  OVER_LIMIT: "That goes past the spending limit you gave for this bag.",
  INVALID_QUANTITY: "You can order up to 20 of each dish.",
  BLOCKED: "Something here clashes with your saved preferences.",
  EMPTY_CART: "Your bag is empty.",
  NOT_FOUND: "We couldn’t find that. It may have changed or expired.",
  GROUP_LOCKED: "The host has locked this order.",
  GROUP_FULL: "This group already has 20 people.",
  ALREADY_IN_GROUP: "You’re already in a group order.",
  DIFFERENT_CITY: "This group is ordering in another city.",
  HOST_ONLY: "Only the host can do that.",
  NO_GROUP: "This group order has ended.",
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code = "",
  ) {
    super(message);
  }
}

export async function api<T = unknown>(
  path: string,
  body?: object,
  method = "POST",
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(
      "/api/" + path,
      body
        ? {
            method,
            headers: { "Content-Type": "application/json", "X-Twiggy": "web" },
            body: JSON.stringify(body),
          }
        : { cache: "no-store" },
    );
  } catch {
    throw new ApiError("We can’t reach Twiggy. Check your connection.", 0);
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok)
    throw new ApiError(
      typeof data.detail === "string"
        ? data.detail
        : "That didn’t go through. Please try again.",
      response.status,
    );
  if (data.code)
    throw new ApiError(
      messages[data.code] || "That didn’t go through. Please try again.",
      200,
      data.code,
    );
  return data;
}
