"use client";

import { useEffect, type CSSProperties, type ReactNode, type RefObject } from "react";
import { Camera, CameraOff, Flashlight, FlashlightOff, Loader2, RotateCcw, X } from "lucide-react";
import type { Hint, useCamera } from "@/lib/camera";
import { cn } from "@/lib/utils";

export type GuideShape = "card" | "page" | "plate" | "face" | "square";

/** Width-to-height of each frame, and how much of the stage it may take. */
const GUIDES: Record<GuideShape, { aspect: number; maxW: number; maxH: number }> = {
  card: { aspect: 1.586, maxW: 88, maxH: 46 },   // ID-1 card
  page: { aspect: 0.72, maxW: 84, maxH: 62 },     // A4 page, a little looser
  plate: { aspect: 3.4, maxW: 88, maxH: 24 },     // number plate
  square: { aspect: 1, maxW: 70, maxH: 50 },      // QR code
  face: { aspect: 0.78, maxW: 66, maxH: 54 },     // head and shoulders
};

export function guideStyle(shape: GuideShape): CSSProperties {
  const g = GUIDES[shape];
  return { width: `min(${g.maxW}cqw, ${g.maxH * g.aspect}cqh)`, aspectRatio: String(g.aspect) };
}

type Props = {
  camera: ReturnType<typeof useCamera>;
  mirror?: boolean;
  shape: GuideShape;
  guideRef: RefObject<HTMLDivElement | null>;
  title: string;
  subtitle?: string;
  stepLabel?: string;
  hint?: Hint | null;
  onClose?: () => void;
  /** Drawn over the guide (the liveness ring, a captured preview). */
  overlay?: ReactNode;
  /** Replaces the live video with a still (the review screen). */
  still?: string | null;
  flashKey?: number;
  scanning?: boolean;
  children?: ReactNode;
};

/**
 * The camera screen. Full screen on a phone, like the built-in camera; a centred panel on a computer.
 * The frame outside the guide is dimmed so people know exactly what to fill.
 */
