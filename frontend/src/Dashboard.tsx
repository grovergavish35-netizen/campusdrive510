import {
  useCallback,
  useEffect,
  useRef,
  useState
} from "react";

import {
  Cloud,
  FolderOpen,
  HardDrive,
  Search,
  UploadCloud,
  Download,
  Trash2,
  LogOut,
  FileText,
  FileImage,
  FileArchive,
  RefreshCw,
  ShieldCheck,
  LoaderCircle,
  LayoutGrid,
  History
} from "lucide-react";

import { api, APIError } from "./api";

import type { Tenant, FileRecord } from "./types";

import VersionHistory from "./VersionHistory";

import "./Dashboard.css";


interface DashboardProps {
  token: string;
  initialTenant: Tenant;
  onLogout: () => void;
}


function formatBytes(bytes: number): string {

  if (bytes < 1000) return `${bytes} B`;

  if (bytes < 1_000_000) {
    return `${(bytes / 1000).toFixed(1)} KB`;
  }

  if (bytes < 1_000_000_000) {
    return `${(bytes / 1_000_000).toFixed(2)} MB`;
  }

  return `${(bytes / 1_000_000_000).toFixed(2)} GB`;
}


function FileIcon({
  filename
}: {
  filename: string
}) {

  const extension = filename
    .split(".")
    .pop()
    ?.toLowerCase();

  if (
    extension &&
    ["jpg", "jpeg", "png", "webp", "gif"]
      .includes(extension)
  ) {
    return <FileImage size={21} />;
  }

  if (
    extension &&
    ["zip", "rar", "7z"].includes(extension)
  ) {
    return <FileArchive size={21} />;
  }

  return <FileText size={21} />;
}


