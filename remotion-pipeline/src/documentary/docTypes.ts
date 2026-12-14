import { z } from "zod";

export const MapWaypointSchema = z.object({
  label: z.string(),
  coords: z.tuple([z.number(), z.number()]), // [lon, lat]
  tag: z.string().optional(),
});

export const ChartPointSchema = z.object({
  label: z.string(),
  value: z.number(),
  note: z.string().optional(),
});

export const TimelineEventSchema = z.object({
  year: z.string(),
  title: z.string(),
  active: z.boolean().default(false),
});

export const DocWordSchema = z.object({
  word: z.string(),
  start: z.number(),
  end: z.number(),
  sceneIndex: z.number().optional(),
});

export const DocSceneSchema = z.object({
  id: z.string(),
  index: z.number(),
  kind: z.enum([
    "act_card",
    "parallax_25d",
    "evidence_desk_3d",
    "geo_map_flight",
    "bubble_chart",
    "chronology_timeline",
  ]),
  chapterTitle: z.string().default(""),
  narration: z.string().default(""),
  durationSeconds: z.number().positive(),
  startSeconds: z.number().default(0),
  endSeconds: z.number().default(0),
  actLabel: z.string().optional(),
  kicker: z.string().optional(),
  headline: z.string().default(""),
  subheadline: z.string().default(""),
  statBadge: z.string().optional(),
  quoteHighlight: z.string().optional(),
  stampText: z.string().optional(),
  citation: z.string().optional(),
  rawAssetPath: z.string().optional(),
  fgAssetPath: z.string().optional(),
  bgAssetPath: z.string().optional(),
  mapWaypoints: z.array(MapWaypointSchema).default([]),
  chartUnit: z.string().default("LIVRES"),
  chartSeries: z.array(ChartPointSchema).default([]),
  timelineEvents: z.array(TimelineEventSchema).default([]),
  shortHighlight: z.boolean().default(false),
});

export const DocumentaryPropsSchema = z.object({
  title: z.string().default("How One Gambler Printed France Into Ruin: John Law"),
  thumbnailHeadline: z.string().default("HE PRINTED EVERYTHING."),
  thumbnailSubtag: z.string().default("PARIS · 1720"),
  fps: z.number().default(30),
  masterAudioPath: z.string().default(""),
  showCaptions: z.boolean().default(true),
  accentColor: z.string().default("#D4AF37"),
  crisisColor: z.string().default("#EF4444"),
  scenes: z.array(DocSceneSchema).default([]),
  words: z.array(DocWordSchema).default([]),
});

export type MapWaypoint = z.infer<typeof MapWaypointSchema>;
export type ChartPoint = z.infer<typeof ChartPointSchema>;
export type TimelineEvent = z.infer<typeof TimelineEventSchema>;
export type DocWord = z.infer<typeof DocWordSchema>;
export type DocScene = z.infer<typeof DocSceneSchema>;
export type DocumentaryProps = z.infer<typeof DocumentaryPropsSchema>;
