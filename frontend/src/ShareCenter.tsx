import { useState } from "react";

import {
  Link2,
  Copy,
  Download,
  ShieldCheck,
  Link2Off,
  LoaderCircle
} from "lucide-react";

import { api, APIError } from "./api";

import type {
  FileRecord,
  ShareLink
} from "./types";

import "./ShareCenter.css";


interface ShareCenterProps {

  token: string;

  files: FileRecord[];

  onUnauthorized: () => void;
}


export default function ShareCenter({
  token,
  files,
  onUnauthorized
}: ShareCenterProps) {

  const [fileId, setFileId] = useState("");

  const [versionInput, setVersionInput] =
    useState("");

  const [expiry, setExpiry] = useState(3600);

  const [share, setShare] =
    useState<ShareLink | null>(null);

  const [redeemToken, setRedeemToken] =
    useState("");

  const [downloadName, setDownloadName] =
    useState("");

  const [busy, setBusy] = useState(false);

  const [error, setError] = useState("");

  const [notice, setNotice] = useState("");


  const selectedFile =
    files.find((file) => file.id === fileId)
    ?? files[0];

  const selectedVersion = versionInput
    ? Number(versionInput)
    : selectedFile?.version ?? 1;


  function handleError(err: unknown) {

    if (
      err instanceof APIError &&
      err.status === 401
    ) {

      onUnauthorized();

      return;
    }

    setError(
      err instanceof Error
        ? err.message
        : "Something went wrong"
    );
  }


  async function generateLink() {

    if (!selectedFile) return;

    if (
      !Number.isInteger(selectedVersion) ||
      selectedVersion < 1 ||
      selectedVersion > selectedFile.version
    ) {

      setError("Select a valid file version.");

      return;
    }

    setBusy(true);
    setError("");
    setNotice("");

    try {

      const result = await api.createShareLink(
        token,
        selectedFile.id,
        selectedVersion,
        expiry
      );

      setShare(result);

      setRedeemToken(result.token);

      setDownloadName(
        `v${selectedVersion}-${selectedFile.filename}`
      );

      setNotice(
        "Secure share token generated successfully."
      );

    } catch (err) {

      handleError(err);

    } finally {

      setBusy(false);
    }
  }


  async function copyToken() {

    if (!share) return;

    setError("");
    setNotice("");

    try {

      await navigator.clipboard.writeText(
        share.token
      );

      setNotice("Share token copied.");

    } catch {

      setError(
        "Clipboard unavailable. Select and copy the token manually."
      );
    }
  }


  function validateToken(value: string): string {

    const cleaned = value.trim();

    if (
      cleaned.length > 2048 ||
      !/^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(cleaned)
    ) {

      throw new Error(
        "Enter a valid CampusDrive share token."
      );
    }

    return cleaned;
  }


  async function redeemLink() {

    setBusy(true);
    setError("");
    setNotice("");

    try {

      const value = validateToken(redeemToken);

      await api.downloadShare(
        token,
        value,
        downloadName.trim() || "shared-file"
      );

      setNotice("Shared file download started.");

    } catch (err) {

      handleError(err);

    } finally {

      setBusy(false);
    }
  }


  async function revokeLink() {

    if (!redeemToken.trim()) return;

    const confirmed = window.confirm(
      "Revoke this share token? Future downloads using it will be blocked."
    );

    if (!confirmed) return;

    setBusy(true);
    setError("");
    setNotice("");

    try {

      const value = validateToken(redeemToken);

      await api.revokeShareLink(
        token,
        value
      );

      if (share?.token === value) {
        setShare(null);
      }

      setNotice("Share link revoked successfully.");

    } catch (err) {

      handleError(err);

    } finally {

      setBusy(false);
    }
  }


  return (

    <section
      className="share-center"
      id="sharing"
    >

      <header className="share-center-header">

        <div className="share-heading-icon">

          <Link2 size={22} />

        </div>

        <div>

          <h2>Secure sharing</h2>

          <p>
            Create and manage expiring file shares.
          </p>

        </div>

      </header>

      <div className="share-center-body">

        <div className="share-center-grid">

          <article className="share-card">

            <h3>Create share token</h3>

            <label>

              Select file

              <select
                value={selectedFile?.id ?? ""}
                disabled={busy || files.length === 0}
                onChange={(event) => {

                  setFileId(event.target.value);

                  setVersionInput("");

                }}
              >

                {files.length === 0 && (

                  <option value="">
                    No files available
                  </option>

                )}

                {files.map((file) => (

                  <option
                    key={file.id}
                    value={file.id}
                  >
                    {file.filename}
                  </option>

                ))}

              </select>

            </label>

            <label>

              File version

              <input
                type="number"
                min={1}
                max={selectedFile?.version ?? 1}
                value={selectedVersion}
                disabled={busy || !selectedFile}
                onChange={(event) =>
                  setVersionInput(event.target.value)
                }
              />

            </label>

            <label>

              Link expiration

              <select
                value={expiry}
                disabled={busy}
                onChange={(event) =>
                  setExpiry(Number(event.target.value))
                }
              >

                <option value={60}>
                  1 minute
                </option>

                <option value={900}>
                  15 minutes
                </option>

                <option value={3600}>
                  1 hour
                </option>

                <option value={86400}>
                  24 hours
                </option>

                <option value={604800}>
                  7 days
                </option>

              </select>

            </label>

            <button
              className="share-primary-button"
              disabled={busy || !selectedFile}
              onClick={() => void generateLink()}
            >

              {busy
                ? <LoaderCircle
                    className="spinner"
                    size={18}
                  />
                : <Link2 size={18} />}

              Generate share token

            </button>

            {share && (

              <div className="generated-token">

                <label>

                  Share token

                  <textarea
                    value={share.token}
                    readOnly
                    rows={3}
                  />

                </label>

                <div className="share-expiry">

                  <ShieldCheck size={17} />

                  <span>
                    Version {share.version} · Expires{" "}
                    {new Date(
                      share.expires_at * 1000
                    ).toLocaleString()}
                  </span>

                </div>

                <button
                  className="share-secondary-button"
                  onClick={() => void copyToken()}
                >

                  <Copy size={17} />

                  Copy token

                </button>

              </div>

            )}

          </article>

          <article className="share-card">

            <h3>Manage shared access</h3>

            <label>

              Paste share token

              <textarea
                rows={5}
                value={redeemToken}
                disabled={busy}
                placeholder="Paste a CampusDrive share token..."
                onChange={(event) =>
                  setRedeemToken(event.target.value)
                }
              />

            </label>

            <label>

              Download filename

              <input
                value={downloadName}
                disabled={busy}
                placeholder="shared-file.pdf"
                onChange={(event) =>
                  setDownloadName(event.target.value)
                }
              />

            </label>

            <button
              className="share-primary-button"
              disabled={busy || !redeemToken.trim()}
              onClick={() => void redeemLink()}
            >

              <Download size={18} />

              Download shared file

            </button>

            <button
              className="share-revoke-button"
              disabled={busy || !redeemToken.trim()}
              onClick={() => void revokeLink()}
            >

              <Link2Off size={18} />

              Revoke share token

            </button>

            <div className="share-security-note">

              <ShieldCheck size={18} />

              <p>
                Share tokens require authentication
                within the same workspace.
              </p>

            </div>

          </article>

        </div>

        {error && (

          <div className="share-error" role="alert">
            {error}
          </div>

        )}

        {notice && (

          <div className="share-notice" role="status">
            {notice}
          </div>

        )}

      </div>

    </section>
  );
}