export default function Dashboard({
  token,
  initialTenant,
  onLogout
}: DashboardProps) {

  const [tenant, setTenant] = useState(initialTenant);

  const [files, setFiles] =
    useState<FileRecord[]>([]);

  const [selectedFileId, setSelectedFileId] =
    useState<string | null>(null);

  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState("name");

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const fileInput = useRef<HTMLInputElement>(null);


  const handleError = useCallback((err: unknown) => {

    if (
      err instanceof APIError &&
      err.status === 401
    ) {

      onLogout();

      return;
    }

    setError(
      err instanceof Error
        ? err.message
        : "Something went wrong"
    );

  }, [onLogout]);


  const refresh = useCallback(async () => {

    try {

      const [tenantData, fileData] =
        await Promise.all([
          api.getTenant(token),
          api.getFiles(token)
        ]);

      setTenant(tenantData);
      setFiles(fileData);

    } catch (err) {

      handleError(err);

    } finally {

      setLoading(false);
    }

  }, [token, handleError]);


  useEffect(() => {

    void refresh();

  }, [refresh]);


  async function handleUpload(file: File) {

    setBusy(true);
    setError("");
    setNotice("");

    try {

      const record = await api.uploadFile(
        token,
        file
      );

      setNotice(
        `${record.filename} — version ${record.version} uploaded.`
      );

      await refresh();

    } catch (err) {

      handleError(err);

    } finally {

      setBusy(false);
    }
  }


  async function handleDownload(file: FileRecord) {

    setBusy(true);
    setError("");
    setNotice("");

    try {

      await api.downloadFile(
        token,
        file.id,
        file.filename
      );

      setNotice("Download started.");

    } catch (err) {

      handleError(err);

    } finally {

      setBusy(false);
    }
  }


  async function handleDelete(file: FileRecord) {

    if (!window.confirm(
      `Delete "${file.filename}" and all its versions?`
    )) return;

    setBusy(true);
    setError("");
    setNotice("");

    try {

      await api.deleteFile(
        token,
        file.id
      );

      setNotice(`${file.filename} deleted.`);

      await refresh();

    } catch (err) {

      handleError(err);

    } finally {

      setBusy(false);
    }
  }


  const usedPercentage = Math.min(
    100,
    (tenant.used_bytes / tenant.quota_bytes) * 100
  );

  const availableBytes = Math.max(
    0,
    tenant.quota_bytes - tenant.used_bytes
  );

  const totalVersions = files.reduce(
    (total, file) => total + file.version,
    0
  );

  const selectedFile = files.find(
    (file) => file.id === selectedFileId
  );

  const visibleFiles = files
    .filter((file) =>
      file.filename
        .toLowerCase()
        .includes(search.toLowerCase())
    )
    .sort((a, b) => {

      if (sortBy === "size") {
        return b.size_bytes - a.size_bytes;
      }

      if (sortBy === "versions") {
        return b.version - a.version;
      }

      return a.filename.localeCompare(b.filename);
    });


  return (

    <div className="dashboard-shell">

      <aside className="dashboard-sidebar">

        <div className="dashboard-brand">

          <div className="dashboard-logo">
            <Cloud size={24} />
          </div>

          <strong>CampusDrive</strong>

        </div>

        <div className="workspace-selector">

          <div className="workspace-avatar">
            {tenant.name.charAt(0).toUpperCase()}
          </div>

          <div className="workspace-info">
            <strong>{tenant.name}</strong>
            <span>{tenant.slug}</span>
          </div>

        </div>

        <nav className="sidebar-nav">

          <a href="#overview">
            <LayoutGrid size={19} />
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

        </nav>

        <div className="sidebar-storage" id="storage">

          <div className="sidebar-storage-heading">
            <HardDrive size={17} />
            <span>Storage</span>
          </div>

          <div className="dashboard-progress-track">

            <div
              className="dashboard-progress-fill"
              style={{
                width: `${usedPercentage}%`
              }}
            />

          </div>

          <p>
            {formatBytes(tenant.used_bytes)}
            {" / "}
            {formatBytes(tenant.quota_bytes)}
          </p>

          <span className="dashboard-plan">
            {tenant.plan.toUpperCase()} PLAN
          </span>

        </div>

        <button
          className="sidebar-logout"
          onClick={onLogout}
        >

          <LogOut size={18} />
          Sign out

        </button>

      </aside>

      <main className="dashboard-main">

        <header className="dashboard-topbar">

          <div>

            <div className="dashboard-breadcrumb">
              Workspace / {tenant.name}
            </div>

            <h1>File vault</h1>

          </div>

          <div className="dashboard-top-actions">

            <button
              className="dashboard-refresh"
              aria-label="Refresh workspace"
              disabled={busy || loading}
              onClick={() => void refresh()}
            >
              <RefreshCw size={18} />
            </button>

            <button
              className="dashboard-upload"
              disabled={busy}
              onClick={() => fileInput.current?.click()}
            >

              {busy
                ? <LoaderCircle className="spinner" size={19} />
                : <UploadCloud size={19} />}

              Upload file

            </button>

            <input
              type="file"
              ref={fileInput}
              hidden
              onChange={(event) => {

                const file = event.target.files?.[0];

                event.target.value = "";

                if (file && !busy) {
                  void handleUpload(file);
                }
              }}
            />

          </div>

        </header>

        <section
          id="overview"
          className="dashboard-stats"
        >

          <article className="dashboard-stat">

            <div className="stat-icon purple">
              <FolderOpen size={22} />
            </div>

            <span>Total files</span>

            <strong>{files.length}</strong>

          </article>

          <article className="dashboard-stat">

            <div className="stat-icon blue">
              <HardDrive size={22} />
            </div>

            <span>Storage used</span>

            <strong>
              {formatBytes(tenant.used_bytes)}
            </strong>

          </article>

          <article className="dashboard-stat">

            <div className="stat-icon green">
              <ShieldCheck size={22} />
            </div>

            <span>Available storage</span>

            <strong>
              {formatBytes(availableBytes)}
            </strong>

          </article>

          <article className="dashboard-stat">

            <div className="stat-icon orange">
              <FileText size={22} />
            </div>

            <span>Total versions</span>

            <strong>{totalVersions}</strong>

          </article>

        </section>

        {error && (

          <div
            className="dashboard-alert error"
            role="alert"
          >
            {error}
          </div>

        )}

        {notice && (

          <div
            className="dashboard-alert success"
            role="status"
          >
            <ShieldCheck size={18} />
            {notice}
          </div>

        )}

        <section
          className="dashboard-file-panel"
          id="files"
        >

          <div className="file-panel-header">

            <div>

              <h2>My files</h2>

              <p>{visibleFiles.length} files</p>

            </div>

            <div className="file-controls">

              <div className="dashboard-search">

                <Search size={18} />

                <input
                  aria-label="Search files"
                  placeholder="Search files..."
                  value={search}
                  onChange={(e) =>
                    setSearch(e.target.value)
                  }
                />

              </div>

              <select
                aria-label="Sort files"
                value={sortBy}
                onChange={(e) =>
                  setSortBy(e.target.value)
                }
              >

                <option value="name">Name</option>

                <option value="size">
                  Largest first
                </option>

                <option value="versions">
                  Most versions
                </option>

              </select>

            </div>

          </div>

          {loading ? (

            <div className="dashboard-empty">

              <LoaderCircle
                className="spinner"
                size={34}
              />

              <p>Loading files...</p>

            </div>

          ) : visibleFiles.length === 0 ? (

            <div className="dashboard-empty">

              <div className="empty-folder-icon">
                <FolderOpen size={43} />
              </div>

              <h3>
                {search
                  ? "No matching files"
                  : "Your vault is empty"}
              </h3>

              <p>
                {search
                  ? "Try a different filename."
                  : "Upload your first file to get started."}
              </p>

              {!search && (

                <button
                  className="dashboard-upload"
                  disabled={busy}
                  onClick={() =>
                    fileInput.current?.click()
                  }
                >
                  <UploadCloud size={18} />
                  Upload file
                </button>

              )}

            </div>

          ) : (

            <div className="file-table-scroll">

              <table className="dashboard-file-table">

                <thead>

                  <tr>
                    <th>File name</th>
                    <th>Current size</th>
                    <th>Version</th>
                    <th>Actions</th>
                  </tr>

                </thead>

                <tbody>

                  {visibleFiles.map((file) => (

                    <tr key={file.id}>

                      <td>

                        <div className="filename-cell">

                          <div className="file-type-icon">

                            <FileIcon
                              filename={file.filename}
                            />

                          </div>

                          <span>{file.filename}</span>

                        </div>

                      </td>

                      <td>
                        {formatBytes(file.size_bytes)}
                      </td>

                      <td>

                        <span className="version-tag">
                          v{file.version}
                        </span>

                      </td>

                      <td>

                        <div className="file-actions">

                          <button
                            title="Version history"
                            aria-label={
                              `View versions of ${file.filename}`
                            }
                            disabled={busy}
                            onClick={() =>
                              setSelectedFileId(file.id)
                            }
                          >
                            <History size={18} />
                          </button>

                          <button
                            title="Download file"
                            aria-label={
                              `Download ${file.filename}`
                            }
                            disabled={busy}
                            onClick={() =>
                              void handleDownload(file)
                            }
                          >
                            <Download size={18} />
                          </button>

                          <button
                            className="delete-action"
                            title="Delete file"
                            aria-label={
                              `Delete ${file.filename}`
                            }
                            disabled={busy}
                            onClick={() =>
                              void handleDelete(file)
                            }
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

      </main>

      {selectedFile && (

        <VersionHistory
          key={selectedFile.id}
          token={token}
          file={selectedFile}
          onClose={() =>
            setSelectedFileId(null)
          }
          onChanged={refresh}
          onUnauthorized={onLogout}
        />

      )}

    </div>
  );
}