"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Live camera only. Nothing in this app reads a file from the device: there is no <input type="file">,
 * not even with `capture`, because that lets anyone pick an old photo of someone else's ID. Every
 * identity and document photo is a frame grabbed from getUserMedia at the moment it is taken.
 *
 * That alone is not proof of liveness (a virtual camera can feed anything), so the selfie also carries
 * a head-turn challenge for Idswyft, and the camera's name is checked for known virtual-camera drivers.
 */

export type Facing = "user" | "environment";
export type CameraState = "idle" | "starting" | "live" | "denied" | "unsupported" | "error";

const VIRTUAL_CAMERA_HINTS = [
  "virtual", "obs", "manycam", "snap camera", "xsplit", "droidcam", "iriun", "epoccam", "camo", "nvidia broadcast",
  "mmhmm", "ndi", "splitcam", "youcam", "e2esoft", "vcam", "fake",
];

export function isVirtualCamera(label: string): boolean {
  const l = label.toLowerCase();
  return VIRTUAL_CAMERA_HINTS.some((h) => l.includes(h));
}

export function useCamera(facing: Facing) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [state, setState] = useState<CameraState>("idle");
  const [error, setError] = useState<string | null>(null);
  const [label, setLabel] = useState("");
  const [torch, setTorch] = useState<{ supported: boolean; on: boolean }>({ supported: false, on: false });

  const stop = useCallback(() => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
  }, []);

  const start = useCallback(async () => {
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setState("unsupported");
      setError(
        window.isSecureContext
          ? "This browser cannot open a camera. Try Chrome or Safari."
          : "The camera needs a secure (https) link. Open the link we sent you again.",
      );
      return;
    }
    setState("starting");
    stop();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video:
          facing === "environment"
            ? { facingMode: { ideal: "environment" }, width: { ideal: 2560 }, height: { ideal: 1440 } }
            : { facingMode: { ideal: "user" }, width: { ideal: 1280 }, height: { ideal: 960 } },
      });
      streamRef.current = stream;
      const track = stream.getVideoTracks()[0];
      setLabel(track?.label ?? "");
      const caps = (track?.getCapabilities?.() ?? {}) as MediaTrackCapabilities & { torch?: boolean; focusMode?: string[] };
      setTorch({ supported: Boolean(caps.torch), on: false });
      if (caps.focusMode?.includes("continuous")) {
        track.applyConstraints({ advanced: [{ focusMode: "continuous" } as MediaTrackConstraintSet] }).catch(() => {});
      }
      const video = videoRef.current;
      if (video) {
        video.srcObject = stream;
        await video.play().catch(() => {});
      }
      setState("live");
    } catch (e) {
      const name = (e as DOMException)?.name;
      if (name === "NotAllowedError" || name === "SecurityError") {
        setState("denied");
        setError("Camera access is blocked. Allow the camera for this site in your browser settings, then try again.");
      } else if (name === "NotFoundError" || name === "OverconstrainedError") {
        setState("unsupported");
        setError("We couldn't find a camera on this device. Open the link on your phone instead.");
      } else if (name === "NotReadableError") {
        setState("error");
        setError("Another app is using the camera. Close it and try again.");
      } else {
        setState("error");
        setError("The camera could not start. Please try again.");
      }
    }
  }, [facing, stop]);

  const toggleTorch = useCallback(async () => {
    const track = streamRef.current?.getVideoTracks()[0];
    if (!track) return;
    const next = !torch.on;
    try {
      await track.applyConstraints({ advanced: [{ torch: next } as MediaTrackConstraintSet] });
      setTorch((t) => ({ ...t, on: next }));
    } catch {
      setTorch({ supported: false, on: false });
    }
  }, [torch.on]);

  // Releasing the camera on unmount matters: a running stream keeps the recording light on.
  useEffect(() => stop, [stop]);

  // Phones suspend the camera when the screen locks or the person switches apps; start it again on return.
  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState === "visible" && streamRef.current) {
        const ended = streamRef.current.getVideoTracks().every((t) => t.readyState === "ended");
        if (ended) void start();
      }
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [start]);

  return { videoRef, state, error, label, start, stop, torch, toggleTorch };
}

// ─── Framing ─────────────────────────────────────────────────────────────────

export type Rect = { x: number; y: number; w: number; h: number };

/**
 * The video is shown with object-fit: cover, so what the person sees inside the on-screen guide is a
 * scaled, offset window onto the camera frame. Map the guide (in element pixels) back to camera pixels
 * so the saved photo is exactly what was framed, plus a small margin so no edge is cut.
 */
export function guideToVideoRect(video: HTMLVideoElement, guide: DOMRect, margin = 0.04): Rect {
  const box = video.getBoundingClientRect();
  const vw = video.videoWidth;
  const vh = video.videoHeight;
  const scale = Math.max(box.width / vw, box.height / vh);
  const ox = (vw * scale - box.width) / 2;
  const oy = (vh * scale - box.height) / 2;
  let x = (guide.left - box.left + ox) / scale;
  let y = (guide.top - box.top + oy) / scale;
  let w = guide.width / scale;
  let h = guide.height / scale;
  x -= w * margin;
  y -= h * margin;
  w *= 1 + margin * 2;
  h *= 1 + margin * 2;
  x = Math.max(0, x);
  y = Math.max(0, y);
  return { x, y, w: Math.min(vw - x, w), h: Math.min(vh - y, h) };
}

/** A passport photo is 35 x 45 mm. */
export const PASSPORT_RATIO = 35 / 45;

/**
 * The passport-photo frame around the face oval the person lined up with: head and shoulders, a little room above the
 * head, in the 35 x 45 shape. The selfie is saved cropped to this, so
 * Idswyft gets a large, clear face to match.
 */
