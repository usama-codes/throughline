import type { MetadataRoute } from "next";

/** Search engines may list the pages, but not follow every line and question: each could cost an AI call. */
export default function robots(): MetadataRoute.Robots {
  return { rules: { userAgent: "*", disallow: "/*?" } };
}
