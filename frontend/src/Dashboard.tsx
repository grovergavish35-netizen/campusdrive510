import { useEffect, useRef, useState } from "react";
import {
  Cloud,
  FolderOpen,
  LayoutDashboard,
  HardDrive,
  ShieldCheck,
  FileText,
  UploadCloud,
  Download,
  Trash2,
  History,
  Search,
  RefreshCw,
  LogOut,
} from "lucide-react";

import {
  getTenant,
  getFiles,
  uploadFile,
  downloadFile,
  deleteFile,
  getVersions,
  downloadVersion,
  restoreVersion,
  APIError,
} from "./api";

import type { Tenant, FileRecord } from "./types";

import ShareCenter from "./ShareCenter";
import "./Dashboard.css";

interface DashboardProps {
  token: string;
  initialTenant: Tenant;
  onLogout: () => void;
}

type SortOption = "name" | "size" | "version";

type VersionList = Awaited<ReturnType<typeof getVersions>>;

function formatBytes(bytes: number): string {
  if (bytes === 0) return "0 B";

  const units = ["B", "KB", "MB", "GB", "TB"];

  const index = Math.min(
    Math.floor(Math.log(bytes) / Math.log(1024)),
    units.length - 1
  );

  return `${(bytes / Math.pow(1024, index)).toFixed(2)} ${units[index]}`;
}

