"use client";
import { workshopWhatsApp } from "@/lib/workshop";
import { useMemo, useState } from "react";
import { MediaGallery } from "@/components/ui/media-gallery";
import { Header } from "@/components/layout/header";
import { Footer } from "@/components/layout/footer";
import { ContactSection } from "@/components/sections/contact-section";
import { readBrushGrades } from "@/lib/brush-grades";
import type { Product } from "@/lib/catalogue";

export default function BrushDetails({product}: {product: Product}) {
  const [lang,setLang] = useState<"en"|"hi">("en");
  const hi = lang === "hi";
  const name = hi && product.name_hi || product.name;
  const grades = readBrushGrades(product.specifications);
  const prefill = useMemo(()=>({category:product.category, message:"Please quote for " + product.name + ".",timestamp:0}),[product.category,product.name]);
  return <div className="shop foundry" lang={lang}>
    <Header lang={lang} setLang={setLang}/>
    <main>
      <section className="cc-inner brush-detail">
        <a href="/#products">{hi ? "← ब्रश सूची" : "← Brush catalogue"}</a>
        <article className="brush-listing"><figure><MediaGallery title={name} media={[{url:product.image_url,kind:"image"}]} hi={hi}/></figure>
          <div className="brush-copy"><h1>{name}</h1><p>{hi && product.description_hi || product.description}</p>
            {grades.length > 0 && <div className="brush-grades"><h2>{hi ? "ग्रेड" : "Brush grades"}</h2>
              <ul>{grades.map(grade=><li key={grade}>{grade}</li>)}</ul></div>}
            <p>{hi ? "कोटेशन के लिए साइज़ और मात्रा भेजें।" : "For a quote, share the brush size and quantity. You can send a sample photo on WhatsApp."}</p>
            <div className="cc-tools"><a className="cc-action" href="#contact">{hi ? "कोटेशन माँगें" : "Request a quote"}</a>
              <a href={workshopWhatsApp+"?text="+encodeURIComponent(prefill.message)}>WhatsApp ↗</a></div>
          </div></article>
      </section>
      <ContactSection lang={lang} prefill={prefill}/>
    </main><Footer lang={lang}/></div>;
}
