/** What is known about one original file of Landing. */
import type { NativeLandingFile } from "@/services/lakehouse";

export function FileDetails({ file }: { file: NativeLandingFile }) {
  return (
    <details className="text-muted-foreground">
      <summary className="cursor-pointer py-1">File details</summary>
      <dl className="mt-1 space-y-1 break-all">
        <div>
          <dt className="inline font-medium">Original name: </dt>
          <dd className="inline">{file.name}</dd>
        </div>
        <div>
          <dt className="inline font-medium">Source lineage ID: </dt>
          <dd className="inline">{file.id}</dd>
        </div>
        <div>
          <dt className="inline font-medium">Format: </dt>
          <dd className="inline">{file.mimeType || "Unknown"}</dd>
        </div>
        {file.modifiedTime && (
          <div>
            <dt className="inline font-medium">Modified: </dt>
            <dd className="inline">
              {new Date(file.modifiedTime).toLocaleString()}
            </dd>
          </div>
        )}
        {file.version && (
          <div>
            <dt className="inline font-medium">Version: </dt>
            <dd className="inline">{file.version}</dd>
          </div>
        )}
        {(file.sha256Checksum || file.md5Checksum) && (
          <div>
            <dt className="inline font-medium">
              {file.sha256Checksum ? "SHA-256: " : "MD5: "}
            </dt>
            <dd className="inline">
              {file.sha256Checksum || file.md5Checksum}
            </dd>
          </div>
        )}
      </dl>
    </details>
  );
}
