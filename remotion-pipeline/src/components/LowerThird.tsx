import React from "react";
import { useCurrentFrame, useVideoConfig, spring, interpolate } from "remotion";
import { ThemeTokens } from "../types";

/**
 * Documentary-style lower-third information band.
 *
 * Künye bandı: accent çubuk + başlık + alt satır + detay. Giriş, yay
 * (spring) ve çıkış animasyonları kendi içinde yönetilir; üst kompozisyon
 * yalnızca bir `<Sequence>` ile pencereyi belirler. Belgesel ve röportaj
 * kesimlerinde kimlik/bağlam vermek için kullanılır.
 */
export interface LowerThirdProps {
  title: string;
  subtitle?: string;
  detail?: string;
  theme: ThemeTokens;
  /** Görünürlük penceresi (frame); verilmezse sekans boyunca kalır. */
  visibleFrames?: number;
  /** Giriş yay uzunluğu (frame). */
  enterFrames?: number;
  /** Çıkış solması uzunluğu (frame). */
  exitFrames?: number;
  /** Bantın dikey konumu (px, 1080x1920 sahne için ~1150 önerilir). */
  positionY?: number;
  /** Sol kenardan içeride pay (px). */
  marginX?: number;
}

export const LowerThird: React.FC<LowerThirdProps> = ({
  title,
  subtitle,
  detail,
  theme,
  visibleFrames,
  enterFrames = 18,
  exitFrames = 14,
  positionY = 1150,
  marginX = 70,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const entrance = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 160, mass: 0.7 },
  });

  // Çıkış solması: pencerenin son `exitFrames` karesi.
  const fadeOut =
    visibleFrames !== undefined
      ? interpolate(
          frame,
          [
            Math.max(0, visibleFrames - exitFrames),
            Math.max(1, visibleFrames),
          ],
          [1, 0],
          { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
        )
      : 1;

  const slideIn = interpolate(entrance, [0, 1], [-60, 0]);
  const barGrow = Math.max(0.001, entrance);
  const subDelay = Math.max(0, entrance - 0.25) / 0.75; // başlığın ardından girer
  const detailDelay = Math.max(0, entrance - 0.45) / 0.55;

  return (
    <div
      style={{
        position: "absolute",
        left: marginX,
        top: positionY,
        display: "flex",
        alignItems: "stretch",
        gap: 22,
        opacity: Math.min(entrance * 1.4, 1) * fadeOut,
        transform: `translateX(${slideIn}px)`,
        pointerEvents: "none",
        zIndex: 60,
      }}
    >
      {/* Accent çubuk — künyenin görsel imzası. */}
      <div
        style={{
          width: 6,
          borderRadius: 3,
          background: `linear-gradient(to bottom, ${theme.accentColor}, ${theme.secondaryColor})`,
          transform: `scaleY(${barGrow})`,
          transformOrigin: "top center",
          boxShadow: `0 0 18px ${theme.accentColor}66`,
        }}
      />

      <div
        style={{
          display: "flex",
          flexDirection: "column",
          gap: 6,
          justifyContent: "center",
        }}
      >
        {/* Başlık */}
        <div
          style={{
            fontFamily: theme.fontFamily,
            fontSize: 58,
            fontWeight: 900,
            letterSpacing: "0.02em",
            color: theme.textColor,
            textShadow: "0 4px 14px rgba(0,0,0,0.85)",
            lineHeight: 1.05,
            maxWidth: 860,
          }}
        >
          {title}
        </div>

        {/* Alt satır — unvan/konum. */}
        {subtitle ? (
          <div
            style={{
              fontFamily: theme.fontFamily,
              fontSize: 30,
              fontWeight: 600,
              letterSpacing: "0.18em",
              textTransform: "uppercase",
              color: theme.accentColor,
              opacity: subDelay,
              textShadow: "0 2px 10px rgba(0,0,0,0.8)",
            }}
          >
            {subtitle}
          </div>
        ) : null}

        {/* Detay — bağlam/tarih/kaynak. */}
        {detail ? (
          <div
            style={{
              fontFamily: theme.fontFamily,
              fontSize: 24,
              fontWeight: 400,
              color: "rgba(255,255,255,0.62)",
              opacity: detailDelay,
              maxWidth: 820,
              lineHeight: 1.4,
            }}
          >
            {detail}
          </div>
        ) : null}
      </div>
    </div>
  );
};
