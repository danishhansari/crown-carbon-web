import { getApiBaseUrl } from "./api";

export const categories = {
  "carbon-brushes": ["Carbon brushes", "कार्बन ब्रश"],
  "brush-holders": ["Brush holders", "ब्रश होल्डर"],
  "slip-rings": ["Slip rings", "स्लिप रिंग"],
  springs: ["Springs", "स्प्रिंग"],
  "custom-solution": ["Custom components", "कस्टम पार्ट्स"],
};
export type Product = {
  id: string; category: string; name: string; description: string; specifications: string;
  name_hi: string; description_hi: string; specifications_hi: string;
  published: boolean; image_url: string; revision: number;
};

export class AdminPasswordError extends Error {
  constructor() { super("The workshop password was not accepted. Enter the current admin password."); }
}

export async function catalogueRequest(path: string, options: RequestInit = {}) {
  const base = getApiBaseUrl();
  if (!base) throw new Error("The catalogue API address has not been configured.");
  const res = await fetch(base + "/api/" + path, { cache: "no-store", ...options });
  if (res.status === 401 && new Headers(options.headers).has("X-Admin-Key")) throw new AdminPasswordError();
  if ((res.status === 404 || res.status === 405) && path === "admin/past-orders/gallery") throw new Error("Gallery uploads need the updated workshop API. Your selected files are still here.");
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(typeof data.detail === "string" ? data.detail : "The catalogue request failed.");
  }
  return res.status === 204 ? null : res.json();
}

export type CataloguePage<T> = { items: T[]; has_next: boolean };

export async function cataloguePage<T>(path: string, page: number, options: RequestInit = {}, category = ""): Promise<CataloguePage<T>> {
  const query = new URLSearchParams({page: String(page)});
  if (category) query.set("category", category);
  const result = await catalogueRequest(path + "?" + query, options);
  if (!Array.isArray(result?.items) || typeof result.has_next !== "boolean") {
    throw new Error("The gallery is temporarily unavailable. Please try again after the API update.");
  }
  return result;
}

export function brushPath(id: string) {
  return "/carbon-brushes/" + encodeURIComponent(id);
}

export function cataloguePath(page: number) {
  return page === 1 ? "/" : "/?page=" + page;
}
