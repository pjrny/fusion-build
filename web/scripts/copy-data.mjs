import { cpSync, mkdirSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const dest = join(root, "web", "public", "data");
mkdirSync(dest, { recursive: true });
cpSync(join(root, "results", "index.json"), join(dest, "index.json"));
cpSync(join(root, "MODULE_REGISTRY.json"), join(dest, "MODULE_REGISTRY.json"));
for (const name of readdirSync(join(root, "results"))) {
  if (name.endsWith(".json") && name !== "index.json") {
    cpSync(join(root, "results", name), join(dest, name));
  }
}
