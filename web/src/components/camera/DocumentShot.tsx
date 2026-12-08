"use client";

import { useEffect, useRef, useState } from "react";
import { Check, RotateCcw } from "lucide-react";
import { blobUrl, grabPhoto, guideToVideoRect, hintFor, measure, useCamera, type Hint } from "@/lib/camera";
import CameraStage, { ShutterButton, type GuideShape } from "./CameraStage";

export type Shot = { blob: Blob; url: string };

type Props = {
  shape: Exclude<GuideShape, "face">;
  title: string;
  tip: string;
  stepLabel?: string;
  onDone: (shot: Shot) => void;
  onClose: () => void;
};

/**
 * One document photo: frame it, take it, check it, keep it or take it again. The saved photo is cropped
 * to the guide, so the OCR sees the document and not the table it lies on.
 */
export default function DocumentShot({ shape, title, tip, stepLabel, onDone, onClose }: Props) {
  const camera = useCamera("environment");
  const guideRef = useRef<HTMLDivElement>(null);
  const [hint, setHint] = useState<Hint | null>(null);
  const [shot, setShot] = useState<(Shot & { warning: string | null }) | null>(null);
  const [flash, setFlash] = useState(0);
  const [busy, setBusy] = useState(false);
  // The sharpest this camera has been lately; it fades so one lucky frame does not set the bar for good.
  const peak = useRef(0);
  const { start, state, videoRef } = camera;

  useEffect(() => {
    void start();
  }, [start]);

  // A live hint about light, glare and focus, measured inside the guide twice a second.
  useEffect(() => {
    if (state !== "live" || shot) return;
    const id = window.setInterval(() => {
      const video = videoRef.current;
      const guide = guideRef.current;
      if (!video?.videoWidth || !guide) return;
      const q = measure(video, guideToVideoRect(video, guide.getBoundingClientRect()));
      peak.current = Math.max(q.sharpness, peak.current * 0.97);
      setHint(hintFor(q, "document", peak.current));
    }, 500);
    return () => window.clearInterval(id);
  }, [state, shot, videoRef]);

  async function take() {
    const video = videoRef.current;
    const guide = guideRef.current;
    if (!video?.videoWidth || !guide || busy) return;
    setBusy(true);
    setFlash((n) => n + 1);
    navigator.vibrate?.(30);
    try {
      const rect = guideToVideoRect(video, guide.getBoundingClientRect());
      const q = hintFor(measure(video, rect), "document", peak.current);
      const blob = await grabPhoto(video, { rect, maxWidth: shape === "page" ? 2200 : 1600 });
      setShot({ blob, url: blobUrl(blob), warning: q.tone === "warn" ? q.text : null });
    } finally {
      setBusy(false);
    }
  }

  function retake() {
    if (shot) URL.revokeObjectURL(shot.url);
    setShot(null);
  }

  return (
    <CameraStage
      camera={camera}
      shape={shape}
      guideRef={guideRef}
      title={shot ? "Check the photo" : title}
      subtitle={shot ? (shot.warning ?? "Can you read every word, and are all four corners in?") : tip}
      stepLabel={stepLabel}
      hint={hint}
      onClose={onClose}
      still={shot?.url}
      flashKey={flash}
      scanning
    >
      {shot ? (
        <div className="mx-auto grid max-w-md grid-cols-2 gap-3">
          <button type="button" onClick={retake} className="inline-flex h-13 items-center justify-center gap-2 rounded-2xl bg-white/12 text-[15px] font-semibold text-white backdrop-blur-md transition hover:bg-white/20">
            <RotateCcw className="size-4" /> Retake
          </button>
          <button type="button" onClick={() => onDone(shot)} className="btn-brand h-13 rounded-2xl">
            <Check className="size-4" /> Use photo
          </button>
        </div>
      ) : (
        <ShutterButton onClick={take} disabled={state !== "live" || busy} />
      )}
    </CameraStage>
  );
}
