import React, { useMemo } from "react";
import {
  Easing,
  Img,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {
  geoGraticule10,
  geoInterpolate,
  geoNaturalEarth1,
  geoPath,
} from "d3-geo";
import { feature } from "topojson-client";
import worldData from "world-atlas/countries-110m.json";
import { DocScene, DocWord } from "./docTypes";

const SERIF = '"Georgia", "Times New Roman", serif';
const SANS = '"Inter", "Segoe UI", system-ui, sans-serif';
const MONO = '"JetBrains Mono", "Consolas", monospace';

export function resolveAssetSrc(relOrUrl?: string): string | undefined {
  if (!relOrUrl) return undefined;
  if (relOrUrl.startsWith("http://") || relOrUrl.startsWith("https://") || relOrUrl.startsWith("data:")) {
    return relOrUrl;
  }
  return staticFile(relOrUrl.replace(/^\/+/, ""));
}

/** Subtle film grain + letterbox vignette + top chapter progress bar */
export const EditorialChrome: React.FC<{
  chapterTitle: string;
  accentColor: string;
  totalFrames: number;
}> = ({ chapterTitle, accentColor, totalFrames }) => {
  const frame = useCurrentFrame();
  const progress = Math.min(100, Math.max(0, (frame / Math.max(1, totalFrames)) * 100));

  return (
    <div style={{ position: "absolute", inset: 0, pointerEvents: "none", zIndex: 80 }}>
      {/* Cinematic radial vignette */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "radial-gradient(ellipse at center, rgba(0,0,0,0) 54%, rgba(3,4,8,0.72) 100%)",
        }}
      />
      {/* Top hairline progress + active chapter indicator */}
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          right: 0,
          height: 3,
          backgroundColor: "rgba(255,255,255,0.08)",
        }}
      >
        <div
          style={{
            width: `${progress}%`,
            height: "100%",
            background: `linear-gradient(90deg, ${accentColor}, #FDE68A)`,
            boxShadow: `0 0 12px ${accentColor}`,
          }}
        />
      </div>
      {chapterTitle ? (
        <div
          style={{
            position: "absolute",
            top: 26,
            left: 72,
            display: "flex",
            alignItems: "center",
            gap: 12,
            padding: "7px 16px",
            borderRadius: 6,
            backgroundColor: "rgba(8, 10, 16, 0.72)",
            border: "1px solid rgba(212, 175, 55, 0.24)",
          }}
        >
          <div
            style={{
              width: 7,
              height: 7,
              borderRadius: "50%",
              backgroundColor: accentColor,
            }}
          />
          <span
            style={{
              fontFamily: MONO,
              fontSize: 14,
              fontWeight: 600,
              letterSpacing: "0.14em",
              textTransform: "uppercase",
              color: "rgba(255,255,255,0.78)",
            }}
          >
            {chapterTitle}
          </span>
        </div>
      ) : null}
    </div>
  );
};

/** Clean Netflix/Vox style documentary lower caption strip (non-intrusive) */
export const EditorialCaptions: React.FC<{
  words: DocWord[];
  accentColor: string;
  vertical?: boolean;
}> = ({ words, accentColor, vertical = false }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  if (!words.length) return null;

  let activeIdx = words.findIndex((w) => t >= w.start && t <= w.end);
  if (activeIdx === -1) {
    const nextIdx = words.findIndex((w) => t < w.start);
    if (nextIdx > 0 && t - words[nextIdx - 1].end < 0.35) {
      activeIdx = nextIdx - 1;
    }
  }
  if (activeIdx === -1) return null;

  const chunkSize = vertical ? 4 : 8;
  const start = Math.floor(activeIdx / chunkSize) * chunkSize;
  const slice = words.slice(start, start + chunkSize);

  return (
    <div
      style={{
        position: "absolute",
        bottom: vertical ? 210 : 34,
        left: 0,
        right: 0,
        display: "flex",
        justifyContent: "center",
        padding: vertical ? "0 48px" : "0 140px",
        pointerEvents: "none",
        zIndex: 90,
      }}
    >
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          gap: vertical ? "8px 12px" : "6px 10px",
          padding: vertical ? "16px 26px" : "11px 24px",
          borderRadius: 10,
          backgroundColor: "rgba(6, 8, 13, 0.84)",
          border: "1px solid rgba(255,255,255,0.10)",
          boxShadow: "0 12px 32px rgba(0,0,0,0.75)",
        }}
      >
        {slice.map((w, i) => {
          const abs = start + i;
          const isCurrent = abs === activeIdx;
          return (
            <span
              key={`${abs}-${w.word}`}
              style={{
                fontFamily: SANS,
                fontSize: vertical ? 42 : 27,
                fontWeight: isCurrent ? 700 : 500,
                letterSpacing: "0.01em",
                color: isCurrent ? accentColor : "rgba(248, 250, 252, 0.94)",
                textShadow: "0 2px 8px rgba(0,0,0,0.9)",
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

/** 1) ACT / CHAPTER DIVIDER SCENE */
export const ActChapterCardScene: React.FC<{
  scene: DocScene;
  durationInFrames: number;
  accentColor: string;
}> = ({ scene, durationInFrames, accentColor }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 18, stiffness: 120 } });
  const push = interpolate(frame, [0, durationInFrames], [0.98, 1.04], {
    extrapolateRight: "clamp",
  });
  const lineGrow = interpolate(frame, [4, 34], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.cubic),
  });

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        background: "radial-gradient(circle at 50% 42%, #151926 0%, #07090e 72%)",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        position: "relative",
        overflow: "hidden",
      }}
    >
      {/* Subtle architectural background rings */}
      <div
        style={{
          position: "absolute",
          width: 940,
          height: 940,
          borderRadius: "50%",
          border: "1px solid rgba(212, 175, 55, 0.09)",
          transform: `scale(${push})`,
        }}
      />
      <div
        style={{
          transform: `scale(${push}) translateY(${interpolate(enter, [0, 1], [24, 0])}px)`,
          opacity: enter,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          textAlign: "center",
          padding: "0 120px",
        }}
      >
        <div
          style={{
            fontFamily: MONO,
            fontSize: 22,
            fontWeight: 700,
            letterSpacing: "0.38em",
            color: accentColor,
            marginBottom: 22,
          }}
        >
          {scene.actLabel || "ACT I"}
        </div>

        <div
          style={{
            width: 360,
            height: 2,
            backgroundColor: accentColor,
            transform: `scaleX(${lineGrow})`,
            marginBottom: 30,
          }}
        />

        <div
          style={{
            fontFamily: SERIF,
            fontSize: 84,
            fontWeight: 700,
            letterSpacing: "0.03em",
            color: "#F8FAFC",
            lineHeight: 1.08,
            textShadow: "0 12px 36px rgba(0,0,0,0.85)",
          }}
        >
          {scene.headline}
        </div>

        {scene.subheadline ? (
          <div
            style={{
              marginTop: 26,
              fontFamily: MONO,
              fontSize: 21,
              fontWeight: 500,
              letterSpacing: "0.18em",
              color: "rgba(226, 232, 240, 0.72)",
            }}
          >
            {scene.subheadline}
          </div>
        ) : null}
      </div>
    </div>
  );
};

