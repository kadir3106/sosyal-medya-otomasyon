import React from "react";
import { useCurrentFrame, useVideoConfig, spring } from "remotion";
import { WordTimestamp, ThemeTokens } from "../types";

interface SubtitleProps {
  words: WordTimestamp[];
  theme: ThemeTokens;
  /**
   * Aktif kelime vurgusu:
   * - "fill": karaoke dolgusu — kelime konuşuldukça accent renge dolar (default)
   * - "glow": klasik parlama + ölçek pop
   * - "none": yalnız renk değişimi
   */
  emphasis?: "fill" | "glow" | "none";
}

export const KineticSubtitles: React.FC<SubtitleProps> = ({
  words,
  theme,
  emphasis = "fill",
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const currentTime = frame / fps;

  if (!words || words.length === 0) {
    return null;
  }

  // Find the active word based on currentTime
  const activeIndex = words.findIndex(
    (w) => currentTime >= w.start && currentTime <= w.end
  );

  // Fallback: if between words, check if we're near the last spoken word
  let targetIndex = activeIndex;
  if (targetIndex === -1) {
    targetIndex = words.findIndex((w) => currentTime < w.start);
    if (targetIndex > 0) {
      const prevWord = words[targetIndex - 1];
      if (currentTime - prevWord.end < 0.4) {
        targetIndex = targetIndex - 1;
      } else {
        targetIndex = -1;
      }
    } else if (targetIndex === -1 && words.length > 0) {
      const lastWord = words[words.length - 1];
      if (currentTime - lastWord.end < 0.8) {
        targetIndex = words.length - 1;
      }
    }
  }

  if (targetIndex === -1) {
    return null;
  }

  // Window of words: 3 words centered or sliding around the active index
  const windowSize = 3;
  const chunkStart = Math.floor(targetIndex / windowSize) * windowSize;
  const currentChunk = words.slice(chunkStart, chunkStart + windowSize);

  return (
    <div
      style={{
        position: "absolute",
        bottom: 340,
        left: 0,
        right: 0,
        display: "flex",
        justifyContent: "center",
        alignItems: "center",
        padding: "0 40px",
        pointerEvents: "none",
        zIndex: 50,
      }}
    >
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          alignItems: "center",
          gap: "14px 18px",
          background: theme.badgeBg,
          padding: "16px 28px",
          borderRadius: 24,
          boxShadow: "0 20px 50px rgba(0,0,0,0.7), inset 0 0 1px rgba(255,255,255,0.2)",
          backdropFilter: "blur(14px)",
          border: "1px solid rgba(255, 215, 0, 0.2)",
          maxWidth: "85%",
        }}
      >
        {currentChunk.map((w, idx) => {
          const absoluteIndex = chunkStart + idx;
          const isActive = absoluteIndex === targetIndex;

          const wordStartFrame = Math.round(w.start * fps);
          const wordFrameProgress = Math.max(0, frame - wordStartFrame);

          // Spring pop animation when active
          const scale = isActive
            ? spring({
                frame: wordFrameProgress,
                fps,
                config: { damping: 12, stiffness: 220, mass: 0.5 },
              }) * 0.15 + 1.05
            : 1.0;

          // Karaoke dolgusu: kelimenin konuşulma oranı (0..1).
          const wordDuration = Math.max(0.0001, w.end - w.start);
          const spoken =
            emphasis === "fill" && isActive
              ? Math.min(
                  1,
                  Math.max(0, (currentTime - w.start) / wordDuration)
                )
              : 0;

          const activeStyle: React.CSSProperties =
            emphasis === "fill" && isActive
              ? {
                  // background-clip:text + gradient → kelime dolarak renklenir.
                  backgroundImage: `linear-gradient(90deg, ${theme.accentColor} 0%, ${theme.accentColor} ${spoken * 100}%, ${theme.textColor} ${spoken * 100}%, ${theme.textColor} 100%)`,
                  WebkitBackgroundClip: "text",
                  backgroundClip: "text",
                  color: "transparent",
                  textShadow: "0 4px 10px rgba(0,0,0,0.9)",
                }
              : emphasis === "glow" && isActive
                ? {
                    color: theme.accentColor,
                    textShadow: `0 0 25px ${theme.accentColor}88, 0 4px 10px rgba(0,0,0,0.9)`,
                  }
                : {
                    color: isActive
                      ? theme.accentColor
                      : theme.textColor,
                    textShadow: isActive
                      ? `0 0 25px ${theme.accentColor}88, 0 4px 10px rgba(0,0,0,0.9)`
                      : "0 4px 10px rgba(0,0,0,0.8)",
                  };

          return (
            <span
              key={`${w.word}-${absoluteIndex}`}
              style={{
                fontFamily: theme.fontFamily,
                fontWeight: 900,
                fontSize: 52,
                textTransform: "uppercase",
                letterSpacing: "0.04em",
                transform: `scale(${scale})`,
                transition: "color 0.1s ease",
                display: "inline-block",
                ...activeStyle,
              }}
            >
              {w.word}
            </span>
          );
        })}
      </div>
    </div>
  );
};
