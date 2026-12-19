"use client";
import { useRef, useState } from "react";
import { Expand, X, ChevronLeft, ChevronRight, Play } from "lucide-react";

type Media = {url: string; kind: "image" | "video"};
type Props = {title: string; media: Media[]; hi?: boolean};
export function MediaGallery({title, media, hi = false}: Props) {
  const [index, setIndex] = useState(0);
  const [expanded, setExpanded] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const startX = useRef<number | null>(null);
  const current = media[index] || media[0];
  if (!current) return null;
  function move(offset: number) {
    setIndex(i => Math.min(media.length - 1, Math.max(0, i + offset)));
  }
  function open() {
    setExpanded(true);
    dialog.current?.showModal();
  }
  const position = (index + 1) + " / " + media.length;
  const back = hi ? "पिछला" : "Previous slide";
  const next = hi ? "अगला" : "Next slide";
  const view = hi ? "पूरी स्क्रीन पर देखें" : "View full screen";
  const navigation = media.length > 1 && <>
    <button type="button" disabled={index === 0} aria-label={back} onClick={()=>move(-1)}><ChevronLeft/></button>
    <output aria-live="polite">{position}</output>
    <button type="button" disabled={index === media.length-1} aria-label={next} onClick={()=>move(1)}><ChevronRight/></button>
  </>;
  return <div className="media-gallery" onTouchStart={e=>{startX.current=e.touches[0].clientX;}}
    onTouchEnd={e=>{if(startX.current !== null) {
      const dx=e.changedTouches[0].clientX-startX.current;
      if(Math.abs(dx)>60) move(dx<0 ? 1 : -1);
      startX.current=null;
    }}}>
    <div className="gallery-cover">
      {current.kind === "image" ? <button type="button" className="gallery-image" aria-label={view+" · "+title} onClick={open}>
        <img src={current.url} alt={title} loading="lazy"/><Expand className="expand-glyph"/>
      </button> : <><video key={current.url} controls playsInline preload="metadata" src={current.url} aria-label={title}/>
        <button className="video-expand" type="button" onClick={e=>{e.currentTarget.parentElement?.querySelector("video")?.pause();open();}} aria-label={view}><Expand/></button></>}
    </div>
    {media.length>1 && <div className="gallery-strip">
      <div className="gallery-thumbs">{media.map((m,i)=><button key={m.url} type="button" aria-label={title+" · "+(i+1)}
        aria-pressed={index===i} onClick={()=>setIndex(i)}>{m.kind==="image"?<img src={m.url} alt="" loading="lazy"/>:<Play/>}</button>)}</div>
      <div className="gallery-nav">{navigation}</div>
    </div>}
    <dialog ref={dialog} className="media-dialog" aria-label={title} onClose={()=>setExpanded(false)}
      onKeyDown={e=>{if(e.key==="ArrowLeft") move(-1); if(e.key==="ArrowRight") move(1);}}>
      {expanded && <div className="viewer-shell"><header><strong>{title}</strong>
        <button type="button" aria-label={hi?"बंद करें":"Close viewer"} onClick={()=>dialog.current?.close()}><X/></button></header>
        {current.kind==="video"?<video key={current.url} controls playsInline src={current.url}/>:<img src={current.url} alt={title}/>}
        <div className="gallery-nav">{navigation}</div>
      </div>}
    </dialog>
  </div>;
}
