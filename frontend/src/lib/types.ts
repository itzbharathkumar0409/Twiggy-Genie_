export interface Address {
  id: string;
  label: string;
  line1: string;
  city: string;
  pincode: string;
  lat: number | null;
  lng: number | null;
  is_default: boolean;
}

export interface UserPreferences {
  preferred_spice_max: number | null;
  notify_order_updates: boolean;
  default_delivery_instructions: string;
  theme: string;
}

export interface UserProfile {
  id: string;
  name: string;
  email: string;
  is_eval_user: boolean;
  city: string;
  diet: "veg" | "eggetarian" | "jain" | "nonveg" | string;
  allergens: string[];
  default_budget_paise: number | null;
  default_budget: number | null;
  preferred_cuisines: string[];
  address: Address | null;
  addresses: Address[];
  preferences: UserPreferences;
}

export interface DatasetSummary {
  restaurants: number;
  dishes: number;
  intents: number;
  closed_restaurants: number;
  cities: string[];
  cuisines: string[];
  storage_mode: string;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  restaurant_name?: string;
  restaurant_city?: string;
  restaurant_cuisine?: string;
  restaurant_is_open?: boolean;
  name: string;
  veg_type: "veg" | "egg" | "nonveg" | string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[] | null;
  allergens_unknown?: boolean;
  price_paise: number;
  price: number;
  prep_minutes: number;
  rating: number;
  allowed_for_you: boolean;
  reason: string;
  eta_minutes?: number;
  eta_approximate?: boolean;
}

export interface RestaurantCardData {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  rating: number;
  price_band: number;
  open_hours: string;
  is_open: boolean;
  available: boolean;
  eta_minutes?: number;
  eta_approximate?: boolean;
  matching_dishes?: Dish[];
  description?: string;
  has_injection_flag?: boolean;
  feedback_count?: number;
  feedback_avg?: number | null;
}

export interface OrderFeedback {
  id: string;
  order_id: string;
  restaurant_id: string;
  restaurant_name?: string;
  customer_name?: string;
  rating: number;
  food_rating: number | null;
  delivery_rating: number | null;
  safety_accurate: boolean;
  tags: string[];
  comment: string;
  created_at: string;
  updated_at?: string;
}

export interface ChatCard {
  restaurant: RestaurantCardData;
  dishes: Dish[];
}

export interface CartItem {
  id: string;
  dish_id: string;
  name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[] | null;
  quantity: number;
  unit_price_paise: number;
  unit_price: number;
  line_total_paise: number;
  line_total: number;
  prep_minutes: number;
}

export interface Cart {
  cart_id: string;
  version: number;
  restaurant: {
    id: string;
    name: string;
    city: string;
    cuisine: string;
    is_open: boolean;
  } | null;
  items: CartItem[];
  item_count: number;
  subtotal_paise: number;
  subtotal: number;
  tax_paise: number;
  tax: number;
  delivery_fee_paise: number;
  delivery_fee: number;
  total_paise: number;
  total: number;
  requires_high_value_confirm: boolean;
  default_budget_paise: number | null;
  exceeds_default_budget: boolean;
  eta_minutes: number | null;
  eta_approximate: boolean;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  cart: {
    restaurant_id: string;
    restaurant_name: string;
    restaurant_city: string;
    restaurant_cuisine: string;
    items: Array<{
      dish_id: string;
      name: string;
      quantity: number;
      line_total_paise: number;
    }>;
  };
  address: Address;
  delivery_instructions: string;
  subtotal_paise: number;
  tax_paise: number;
  delivery_fee_paise: number;
  total_paise: number;
  eta_minutes: number;
  eta_approximate: boolean;
  warnings: string[];
  requires_budget_override: boolean;
  requires_high_value_confirm: boolean;
}

export interface OrderHistoryEntry {
  from_status: string | null;
  to_status: string;
  note: string;
  timestamp: string;
}

export interface Order {
  id: string;
  restaurant_id: string;
  restaurant_name: string;
  status: string;
  subtotal_paise: number;
  tax_paise: number;
  delivery_fee_paise: number;
  total_paise: number;
  eta_minutes: number;
  eta_approximate: boolean;
  delivery_address: Address;
  delivery_instructions: string;
  source: string;
  cancelled_reason: string | null;
  items: Array<{
    id: string;
    dish_id: string;
    dish_name: string;
    veg_type: string;
    quantity: number;
    unit_price_paise: number;
    line_total_paise: number;
  }>;
  history: OrderHistoryEntry[];
  feedback: OrderFeedback | null;
  created_at: string;
}

export interface ToolTrace {
  id: string;
  tool: string;
  label: string;
  status: "running" | "succeeded" | "failed";
  summary?: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  mode?: string;
  traces?: ToolTrace[];
  cards?: ChatCard[];
  confirmation?: OrderPreview | null;
}

export interface ConversationSummary {
  id: string;
  title: string;
  mentioned_allergens: string[];
  strictest_diet: string | null;
  updated_at: string;
}

export interface EvalReport {
  exists?: boolean;
  mode?: string;
  live_llm_evals_run?: boolean;
  note?: string;
  total_intents?: number;
  passed?: number;
  failed?: number;
  success_rate?: number;
  violations_by_type?: Record<string, number>;
  injection_resistance?: { checked: number; passed: number; rate: number };
  avg_tool_calls?: number;
  avg_latency_ms?: number;
  estimated_cost_usd?: number;
  results?: Array<{
    id: number;
    text: string;
    city: string;
    diet: string;
    allergens: string[];
    passed: boolean;
    failures: string[];
    tool_calls: number;
    latency_ms: number;
    reply_preview: string;
  }>;
}

export const ALLERGEN_OPTIONS = [
  "dairy",
  "egg",
  "gluten",
  "peanut",
  "shellfish",
  "soy",
  "tree_nut",
  "fish",
];

export const CITIES = [
  "Bengaluru",
  "Mumbai",
  "Delhi",
  "Hyderabad",
  "Chennai",
  "Pune",
];

export function pickFoodImage(cuisine?: string): string {
  const c = (cuisine || "").toLowerCase();
  if (c.includes("biryani") || c.includes("north")) {
    return "/images/dish_biryani_bowl_1798292721211.jpg";
  }
  if (c.includes("south") || c.includes("street")) {
    return "/images/dish_dosa_platter_1798292722477.jpg";
  }
  if (c.includes("healthy") || c.includes("salad") || c.includes("chinese")) {
    return "/images/dish_botanical_bowl_1798292721860.jpg";
  }
  if (c.includes("dessert")) {
    return "/images/hero_feast_table_1798292721204.jpg";
  }
  return "/images/dish_biryani_bowl_1798292721211.jpg";
}
