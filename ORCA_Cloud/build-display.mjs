// Use the same React and esbuild installation as the venue application.
import { build } from "../ORCA_Shared/node_modules/esbuild/lib/main.js";
import { copyFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
process.chdir(fileURLToPath(new URL(".", import.meta.url)));
const output = "registry/static/";
await build({
  absWorkingDir: process.cwd(),
  entryPoints: ["display.tsx"], outfile: output + "display.js", bundle: true,
  nodePaths: ["../ORCA_Shared/node_modules"], jsx: "automatic", minify: true,
  define: { "process.env.NODE_ENV": '"production"' },
});
for (const name of ["overload_logo.png", "liftoff_logo.png", "freesansbold.ttf"])
  await copyFile("../ORCA_Shared/public/" + name, output + name);
