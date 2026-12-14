import React from "react";
import {
  Audio,
  Img,
  Sequence,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { DocScene, DocumentaryProps } from "./docTypes";
import {
  ActChapterCardScene,
  ChronologyTimelineScene,
  EditorialCaptions,
  EditorialChrome,
  EvidenceDesk3DScene,
  FinancialBubbleChartScene,
  GeoMapFlightScene,
  Parallax25DScene,
  resolveAssetSrc,
} from "./DocumentaryScenes";

const SERIF = '"Georgia", "Times New Roman", serif';
const SANS = '"Inter", "Segoe UI", system-ui, sans-serif';
const MONO = '"JetBrains Mono", "Consolas", monospace';

const SceneDispatcher: React.FC<{
  scene: DocScene;
  durationInFrames: number;
  accentColor: string;
  crisisColor: string;
}> = ({ scene, durationInFrames, accentColor, crisisColor }) => {
  const frame = useCurrentFrame();
  // Smooth 10-frame dip-from-black & fade-out at cuts so transitions feel filmic
  const opacity = interpolate(
    frame,
    [0, 9, Math.max(10, durationInFrames - 9), Math.max(11, durationInFrames)],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  let body: React.ReactNode;
  switch (scene.kind) {
    case "act_card":
      body = (
        <ActChapterCardScene
          scene={scene}
          durationInFrames={durationInFrames}
          accentColor={accentColor}
        />
      );
      break;
    case "evidence_desk_3d":
      body = (
        <EvidenceDesk3DScene
          scene={scene}
          durationInFrames={durationInFrames}
          accentColor={accentColor}
          crisisColor={crisisColor}
        />
      );
      break;
    case "geo_map_flight":
      body = (
        <GeoMapFlightScene
          scene={scene}
          durationInFrames={durationInFrames}
          accentColor={accentColor}
          crisisColor={crisisColor}
        />
      );
      break;
    case "bubble_chart":
      body = (
        <FinancialBubbleChartScene
          scene={scene}
          durationInFrames={durationInFrames}
          accentColor={accentColor}
          crisisColor={crisisColor}
        />
      );
      break;
    case "chronology_timeline":
      body = (
        <ChronologyTimelineScene
          scene={scene}
          durationInFrames={durationInFrames}
          accentColor={accentColor}
          crisisColor={crisisColor}
        />
      );
      break;
    case "parallax_25d":
    default:
      body = (
        <Parallax25DScene
          scene={scene}
          durationInFrames={durationInFrames}
          accentColor={accentColor}
        />
      );
      break;
  }

  return <div style={{ width: "100%", height: "100%", opacity }}>{body}</div>;
};

/** 1) MAIN 16:9 (1920x1080) LONG-FORM HISTORICAL DOCUMENTARY COMPOSITION */
export const HistoricalDocumentary16x9: React.FC<DocumentaryProps> = ({
  scenes,
  words,
  masterAudioPath,
  showCaptions,
  accentColor,
  crisisColor,
}) => {
  const { fps, durationInFrames } = useVideoConfig();
  const frame = useCurrentFrame();

  let cursor = 0;
  const scheduled = scenes.map((scene) => {
    const durFrames = Math.max(15, Math.round(scene.durationSeconds * fps));
    const from = cursor;
    cursor += durFrames;
    return { scene, from, durFrames };
  });

  const activeEntry =
    scheduled.find((s) => frame >= s.from && frame < s.from + s.durFrames) || scheduled[0];
  const audioSrc = resolveAssetSrc(masterAudioPath);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        backgroundColor: "#05070c",
        position: "relative",
        overflow: "hidden",
      }}
    >
      {scheduled.map(({ scene, from, durFrames }) => (
        <Sequence key={scene.id} from={from} durationInFrames={durFrames}>
          <SceneDispatcher
            scene={scene}
            durationInFrames={durFrames}
            accentColor={accentColor}
            crisisColor={crisisColor}
          />
        </Sequence>
      ))}

      <EditorialChrome
        chapterTitle={activeEntry?.scene.chapterTitle || ""}
        accentColor={accentColor}
        totalFrames={durationInFrames}
      />

      {showCaptions ? (
        <EditorialCaptions words={words} accentColor={accentColor} vertical={false} />
      ) : null}

      {audioSrc ? <Audio src={audioSrc} /> : null}
    </div>
  );
};

