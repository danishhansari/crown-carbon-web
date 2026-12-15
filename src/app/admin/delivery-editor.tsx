"use client";
import { FormEvent, useRef, useState } from "react";
import { PageControls } from "@/components/ui/page-controls";
import { cataloguePage, catalogueRequest, categories } from "@/lib/catalogue";
import { dispatchDate, ManagedOrder } from "@/lib/past-orders";

export function DeliveryEditor({adminKey,onError}:{adminKey:string; onError:(error:unknown)=>void}) {
  const [files,setFiles]=useState<File[]>([]);
  const [busy,setBusy]=useState(false);
  const [notice,setNotice]=useState("");
  const [entries,setEntries]=useState<ManagedOrder[]>([]);
  const [loaded,setLoaded]=useState(false);
  const [page,setPage]=useState(1);
  const [hasNext,setHasNext]=useState(false);
  const requestId = useRef("");
  const headers = {"X-Admin-Key": adminKey};
  async function refresh(target: number) {
    let result = await cataloguePage<ManagedOrder>("admin/past-orders",target,{headers});
    if (!result.items.length && target > 1) {
      target = 1;
      result = await cataloguePage<ManagedOrder>("admin/past-orders",target,{headers});
    }
    setEntries(result.items); setHasNext(result.has_next); setPage(target); setLoaded(true);
  }
  async function load(target: number) {
    setBusy(true); setNotice("");
    try { await refresh(target); }
    catch (error) { onError(error); setNotice("Could not load past orders. Try refreshing the list."); }
    finally { setBusy(false); }
  }
  async function publish(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form=event.currentTarget;
    const data=new FormData(form);
    if (!files.length) { setNotice("Choose at least one photo or video."); return; }
    for (const file of files) data.append("file", file);
    if (!requestId.current) requestId.current=crypto.randomUUID();
    data.set("request_id",requestId.current);
    setBusy(true);
    try {
      const saved:ManagedOrder=await catalogueRequest("admin/past-orders",{method:"POST",headers,body:data});

      requestId.current="";
      form.reset(); setFiles([]);
      setNotice("Order #"+saved.id+" published.");
      try { await refresh(1); } catch { setNotice("Order published. Refresh the list to see it."); }
    } catch(e) {onError(e); setNotice(e instanceof Error?e.message:"Could not save the order.");}
    finally {setBusy(false);}
  }
  async function remove(order:ManagedOrder) {
    if (!window.confirm("Remove this order and its media from the website?")) return;
    setBusy(true);
    try {
      await catalogueRequest("media/"+order.id,{method:"DELETE",headers});
      setEntries(previous=>previous.filter(item=>item.id!==order.id));
      setNotice("Order removed.");
      try { await refresh(page); } catch { setNotice("Order removed. Refresh the list to update the page."); }
    } catch(e) {onError(e); setNotice(e instanceof Error?e.message:"Could not remove this order.");}
    finally {setBusy(false);}
  }
  return <details className="cc-delivery-admin" onToggle={e=>{
    if(e.currentTarget.open && !loaded && !busy) load(1);
  }}><summary>Past orders</summary><form onSubmit={publish} onChange={()=>{requestId.current="";}}><fieldset disabled={busy}>
    <label>Title<input name="title" required maxLength={160}/></label>
    <label>Category<select name="category" defaultValue="carbon-brushes">{Object.entries(categories).map(([value,labels])=><option key={value} value={value}>{labels[0]}</option>)}</select></label>
    <label>User or customer ID · private, optional<input name="user_id" maxLength={120}/></label>
    <label>Batch size (pieces)<input name="batch_size" type="number" inputMode="numeric" min="1" max="999999999" step="1" required/></label>
    <label>Dispatch month<input name="dispatch_month" type="month" required/></label>
    <label>Description · optional<textarea name="description" rows={2} maxLength={2000}/></label>
    <label>Showcase photos and videos
      <small>Choose up to 8 files. The first opens the gallery. MP4 videos can be up to 30 seconds.</small>
      <input type="file" multiple accept="image/jpeg,image/png,image/webp,video/mp4" onChange={event=>{
        const added=Array.from(event.target.files || []);
        event.target.value="";
        if (added.length + files.length > 8) { setNotice("Choose up to 8 files per order."); return; }
        setFiles(previous=>[...previous,...added]); setNotice("");
      }}/>
    </label>
    {files.length > 0 && <ol className="gallery-files">{files.map((file,index)=><li key={index}>
      <span>{index+1}. {file.name}</span><button type="button" aria-label={"Remove "+file.name} onClick={()=>{
        requestId.current=""; setFiles(previous=>previous.filter((_,i)=>i!==index));
      }}>Remove</button>
    </li>)}</ol>}
    <button disabled={busy} className="cc-action">Publish past order</button>
  </fieldset></form>{notice && <p role="status">{notice}</p>}
  <a href="/past-orders">View published orders ↗</a>
  <button type="button" disabled={busy} onClick={()=>load(page)}>Refresh orders</button>
  {entries.length>0 && <ul>{entries.map(order=><li key={order.id}><span>#{order.id} · {order.title}<small>{[order.batch_size && order.batch_size.toLocaleString("en-IN")+" pieces",order.dispatch_month && dispatchDate(order.dispatch_month,"en"),order.user_id].filter(Boolean).join(" · ")}</small></span>
    <button disabled={busy} onClick={()=>remove(order)}>Remove</button></li>)}</ul>}
  <PageControls page={page} hasNext={hasNext} busy={busy} onPage={load}/></details>;
}
