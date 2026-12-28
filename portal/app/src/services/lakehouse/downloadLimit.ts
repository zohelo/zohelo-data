/** The limit for downloads of one browser session, and the check of a file by its SHA-256. */

export const DOWNLOAD_LIMIT_BYTES = 512 * 1024 * 1024;

export class DownloadBudget {
  private planned = 0;
  private consumed = 0;

  reserve(bytes: number, label: string) {
    if (!Number.isSafeInteger(bytes) || bytes < 0) {
      throw new Error(`The R2 index did not provide a valid size for ${label}.`);
    }
    if (bytes > DOWNLOAD_LIMIT_BYTES) {
      throw new Error(`${label} exceeds the per-file download limit of 512 MiB.`);
    }
    if (this.planned + bytes > DOWNLOAD_LIMIT_BYTES) {
      throw new Error(
        "The selected release exceeds the 512 MiB browser download limit for this session."
      );
    }
    this.planned += bytes;
  }

  consume(bytes: number, label: string) {
    if (!Number.isSafeInteger(bytes) || bytes < 0 || bytes > DOWNLOAD_LIMIT_BYTES) {
      throw new Error(`${label} exceeded the per-file download limit of 512 MiB.`);
    }
    if (this.consumed + bytes > DOWNLOAD_LIMIT_BYTES) {
      throw new Error("R2 downloads exceeded the 512 MiB browser download limit for this session.");
    }
    this.consumed += bytes;
  }

  get consumedBytes() {
    return this.consumed;
  }
}

export const createDownloadBudget = () => new DownloadBudget();

export const sha256Hex = async (bytes: Uint8Array): Promise<string> => {
  if (!globalThis.crypto?.subtle)
    throw new Error("This browser cannot verify SHA-256 release files.");
  const input = new Uint8Array(bytes.byteLength);
  input.set(bytes);
  const digest = await globalThis.crypto.subtle.digest("SHA-256", input);
  return Array.from(new Uint8Array(digest), (value) => value.toString(16).padStart(2, "0")).join(
    ""
  );
};