export default function CameraStage({
  camera, mirror, shape, guideRef, title, subtitle, stepLabel, hint, onClose, overlay, still, flashKey, scanning, children,
}: Props) {
  const { videoRef, state, error, start, torch, toggleTorch } = camera;

  // The page behind must not scroll while the camera is open.
  useEffect(() => {
    const prev = document.documentElement.style.overflow;
    document.documentElement.style.overflow = "hidden";
    return () => {
      document.documentElement.style.overflow = prev;
    };
  }, []);

  const live = state === "live";
  const face = shape === "face";

  return (
    <div className="fixed inset-0 z-[80] bg-black md:grid md:place-items-center md:bg-slate-950/80 md:p-6 md:backdrop-blur-sm" role="dialog" aria-modal="true" aria-label={title}>
      <div className="relative flex h-dvh w-full flex-col overflow-hidden bg-black text-white md:h-[min(88vh,780px)] md:w-[min(92vw,760px)] md:rounded-[28px] md:shadow-2xl">
        {/* Camera */}
        <div className="absolute inset-0 [container-type:size]">
          <video
            ref={videoRef}
            playsInline
            muted
            autoPlay
            className={cn("absolute inset-0 h-full w-full object-cover transition-opacity duration-300", live && !still ? "opacity-100" : "opacity-0")}
            style={{ transform: mirror ? "scaleX(-1)" : undefined }}
          />

          {/* Guide, with everything outside it dimmed */}
          <div className="absolute inset-0 flex items-center justify-center pb-[14cqh] pt-[8cqh]">
            <div
              ref={guideRef}
              className={cn("relative", face ? "rounded-[50%]" : "rounded-2xl")}
              style={{ ...guideStyle(shape), boxShadow: "0 0 0 200vmax rgb(0 0 0 / 0.58)" }}
            >
              {still && (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={still} alt="The photo you just took" className={cn("absolute inset-0 h-full w-full object-cover", face ? "rounded-[50%]" : "rounded-2xl")} />
              )}
              {!face && <Corners tone={hint?.tone} />}
              {face && !still && (
                <div className={cn("absolute inset-0 rounded-[50%] border-[3px] transition-colors duration-300", hint?.tone === "warn" ? "border-amber-300/90" : "border-white/85")} />
              )}
              {scanning && live && !still && !face && (
                <div aria-hidden className="animate-scan-line absolute inset-x-3 h-0.5 rounded-full bg-gradient-to-r from-transparent via-brand-300 to-transparent shadow-[0_0_14px_2px_rgb(74_222_128/0.55)]" />
              )}
              {overlay}
            </div>
          </div>

          {flashKey ? <div key={flashKey} aria-hidden className="animate-shutter pointer-events-none absolute inset-0 bg-white" /> : null}
        </div>

        {/* Top bar */}
        <div className="relative z-10 flex items-start gap-3 bg-gradient-to-b from-black/75 via-black/35 to-transparent px-4 pb-10 pt-[max(16px,env(safe-area-inset-top))]">
          {onClose && (
            <button type="button" onClick={onClose} className="grid size-10 shrink-0 place-items-center rounded-full bg-white/12 backdrop-blur-md transition hover:bg-white/20" aria-label="Close camera">
              <X className="size-5" />
            </button>
          )}
          <div className="min-w-0 flex-1 pt-0.5">
            {stepLabel && <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-brand-200">{stepLabel}</p>}
            <h2 className="text-[19px] font-semibold leading-tight tracking-[-0.01em] text-white">{title}</h2>
            {subtitle && <p className="mt-1 text-[14px] leading-snug text-white/75">{subtitle}</p>}
          </div>
          {torch.supported && live && !still && (
            <button type="button" onClick={toggleTorch} className="grid size-10 shrink-0 place-items-center rounded-full bg-white/12 backdrop-blur-md transition hover:bg-white/20" aria-label={torch.on ? "Turn light off" : "Turn light on"} aria-pressed={torch.on}>
              {torch.on ? <FlashlightOff className="size-5" /> : <Flashlight className="size-5" />}
            </button>
          )}
        </div>

        {/* Not live yet, or blocked */}
        {!live && !still && (
          <div className="relative z-10 flex flex-1 flex-col items-center justify-center gap-4 px-8 text-center">
            {state === "starting" || state === "idle" ? (
              <>
                <Loader2 className="size-9 animate-spin text-white/80" />
                <p className="text-[15px] text-white/80">Opening your camera…</p>
              </>
            ) : (
              <>
                <span className="grid size-16 place-items-center rounded-2xl bg-white/10">
                  <CameraOff className="size-8 text-amber-300" />
                </span>
                <p className="max-w-xs text-[15px] leading-relaxed text-white/90">{error}</p>
                {state === "denied" && (
                  <p className="max-w-xs text-[13px] leading-relaxed text-white/60">
                    On Android: tap the lock next to the address, then Permissions, then Camera. On iPhone: Settings, Safari, Camera.
                  </p>
                )}
                <button type="button" onClick={() => void start()} className="btn-brand mt-1">
                  <RotateCcw className="size-4" /> Try again
                </button>
              </>
            )}
          </div>
        )}

        {/* Bottom */}
        <div className="relative z-10 mt-auto bg-gradient-to-t from-black/85 via-black/55 to-transparent px-5 pb-[max(24px,env(safe-area-inset-bottom))] pt-12">
          {hint && live && !still && (
            <p
              role="status"
              aria-live="polite"
              className={cn(
                "mx-auto mb-5 w-fit max-w-full rounded-full px-4 py-2 text-center text-[13.5px] font-medium backdrop-blur-md transition-colors",
                hint.tone === "warn" ? "bg-amber-400/20 text-amber-100 ring-1 ring-amber-300/40" : "bg-brand-500/20 text-brand-50 ring-1 ring-brand-300/40",
              )}
            >
              {hint.text}
            </p>
          )}
          {children}
        </div>
      </div>
    </div>
  );
}

function Corners({ tone }: { tone?: "ok" | "warn" }) {
  const c = tone === "warn" ? "border-amber-300" : "border-white";
  const base = cn("absolute size-7 transition-colors duration-300", c);
  return (
    <div aria-hidden className="pointer-events-none absolute -inset-1">
      <span className={cn(base, "left-0 top-0 rounded-tl-2xl border-l-[3px] border-t-[3px]")} />
      <span className={cn(base, "right-0 top-0 rounded-tr-2xl border-r-[3px] border-t-[3px]")} />
      <span className={cn(base, "bottom-0 left-0 rounded-bl-2xl border-b-[3px] border-l-[3px]")} />
      <span className={cn(base, "bottom-0 right-0 rounded-br-2xl border-b-[3px] border-r-[3px]")} />
    </div>
  );
}

export function ShutterButton({ onClick, disabled, label = "Take photo" }: { onClick: () => void; disabled?: boolean; label?: string }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={label}
      className="group mx-auto grid size-[78px] place-items-center rounded-full border-[4px] border-white/90 transition active:scale-95 disabled:opacity-40"
    >
      <span className="grid size-[60px] place-items-center rounded-full bg-white transition group-hover:bg-brand-50 group-active:bg-brand-100">
        <Camera className="size-6 text-slate-900" />
      </span>
    </button>
  );
}
