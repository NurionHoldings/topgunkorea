"use client";

import { useEffect, useRef, useState } from "react";

const ENTRY_KEY = "tg-home-entry";
const LETTER_LEFT = 62 / 283;
const LETTER_RIGHT = 219 / 283;
const LOWER_BAND = 52 / 98;
const STAR_BAND = 75 / 98;

type PieceId = "wing-left" | "word" | "wing-right" | "lower-left" | "lower-right" | "star";
type LogoPiece = { id: PieceId; src: string; x: number; y: number; w: number; h: number };
type Phase = "jets" | "logo" | "motion";

function pieceId(x: number, y: number, width: number, height: number): PieceId {
  const xf = x / width;
  const yf = y / height;
  if (yf >= STAR_BAND) return "star";
  if (yf >= LOWER_BAND) return xf < 0.5 ? "lower-left" : "lower-right";
  if (xf < LETTER_LEFT) return "wing-left";
  if (xf > LETTER_RIGHT) return "wing-right";
  return "word";
}

function sliceLogo(img: HTMLImageElement): LogoPiece[] {
  const width = img.naturalWidth;
  const height = img.naturalHeight;
  const source = document.createElement("canvas");
  source.width = width;
  source.height = height;
  const sourceCtx = source.getContext("2d", { willReadFrequently: true });
  if (!sourceCtx) return [];
  sourceCtx.drawImage(img, 0, 0);
  const frame = sourceCtx.getImageData(0, 0, width, height);
  const data = frame.data;
  const baseR = data[0];
  const baseG = data[1];
  const baseB = data[2];
  const ids: PieceId[] = ["wing-left", "word", "wing-right", "lower-left", "lower-right", "star"];
  const layers = new Map<PieceId, { image: ImageData; ctx: CanvasRenderingContext2D; minX: number; minY: number; maxX: number; maxY: number; count: number }>();
  for (const id of ids) {
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) return [];
    layers.set(id, { image: ctx.createImageData(width, height), ctx, minX: width, minY: height, maxX: 0, maxY: 0, count: 0 });
  }
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const index = (y * width + x) * 4;
      const red = data[index];
      const green = data[index + 1];
      const blue = data[index + 2];
      const alpha = data[index + 3];
      if (alpha < 16) continue;
      const dr = red - baseR;
      const dg = green - baseG;
      const db = blue - baseB;
      if (dr * dr + dg * dg + db * db < 40 * 40) continue;
      const id = pieceId(x, y, width, height);
      const layer = layers.get(id);
      if (!layer) continue;
      layer.image.data[index] = red;
      layer.image.data[index + 1] = green;
      layer.image.data[index + 2] = blue;
      layer.image.data[index + 3] = alpha;
      layer.count += 1;
      if (x < layer.minX) layer.minX = x;
      if (y < layer.minY) layer.minY = y;
      if (x > layer.maxX) layer.maxX = x;
      if (y > layer.maxY) layer.maxY = y;
    }
  }
  for (const layer of layers.values()) layer.ctx.putImageData(layer.image, 0, 0);
  const pieces: LogoPiece[] = [];
  for (const id of ids) {
    const layer = layers.get(id);
    if (!layer || layer.count < 8) continue;
    const pieceWidth = layer.maxX - layer.minX + 1;
    const pieceHeight = layer.maxY - layer.minY + 1;
    const crop = document.createElement("canvas");
    crop.width = pieceWidth;
    crop.height = pieceHeight;
    const cropCtx = crop.getContext("2d");
    if (!cropCtx) continue;
    cropCtx.drawImage(layer.ctx.canvas, layer.minX, layer.minY, pieceWidth, pieceHeight, 0, 0, pieceWidth, pieceHeight);
    pieces.push({
      id,
      src: crop.toDataURL("image/png"),
      x: (layer.minX / width) * 100,
      y: (layer.minY / height) * 100,
      w: (pieceWidth / width) * 100,
      h: (pieceHeight / height) * 100,
    });
  }
  return pieces;
}

function Craft({ className }: { className: string }) {
  return (
    <svg className={className} viewBox="0 0 320 86" aria-hidden="true">
      <line x1="0" y1="46" x2="132" y2="46" stroke="#f7fcff" strokeWidth="2.4" strokeLinecap="round" opacity="0.75" />
      <line x1="18" y1="42" x2="118" y2="42" stroke="#ffffff" strokeWidth="1" opacity="0.35" />
      <path fill="#ffb15a" d="M124 43 L140 46 L124 49 Z" />
      <path fill="#101820" d="M136 44 L168 40 L186 16 L198 16 L184 40 L230 36 L286 34 L312 42 L304 50 L270 52 L214 54 L196 70 L184 70 L176 52 L156 50 L140 48 Z" />
      <path fill="#1a2834" d="M236 44 L156 30 L164 26 L242 42 Z" />
      <path fill="#d5e7f5" d="M250 36 C266 30 286 32 296 40 C280 42 262 42 250 36 Z" />
    </svg>
  );
}

