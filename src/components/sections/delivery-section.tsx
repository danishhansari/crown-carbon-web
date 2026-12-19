"use client";
import { MediaGallery } from "@/components/ui/media-gallery";
import { categories } from "@/lib/catalogue";
import { dispatchDate, PastOrder } from "@/lib/past-orders";

type Props = { orders: PastOrder[]; lang: "en" | "hi"; category: string; onCategory: (category: string) => void };
export function DeliverySection({ orders, lang, category, onCategory }: Props) {
  const hi = lang === "hi";
  return <section id="past-orders" className="order-sheet shop-width">
    <header className="orders-heading"><h1>{hi ? "पिछले ऑर्डर" : "Past orders"}</h1>
    <label>{hi?"श्रेणी":"Category"} <select value={category} onChange={e=>onCategory(e.target.value)}>
      <option value="">{hi?"सभी":"All categories"}</option>{Object.entries(categories).map(([id,label])=><option key={id} value={id}>{label[hi?1:0]}</option>)}</select></label></header>
    <div className="orders-grid">
    {orders.map(batch => {
      const isPreview = batch.is_sample;
      const title = isPreview ? (hi ? "कार्बन ब्रश" : "Carbon brushes") : batch.title;
      return <figure className="order-entry" key={batch.id}>
        <MediaGallery title={title} hi={hi} media={batch.media?.length ? batch.media : [{url:batch.image_url,kind:"image"}]}/>
        <figcaption>{isPreview && <small>{hi?"नमूना ऑर्डर":"Sample order"}</small>}<h2>{title}</h2>
          {(batch.batch_size || batch.dispatch_month) && <dl>
            {batch.batch_size && <div><dt>{hi ? "बैच की मात्रा" : "Batch size"}</dt><dd>{batch.batch_size.toLocaleString(hi?"hi-IN":"en-IN")} {hi?"पीस":"pieces"}</dd></div>}
            {batch.dispatch_month && <div><dt>{hi ? "डिस्पैच" : "Dispatched"}</dt><dd>{dispatchDate(batch.dispatch_month,lang)}</dd></div>}
          </dl>}
          {!isPreview && batch.description && <p>{batch.description}</p>}
          <a className="order-enquire" href="/#contact">{hi ? "ऐसे बैच के लिए पूछें" : "Enquire about a similar batch"} ↗</a>
        </figcaption>
      </figure>;
    })}</div>
    {!orders.length && <p className="dispatch-empty"><a href="/#contact">{hi ? "बैच की जानकारी के लिए संपर्क करें" : "Ask the workshop about a previous batch"}</a></p>}
  </section>;
}
