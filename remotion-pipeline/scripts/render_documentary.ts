import path from "path";
import fs from "fs";
import { execFileSync } from "child_process";
import { bundle } from "@remotion/bundler";
import { renderMedia, renderStill, selectComposition } from "@remotion/renderer";
import { DocumentaryProps } from "../src/documentary/docTypes";

function getArg(flag: string): string | undefined {
  const hit = process.argv.slice(2).find((a) => a.startsWith(`${flag}=`));
  return hit ? hit.slice(flag.length + 1) : undefined;
}

async function main() {
  const propsPath = getArg("--props");
  const outMp4 = getArg("--out");
  const outThumb = getArg("--thumb");
  const outShort = getArg("--short");
  const shortMaxSec = Number(getArg("--short-sec") || "36");
  const chunkFrames = Number(getArg("--chunk-frames") || "1800");

  if (!propsPath || !outMp4) {
    throw new Error("Usage: tsx scripts/render_documentary.ts --props=<file.json> --out=<video.mp4> [--thumb=<thumb.png>] [--short=<short.mp4>]");
  }

  const rawJson = fs.readFileSync(path.resolve(propsPath), "utf-8");
  const inputProps: DocumentaryProps = JSON.parse(rawJson);

  const projectRoot = process.cwd();
  const entryPoint = path.resolve(projectRoot, "src/index.ts");
  console.log("[doc-render] Bundling Remotion 16:9 Documentary Studio...");
  const serveUrl = await bundle({
    entryPoint,
    webpackOverride: (cfg) => cfg,
  });

  // 1) Main 16:9 Documentary (chunked when > chunkFrames to keep 16 GB RAM flat)
  const mainComp = await selectComposition({
    serveUrl,
    id: "HistoricalDocumentary16x9",
    inputProps,
  });
  const totalFrames = mainComp.durationInFrames;
  const resolvedOut = path.resolve(outMp4);
  fs.mkdirSync(path.dirname(resolvedOut), { recursive: true });

  if (totalFrames <= chunkFrames) {
    console.log(`[doc-render] Rendering HistoricalDocumentary16x9 (${totalFrames} frames @ 1920x1080)...`);
    let lastPct = -1;
    await renderMedia({
      composition: mainComp,
      serveUrl,
      codec: "h264",
      crf: 18,
      outputLocation: resolvedOut,
      inputProps,
      onProgress: ({ encodedFrames }) => {
        const pct = Math.round((encodedFrames / totalFrames) * 100);
        if (pct % 10 === 0 && pct !== lastPct) {
          lastPct = pct;
          console.log(`   [Render Progress] ${pct}% (${encodedFrames}/${totalFrames})`);
        }
      },
    });
  } else {
    console.log(`[doc-render] Chapter-chunked rendering (${totalFrames} frames in ${chunkFrames}-frame chunks)...`);
    const chunkDir = path.join(path.dirname(resolvedOut), `_chunks_${Date.now()}`);
    fs.mkdirSync(chunkDir, { recursive: true });
    const chunkPaths: string[] = [];

    for (let start = 0; start < totalFrames; start += chunkFrames) {
      const end = Math.min(totalFrames - 1, start + chunkFrames - 1);
      const partPath = path.join(chunkDir, `part_${chunkPaths.length}.mp4`);
      console.log(`   -> Chunk ${chunkPaths.length + 1}: frames ${start}..${end}`);
      await renderMedia({
        composition: mainComp,
        serveUrl,
        codec: "h264",
        crf: 18,
        frameRange: [start, end],
        outputLocation: partPath,
        inputProps,
      });
      chunkPaths.push(partPath);
    }

    const concatList = path.join(chunkDir, "concat.txt");
    fs.writeFileSync(
      concatList,
      chunkPaths.map((p) => `file '${p.replace(/\\/g, "/").replace(/'/g, "'\\''")}'`).join("\n"),
      "utf-8"
    );
    execFileSync("ffmpeg", ["-y", "-f", "concat", "-safe", "0", "-i", concatList, "-c", "copy", resolvedOut], {
      stdio: "ignore",
    });
    fs.rmSync(chunkDir, { recursive: true, force: true });
  }
  console.log(`[doc-render] 16:9 Master Complete: ${resolvedOut}`);

  // 2) High-CTR 16:9 Thumbnail PNG
  if (outThumb) {
    const thumbComp = await selectComposition({
      serveUrl,
      id: "DocumentaryThumbnail16x9",
      inputProps,
    });
    const resolvedThumb = path.resolve(outThumb);
    fs.mkdirSync(path.dirname(resolvedThumb), { recursive: true });
    await renderStill({
      composition: thumbComp,
      serveUrl,
      output: resolvedThumb,
      inputProps,
      imageFormat: "png",
    });
    console.log(`[doc-render] Thumbnail Complete: ${resolvedThumb}`);
  }

  // 3) 9:16 Short Bridge Teaser from the opening highlight window
  if (outShort) {
    const shortComp = await selectComposition({
      serveUrl,
      id: "DocumentaryShort9x16",
      inputProps,
    });
    const maxShortFrames = Math.min(
      shortComp.durationInFrames,
      Math.max(90, Math.round(shortMaxSec * (inputProps.fps || 30)))
    );
    const resolvedShort = path.resolve(outShort);
    fs.mkdirSync(path.dirname(resolvedShort), { recursive: true });
    console.log(`[doc-render] Rendering 9:16 Short Bridge (${maxShortFrames} frames @ 1080x1920)...`);
    await renderMedia({
      composition: shortComp,
      serveUrl,
      codec: "h264",
      crf: 19,
      frameRange: [0, maxShortFrames - 1],
      outputLocation: resolvedShort,
      inputProps,
    });
    console.log(`[doc-render] 9:16 Short Complete: ${resolvedShort}`);
  }
}

main().catch((err) => {
  console.error("[doc-render] FAILED:", err);
  process.exit(1);
});