/** 2) TRUE 2.5D MULTI-PLANE PARALLAX PORTRAIT / DOSSIER SCENE */
export const Parallax25DScene: React.FC<{
  scene: DocScene;
  durationInFrames: number;
  accentColor: string;
}> = ({ scene, durationInFrames, accentColor }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const t = interpolate(frame, [0, Math.max(1, durationInFrames)], [0, 1], {
    extrapolateRight: "clamp",
    easing: Easing.inOut(Easing.sin),
  });
  const cardEnter = spring({
    frame: Math.max(0, frame - 6),
    fps,
    config: { damping: 16, stiffness: 130 },
  });

  // Opposite camera vectors create unmistakable 3D Z-depth parallax
  const bgX = interpolate(t, [0, 1], [32, -32]);
  const bgScale = interpolate(t, [0, 1], [1.10, 1.16]);
  const midYearX = interpolate(t, [0, 1], [14, -18]);
  const fgX = interpolate(t, [0, 1], [-26, 26]);
  const fgScale = interpolate(t, [0, 1], [1.0, 1.08]);
  const fgRotY = interpolate(t, [0, 1], [-3.2, 3.2]);

  const bgSrc = resolveAssetSrc(scene.bgAssetPath || scene.rawAssetPath);
  const fgSrc = resolveAssetSrc(scene.fgAssetPath || scene.rawAssetPath);
  const watermarkYear = (scene.kicker || "1720").match(/\d{4}/)?.[0] || "1720";

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        position: "relative",
        overflow: "hidden",
        backgroundColor: "#07090f",
        perspective: "1300px",
      }}
    >
      {/* PLANE 1: Inpainted & Depth-Blurred Historical Environment Backplate */}
      {bgSrc ? (
        <Img
          src={bgSrc}
          style={{
            position: "absolute",
            inset: -40,
            width: "calc(100% + 80px)",
            height: "calc(100% + 80px)",
            objectFit: "cover",
            opacity: 0.48,
            filter: "blur(4px) contrast(1.08) saturate(0.85)",
            transform: `translate3d(${bgX}px, 0px, -90px) scale(${bgScale})`,
          }}
        />
      ) : null}

      {/* Warm chiaroscuro candlelight key-light behind subject */}
      <div
        style={{
          position: "absolute",
          right: "8%",
          top: "12%",
          width: 760,
          height: 760,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${accentColor}38 0%, rgba(212,175,55,0.06) 46%, rgba(0,0,0,0) 72%)`,
          transform: `translateX(${midYearX * -0.6}px)`,
        }}
      />

      {/* PLANE 2 (SANDWICHED BEHIND FOREGROUND CUTOUT!): Monumental Archival Year */}
      <div
        style={{
          position: "absolute",
          right: 76,
          top: 90,
          fontFamily: SERIF,
          fontSize: 270,
          fontWeight: 700,
          letterSpacing: "-0.03em",
          color: "rgba(212, 175, 55, 0.13)",
          transform: `translate3d(${midYearX}px, 0px, -20px)`,
          userSelect: "none",
          lineHeight: 0.9,
        }}
      >
        {watermarkYear}
      </div>

      {/* Floating atmospheric dust particles in mid-space */}
      {[0, 1, 2, 3, 4, 5, 6].map((p) => {
        const px = ((p * 277 + frame * (0.7 + p * 0.15)) % 1820) + 40;
        const py = ((p * 163 - frame * (0.4 + p * 0.1)) % 920 + 920) % 920 + 60;
        return (
          <div
            key={p}
            style={{
              position: "absolute",
              left: px,
              top: py,
              width: 3 + (p % 3),
              height: 3 + (p % 3),
              borderRadius: "50%",
              backgroundColor: "rgba(253, 230, 138, 0.28)",
              boxShadow: "0 0 8px rgba(253,230,138,0.35)",
            }}
          />
        );
      })}

      {/* PLANE 3: Crisp RGBA Foreground Subject Cutout in 3D Camera Orbit */}
      {fgSrc ? (
        <div
          style={{
            position: "absolute",
            right: 70,
            bottom: 105,
            width: 790,
            height: 860,
            display: "flex",
            alignItems: "flex-end",
            justifyContent: "center",
            transformStyle: "preserve-3d",
            transform: `translate3d(${fgX}px, 0px, 45px) rotateY(${fgRotY}deg) scale(${fgScale})`,
          }}
        >
          <Img
            src={fgSrc}
            style={{
              maxWidth: "100%",
              maxHeight: "100%",
              objectFit: "contain",
              borderRadius: 8,
              filter:
                "drop-shadow(-26px 28px 46px rgba(0,0,0,0.92)) drop-shadow(0 0 22px rgba(212,175,55,0.18)) contrast(1.06)",
            }}
          />
        </div>
      ) : null}

      {/* PLANE 4: Left-Side Editorial Dossier Identity & Metric Panel */}
      <div
        style={{
          position: "absolute",
          left: 88,
          top: 165,
          width: 840,
          padding: "40px 44px",
          borderRadius: 14,
          background:
            "linear-gradient(145deg, rgba(10, 13, 21, 0.90) 0%, rgba(15, 19, 30, 0.78) 100%)",
          border: "1px solid rgba(212, 175, 55, 0.28)",
          boxShadow: "0 28px 70px rgba(0,0,0,0.82)",
          opacity: cardEnter,
          transform: `translateX(${interpolate(cardEnter, [0, 1], [-48, 0])}px)`,
        }}
      >
        {scene.kicker ? (
          <div
            style={{
              fontFamily: MONO,
              fontSize: 17,
              fontWeight: 700,
              letterSpacing: "0.24em",
              color: accentColor,
              marginBottom: 14,
            }}
          >
            {scene.kicker}
          </div>
        ) : null}

        <div
          style={{
            fontFamily: SERIF,
            fontSize: 58,
            fontWeight: 700,
            color: "#F8FAFC",
            lineHeight: 1.1,
            marginBottom: 16,
          }}
        >
          {scene.headline}
        </div>

        <div
          style={{
            width: 110,
            height: 3,
            backgroundColor: accentColor,
            marginBottom: 18,
          }}
        />

        <div
          style={{
            fontFamily: SANS,
            fontSize: 22,
            fontWeight: 600,
            letterSpacing: "0.08em",
            color: "rgba(226, 232, 240, 0.84)",
            lineHeight: 1.4,
          }}
        >
          {scene.subheadline}
        </div>

        {scene.statBadge ? (
          <div
            style={{
              marginTop: 28,
              display: "inline-flex",
              alignItems: "center",
              gap: 12,
              padding: "12px 20px",
              borderRadius: 8,
              backgroundColor: "rgba(239, 68, 68, 0.16)",
              border: "1px solid rgba(239, 68, 68, 0.48)",
            }}
          >
            <div
              style={{
                width: 9,
                height: 9,
                borderRadius: "50%",
                backgroundColor: "#EF4444",
                boxShadow: "0 0 10px #EF4444",
              }}
            />
            <span
              style={{
                fontFamily: MONO,
                fontSize: 20,
                fontWeight: 700,
                letterSpacing: "0.08em",
                color: "#FCA5A5",
              }}
            >
              {scene.statBadge}
            </span>
          </div>
        ) : null}

        {scene.citation ? (
          <div
            style={{
              marginTop: 24,
              paddingTop: 14,
              borderTop: "1px solid rgba(255,255,255,0.09)",
              fontFamily: MONO,
              fontSize: 13,
              color: "rgba(148, 163, 184, 0.85)",
            }}
          >
            ARCHIVE · {scene.citation}
          </div>
        ) : null}
      </div>
    </div>
  );
};

/** 3) 3D TACTICAL ARCHIVAL EVIDENCE DESK + LIVE INK HIGHLIGHTER + STAMP */
export const EvidenceDesk3DScene: React.FC<{
  scene: DocScene;
  durationInFrames: number;
  accentColor: string;
  crisisColor: string;
}> = ({ scene, durationInFrames, accentColor, crisisColor }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const t = interpolate(frame, [0, Math.max(1, durationInFrames)], [0, 1], {
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.cubic),
  });
  const docLand = spring({ frame, fps, config: { damping: 15, stiffness: 115 } });
  const highlightProgress = interpolate(
    frame,
    [Math.round(durationInFrames * 0.22), Math.round(durationInFrames * 0.52)],
    [0, 1],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.inOut(Easing.cubic) }
  );
  const stampSlam = spring({
    frame: Math.max(0, frame - Math.round(durationInFrames * 0.58)),
    fps,
    config: { damping: 11, stiffness: 220, mass: 0.6 },
  });

  const rotX = interpolate(t, [0, 1], [15, 7]);
  const rotY = interpolate(t, [0, 1], [-9, -3]);
  const docScale = interpolate(t, [0, 1], [0.95, 1.05]);
  const docSrc = resolveAssetSrc(scene.rawAssetPath || scene.fgAssetPath);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        position: "relative",
        overflow: "hidden",
        background:
          "radial-gradient(circle at 35% 45%, #191714 0%, #0a0b10 75%)",
        perspective: "1400px",
      }}
    >
      {/* Subtle tactical desk coordinate grid */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage:
            "linear-gradient(rgba(212,175,55,0.045) 1px, transparent 1px), linear-gradient(90deg, rgba(212,175,55,0.045) 1px, transparent 1px)",
          backgroundSize: "56px 56px",
        }}
      />

      {/* 3D Tilted Physical Parchment Sheet on Left/Center */}
      <div
        style={{
          position: "absolute",
          left: 100,
          top: 118,
          width: 850,
          height: 790,
          padding: 26,
          borderRadius: 10,
          backgroundColor: "#E8DEC8",
          border: "2px solid #B8A47E",
          boxShadow: "0 45px 95px rgba(0,0,0,0.88), inset 0 0 36px rgba(120,90,40,0.28)",
          transformStyle: "preserve-3d",
          transform: `translateY(${interpolate(docLand, [0, 1], [60, 0])}px) rotateX(${rotX}deg) rotateY(${rotY}deg) scale(${docScale})`,
          display: "flex",
          flexDirection: "column",
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            fontFamily: MONO,
            fontSize: 14,
            fontWeight: 700,
            color: "#4A3B22",
            borderBottom: "1px solid rgba(74,59,34,0.3)",
            paddingBottom: 10,
            marginBottom: 14,
          }}
        >
          <span>EXHIBIT A · ROYAL MONETARY ARCHIVE</span>
          <span>PARIS · 1716–1720</span>
        </div>

        <div
          style={{
            flex: 1,
            backgroundColor: "#D8CCB2",
            borderRadius: 6,
            overflow: "hidden",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            position: "relative",
          }}
        >
          {docSrc ? (
            <Img
              src={docSrc}
              style={{
                width: "100%",
                height: "100%",
                objectFit: "contain",
                filter: "sepia(0.16) contrast(1.08)",
              }}
            />
          ) : null}
        </div>

        {scene.citation ? (
          <div
            style={{
              marginTop: 10,
              fontFamily: MONO,
              fontSize: 12,
              color: "#5C4B30",
            }}
          >
            SOURCE: {scene.citation}
          </div>
        ) : null}
      </div>

      {/* Floating Z-Elevated Magnified Analysis Card + Live Ink Highlighter */}
      <div
        style={{
          position: "absolute",
          right: 88,
          top: 190,
          width: 790,
          padding: "42px 46px",
          borderRadius: 14,
          backgroundColor: "rgba(11, 14, 22, 0.93)",
          border: `1px solid ${accentColor}55`,
          boxShadow: "0 34px 85px rgba(0,0,0,0.9)",
          transform: `translateZ(65px)`,
        }}
      >
        <div
          style={{
            fontFamily: MONO,
            fontSize: 16,
            fontWeight: 700,
            letterSpacing: "0.22em",
            color: accentColor,
            marginBottom: 14,
          }}
        >
          PRIMARY DOCUMENT INSPECTION
        </div>

        <div
          style={{
            fontFamily: SERIF,
            fontSize: 44,
            fontWeight: 700,
            color: "#F8FAFC",
            lineHeight: 1.15,
            marginBottom: 14,
          }}
        >
          {scene.headline}
        </div>

        <div
          style={{
            fontFamily: SANS,
            fontSize: 20,
            color: "rgba(203, 213, 225, 0.82)",
            marginBottom: 32,
          }}
        >
          {scene.subheadline}
        </div>

        {/* Live Ink-Highlighted Clause Box */}
        <div
          style={{
            position: "relative",
            padding: "22px 26px",
            borderRadius: 10,
            backgroundColor: "rgba(255, 251, 235, 0.06)",
            borderLeft: `4px solid ${accentColor}`,
            overflow: "hidden",
          }}
        >
          <div
            style={{
              position: "absolute",
              left: 0,
              top: 0,
              bottom: 0,
              width: `${highlightProgress * 100}%`,
              background:
                "linear-gradient(90deg, rgba(234, 179, 8, 0.34) 0%, rgba(250, 204, 21, 0.20) 100%)",
            }}
          />
          <div
            style={{
              position: "relative",
              fontFamily: SERIF,
              fontSize: 28,
              fontWeight: 700,
              letterSpacing: "0.02em",
              color: "#FEF08A",
              lineHeight: 1.35,
            }}
          >
            “{scene.quoteHighlight || scene.headline}”
          </div>
        </div>

        {/* Archival Crimson Stamp Slam */}
        {scene.stampText && frame >= Math.round(durationInFrames * 0.58) ? (
          <div
            style={{
              marginTop: 34,
              display: "inline-block",
              padding: "10px 24px",
              border: `3px solid ${crisisColor}`,
              borderRadius: 6,
              fontFamily: MONO,
              fontSize: 22,
              fontWeight: 800,
              letterSpacing: "0.18em",
              color: crisisColor,
              textTransform: "uppercase",
              transform: `rotate(-5deg) scale(${interpolate(stampSlam, [0, 1], [1.7, 1])})`,
              opacity: Math.min(1, stampSlam * 1.4),
              boxShadow: `0 0 24px ${crisisColor}44`,
            }}
          >
            {scene.stampText}
          </div>
        ) : null}
      </div>
    </div>
  );
};

/** 4) D3-GEO HISTORICAL CARTOGRAPHY & TRANSATLANTIC CAMERA FLIGHT */
export const GeoMapFlightScene: React.FC<{
  scene: DocScene;
  durationInFrames: number;
  accentColor: string;
  crisisColor: string;
}> = ({ scene, durationInFrames, accentColor, crisisColor }) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();

  const countriesGeo = useMemo(() => {
    const topo = worldData as unknown as {
      objects: { countries: Parameters<typeof feature>[1] };
    };
    return feature(worldData as unknown as Parameters<typeof feature>[0], topo.objects.countries);
  }, []);

  const graticule = useMemo(() => geoGraticule10(), []);

  const waypoints = scene.mapWaypoints.length
    ? scene.mapWaypoints
    : [
        { label: "EDINBURGH", coords: [-3.19, 55.95] as [number, number], tag: "ORIGIN" },
        { label: "PARIS", coords: [2.35, 48.86] as [number, number], tag: "CAPITAL" },
        { label: "LOUISIANA", coords: [-90.07, 29.95] as [number, number], tag: "MIRAGE" },
      ];

  const flight = interpolate(
    frame,
    [8, Math.max(20, Math.round(durationInFrames * 0.82))],
    [0, 1],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.inOut(Easing.cubic) }
  );

  // Smooth camera center & zoom across Atlantic
  const camLon = interpolate(flight, [0, 0.35, 1], [waypoints[0].coords[0], waypoints[1]?.coords[0] ?? 2.35, -42]);
  const camLat = interpolate(flight, [0, 0.35, 1], [waypoints[0].coords[1], waypoints[1]?.coords[1] ?? 48.86, 39]);
  const camScale = interpolate(flight, [0, 0.35, 1], [1050, 920, 490]);

  const projection = useMemo(() => {
    return geoNaturalEarth1()
      .scale(camScale)
      .center([camLon, camLat])
      .translate([width * 0.52, height * 0.54]);
  }, [camLon, camLat, camScale, width, height]);

  const pathGen = useMemo(() => geoPath(projection), [projection]);

  // Great-circle route sampled along flight progress
  const routeCoords = useMemo(() => {
    const pts: [number, number][] = [];
    const totalLegs = Math.max(1, waypoints.length - 1);
    const stepsPerLeg = 36;
    for (let leg = 0; leg < totalLegs; leg++) {
      const a = waypoints[leg].coords;
      const b = waypoints[leg + 1].coords;
      const interp = geoInterpolate(a, b);
      const legStart = leg / totalLegs;
      const legEnd = (leg + 1) / totalLegs;
      const localP = Math.min(1, Math.max(0, (flight - legStart) / (legEnd - legStart)));
      if (localP <= 0) break;
      const maxStep = Math.max(1, Math.round(localP * stepsPerLeg));
      for (let s = 0; s <= maxStep; s++) {
        pts.push(interp(s / stepsPerLeg));
      }
    }
    return pts;
  }, [waypoints, flight]);

  const routeSvgD = useMemo(() => {
    if (routeCoords.length < 2) return "";
    return (
      pathGen({
        type: "LineString",
        coordinates: routeCoords,
      }) || ""
    );
  }, [pathGen, routeCoords]);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        position: "relative",
        overflow: "hidden",
        background: "radial-gradient(circle at 50% 50%, #0d1626 0%, #05080f 85%)",
      }}
    >
      <svg width={width} height={height} style={{ position: "absolute", inset: 0 }}>
        <defs>
          <filter id="routeGlow">
            <feGaussianBlur stdDeviation="4" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* Latitude/Longitude Graticule */}
        <path
          d={pathGen(graticule) || ""}
          fill="none"
          stroke="rgba(148, 163, 184, 0.11)"
          strokeWidth={1}
        />

        {/* World Landmasses */}
        <path
          d={pathGen(countriesGeo as Parameters<typeof pathGen>[0]) || ""}
          fill="#172235"
          stroke="#33496B"
          strokeWidth={1.1}
        />

        {/* Animated Great-Circle Trade & Capital Flight Arc */}
        {routeSvgD ? (
          <path
            d={routeSvgD}
            fill="none"
            stroke={accentColor}
            strokeWidth={4}
            strokeLinecap="round"
            filter="url(#routeGlow)"
          />
        ) : null}

        {/* City Beacons & Labels */}
        {waypoints.map((wp, idx) => {
          const threshold = idx / Math.max(1, waypoints.length - 1) - 0.05;
          if (flight < threshold && idx > 0) return null;
          const projected = projection(wp.coords);
          if (!projected) return null;
          const [px, py] = projected;
          const isLast = idx === waypoints.length - 1;
          const beaconColor = isLast ? crisisColor : accentColor;
          const pulseR = 10 + ((frame * 0.45 + idx * 9) % 18);

          return (
            <g key={wp.label} transform={`translate(${px}, ${py})`}>
              <circle
                r={pulseR}
                fill="none"
                stroke={beaconColor}
                strokeWidth={2}
                opacity={Math.max(0, 1 - pulseR / 28)}
              />
              <circle r={6.5} fill={beaconColor} />
              <g transform={`translate(14, ${idx === 1 ? -34 : 10})`}>
                <rect
                  x={0}
                  y={-22}
                  width={wp.label.length * 10.2 + 28}
                  height={34}
                  rx={6}
                  fill="rgba(7, 10, 18, 0.88)"
                  stroke={beaconColor}
                  strokeWidth={1.2}
                />
                <text
                  x={13}
                  y={0}
                  fill="#F8FAFC"
                  fontFamily={MONO}
                  fontSize={14}
                  fontWeight={700}
                >
                  {wp.label}
                </text>
              </g>
            </g>
          );
        })}
      </svg>

      {/* Top-Left Cartography Header Card */}
      <div
        style={{
          position: "absolute",
          left: 72,
          top: 84,
          padding: "24px 32px",
          borderRadius: 12,
          backgroundColor: "rgba(8, 11, 19, 0.88)",
          border: "1px solid rgba(212, 175, 55, 0.30)",
          boxShadow: "0 20px 50px rgba(0,0,0,0.75)",
          maxWidth: 740,
        }}
      >
        <div
          style={{
            fontFamily: SERIF,
            fontSize: 40,
            fontWeight: 700,
            color: "#F8FAFC",
            marginBottom: 8,
          }}
        >
          {scene.headline}
        </div>
        <div
          style={{
            fontFamily: MONO,
            fontSize: 16,
            letterSpacing: "0.10em",
            color: accentColor,
          }}
        >
          {scene.subheadline}
        </div>
      </div>

      {/* Bottom-Right Reality Alert Badge */}
      {scene.statBadge ? (
        <div
          style={{
            position: "absolute",
            right: 76,
            bottom: 132,
            padding: "16px 26px",
            borderRadius: 10,
            backgroundColor: "rgba(28, 10, 14, 0.90)",
            border: `1.5px solid ${crisisColor}`,
            boxShadow: "0 18px 44px rgba(0,0,0,0.8)",
          }}
        >
          <div
            style={{
              fontFamily: MONO,
              fontSize: 12,
              letterSpacing: "0.2em",
              color: "#FCA5A5",
              marginBottom: 4,
            }}
          >
            EXPEDITION REALITY CHECK
          </div>
          <div
            style={{
              fontFamily: MONO,
              fontSize: 26,
              fontWeight: 800,
              color: "#FEE2E2",
            }}
          >
            {scene.statBadge}
          </div>
        </div>
      ) : null}
    </div>
  );
};

/** 5) KINETIC FINANCIAL BUBBLE & CRASH CHART + ROLLING ODOMETER */
export const FinancialBubbleChartScene: React.FC<{
  scene: DocScene;
  durationInFrames: number;
  accentColor: string;
  crisisColor: string;
}> = ({ scene, durationInFrames, accentColor, crisisColor }) => {
  const frame = useCurrentFrame();
  const series = scene.chartSeries.length
    ? scene.chartSeries
    : [
        { label: "MAY 1719", value: 500, note: "IPO" },
        { label: "JAN 1720", value: 10000, note: "PEAK" },
        { label: "DEC 1720", value: 550, note: "CRASH" },
      ];

  const drawP = interpolate(
    frame,
    [10, Math.max(24, Math.round(durationInFrames * 0.84))],
    [0.02, 1],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.inOut(Easing.cubic) }
  );

  const chartLeft = 170;
  const chartRight = 1770;
  const chartTop = 270;
  const chartBottom = 835;
  const chartW = chartRight - chartLeft;
  const chartH = chartBottom - chartTop;
  const maxVal = Math.max(...series.map((s) => s.value), 1000) * 1.08;

  const coords = series.map((pt, i) => {
    const x = chartLeft + (i / Math.max(1, series.length - 1)) * chartW;
    const y = chartBottom - (pt.value / maxVal) * chartH;
    return { ...pt, x, y };
  });

  // Progressive polyline interpolation along `drawP`
  const floatIdx = drawP * (coords.length - 1);
  const segIdx = Math.min(coords.length - 2, Math.max(0, Math.floor(floatIdx)));
  const segFrac = floatIdx - segIdx;
  const curA = coords[segIdx];
  const curB = coords[segIdx + 1] || curA;
  const tipX = curA.x + (curB.x - curA.x) * segFrac;
  const tipY = curA.y + (curB.y - curA.y) * segFrac;
  const liveValue = Math.round(curA.value + (curB.value - curA.value) * segFrac);

  const peakIdx = series.reduce((best, s, i) => (s.value > series[best].value ? i : best), 0);
  const inCrash = floatIdx > peakIdx + 0.15;
  const lineColor = inCrash ? crisisColor : accentColor;

  const visiblePts = coords.slice(0, segIdx + 1);
  const linePoints = [...visiblePts.map((p) => `${p.x},${p.y}`), `${tipX},${tipY}`].join(" ");
  const areaPoints = `${chartLeft},${chartBottom} ${linePoints} ${tipX},${chartBottom}`;

  const baseVal = series[0]?.value || 500;
  const pctChange = Math.round(((liveValue - baseVal) / baseVal) * 100);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        position: "relative",
        overflow: "hidden",
        background: "radial-gradient(circle at 50% 35%, #121724 0%, #06080d 85%)",
      }}
    >
      {/* Header & Live Rolling Odometer */}
      <div
        style={{
          position: "absolute",
          top: 82,
          left: 110,
          right: 110,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-start",
        }}
      >
        <div>
          <div
            style={{
              fontFamily: SERIF,
              fontSize: 44,
              fontWeight: 700,
              color: "#F8FAFC",
              marginBottom: 8,
            }}
          >
            {scene.headline}
          </div>
          <div
            style={{
              fontFamily: MONO,
              fontSize: 16,
              letterSpacing: "0.12em",
              color: "rgba(148, 163, 184, 0.9)",
            }}
          >
            {scene.subheadline}
          </div>
        </div>

        <div
          style={{
            padding: "16px 28px",
            borderRadius: 12,
            backgroundColor: "rgba(9, 12, 20, 0.92)",
            border: `1.5px solid ${lineColor}`,
            textAlign: "right",
            boxShadow: `0 12px 36px rgba(0,0,0,0.7), 0 0 22px ${lineColor}33`,
          }}
        >
          <div
            style={{
              fontFamily: MONO,
              fontSize: 46,
              fontWeight: 800,
              color: lineColor,
              lineHeight: 1.05,
            }}
          >
            {liveValue.toLocaleString("en-US")} {scene.chartUnit}
          </div>
          <div
            style={{
              marginTop: 6,
              fontFamily: MONO,
              fontSize: 15,
              fontWeight: 700,
              color: inCrash ? "#FCA5A5" : "#FDE68A",
            }}
          >
            {inCrash
              ? `CRASH PHASE · ${pctChange >= 0 ? "+" : ""}${pctChange}% FROM PAR`
              : `SPECULATIVE MANIA · +${pctChange}%`}
          </div>
        </div>
      </div>

      {/* SVG Financial Stage */}
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        <defs>
          <linearGradient id="bubbleAreaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={lineColor} stopOpacity={0.38} />
            <stop offset="100%" stopColor={lineColor} stopOpacity={0.0} />
          </linearGradient>
        </defs>

        {/* Horizontal Y-Axis Gridlines */}
        {[0, 2500, 5000, 7500, 10000].map((tick) => {
          const y = chartBottom - (tick / maxVal) * chartH;
          return (
            <g key={tick}>
              <line
                x1={chartLeft}
                y1={y}
                x2={chartRight}
                y2={y}
                stroke="rgba(148, 163, 184, 0.14)"
                strokeDasharray="6 6"
              />
              <text
                x={chartLeft - 18}
                y={y + 5}
                textAnchor="end"
                fill="rgba(148, 163, 184, 0.78)"
                fontFamily={MONO}
                fontSize={16}
              >
                {tick.toLocaleString("en-US")}
              </text>
            </g>
          );
        })}

        {/* Area & Main Price Curve */}
        <polygon points={areaPoints} fill="url(#bubbleAreaGrad)" />
        <polyline
          points={linePoints}
          fill="none"
          stroke={lineColor}
          strokeWidth={5.5}
          strokeLinejoin="round"
          strokeLinecap="round"
        />

        {/* Milestone Nodes & Callouts */}
        {coords.map((pt, i) => {
          const reached = floatIdx >= i - 0.04;
          const isPeak = i === peakIdx;
          return (
            <g key={pt.label}>
              <text
                x={pt.x}
                y={chartBottom + 36}
                textAnchor="middle"
                fill={reached ? "#E2E8F0" : "rgba(148,163,184,0.45)"}
                fontFamily={MONO}
                fontSize={16}
                fontWeight={700}
              >
                {pt.label}
              </text>
              {reached ? (
                <g>
                  <circle
                    cx={pt.x}
                    cy={pt.y}
                    r={isPeak ? 9 : 6.5}
                    fill={isPeak ? "#FDE047" : lineColor}
                    stroke="#06080D"
                    strokeWidth={2.5}
                  />
                  {pt.note ? (
                    <g transform={`translate(${pt.x}, ${pt.y - 22})`}>
                      <rect
                        x={-84}
                        y={-26}
                        width={168}
                        height={28}
                        rx={5}
                        fill="rgba(9, 12, 20, 0.9)"
                        stroke={isPeak ? accentColor : "rgba(255,255,255,0.22)"}
                      />
                      <text
                        x={0}
                        y={-7}
                        textAnchor="middle"
                        fill={isPeak ? "#FDE047" : "#F8FAFC"}
                        fontFamily={MONO}
                        fontSize={13}
                        fontWeight={700}
                      >
                        {pt.note}
                      </text>
                    </g>
                  ) : null}
                </g>
              ) : null}
            </g>
          );
        })}

        {/* Leading Live Price Puck */}
        <circle cx={tipX} cy={tipY} r={16} fill={lineColor} opacity={0.28} />
        <circle cx={tipX} cy={tipY} r={7.5} fill="#FFFFFF" stroke={lineColor} strokeWidth={3} />
      </svg>
    </div>
  );
};

/** 6) SLIDING MECHANICAL CHRONOLOGY RULER + ARCHIVAL BACKDROP */
export const ChronologyTimelineScene: React.FC<{
  scene: DocScene;
  durationInFrames: number;
  accentColor: string;
  crisisColor: string;
}> = ({ scene, durationInFrames, accentColor, crisisColor }) => {
  const frame = useCurrentFrame();
  const t = interpolate(frame, [0, Math.max(1, durationInFrames)], [0, 1], {
    extrapolateRight: "clamp",
    easing: Easing.inOut(Easing.cubic),
  });

  const bgSrc = resolveAssetSrc(scene.rawAssetPath || scene.bgAssetPath);
  const events = scene.timelineEvents;
  const scrollX = interpolate(t, [0, 1], [60, -140]);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        position: "relative",
        overflow: "hidden",
        backgroundColor: "#06080e",
      }}
    >
      {/* Upper Archival Backdrop with subtle opposing drift */}
      {bgSrc ? (
        <Img
          src={bgSrc}
          style={{
            position: "absolute",
            top: 0,
            left: 0,
            width: "100%",
            height: "70%",
            objectFit: "cover",
            opacity: 0.44,
            filter: "contrast(1.1) saturate(0.8)",
            transform: `scale(${interpolate(t, [0, 1], [1.04, 1.12])})`,
          }}
        />
      ) : null}

      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "linear-gradient(180deg, rgba(6,8,14,0.55) 0%, rgba(6,8,14,0.82) 56%, #06080e 72%)",
        }}
      />

      {/* Top Editorial Header */}
      <div style={{ position: "absolute", top: 92, left: 96, maxWidth: 1100 }}>
        <div
          style={{
            fontFamily: SERIF,
            fontSize: 52,
            fontWeight: 700,
            color: "#F8FAFC",
            marginBottom: 10,
            textShadow: "0 8px 28px rgba(0,0,0,0.9)",
          }}
        >
          {scene.headline}
        </div>
        <div
          style={{
            fontFamily: MONO,
            fontSize: 17,
            letterSpacing: "0.16em",
            color: accentColor,
          }}
        >
          {scene.subheadline}
        </div>
      </div>

      {/* Mechanical Brass Chronology Ruler */}
      <div
        style={{
          position: "absolute",
          left: 90,
          right: 90,
          bottom: 148,
          height: 250,
          display: "flex",
          alignItems: "center",
        }}
      >
        {/* Horizontal axis line */}
        <div
          style={{
            position: "absolute",
            left: 0,
            right: 0,
            top: "50%",
            height: 2,
            backgroundColor: "rgba(212, 175, 55, 0.35)",
          }}
        />

        <div
          style={{
            display: "flex",
            gap: 36,
            transform: `translateX(${scrollX}px)`,
          }}
        >
          {events.map((ev, idx) => {
            const nodeColor = ev.active ? crisisColor : accentColor;
            return (
              <div
                key={`${ev.year}-${idx}`}
                style={{
                  width: 325,
                  padding: "22px 24px",
                  borderRadius: 12,
                  backgroundColor: ev.active
                    ? "rgba(32, 11, 16, 0.94)"
                    : "rgba(12, 16, 26, 0.90)",
                  border: `1.5px solid ${ev.active ? crisisColor : "rgba(212,175,55,0.28)"}`,
                  boxShadow: ev.active
                    ? `0 18px 46px rgba(0,0,0,0.85), 0 0 24px ${crisisColor}33`
                    : "0 14px 34px rgba(0,0,0,0.7)",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 10 }}>
                  <div
                    style={{
                      width: 10,
                      height: 10,
                      borderRadius: "50%",
                      backgroundColor: nodeColor,
                    }}
                  />
                  <span
                    style={{
                      fontFamily: MONO,
                      fontSize: 20,
                      fontWeight: 800,
                      color: nodeColor,
                    }}
                  >
                    {ev.year}
                  </span>
                </div>
                <div
                  style={{
                    fontFamily: SANS,
                    fontSize: 20,
                    fontWeight: 700,
                    color: "#F8FAFC",
                    lineHeight: 1.3,
                  }}
                >
                  {ev.title}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
