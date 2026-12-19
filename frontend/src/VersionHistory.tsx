import {
  useCallback,
  useEffect,
  useRef,
  useState
} from "react";

import {
  X,
  History,
  Download,
  RotateCcw,
  LoaderCircle,
  FileText
} from "lucide-react";

import { api, APIError } from "./api";

import type {
  FileRecord,
  FileVersion
} from "./types";

import "./VersionHistory.css";


interface VersionHistoryProps {
  token: string;
  file: FileRecord;
  onClose: () => void;
  onChanged: () => Promise<void>;
  onUnauthorized: () => void;
}


function formatSize(bytes: number): string {

  if (bytes < 1000) {
    return `${bytes} B`;
  }

  if (bytes < 1_000_000) {
    return `${(bytes / 1000).toFixed(2)} KB`;
  }

  return `${(bytes / 1_000_000).toFixed(2)} MB`;
}


export default function VersionHistory({
  token,
  file,
  onClose,
  onChanged,
  onUnauthorized
}: VersionHistoryProps) {

  const [versions, setVersions] =
    useState<FileVersion[]>([]);

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const dialogRef = useRef<HTMLDialogElement>(null);


  useEffect(() => {

    const dialog = dialogRef.current;

    if (dialog && !dialog.open) {
      dialog.showModal();
    }

    return () => {
      dialog?.close();
    };

  }, []);


  const handleError = useCallback((err: unknown) => {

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

  }, [onUnauthorized]);


  const loadVersions = useCallback(async () => {

    try {

      const data = await api.getVersions(
        token,
        file.id
      );

      setVersions(
        [...data].sort(
          (a, b) => b.version - a.version
        )
      );

    } catch (err) {

      handleError(err);

    } finally {

      setLoading(false);
    }

  }, [token, file.id, handleError]);


  useEffect(() => {

    void loadVersions();

  }, [loadVersions]);


  async function downloadVersion(version: number) {

    setBusy(true);
    setError("");
    setNotice("");

    try {

      await api.downloadVersion(
        token,
        file.id,
        version,
        file.filename
      );

      setNotice(
        `Version ${version} download started.`
      );

    } catch (err) {

      handleError(err);

    } finally {

      setBusy(false);
    }
  }


  async function restoreVersion(version: number) {

    const confirmed = window.confirm(
      `Restore version ${version}? ` +
      "A new version will be created and storage quota will be used."
    );

    if (!confirmed) return;

    setBusy(true);
    setError("");
    setNotice("");

    try {

      const restored = await api.restoreVersion(
        token,
        file.id,
        version
      );

      setNotice(
        `Version ${version} restored as version ${restored.version}.`
      );

      await onChanged();
      await loadVersions();

    } catch (err) {

      handleError(err);

    } finally {

      setBusy(false);
    }
  }


  const latestVersion = versions.length > 0
    ? Math.max(...versions.map((item) => item.version))
    : file.version;

  const totalSize = versions.reduce(
    (total, version) => total + version.size_bytes,
    0
  );


  return (

    <dialog
      ref={dialogRef}
      className="version-dialog"
      onCancel={(event) => {

        event.preventDefault();

        if (!busy) {
          onClose();
        }
      }}
    >

      <header className="version-header">

        <div className="version-heading">

          <div className="version-heading-icon">
            <History size={24} />
          </div>

          <div>

            <h2>Version history</h2>

            <p>{file.filename}</p>

          </div>

        </div>

        <button
          className="version-close"
          aria-label="Close version history"
          disabled={busy}
          onClick={onClose}
        >
          <X size={21} />
        </button>

      </header>

      <div className="version-body">

        <div className="version-summary">

          <article>

            <span>Total versions</span>

            <strong>{versions.length}</strong>

          </article>

          <article>

            <span>Historical storage</span>

            <strong>{formatSize(totalSize)}</strong>

          </article>

        </div>

        {error && (

          <div className="version-error" role="alert">
            {error}
          </div>
        )}

        {notice && (

          <div className="version-notice" role="status">
            {notice}
          </div>
        )}

        {loading ? (

          <div className="version-loading">

            <LoaderCircle
              className="spinner"
              size={30}
            />

            <p>Loading version history...</p>

          </div>

        ) : versions.length === 0 ? (

          <p className="version-loading">
            No version history available.
          </p>

        ) : (

          <div className="version-list">

            {versions.map((version) => (

              <article
                key={version.version}
                className="version-item"
              >

                <div className="version-item-icon">
                  <FileText size={22} />
                </div>

                <div className="version-item-info">

                  <div className="version-item-title">

                    <strong>
                      Version {version.version}
                    </strong>

                    {version.version === latestVersion && (

                      <span className="version-current">
                        Current
                      </span>
                    )}

                  </div>

                  <p>
                    {formatSize(version.size_bytes)}
                  </p>

                  <span>

                    {version.created_at === 0

                      ? "Original date unavailable"

                      : new Date(
                          version.created_at * 1000
                        ).toLocaleString()}

                  </span>

                </div>

                <div className="version-item-actions">

                  <button
                    title="Download version"
                    aria-label={
                      `Download version ${version.version}`
                    }
                    disabled={busy}
                    onClick={() =>
                      void downloadVersion(version.version)
                    }
                  >

                    <Download size={17} />

                  </button>

                  {version.version !== latestVersion && (

                    <button
                      title="Restore version"
                      aria-label={
                        `Restore version ${version.version}`
                      }
                      disabled={busy}
                      onClick={() =>
                        void restoreVersion(version.version)
                      }
                    >

                      <RotateCcw size={17} />

                    </button>

                  )}

                </div>

              </article>

            ))}

          </div>

        )}

      </div>

      <footer className="version-footer">
        Restoring a version creates a new copy
        without overwriting earlier versions.
      </footer>

    </dialog>
  );
}