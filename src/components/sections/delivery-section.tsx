"use client";
import { useRef, useState } from "react";
import { categories } from "@/lib/catalogue";
import { dispatchDate, PastOrder } from "@/lib/past-orders";

function OrderGallery({batch, hi}: {batch: PastOrder; hi: boolean}) {
  const media = batch.media?.length ? batch.media : [{url: batch.image_url, kind: "image"}];
  const track = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState(0);
  function slide(index: number) {
    const el = track.current;
    if (el) el.scrollTo({left: el.clientWidth * index, behavior: "instant"});
  }
  return <div className="batch-gallery" role="region" aria-label={batch.title}>
    <div className="batch-track" ref={track} tabIndex={media.length > 1 ? 0 : undefined}
      onScroll={event=>{
        const el=event.currentTarget;
        const index=Math.round(el.scrollLeft / el.clientWidth);
        setActive(index);
        Array.from(el.children).forEach((child,i)=>{ if(i!==index) child.querySelector("video")?.pause(); });
      }}>
      {media.map((item,i)=><div className="batch-slide" key={item.url}>
        {item.kind==="video" ? <video controls playsInline preload="none" aria-label={batch.title+" · "+(i+1)}>
          <source src={item.url} type="video/mp4"/>
        </video> : <img src={item.url} loading="lazy" alt={batch.title+" · "+(i+1)}/>}
      </div>)}
    </div>
    {batch.is_sample && <span className="batch-sample">{hi ? "नमूना ऑर्डर" : "Sample order"}</span>}
    {media.length>1 && <div className="batch-navigation">
      <button type="button" disabled={!active} aria-label={hi?"पिछला":"Previous slide"} onClick={()=>slide(active-1)}>←</button>
      <output aria-live="polite">{active+1} / {media.length}</output>
      <button type="button" disabled={active===media.length-1} aria-label={hi?"अगला":"Next slide"} onClick={()=>slide(active+1)}>→</button>
    </div>}
  </div>;
}

type Props = { orders: PastOrder[]; lang: "en" | "hi"; category: string; onCategory: (category: string) => void };
export function DeliverySection({ orders, lang, category, onCategory }: Props) {
  const hi = lang === "hi";
  return <section id="past-orders" className="order-sheet shop-width">
    <h1>{hi ? "पिछले ऑर्डर" : "Past orders"}</h1>
    <label>{hi?"श्रेणी":"Category"} <select value={category} onChange={e=>onCategory(e.target.value)}>
      <option value="">{hi?"सभी":"All categories"}</option>{Object.entries(categories).map(([id,label])=><option key={id} value={id}>{label[hi?1:0]}</option>)}</select></label>
    {orders.map(batch => {
      const isPreview = batch.is_sample;
      const title = isPreview ? (hi ? "कार्बन ब्रश" : "Carbon brushes") : batch.title;
      return <figure className="order-entry" key={batch.id}>
        <OrderGallery batch={batch} hi={hi}/>
        <figcaption><h2>{title}</h2>
          {(batch.batch_size || batch.dispatch_month) && <dl>
            {batch.batch_size && <div><dt>{hi ? "बैच की मात्रा" : "Batch size"}</dt><dd>{batch.batch_size.toLocaleString(hi?"hi-IN":"en-IN")} {hi?"पीस":"pieces"}</dd></div>}
            {batch.dispatch_month && <div><dt>{hi ? "डिस्पैच" : "Dispatched"}</dt><dd>{dispatchDate(batch.dispatch_month,lang)}</dd></div>}
          </dl>}
          {!isPreview && batch.description && <p>{batch.description}</p>}
          <a className="order-enquire" href="/#contact">{hi ? "ऐसे बैच के लिए पूछें" : "Enquire about a similar batch"} ↗</a>
        </figcaption>
      </figure>;
    })}
    {!orders.length && <p className="dispatch-empty"><a href="/#contact">{hi ? "बैच की जानकारी के लिए संपर्क करें" : "Ask the workshop about a previous batch"}</a></p>}
  </section>;
}
