import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.dirname(fileURLToPath(import.meta.url));
const admin = process.env.ADMIN_BUILD === "1";
const publicEntry = path.join(root, "components", "admin", "PublicEntry.tsx");
const privateEntry = path.join(root, "components", "admin", "PrivateEntry.tsx");

export default {
  output: "export",
  trailingSlash: true,
  productionBrowserSourceMaps: false,
  webpack: (config) => {
    if (admin) {
      config.resolve.alias[publicEntry] = privateEntry;
      config.resolve.alias[publicEntry.replace(/\.tsx$/, "")] = privateEntry;
    }
    return config;
  },
};
