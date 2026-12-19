"use client";
import { FormEvent, useRef, useState } from "react";
import { MediaGallery } from "@/components/ui/media-gallery";
import { PageControls } from "@/components/ui/page-controls";
import { cataloguePage, catalogueRequest, categories } from "@/lib/catalogue";
import { dispatchDate, ManagedOrder } from "@/lib/past-orders";

export function DeliveryEditor({adminKey,onError}:{adminKey:string; onError:(error:unknown)=>void}) {
  const [replaceGallery,setReplaceGallery]=useState(false);
  const [editing,setEditing]=useState<ManagedOrder|null>(null);
  const formRef=useRef<HTMLFormElement>(null);
  function selectOrder(order:ManagedOrder|null) {
    setReplaceGallery(false); setEditing(order); setFiles([]); setNotice(""); requestId.current="";
    formRef.current?.scrollIntoView({block:"start"});
  }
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
    if ((!editing || replaceGallery) && !files.length) { setNotice("Choose at least one photo or video."); return; }
    for (const file of files) data.append("file", file);
    if (!requestId.current) requestId.current=crypto.randomUUID();
    data.set("request_id",requestId.current);
    setBusy(true);
    try {
      if (editing && replaceGallery) data.set("replace_gallery","true");
      if (editing) data.set("revision",editing.revision || "");
      const path = editing ? "admin/past-orders/"+editing.id : "admin/past-orders/gallery";
      const saved:ManagedOrder=await catalogueRequest(path,{method:editing?"PUT":"POST",headers,body:data});


      requestId.current="";
      form.reset(); setFiles([]); setEditing(null); setReplaceGallery(false);
      setNotice("Order #"+saved.id+" saved.");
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
  }}><summary>Past orders</summary><form key={editing?.id ?? "new"} ref={formRef} onSubmit={publish} onChange={()=>{requestId.current="";}}><fieldset disabled={busy}>
    {editing && <h3>Edit order #{editing.id}</h3>}
    <label>Title<input defaultValue={editing?.title} name="title" required maxLength={160}/></label>
    <label>Category<select name="category" defaultValue={editing?.category || "carbon-brushes"}>{Object.entries(categories).map(([value,labels])=><option key={value} value={value}>{labels[0]}</option>)}</select></label>
    <label>User or customer ID · private, optional<input defaultValue={editing?.user_id || ""} name="user_id" maxLength={120}/></label>
    <label>Batch size (pieces)<input defaultValue={editing?.batch_size ?? ""} name="batch_size" type="number" inputMode="numeric" min="1" max="999999999" step="1" required/></label>
    <label>Dispatch month<input defaultValue={editing?.dispatch_month || ""} name="dispatch_month" type="month" required/></label>
    <label>Description · optional<textarea defaultValue={editing?.description || ""} name="description" rows={2} maxLength={2000}/></label>
    {editing && <MediaGallery title={editing.title} media={editing.media?.length ? editing.media : [{kind:"image",url:editing.image_url}]}/>}
    {editing && <label><input type="checkbox" checked={replaceGallery} onChange={e=>{setReplaceGallery(e.target.checked);setFiles([]);}}/>Replace this gallery with new files</label>}
    <div className="order-pickers"><strong>Showcase photos and videos</strong>
      <small>Choose from your photo library or browse folders. Up to 8 files per order. MP4 up to 30 seconds.</small>
      {["Photo library","Browse files"].map((label,i)=><label key={label}>{label}
        <input type="file" multiple accept={i===0 ? "image/*" : undefined} onChange={event=>{
          const added=Array.from(event.target.files || []);
          event.target.value="";
          if (added.some(f=>!/[.](jpe?g|png|webp|mp4)$/i.test(f.name))) {
            setNotice("Choose JPEG, PNG, WebP or MP4 files."); return;
          }
          const existing=editing && !replaceGallery ? editing.media?.length || 1 : 0;
          if (added.length + files.length + existing > 8) { setNotice("Choose up to 8 files per order."); return; }
          setFiles(previous=>[...previous,...added]); setNotice("");
        }}/>
      </label>)}
    </div>
    {files.length > 0 && <ol className="gallery-files">{files.map((file,index)=><li key={index}>
      <span>{index+1}. {file.name}</span><button type="button" aria-label={"Remove "+file.name} onClick={()=>{
        requestId.current=""; setFiles(previous=>previous.filter((_,i)=>i!==index));
      }}>Remove</button>
    </li>)}</ol>}
    <button disabled={busy} className="cc-action">{editing?"Save order":"Publish past order"}</button>
    {editing && <button type="button" onClick={()=>selectOrder(null)}>Cancel edit</button>}
  </fieldset></form>{notice && <p role="status">{notice}</p>}
  <a href="/past-orders">View published orders ↗</a>
  <button type="button" disabled={busy} onClick={()=>load(page)}>Refresh orders</button>
  {entries.length>0 && <ul>{entries.map(order=><li key={order.id}><div className="managed-order"><MediaGallery title={order.title} media={order.media?.length ? order.media : [{kind:"image",url:order.image_url}]}/><span>#{order.id} · {order.title}<small>{[order.batch_size && order.batch_size.toLocaleString("en-IN")+" pieces",order.dispatch_month && dispatchDate(order.dispatch_month,"en"),order.user_id].filter(Boolean).join(" · ")}</small></span>
    <button type="button" disabled={busy} onClick={()=>selectOrder(order)}>Edit order</button>
    <button disabled={busy || editing?.id===order.id} onClick={()=>remove(order)}>Remove</button></div></li>)}</ul>}
  <PageControls page={page} hasNext={hasNext} busy={busy} onPage={load}/></details>;
}
