// Astral Age — One Minute of Star Magic (make.fun entry program).
//
// The video itself (video.mp4) and its 8-still sheet (keyframes.jpg) are
// made before entry by generate_video.py, run on the author's own machine:
// the grading sandbox has no video tools, no network, only the standard
// library and 60 seconds, so this program's only job is to hand in the
// sheet: copy keyframes.jpg to $MAKEFUN_OUTPUT_DIR/entry.png and print
// that path. Standard library only; writes nothing into the repository.
import { copyFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const outDir = process.env.MAKEFUN_OUTPUT_DIR ?? "/output";
const out = join(outDir, "entry.png");
mkdirSync(outDir, { recursive: true });
copyFileSync(join(here, "keyframes.jpg"), out);
console.log(out);
