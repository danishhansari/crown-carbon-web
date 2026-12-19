"use client";
import { Eye, EyeOff } from "lucide-react";
import { readBrushGrades, setBrushGrades } from "@/lib/brush-grades";
import { QuoteLeads } from "./quote-leads";
import { MediaGallery } from "@/components/ui/media-gallery";
import { DeliveryEditor } from "./delivery-editor";
import { FormEvent, useState } from "react";
import { PageControls } from "@/components/ui/page-controls";
import { AdminPasswordError, cataloguePage, catalogueRequest, categories, Product } from "@/lib/catalogue";

function newProduct(): Product {
  return {id: crypto.randomUUID(), category: "carbon-brushes", name:"", description:"", specifications:"",
    name_hi:"", description_hi:"", specifications_hi:"", published:false, image_url:"", revision:0};
}
const messageOf = (e: unknown) => e instanceof Error ? e.message : "Please try again.";

export default function Admin() {
  const [key, setKey] = useState("");
  const [needsPassword,setNeedsPassword] = useState(false);
  const [loginNotice,setLoginNotice] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rows, setRows] = useState<Product[] | null>(null);
  const [page, setPage] = useState(1);
  const [hasNext, setHasNext] = useState(false);
  const [item, setItem] = useState<Product | null>(null);
  const [grades,setGrades] = useState("");
  const [photo, setPhoto] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const headers = {"X-Admin-Key": key};

  function checkPassword(error: unknown) {
    if (error instanceof AdminPasswordError) {
      setLoginNotice(""); setShowPassword(false); setNeedsPassword(true);
    }
  }
  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const password = String(new FormData(event.currentTarget).get("password") || "").trim();
    setBusy(true); setLoginNotice("");
    try {
      await refresh(needsPassword ? page : 1, password);
      setKey(password); setNeedsPassword(false); setShowPassword(false);
      setNotice(needsPassword ? "Signed in. You can retry your last action." : "");
    } catch (error) { setLoginNotice(messageOf(error)); }
    finally { setBusy(false); }
  }
  async function refresh(target: number, password = key) {
    const result = await cataloguePage<Product>("admin/products", target, {headers: {"X-Admin-Key": password}});
    setRows(result.items); setPage(target); setHasNext(result.has_next);
  }
  async function load(target: number) {
    setBusy(true); setNotice("");
    try {await refresh(target);}
    catch (e) {checkPassword(e); setNotice(messageOf(e));}
    finally {setBusy(false);}
  }
  function edit(row: Product | null) {setItem(row); setGrades(row ? readBrushGrades(row.specifications).join(", ") : ""); setPhoto(null); setNotice("");}
  async function save(event: FormEvent) {
    event.preventDefault();
    if (!item) return;
    if (!item.revision && !photo) { setNotice("Choose a product photo."); return; }
    setBusy(true); setNotice("");
    try {
      const {id, revision, image_url: _image, ...details} = item;
      if (details.category === "carbon-brushes") {
        details.specifications = setBrushGrades(details.specifications, grades);
      }
      const data = new FormData();
      data.set("details", JSON.stringify(details)); data.set("revision", String(revision));
      if (photo) data.set("photo", photo);
      await catalogueRequest("admin/products/" + id, {method:"PUT", headers, body:data});
      setItem(null);
      setNotice(details.published ? "Published to the catalogue." : "Saved as a draft.");
      try {await refresh(revision ? page : 1);}
      catch {setNotice("Saved. Refresh the list to get the latest photo.");}
    } catch (e) {checkPassword(e); setNotice(messageOf(e));}
    finally {setBusy(false);}
  }
  function field(label:string, prop:"name"|"name_hi"|"description"|"description_hi"|"specifications"|"specifications_hi", multiline=false) {
    if (!item) return null;
    const props = {value:item[prop], required:prop === "name" || prop === "description", maxLength:multiline ? 4000 : 160,
      onChange:(e: React.ChangeEvent<HTMLInputElement|HTMLTextAreaElement>) => setItem({...item,[prop]:e.target.value})};
    return <label>{label}{multiline ? <textarea rows={3} {...props}/> : <input {...props}/>}</label>;
  }
  return <>
  {(rows === null || needsPassword) && <main className="owner-login">
    <a href="/" className="shop-brand"><img src="/crown-carbon-brush.png" alt="Crown Carbon Brush" width="992" height="216"/></a>
    <form onSubmit={signIn}>
      <h1>Workshop sign-in</h1><p>{needsPassword ? "Enter your current workshop password to continue. Your form and selected files are still here." : "Manage your brushes and past orders."}</p>
      <label htmlFor="owner-password">Password</label>
      <div className="password-input"><input id="owner-password" type={showPassword ? "text" : "password"} required autoComplete="current-password" name="password" disabled={busy}/>
        <button type="button" aria-label={showPassword ? "Hide password" : "Show password"} onClick={()=>setShowPassword(!showPassword)}>{showPassword ? <EyeOff size={19}/> : <Eye size={19}/>}</button></div>
      {loginNotice && <p className="cc-notice" role="alert">{loginNotice}</p>}
      <button className="cc-action" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
    </form>
    <a href="/" className="login-back">← Back to the workshop</a>
  </main>}
  {rows !== null && <div hidden={needsPassword}><main className="cc-admin"><a href="/">← View website</a><h1>Catalogue admin</h1>
    {notice && <p className="cc-notice" role="status">{notice}</p>}
    {item ? <form onSubmit={save}><fieldset disabled={busy}><h2>{item.revision ? "Edit product" : "Add product"}</h2>
      {field("Product name","name")}
      <label>Category<select value={item.category} onChange={e=>setItem({...item,category:e.target.value})}>{Object.entries(categories).map(([id,label])=><option key={id} value={id}>{label[0]}</option>)}</select></label>
      {field("Description","description",true)}
      {item.category === "carbon-brushes" ? <label>Grades · separate codes with commas<input value={grades} maxLength={500} placeholder="EG251, MC79, SG30" onChange={e=>setGrades(e.target.value)}/></label> : field("Technical details · optional","specifications",true)}
      <details><summary>Hindi translation · optional</summary>{field("Hindi name","name_hi")}{field("Hindi description","description_hi",true)}{item.category !== "carbon-brushes" && field("Hindi technical details","specifications_hi",true)}</details>
      {item.image_url && <MediaGallery title={item.name} media={[{url:item.image_url,kind:"image"}]}/>}
      <div className="order-pickers"><strong>{item.revision ? "Replace photo · optional" : "Product photo"}</strong>
        {["Photo library","Browse files"].map((label,i)=><label key={label}>{label}
          <input type="file" accept={i===0 ? "image/*" : undefined} onChange={e=>{
            const file=e.target.files?.[0]; e.target.value="";
            if (!file) return;
            if (!/[.](jpe?g|png|webp)$/i.test(file.name)) {setNotice("Choose a JPEG, PNG or WebP photo.");return;}
            setPhoto(file);setNotice("");
          }}/>
        </label>)}
        {photo && <small>{photo.name}</small>}
      </div>
      <label><input type="checkbox" checked={item.published} onChange={e=>setItem({...item,published:e.target.checked})}/> Show in public catalogue</label>
      <div className="cc-tools"><button className="cc-action">Save product</button><button type="button" onClick={()=>edit(null)}>Cancel</button></div>
    </fieldset></form> : <>
      <div className="cc-tools"><button disabled={busy} className="cc-action" onClick={()=>edit(newProduct())}>Add product</button>
        <button disabled={busy} onClick={()=>load(page)}>Refresh list</button><button disabled={busy} onClick={()=>{setRows(null);setKey("");setShowPassword(false);setNotice("");}}>Sign out</button></div>
      <ul>{rows.map(row=><li key={row.id}><div><strong>{row.name}</strong><small>{row.published ? "Published" : "Draft"}</small></div><button disabled={busy} onClick={()=>edit(row)}>Edit<span className="sr-only"> {row.name}</span></button></li>)}</ul>
      <PageControls page={page} hasNext={hasNext} busy={busy} onPage={load}/>
      <QuoteLeads adminKey={key}/>
      <DeliveryEditor adminKey={key} onError={checkPassword}/>
    </>}
  </main></div>}
  </>;
}
