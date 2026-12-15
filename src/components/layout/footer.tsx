import { workshopEmail } from "@/lib/workshop";
import { ArrowUpRight } from "lucide-react";

import { WhatsAppButton } from "@/components/ui/whatsapp-button";
import { CookieChoice } from "./cookie-choice";

export function Footer({lang}: {lang:"en"|"hi"}) {
  const hi = lang === "hi";
  return <footer className="crown-footer"><div className="shop-width">
    <a href="/" className="footer-brand" aria-label="Crown Carbon Brush">
      <img src="/crown-carbon-brush-light.png" alt="" width="992" height="216"/>
    </a>
    <div className="footer-links">
      <a href="/#products">{hi?"ब्रश सूची":"Brush catalogue"}</a>
      <a href="/past-orders">{hi?"पिछले ऑर्डर":"Past orders"}</a>
      <a href="/privacy">{hi?"गोपनीयता":"Privacy"}</a>
      <CookieChoice lang={lang}/>
      <a href={"mailto:" + workshopEmail}>{workshopEmail} <ArrowUpRight size={15}/></a>
    </div>
  </div><WhatsAppButton lang={lang}/></footer>;
}