export default function Dashboard({
  token,
  initialTenant,
  onLogout,
}: DashboardProps) {
  const [tenant, setTenant] = useState(initialTenant);

  const [files, setFiles] = useState<FileRecord[]>([]);

  const [loading, setLoading] = useState(true);

  const [busy, setBusy] = useState(false);

  const [error, setError] = useState("");

  const [success, setSuccess] = useState("");

  const [search, setSearch] = useState("");

  const [sortBy, setSortBy] = useState<SortOption>("name");

  const [selectedFile, setSelectedFile] =
    useState<FileRecord | null>(null);

  const [versions, setVersions] = useState<VersionList>([]);

  const [versionLoading, setVersionLoading] = useState(false);

  const uploadInput = useRef<HTMLInputElement>(null);

  const versionDialog = useRef<HTMLDialogElement>(null);

  function handleError(err: unknown) {
    if (err instanceof APIError && err.status === 401) {
      onLogout();
      return;
    }

    setError(
      err instanceof Error
        ? err.message
        : "Something went wrong."
    );
  }

  async function refreshDashboard() {
    setLoading(true);
    setError("");

    try {
      const [tenantData, fileData] = await Promise.all([
        getTenant(token),
        getFiles(token),
      ]);

      setTenant(tenantData);
      setFiles(fileData);
    } catch (err) {
      handleError(err);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const [tenantData, fileData] = await Promise.all([
          getTenant(token),
          getFiles(token),
        ]);

        if (!cancelled) {
          setTenant(tenantData);
          setFiles(fileData);
        }
      } catch (err) {
        if (!cancelled) {
          if (err instanceof APIError && err.status === 401) {
            onLogout();
          } else {
            setError(
              err instanceof Error
                ? err.message
                : "Unable to load workspace."
            );
          }
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    void load();

    return () => {
      cancelled = true;
    };
  }, [token, onLogout]);

  async function handleUpload(file: File) {
    setBusy(true);
    setError("");
    setSuccess("");

    try {
      await uploadFile(token, file);

      setSuccess(`${file.name} uploaded successfully.`);

      await refreshDashboard();
    } catch (err) {
      handleError(err);
    } finally {
      setBusy(false);

      if (uploadInput.current) {
        uploadInput.current.value = "";
      }
    }
  }

  async function handleDownload(file: FileRecord) {
    setError("");

    try {
      await downloadFile(token, file.id, file.filename);
    } catch (err) {
      handleError(err);
    }
  }

  async function handleDelete(file: FileRecord) {
    const confirmed = window.confirm(
      `Delete "${file.filename}" and its version history?`
    );

    if (!confirmed) return;

    setBusy(true);
    setError("");
    setSuccess("");

    try {
      await deleteFile(token, file.id);

      setSuccess("File deleted successfully.");

      await refreshDashboard();
    } catch (err) {
      handleError(err);
    } finally {
      setBusy(false);
    }
  }

  async function openVersions(file: FileRecord) {
    setSelectedFile(file);
    setVersions([]);
    setVersionLoading(true);
    setError("");

    versionDialog.current?.showModal();

    try {
      const result = await getVersions(token, file.id);

      setVersions(result);
    } catch (err) {
      handleError(err);
      closeVersions();
    } finally {
      setVersionLoading(false);
    }
  }

  function closeVersions() {
    versionDialog.current?.close();
    setSelectedFile(null);
    setVersions([]);
  }

  async function handleVersionDownload(version: number) {
    if (!selectedFile) return;

    try {
      await downloadVersion(
        token,
        selectedFile.id,
        version,
        selectedFile.filename
      );
    } catch (err) {
      handleError(err);
    }
  }

  async function handleRestore(version: number) {
    if (!selectedFile) return;

    const confirmed = window.confirm(
      `Restore version ${version}? This will create a new version.`
    );

    if (!confirmed) return;

    setBusy(true);
    setError("");
    setSuccess("");

    try {
      await restoreVersion(
        token,
        selectedFile.id,
        version
      );

      closeVersions();

      setSuccess(`Version ${version} restored successfully.`);

      await refreshDashboard();
    } catch (err) {
      handleError(err);
      closeVersions();
    } finally {
      setBusy(false);
    }
  }

  const availableBytes = Math.max(
    0,
    tenant.quota_bytes - tenant.used_bytes
  );

  const storagePercent =
    tenant.quota_bytes > 0
      ? Math.min(
          100,
          (tenant.used_bytes / tenant.quota_bytes) * 100
        )
      : 0;

  const totalVersions = files.reduce(
    (total, file) => total + file.version,
    0
  );

  const visibleFiles = files
    .filter((file) =>
      file.filename.toLowerCase().includes(search.toLowerCase())
    )
    .sort((a, b) => {
      if (sortBy === "size") {
        return b.size_bytes - a.size_bytes;
      }

      if (sortBy === "version") {
        return b.version - a.version;
      }

      return a.filename.localeCompare(b.filename);
    });

  return (
    <div className="dashboard-layout">

      {/* Sidebar */}

      <aside className="dashboard-sidebar">

        <div className="sidebar-brand">
          <div className="brand-icon">
            <Cloud size={26} />
          </div>

          <h2>CampusDrive</h2>
        </div>

        <div className="workspace-card">
          <div className="workspace-avatar">
            {tenant.name.charAt(0).toUpperCase()}
          </div>

          <div>
            <strong>{tenant.name}</strong>
            <p>{tenant.slug}</p>
          </div>
        </div>

        <nav className="sidebar-nav">

          <a href="#overview">
            <LayoutDashboard size={19} />
            Overview
          </a>

          <a href="#files" className="active">
            <FolderOpen size={19} />
            All files
          </a>

          <a href="#storage">
            <HardDrive size={19} />
            Storage
          </a>

          <a href="#sharing">
            <ShieldCheck size={19} />
            Secure sharing
          </a>

        </nav>

        <div className="sidebar-bottom">

          <div className="storage-card" id="storage">

            <div className="storage-title">
              <HardDrive size={18} />
              Storage
            </div>

            <div
              className="storage-progress"
              role="progressbar"
              aria-label="Storage usage"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={Math.round(storagePercent)}
            >
              <div
                className="storage-progress-fill"
                style={{ width: `${storagePercent}%` }}
              />
            </div>

            <p>
              {formatBytes(tenant.used_bytes)} /{" "}
              {formatBytes(tenant.quota_bytes)}
            </p>

            <strong className="plan-label">
              {tenant.plan.toUpperCase()} PLAN
            </strong>

          </div>

          <button
            className="logout-button"
            onClick={onLogout}
          >
            <LogOut size={19} />
            Sign out
          </button>

        </div>

      </aside>

      {/* Main content */}

      <main className="dashboard-main">

        <header className="dashboard-header">

          <div>
            <p className="breadcrumb">
              Workspace / {tenant.name}
            </p>

            <h1>File vault</h1>
          </div>

          <div className="header-actions">

            <button
              className="icon-button"
              onClick={refreshDashboard}
              disabled={loading || busy}
              title="Refresh workspace"
              aria-label="Refresh workspace"
            >
              <RefreshCw size={20} />
            </button>

            <button
              className="primary-button"
              disabled={busy}
              onClick={() => uploadInput.current?.click()}
            >
              <UploadCloud size={21} />
              {busy ? "Processing..." : "Upload file"}
            </button>

          </div>

          <input
            ref={uploadInput}
            type="file"
            hidden
            onChange={(event) => {
              const file = event.target.files?.[0];

              if (file) {
                void handleUpload(file);
              }
            }}
          />

        </header>

        {/* Overview statistics */}

        <section className="stats-grid" id="overview">

          <div className="stat-card">
            <div className="stat-icon purple">
              <FolderOpen size={24} />
            </div>
            <p>Total files</p>
            <h2>{files.length}</h2>
          </div>

          <div className="stat-card">
            <div className="stat-icon blue">
              <HardDrive size={24} />
            </div>
            <p>Storage used</p>
            <h2>{formatBytes(tenant.used_bytes)}</h2>
          </div>

          <div className="stat-card">
            <div className="stat-icon green">
              <ShieldCheck size={24} />
            </div>
            <p>Available storage</p>
            <h2>{formatBytes(availableBytes)}</h2>
          </div>

          <div className="stat-card">
            <div className="stat-icon yellow">
              <FileText size={24} />
            </div>
            <p>Total versions</p>
            <h2>{totalVersions}</h2>
          </div>

        </section>

        {/* Feedback messages */}

        {error && (
          <div className="error-message" role="alert">
            {error}

            <button
              onClick={() => setError("")}
              aria-label="Dismiss error"
            >
              ×
            </button>
          </div>
        )}

        {success && (
          <div className="success-message" role="status">
            {success}

            <button
              onClick={() => setSuccess("")}
              aria-label="Dismiss notification"
            >
              ×
            </button>
          </div>
        )}

        {/* Files */}

        <section className="files-panel" id="files">

          <div className="files-toolbar">

            <div>
              <h2>My files</h2>
              <p>{files.length} files</p>
            </div>

            <div className="files-controls">

              <div className="search-box">

                <Search size={19} />

                <input
                  type="search"
                  placeholder="Search files..."
                  aria-label="Search files"
                  value={search}
                  onChange={(event) =>
                    setSearch(event.target.value)
                  }
                />

              </div>

              <select
                aria-label="Sort files"
                value={sortBy}
                onChange={(event) =>
                  setSortBy(event.target.value as SortOption)
                }
              >
                <option value="name">Name</option>
                <option value="size">Size</option>
                <option value="version">Version</option>
              </select>

            </div>

          </div>

          {loading ? (

            <div className="empty-state">
              <RefreshCw size={38} />
              <h3>Loading workspace...</h3>
            </div>

          ) : files.length === 0 ? (

            <div className="empty-state">

              <div className="empty-icon">
                <FolderOpen size={48} />
              </div>

              <h3>Your vault is empty</h3>

              <p>Upload your first file to get started.</p>

              <button
                className="primary-button"
                disabled={busy}
                onClick={() => uploadInput.current?.click()}
              >
                <UploadCloud size={20} />
                Upload file
              </button>

            </div>

          ) : visibleFiles.length === 0 ? (

            <div className="empty-state">
              <Search size={36} />
              <h3>No matching files</h3>
              <p>Try a different search.</p>
            </div>

          ) : (

            <div className="table-wrapper">

              <table className="files-table">

                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Size</th>
                    <th>Version</th>
                    <th>Actions</th>
                  </tr>
                </thead>

                <tbody>

                  {visibleFiles.map((file) => (

                    <tr key={file.id}>

                      <td>
                        <div className="file-name">
                          <FileText size={23} />
                          <span>{file.filename}</span>
                        </div>
                      </td>

                      <td>
                        {formatBytes(file.size_bytes)}
                      </td>

                      <td>
                        <span className="version-badge">
                          v{file.version}
                        </span>
                      </td>

                      <td>

                        <div className="file-actions">

                          <button
                            className="icon-button"
                            title="Download file"
                            aria-label={`Download ${file.filename}`}
                            disabled={busy}
                            onClick={() => handleDownload(file)}
                          >
                            <Download size={18} />
                          </button>

                          <button
                            className="icon-button"
                            title="Version history"
                            aria-label={`Versions of ${file.filename}`}
                            disabled={busy}
                            onClick={() => openVersions(file)}
                          >
                            <History size={18} />
                          </button>

                          <button
                            className="icon-button danger"
                            title="Delete file"
                            aria-label={`Delete ${file.filename}`}
                            disabled={busy}
                            onClick={() => handleDelete(file)}
                          >
                            <Trash2 size={18} />
                          </button>

                        </div>

                      </td>

                    </tr>

                  ))}

                </tbody>

              </table>

            </div>

          )}

        </section>

        {/* Secure Sharing */}

        <ShareCenter
          token={token}
          files={files}
          onUnauthorized={onLogout}
        />

        {/* Version History */}

        <dialog
          ref={versionDialog}
          className="version-modal"
          onCancel={closeVersions}
        >

          <div className="version-modal-header">

            <div>
              <h2>Version history</h2>
              <p>{selectedFile?.filename}</p>
            </div>

            <button
              className="icon-button"
              aria-label="Close version history"
              onClick={closeVersions}
            >
              ×
            </button>

          </div>

          {versionLoading ? (

            <p>Loading versions...</p>

          ) : (

            <div className="version-list">

              {versions.map((version) => (

                <div
                  className="version-row"
                  key={version.version}
                >

                  <div>

                    <strong>
                      Version {version.version}
                    </strong>

                    <p>{formatBytes(version.size_bytes)}</p>

                    {version.version === selectedFile?.version && (
                      <span className="version-badge">
                        Latest
                      </span>
                    )}

                  </div>

                  <div className="file-actions">

                    <button
                      className="icon-button"
                      title="Download version"
                      disabled={busy}
                      onClick={() =>
                        handleVersionDownload(version.version)
                      }
                    >
                      <Download size={18} />
                    </button>

                    <button
                      className="icon-button"
                      title="Restore version"
                      disabled={
                        busy ||
                        version.version === selectedFile?.version
                      }
                      onClick={() =>
                        handleRestore(version.version)
                      }
                    >
                      <History size={18} />
                      Restore
                    </button>

                  </div>

                </div>

              ))}

            </div>

          )}

        </dialog>

      </main>

    </div>
  );
}