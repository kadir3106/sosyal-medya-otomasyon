import React from "react";
import {
  Img,
  Video,
  useCurrentFrame,
  useVideoConfig,
  interpolate,
  Easing,
} from "remotion";

/**
 * Soft Ken Burns wrapper — cinematic, reusable.
 *
 * Wraps either a remote asset (`src` + `assetType`) or arbitrary children
 * (`<KenBurns><MyLayer/></KenBurns>`) with a smooth camera move. Used by
 * short-form and documentary cuts alike; direction vocabulary matches the
 * FFmpeg pipeline's motion types where possible.
 */
export type KenBurnsDirection =
  | "zoom_in"
  | "zoom_out"
  | "pan_left"
  | "pan_right"
  | "push_in";

export interface KenBurnsProps {
  durationInFrames: number;
  direction?: KenBurnsDirection;
  /** Zoom/pan büyüklüğü. 0.10–0.18 arası sinematik, 0.25+ agresif. */
  intensity?: number;
  src?: string;
  assetType?: "video" | "image";
  children?: React.ReactNode;
  backgroundColor?: string;
}

const _EASE = Easing.inOut(Easing.cubic);

export const KenBurns: React.FC<KenBurnsProps> = ({
  durationInFrames,
  direction = "zoom_in",
  intensity = 0.12,
  src,
  assetType = "image",
  children,
  backgroundColor = "#050507",
}) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();

  // 0..1 normalized, eased progress across the whole shot.
  const t = interpolate(frame, [0, Math.max(1, durationInFrames)], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: _EASE,
  });

  let scale = 1;
  let translateX = 0;
  let translateY = 0;

  switch (direction) {
    case "zoom_out":
      // Başla yakınlaşmış, sakinleşerek geri çekil.
      scale = 1 + intensity - intensity * t;
      break;
    case "pan_left":
      scale = 1 + intensity;
      translateX = interpolate(
        t,
        [0, 1],
        [intensity * width * 0.5, -intensity * width * 0.5]
      );
      break;
    case "pan_right":
      scale = 1 + intensity;
      translateX = interpolate(
        t,
        [0, 1],
        [-intensity * width * 0.5, intensity * width * 0.5]
      );
      break;
    case "push_in":
      // Punch-in: sert giriş yumuşak devam — hook sahneleri için.
      scale = 1 + intensity * 1.8 * t;
      translateY = interpolate(t, [0, 1], [0, -intensity * height * 0.25]);
      break;
    case "zoom_in":
    default:
      scale = 1 + intensity * t;
      translateY = interpolate(t, [0, 1], [0, -intensity * height * 0.2]);
      break;
  }

  return (
    <div
      style={{
        width,
        height,
        position: "relative",
        overflow: "hidden",
        backgroundColor,
      }}
    >
      <div
        style={{
          width: "100%",
          height: "100%",
          transform: `scale(${scale}) translate(${translateX}px, ${translateY}px)`,
          transformOrigin: "center center",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        {src ? (
          assetType === "video" ? (
            <Video
              src={src}
              style={{ width: "100%", height: "100%", objectFit: "cover" }}
              muted
            />
          ) : (
            <Img
              src={src}
              style={{ width: "100%", height: "100%", objectFit: "cover" }}
            />
          )
        ) : children ? (
          children
        ) : (
          /* Mock/dry-run placeholder — kompozisyon varlık gerektirmeden önizlenir. */
          <div
            style={{
              width: "100%",
              height: "100%",
              background:
                "linear-gradient(135deg, #0d0e15 0%, #161a29 50%, #08080c 100%)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <div
              style={{
                color: "rgba(212, 175, 55, 0.55)",
                fontSize: 34,
                fontWeight: 800,
                letterSpacing: "0.25em",
              }}
            >
              KEN BURNS · {direction.toUpperCase()}
            </div>
          </div>
        )}
      </div>

      {/* Sinematik vinyet — hareketi çerçeveye oturtur. */}
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          background:
            "radial-gradient(circle at center, rgba(0,0,0,0) 45%, rgba(0,0,0,0.6) 100%)",
          pointerEvents: "none",
        }}
      />
    </div>
  );
};
