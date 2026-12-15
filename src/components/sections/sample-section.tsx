import { workshopWhatsApp } from "@/lib/workshop";
import { Package, Ruler, Hammer, Truck, ArrowUpRight } from "lucide-react";

const steps = [
  {icon:Package, en:["Post your sample","Send your old brush to our Malad workshop."], hi:["सैंपल भेजें","अपना पुराना ब्रश हमारी मलाड वर्कशॉप में भेजें।"]},
  {icon:Ruler, en:["We check it","We measure the block and check its grade and wire."], hi:["हम जाँचते हैं","हम ब्रश का माप लेते हैं और उसका ग्रेड व तार जाँचते हैं।"]},
  {icon:Hammer, en:["We make your batch","We shape the brushes and check that each lead holds firm."], hi:["आपका बैच बनता है","हम ब्रश बनाते हैं और देखते हैं कि तार मज़बूती से जुड़ा है।"]},
  {icon:Truck, en:["We deliver","Your finished brushes are packed and sent to you."], hi:["डिलीवरी होती है","तैयार ब्रश पैक करके आपके पते पर भेजते हैं।"]},
];

export function SampleSection({lang}:{lang:"en"|"hi"}) {
  const hi = lang === "hi";
  return <section id="match" className="brush-process"><div className="shop-width">
    <div className="process-title"><h2>{hi?"खास माप का ब्रश कैसे बनता है":"Matching an unusual size"}</h2>
      <a href={workshopWhatsApp}>{hi?"वर्कशॉप से बात करें":"Talk to the workshop"} <ArrowUpRight size={17}/></a></div>
    <div className="sizing-guide">
      <img src="/assets/carbon_image/carbonheader.jpeg" loading="lazy" alt={hi?"कॉपर तार और टर्मिनल वाला कार्बन ब्रश":"Carbon brush with copper leads and a terminal"}/>
      <p>{hi?"सामान्य ब्रश के लिए माप, ग्रेड और मात्रा बताएँ। अगर माप पता नहीं है या ब्रश खास आकार का है, तो हम आपके सैंपल से मिलान करते हैं।":"For a standard brush, tell us the size, grade and quantity. When the size is unusual or unknown, we match the replacement to your original brush."} <a className="quote-guide-link" href="/guides/carbon-brush-quote">{hi?"कोटेशन के लिए क्या भेजें":"What to send for a quote"} ↗</a></p>
    </div>
    <ol>{steps.map((step, index) => <li key={step.en[0]}>
      <div className="process-track"><span><step.icon size={23} strokeWidth={1.6} aria-hidden="true"/></span></div>
      <h3><span>{index+1}.</span> {step[lang][0]}</h3><p>{step[lang][1]}</p>
    </li>)}</ol>
  </div></section>;
}