/** 2) HIGH-CTR YOUTUBE THUMBNAIL STILL (1920x1080) — Business Casual / Magnates Formula */
export const DocumentaryThumbnail16x9: React.FC<DocumentaryProps> = ({
  thumbnailHeadline,
  thumbnailSubtag,
  scenes,
  accentColor,
  crisisColor,
}) => {
  const heroScene = scenes.find((s) => s.fgAssetPath) || scenes[0];
  const docScene = scenes.find((s) => s.kind === "evidence_desk_3d" && s.rawAssetPath);
  const fgSrc = resolveAssetSrc(heroScene?.fgAssetPath || heroScene?.rawAssetPath);
  const bgDocSrc = resolveAssetSrc(docScene?.rawAssetPath || heroScene?.bgAssetPath);

  const words = (thumbnailHeadline || "HE PRINTED EVERYTHING.").trim().split(/\s+/);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        position: "relative",
        overflow: "hidden",
        background: "radial-gradient(circle at 72% 42%, #241911 0%, #070910 70%)",
      }}
    >
      {/* Faded 1720 Banknote Texture in Background */}
      {bgDocSrc ? (
        <Img
          src={bgDocSrc}
          style={{
            position: "absolute",
            inset: 0,
            width: "100%",
            height: "100%",
            objectFit: "cover",
            opacity: 0.17,
            filter: "grayscale(0.5) contrast(1.3) blur(2px)",
          }}
        />
      ) : null}

      {/* Dramatic Crashing Red Market Line Across Thumbnail Background */}
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, opacity: 0.85 }}>
        <defs>
          <linearGradient id="thumbCrashFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={crisisColor} stopOpacity={0.36} />
            <stop offset="100%" stopColor={crisisColor} stopOpacity={0} />
          </linearGradient>
        </defs>
        <polygon
          points="0,980 280,820 560,610 860,210 1120,690 1480,960 1480,1080 0,1080"
          fill="url(#thumbCrashFill)"
        />
        <polyline
          points="0,980 280,820 560,610 860,210 1120,690 1480,960"
          fill="none"
          stroke={crisisColor}
          strokeWidth={14}
          strokeLinejoin="round"
        />
      </svg>

      {/* Right-Third Cutout Archival Portrait with Rim Glow */}
      {fgSrc ? (
        <Img
          src={fgSrc}
          style={{
            position: "absolute",
            right: 20,
            bottom: -20,
            width: 900,
            height: 1060,
            objectFit: "contain",
            filter:
              "drop-shadow(-35px 20px 60px rgba(0,0,0,0.95)) drop-shadow(0 0 38px rgba(212,175,55,0.28)) contrast(1.14)",
          }}
        />
      ) : null}

      {/* Left-Side 2-4 Word Tension Headline */}
      <div
        style={{
          position: "absolute",
          left: 92,
          top: 130,
          width: 1020,
          display: "flex",
          flexDirection: "column",
          alignItems: "flex-start",
        }}
      >
        <div
          style={{
            padding: "10px 24px",
            borderRadius: 8,
            backgroundColor: crisisColor,
            fontFamily: MONO,
            fontSize: 28,
            fontWeight: 800,
            letterSpacing: "0.2em",
            color: "#FFFFFF",
            marginBottom: 34,
            boxShadow: "0 12px 30px rgba(0,0,0,0.7)",
          }}
        >
          {thumbnailSubtag || "PARIS · 1720"}
        </div>

        {words.map((word, idx) => {
          const isLast = idx === words.length - 1;
          return (
            <div
              key={`${word}-${idx}`}
              style={{
                fontFamily: SANS,
                fontSize: 138,
                fontWeight: 900,
                letterSpacing: "-0.02em",
                lineHeight: 0.96,
                textTransform: "uppercase",
                color: isLast ? accentColor : "#FFFFFF",
                textShadow: "0 16px 44px rgba(0,0,0,0.95)",
              }}
            >
              {word}
            </div>
          );
        })}
      </div>

      {/* Heavy Cinematic Border Vignette */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          boxShadow: "inset 0 0 150px rgba(0,0,0,0.85)",
          pointerEvents: "none",
        }}
      />
    </div>
  );
};

