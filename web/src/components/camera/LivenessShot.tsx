"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, Check, RotateCcw, ScanFace } from "lucide-react";
import {
  blobUrl, difference, grabFrameBase64, grabPhoto, grayThumb, guideToVideoRect, hintFor, isVirtualCamera, measure, portraitRect, useCamera,
  type Hint,
} from "@/lib/camera";
import { cn } from "@/lib/utils";
import CameraStage from "./CameraStage";

/** The head turn, in the form Idswyft asks for. */
export type LivenessMetadata = {
  challenge_type: "head_turn";
  challenge_direction: "left" | "right";
  start_timestamp: number;
  end_timestamp: number;
  screen_width: number;
  screen_height: number;
  virtual_camera_check: { label: string; suspected_virtual: boolean };
  frames: { frame_base64: string; timestamp: number; phase: "turn_start" | "turn_peak" | "turn_return" }[];
};

export type LiveSelfie = { blob: Blob; url: string; liveness: LivenessMetadata | null };

type Phase = "ready" | "center" | "turn" | "return" | "review";

/**
 * The challenge runs on a clock: look straight, turn to one side, look back. Seven frames are taken on
 * the way (three phases, as Idswyft expects) and the straight-on photo is the selfie. The direction is
 * random each time, so a recording made earlier can't simply be replayed.
 *
 * The browser can't tell a face from a photo of one; Idswyft does that. What we check here is cheaper:
 * that the picture inside the oval really changed during the turn. If it didn't, people are asked to
 * try again once, with clearer words, before we send it anyway and let the server decide.
 */
const PLAN: { phase: "center" | "turn" | "return"; ms: number; shots: number[] }[] = [
  { phase: "center", ms: 1700, shots: [700, 1300] },
  { phase: "turn", ms: 2400, shots: [1300, 1800, 2300] },
  { phase: "return", ms: 1700, shots: [1000, 1500] },
];
const PHASE_OF = { center: "turn_start", turn: "turn_peak", return: "turn_return" } as const;
const MIN_TURN_CHANGE = 7;

