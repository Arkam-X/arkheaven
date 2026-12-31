// The web app serves the result as /widget.js, and runs this before it starts or builds.
import { fileURLToPath } from "node:url";
import { build } from "esbuild";

await build({
  entryPoints: [fileURLToPath(new URL("../src/index.ts", import.meta.url))],
  outfile: fileURLToPath(new URL("../../web/public/widget.js", import.meta.url)),
  bundle: true,
  minify: true,
  target: "es2020",
});