/** 3) NATIVE 9:16 VERTICAL SHORT BRIDGE CUT (1080x1920) FROM SAME SCENE GRAPH */
export const DocumentaryShort9x16: React.FC<DocumentaryProps> = (props) => {
  const { fps } = useVideoConfig();
  const audioSrc = resolveAssetSrc(props.masterAudioPath);

  let cursor = 0;
  const scheduled = props.scenes.map((scene) => {
    const durFrames = Math.max(15, Math.round(scene.durationSeconds * fps));
    const from = cursor;
    cursor += durFrames;
    return { scene, from, durFrames };
  });

  return (
    <div
      style={{
        width: 1080,
        height: 1920,
        backgroundColor: "#05070c",
        position: "relative",
        overflow: "hidden",
      }}
    >
      {/* Top Archival Series Header */}
      <div
        style={{
          position: "absolute",
          top: 96,
          left: 60,
          right: 60,
          zIndex: 70,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          textAlign: "center",
        }}
      >
        <div
          style={{
            fontFamily: MONO,
            fontSize: 22,
            fontWeight: 700,
            letterSpacing: "0.26em",
            color: props.accentColor,
            marginBottom: 14,
          }}
        >
          FINANCIAL HISTORY ARCHIVES · 1720
        </div>
        <div
          style={{
            fontFamily: SERIF,
            fontSize: 46,
            fontWeight: 700,
            color: "#F8FAFC",
            lineHeight: 1.18,
          }}
        >
          {props.title}
        </div>
      </div>

      {/* Center High-Craft 2.5D Stage Window (Scaled Cleanly to 1080px Wide, Zero Edge Clipping) */}
      <div
        style={{
          position: "absolute",
          top: 410,
          left: 0,
          width: 1080,
          height: 980,
          overflow: "hidden",
          borderTop: "1px solid rgba(212,175,55,0.28)",
          borderBottom: "1px solid rgba(212,175,55,0.28)",
          backgroundColor: "#07090f",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        <div
          style={{
            width: 1920,
            height: 1080,
            flexShrink: 0,
            transform: "scale(0.5625)",
            transformOrigin: "center center",
          }}
        >
          {scheduled.map(({ scene, from, durFrames }) => (
            <Sequence key={`v-${scene.id}`} from={from} durationInFrames={durFrames}>
              <SceneDispatcher
                scene={scene}
                durationInFrames={durFrames}
                accentColor={props.accentColor}
                crisisColor={props.crisisColor}
              />
            </Sequence>
          ))}
        </div>
      </div>

      {/* Bold Vertical Captions */}
      <EditorialCaptions words={props.words} accentColor={props.accentColor} vertical />

      {/* Bottom Related-Video Bridge CTA */}
      <div
        style={{
          position: "absolute",
          bottom: 84,
          left: 0,
          right: 0,
          display: "flex",
          justifyContent: "center",
          zIndex: 85,
        }}
      >
        <div
          style={{
            padding: "12px 28px",
            borderRadius: 999,
            backgroundColor: "rgba(212, 175, 55, 0.14)",
            border: `1.5px solid ${props.accentColor}`,
            fontFamily: MONO,
            fontSize: 21,
            fontWeight: 700,
            letterSpacing: "0.12em",
            color: "#FDE68A",
          }}
        >
          ▶ WATCH FULL DOCUMENTARY BELOW
        </div>
      </div>

      {audioSrc ? <Audio src={audioSrc} /> : null}
    </div>
  );
};