export default function LivenessShot({
  title = "Take a selfie",
  stepLabel,
  onDone,
  onClose,
}: {
  title?: string;
  stepLabel?: string;
  onDone: (s: LiveSelfie) => void;
  onClose: () => void;
}) {
  const camera = useCamera("user");
  const guideRef = useRef<HTMLDivElement>(null);
  const timers = useRef<number[]>([]);
  const [phase, setPhase] = useState<Phase>("ready");
  const [direction, setDirection] = useState<"left" | "right">("left");
  const [hint, setHint] = useState<Hint | null>(null);
  const [result, setResult] = useState<LiveSelfie | null>(null);
  const [retryNote, setRetryNote] = useState<string | null>(null);
  const [attempts, setAttempts] = useState(0);
  const [flash, setFlash] = useState(0);
  const { start, state, videoRef, label } = camera;

  useEffect(() => {
    void start();
  }, [start]);

  const clearTimers = useCallback(() => {
    timers.current.forEach((t) => window.clearTimeout(t));
    timers.current = [];
  }, []);
  useEffect(() => clearTimers, [clearTimers]);

  useEffect(() => {
    if (state !== "live" || phase !== "ready") return;
    const id = window.setInterval(() => {
      const video = videoRef.current;
      const guide = guideRef.current;
      if (!video?.videoWidth || !guide) return;
      setHint(hintFor(measure(video, guideToVideoRect(video, guide.getBoundingClientRect(), 0)), "face"));
    }, 600);
    return () => window.clearInterval(id);
  }, [state, phase, videoRef]);

  /** The selfie, cropped to the head and shoulders. */
  function portraitPhoto(video: HTMLVideoElement) {
    const oval = guideRef.current;
    return grabPhoto(video, { rect: oval ? portraitRect(video, oval.getBoundingClientRect()) : undefined, maxWidth: 900, quality: 0.92 });
  }

  function faceRect() {
    const video = videoRef.current!;
    return guideToVideoRect(video, guideRef.current!.getBoundingClientRect(), 0);
  }

  function run() {
    const video = videoRef.current;
    if (!video?.videoWidth) return;
    clearTimers();
    setRetryNote(null);
    const dir = Math.random() < 0.5 ? "left" : "right";
    setDirection(dir);

    const frames: LivenessMetadata["frames"] = [];
    const thumbs: { phase: string; data: Float32Array }[] = [];
    let selfie: Promise<Blob> | null = null;
    const t0 = performance.now();
    let offset = 0;

    for (const step of PLAN) {
      timers.current.push(window.setTimeout(() => setPhase(step.phase), offset));
      step.shots.forEach((at, i) => {
        timers.current.push(
          window.setTimeout(() => {
            const v = videoRef.current;
            if (!v?.videoWidth) return;
            frames.push({ frame_base64: grabFrameBase64(v), timestamp: performance.now(), phase: PHASE_OF[step.phase] });
            thumbs.push({ phase: step.phase, data: grayThumb(v, 48, faceRect()).data });
            if (step.phase === "center" && i === 0) {
              selfie = portraitPhoto(v);
              setFlash((n) => n + 1);
            }
          }, offset + at),
        );
      });
      offset += step.ms;
    }

    timers.current.push(
      window.setTimeout(async () => {
        const straight = thumbs.filter((t) => t.phase === "center").at(-1)?.data;
        const turned = thumbs.filter((t) => t.phase === "turn").map((t) => t.data);
        const change = straight ? Math.max(0, ...turned.map((t) => difference(straight, t))) : 0;
        if (change < MIN_TURN_CHANGE && attempts < 1) {
          setAttempts((a) => a + 1);
          setRetryNote("We didn't see your head turn. Turn slowly until your nose points to the side, then come back.");
          setPhase("ready");
          return;
        }
        const blob = await (selfie ?? portraitPhoto(videoRef.current!));
        const meta: LivenessMetadata = {
          challenge_type: "head_turn",
          challenge_direction: dir,
          start_timestamp: t0,
          end_timestamp: performance.now(),
          screen_width: window.screen.width,
          screen_height: window.screen.height,
          virtual_camera_check: { label: label.slice(0, 100), suspected_virtual: isVirtualCamera(label) },
          frames,
        };
        setResult({ blob, url: blobUrl(blob), liveness: meta });
        setPhase("review");
      }, offset + 150),
    );
  }

  function retake() {
    if (result) URL.revokeObjectURL(result.url);
    setResult(null);
    setAttempts(0);
    setPhase("ready");
  }

  const running = phase === "center" || phase === "turn" || phase === "return";
  // The preview is a mirror, so the person's own left is on the left of the screen.
  const Arrow = direction === "left" ? ArrowLeft : ArrowRight;
  const words = {
    ready: "Fit your face in the oval",
    center: "Look straight at the camera",
    turn: `Slowly turn your head to your ${direction}`,
    return: "Now look back at the camera",
    review: "Is this a clear photo of you?",
  }[phase];

  const overlay =
    phase === "review" ? null : (
      <>
        {running && <ProgressRing phase={phase} />}
        {phase === "turn" && (
          <div
            className={cn("absolute top-1/2 -translate-y-1/2", direction === "left" ? "left-2" : "right-2")}
            style={{ ["--nudge" as string]: direction === "left" ? "-12px" : "12px" }}
          >
            <span className="animate-nudge-x grid size-12 place-items-center rounded-full bg-brand-500 text-white shadow-[0_8px_24px_rgb(22_163_74/0.5)]">
              <Arrow className="size-6" />
            </span>
          </div>
        )}
      </>
    );

  return (
    <CameraStage
      camera={camera}
      mirror={phase !== "review"}
      shape="face"
      guideRef={guideRef}
      title={phase === "ready" ? title : words}
      subtitle={
        phase === "ready"
          ? retryNote ?? "Take off hats and glasses. When you tap Start, follow the words on screen."
          : phase === "review"
            ? "Your whole face, in focus, with nothing covering it."
            : undefined
      }
      stepLabel={stepLabel}
      hint={phase === "ready" ? hint : null}
      onClose={() => {
        clearTimers();
        onClose();
      }}
      overlay={overlay}
      still={phase === "review" ? result?.url : null}
      flashKey={flash}
    >
      {phase === "review" && result ? (
        <div className="mx-auto grid max-w-md grid-cols-2 gap-3">
          <button type="button" onClick={retake} className="inline-flex h-13 items-center justify-center gap-2 rounded-2xl bg-white/12 text-[15px] font-semibold text-white backdrop-blur-md transition hover:bg-white/20">
            <RotateCcw className="size-4" /> Retake
          </button>
          <button type="button" onClick={() => onDone(result)} className="btn-brand h-13 rounded-2xl">
            <Check className="size-4" /> Use photo
          </button>
        </div>
      ) : phase === "ready" ? (
          <button type="button" onClick={run} disabled={state !== "live"} className="btn-brand mx-auto flex h-14 w-full max-w-sm rounded-2xl text-[16px]">
            <ScanFace className="size-5" /> {retryNote ? "Try again" : "Start"}
          </button>

      ) : (
        <p className="text-center text-[15px] font-medium text-white/85" aria-live="assertive">{words}</p>
      )}
    </CameraStage>
  );
}

/** A ring around the oval that fills once per phase, so people can feel the timing. */
function ProgressRing({ phase }: { phase: "center" | "turn" | "return" }) {
  const ms = PLAN.find((p) => p.phase === phase)!.ms;
  return (
    <svg key={phase} aria-hidden viewBox="0 0 100 128" preserveAspectRatio="none" className="absolute -inset-2 h-[calc(100%+16px)] w-[calc(100%+16px)]">
      <ellipse cx="50" cy="64" rx="48" ry="62" fill="none" stroke="rgb(255 255 255 / 0.2)" strokeWidth="2.2" vectorEffect="non-scaling-stroke" />
      <ellipse
        cx="50"
        cy="64"
        rx="48"
        ry="62"
        fill="none"
        stroke="#4ade80"
        strokeWidth="4"
        strokeLinecap="round"
        pathLength={100}
        strokeDasharray="100"
        vectorEffect="non-scaling-stroke"
        style={{ strokeDashoffset: 100, animation: `ring-fill ${ms}ms linear forwards` }}
      />
      <style>{`@keyframes ring-fill { to { stroke-dashoffset: 0; } }`}</style>
    </svg>
  );
}
