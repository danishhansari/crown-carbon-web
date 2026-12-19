export type PastOrder = {
  id: number;
  title: string;
  image_url: string;
  media?: { url: string; kind: "image" | "video" }[];
  category: string | null;
  description: string;
  batch_size: number | null;
  dispatch_month: string | null;
  is_sample: boolean;
};

export type ManagedOrder = PastOrder & { revision?: string; user_id: string | null };

export function dispatchDate(month: string, lang: "en" | "hi") {
  return new Intl.DateTimeFormat(lang === "hi" ? "hi-IN" : "en-IN", {
    month:"long", year:"numeric", timeZone:"UTC",
  }).format(new Date(month + "-01T00:00:00Z"));
}
