import { spawnSync } from "node:child_process";
import { renameSync, rmSync } from "node:fs";

rmSync("out-public", { recursive: true, force: true });
renameSync("out", "out-public");
rmSync(".next", { recursive: true, force: true });
const result = spawnSync("npm", ["run", "build"], {
  env: { ...process.env, ADMIN_BUILD: "1" },
  stdio: "inherit",
  shell: true,
});
if (result.status !== 0) process.exit(result.status ?? 1);
