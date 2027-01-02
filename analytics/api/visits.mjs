import { BlobPreconditionFailedError, get, put } from "@vercel/blob";
import { createVisitHandler } from "../visits.mjs";

const file = "princeton-visit-totals.json";
const access = "private";
const notCached = { access, useCache: false };

const store = {
  async read() {
    const result = await get(file, notCached);
    if (!result) return null;
    return { totals: await new Response(result.stream).json(), etag: result.blob.etag };
  },

  async write(totals, etag) {
    try {
      await put(file, JSON.stringify(totals, null, 2), {
        access,
        contentType: "application/json",
        cacheControlMaxAge: 60,
        addRandomSuffix: false,
        allowOverwrite: Boolean(etag),
        ifMatch: etag,
      });
      return true;
    } catch (error) {
      if (error instanceof BlobPreconditionFailedError) return false;
      // Two simultaneous first writes can start with no ETag. Retry using the one that won.
      if (!etag) {
        const created = await get(file, notCached);
        if (created) {
          await created.stream.cancel();
          return false;
        }
      }
      throw error;
    }
  },
};

export default { fetch: createVisitHandler(store, "https://sidchellappan.github.io") };