export default function EntryGate() {
  const [open, setOpen] = useState(false);
  const [phase, setPhase] = useState<Phase>("jets");
  const [leaving, setLeaving] = useState(false);
  const [pieces, setPieces] = useState<LogoPiece[]>([]);
  const done = useRef(false);
  const closeTimer = useRef<number | null>(null);

  useEffect(() => {
    let play = false;
    try {
      const path = window.location.pathname;
      const home = path === "/" || path === "/index.html";
      play = home && !window.sessionStorage.getItem(ENTRY_KEY) && !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    } catch {
      play = false;
    }
    if (!play) {
      document.documentElement.classList.remove("tg-entry");
      return;
    }
    document.documentElement.classList.add("tg-entry");
    setOpen(true);
    let cancel = false;
    const finish = () => {
      if (done.current) return;
      done.current = true;
      try { window.sessionStorage.setItem(ENTRY_KEY, "1"); } catch { /* private mode still closes */ }
      document.documentElement.classList.remove("tg-entry");
      setLeaving(true);
      closeTimer.current = window.setTimeout(() => setOpen(false), 520);
    };
    const timers = [
      window.setTimeout(() => { if (!done.current) setPhase("logo"); }, 2400),
      window.setTimeout(() => { if (!done.current) setPhase("motion"); }, 4000),
      window.setTimeout(finish, 5900),
    ];
    (async () => {
      try {
        const text = await fetch("/brand/topgun-logo.svg").then((response) => response.text());
        const match = text.match(/base64,([^"]+)/);
        if (!match || cancel) return;
        const img = new Image();
        img.src = `data:image/png;base64,${match[1]}`;
        await img.decode();
        if (!cancel) setPieces(sliceLogo(img));
      } catch {
        /* the whole logo image remains as the fallback */
      }
    })();
    const node = document.querySelector(".entry-skip");
    return () => {
      cancel = true;
      timers.forEach((timer) => window.clearTimeout(timer));
      if (closeTimer.current) window.clearTimeout(closeTimer.current);
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const site = document.querySelector(".site");
    site?.setAttribute("aria-hidden", "true");
    const button = document.querySelector<HTMLButtonElement>(".entry-skip");
    button?.focus();
    return () => {
      document.body.style.overflow = previous;
      site?.removeAttribute("aria-hidden");
    };
  }, [open]);

  if (!open) return null;

  const status = phase === "jets"
    ? "푸른 하늘을 전투기가 지나갑니다."
    : phase === "logo"
      ? "로고가 나타났습니다."
      : "로고가 움직입니다.";

  const finishNow = () => {
    if (done.current) return;
    done.current = true;
    try { window.sessionStorage.setItem(ENTRY_KEY, "1"); } catch { /* private mode still closes */ }
    document.documentElement.classList.remove("tg-entry");
    setLeaving(true);
    closeTimer.current = window.setTimeout(() => setOpen(false), 520);
  };

  return (
    <div className={`entry-gate${leaving ? " is-exit" : ""}`} data-phase={phase} role="dialog" aria-modal="true" aria-label="TOP GUN KOREA 진입 화면">
      <p className="entry-status">{status}</p>
      <button type="button" className="entry-skip" onClick={finishNow}>건너뛰기</button>
      <div className="entry-sky" aria-hidden="true">
        <span className="entry-sun" />
        <span className="entry-cloud entry-cloud-a" />
        <span className="entry-cloud entry-cloud-b" />
        <span className="entry-cloud entry-cloud-c" />
        <span className="entry-haze" />
      </div>
      <div className="entry-craft" aria-hidden="true">
        <Craft className="entry-jet entry-jet-1" />
        <Craft className="entry-jet entry-jet-2" />
        <Craft className="entry-jet entry-jet-3" />
        <Craft className="entry-jet entry-jet-4" />
      </div>
      <div className="entry-logo">
        <div className="entry-mark" aria-hidden={pieces.length === 0}>
          {pieces.length ? pieces.map((piece) => (
            <span key={piece.id} className={`entry-piece ${piece.id}`} style={{ left: `${piece.x}%`, top: `${piece.y}%`, width: `${piece.w}%`, height: `${piece.h}%` }}>
              <img src={piece.src} alt="" />
              {piece.id === "word" ? <i className="entry-sheen" /> : null}
            </span>
          )) : <img className="entry-fallback" src="/brand/topgun-logo.svg" alt="TOP GUN" />}
        </div>
      </div>
    </div>
  );
}
