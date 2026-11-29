/**
 * Shrink nose photos in the browser before they are uploaded.
 *
 * Why: the backend can run as a Vercel function, which accepts at most 4.5 MB per
 * request, and enrolment sends 5 photos in one request. Gallery photos from a phone
 * are often 3–5 MB each. The server only ever looks at a 256×256 version of each
 * photo (quality gate and embedder both resize to that), so 1024 px loses nothing it
 * uses, and smaller uploads also help on slow rural networks.
 */

export const MAX_UPLOAD_SIDE = 1024;
export const UPLOAD_JPEG_QUALITY = 0.85;
/** Already-small JPEGs are sent as they are (no second round of compression). */
export const SMALL_ENOUGH_BYTES = 400_000;

/** Scale (w, h) down to fit inside `max`×`max`, keeping the aspect ratio. Never scales up. */
export function fitWithin(width: number, height: number, max = MAX_UPLOAD_SIDE): { width: number; height: number } {
  if (width <= max && height <= max) return { width, height };
  const scale = max / Math.max(width, height);
  return { width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale)) };
}

/** True when a photo can be uploaded unchanged. */
export function isUploadReady(type: string, size: number, width: number, height: number): boolean {
  return type === "image/jpeg" && size <= SMALL_ENOUGH_BYTES && width <= MAX_UPLOAD_SIDE && height <= MAX_UPLOAD_SIDE;
}

/**
 * Return a JPEG of at most MAX_UPLOAD_SIDE px per side. If the browser cannot decode the
 * file (for example HEIC on some browsers), the original is returned and the server's
 * own check explains the problem to the user.
 */
export async function shrinkForUpload(blob: Blob): Promise<Blob> {
  if (typeof createImageBitmap !== "function" || typeof document === "undefined") return blob;
  let bitmap: ImageBitmap;
  try {
    bitmap = await createImageBitmap(blob, { imageOrientation: "from-image" });
  } catch {
    return blob;
  }
  try {
    if (isUploadReady(blob.type, blob.size, bitmap.width, bitmap.height)) return blob;
    const { width, height } = fitWithin(bitmap.width, bitmap.height);
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) return blob;
    ctx.drawImage(bitmap, 0, 0, width, height);
    const out = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", UPLOAD_JPEG_QUALITY));
    // Keep whichever is smaller when no resize was needed (re-encoding can grow a file).
    if (!out) return blob;
    if (width === bitmap.width && height === bitmap.height && out.size >= blob.size) return blob;
    return out;
  } finally {
    bitmap.close();
  }
}

export function shrinkAllForUpload(blobs: Blob[]): Promise<Blob[]> {
  return Promise.all(blobs.map(shrinkForUpload));
}