export function portraitRect(video: HTMLVideoElement, oval: DOMRect): Rect {
  const face = guideToVideoRect(video, oval, 0);
  const vw = video.videoWidth;
  const vh = video.videoHeight;
  let w = face.w * 1.6;
  let h = w / PASSPORT_RATIO;
  if (h > vh) {
    h = vh;
    w = h * PASSPORT_RATIO;
  }
  if (w > vw) {
    w = vw;
    h = w / PASSPORT_RATIO;
  }
  const cx = face.x + face.w / 2;
  const cy = face.y + face.h / 2 + h * 0.04;      // the face sits a touch above the middle, as in a passport photo
  const x = Math.max(0, Math.min(vw - w, cx - w / 2));
  const y = Math.max(0, Math.min(vh - h, cy - h / 2));
  return { x, y, w, h };
}

function canvasFrom(video: HTMLVideoElement, rect?: Rect, maxWidth?: number) {
  const src = rect ?? { x: 0, y: 0, w: video.videoWidth, h: video.videoHeight };
  const scale = maxWidth && src.w > maxWidth ? maxWidth / src.w : 1;
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(src.w * scale);
  canvas.height = Math.round(src.h * scale);
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  // A front camera previews mirrored, as people expect of a mirror, but the saved frame is never
  // mirrored: OCR would read reversed text and the face match would compare a flipped face.
  ctx.drawImage(video, src.x, src.y, src.w, src.h, 0, 0, canvas.width, canvas.height);
  return canvas;
}

export function grabPhoto(video: HTMLVideoElement, opts: { rect?: Rect; maxWidth?: number; quality?: number } = {}): Promise<Blob> {
  const canvas = canvasFrom(video, opts.rect, opts.maxWidth ?? 2200);
  return new Promise((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("The photo could not be saved."))), "image/jpeg", opts.quality ?? 0.92),
  );
}

/** Idswyft takes at most 200 000 base64 characters per liveness frame. */
const MAX_FRAME_CHARS = 200_000;

export function grabFrameBase64(video: HTMLVideoElement, width = 360): string {
  const canvas = canvasFrom(video, undefined, width);
  for (const q of [0.72, 0.6, 0.5, 0.4]) {
    const data = canvas.toDataURL("image/jpeg", q).split(",")[1] ?? "";
    if (data.length <= MAX_FRAME_CHARS) return data;
  }
  return canvasFrom(video, undefined, 240).toDataURL("image/jpeg", 0.5).split(",")[1] ?? "";
}

// ─── Quality ─────────────────────────────────────────────────────────────────

export type Quality = { brightness: number; sharpness: number; glare: number };

/** Grayscale thumbnail of the frame (or a region of it), for quick checks. */
export function grayThumb(video: HTMLVideoElement, width = 160, rect?: Rect): { data: Float32Array; w: number; h: number } {
  const canvas = canvasFrom(video, rect, width);
  const { width: w, height: h } = canvas;
  const px = canvas.getContext("2d")!.getImageData(0, 0, w, h).data;
  const data = new Float32Array(w * h);
  for (let i = 0, j = 0; i < px.length; i += 4, j++) data[j] = 0.299 * px[i] + 0.587 * px[i + 1] + 0.114 * px[i + 2];
  return { data, w, h };
}

/** Mean brightness, variance of the Laplacian (focus), and the share of blown-out pixels (glare). */
export function measure(video: HTMLVideoElement, rect?: Rect): Quality {
  const { data, w, h } = grayThumb(video, 320, rect);
  let sum = 0;
  let blown = 0;
  for (let i = 0; i < data.length; i++) {
    sum += data[i];
    if (data[i] > 248) blown++;
  }
  let lapSum = 0;
  let lapSq = 0;
  let n = 0;
  for (let y = 1; y < h - 1; y++) {
    for (let x = 1; x < w - 1; x++) {
      const i = y * w + x;
      const lap = data[i - w] + data[i + w] + data[i - 1] + data[i + 1] - 4 * data[i];
      lapSum += lap;
      lapSq += lap * lap;
      n++;
    }
  }
  const mean = lapSum / Math.max(1, n);
  return { brightness: sum / data.length, sharpness: lapSq / Math.max(1, n) - mean * mean, glare: blown / data.length };
}

export type Hint = { tone: "ok" | "warn"; text: string };

/**
 * Focus is judged against the sharpest frame this camera has given in the session (`peakSharpness`), not a fixed
 * number: phone cameras and cards differ so much that a fixed bar calls a perfectly readable ID "blurry". What it
 * catches is the real problem, shake or refocusing, when the picture is much softer than the camera can do.
 */
export function hintFor(q: Quality, kind: "document" | "face", peakSharpness = 0): Hint {
  if (q.brightness < 60) return { tone: "warn", text: "Too dark. Move closer to a light or a window." };
  if (q.brightness > 225) return { tone: "warn", text: "Too bright. Move out of direct sun." };
  if (kind === "document" && q.glare > 0.06) return { tone: "warn", text: "Glare on the photo. Tilt it a little away from the light." };
  if (kind === "document" && peakSharpness > 0 && q.sharpness < peakSharpness * 0.45) return { tone: "warn", text: "Hold still. It's a bit blurry." };
  return { tone: "ok", text: kind === "document" ? "Looks good. Hold still and tap the button." : "Good light. Keep your face inside the oval." };
}

/** Average change between two grayscale thumbnails of the same size, 0 to 255. */
export function difference(a: Float32Array, b: Float32Array): number {
  const n = Math.min(a.length, b.length);
  let d = 0;
  for (let i = 0; i < n; i++) d += Math.abs(a[i] - b[i]);
  return d / Math.max(1, n);
}

export function blobUrl(blob: Blob) {
  return URL.createObjectURL(blob);
}
