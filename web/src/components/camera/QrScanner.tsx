"use client";

import { useEffect, useRef } from "react";
import jsQR from "jsqr";
import { useCamera } from "@/lib/camera";
import CameraStage from "./CameraStage";

/** Looks through the camera until it sees a QR code. */
export default function QrScanner({ title, tip, onFound, onClose }: { title: string; tip: string; onFound: (text: string) => void; onClose: () => void }) {
  const camera = useCamera("environment");
  const guideRef = useRef<HTMLDivElement>(null);
  const { start, state, videoRef } = camera;

  useEffect(() => {
    void start();
  }, [start]);

  useEffect(() => {
    if (state !== "live") return;
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
    const timer = setInterval(() => {
      const video = videoRef.current;
      if (!video?.videoWidth) return;
      // 640 pixels across is plenty for a QR code, and quick on an old phone.
      canvas.width = 640;
      canvas.height = Math.round((640 * video.videoHeight) / video.videoWidth);
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
      const found = jsQR(ctx.getImageData(0, 0, canvas.width, canvas.height).data, canvas.width, canvas.height);
      if (found?.data) {
        clearInterval(timer);
        navigator.vibrate?.(40);
        onFound(found.data);
      }
    }, 250);
    return () => clearInterval(timer);
  }, [state, videoRef, onFound]);

  return <CameraStage camera={camera} shape="square" guideRef={guideRef} title={title} subtitle={tip} onClose={onClose} scanning />;
}
