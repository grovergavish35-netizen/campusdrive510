import { useState } from "react";
import type { FormEvent } from "react";

import {
  Cloud,
  ShieldCheck,
  ArrowRight,
  Eye,
  EyeOff,
  LogOut,
  HardDrive,
  FolderLock,
  FileClock,
  Link2,
  LoaderCircle
} from "lucide-react";

import { api } from "./api";
import type { Plan, Tenant } from "./types";

import "./App.css";


function App() {

  const [mode, setMode] = useState<
    "login" | "register"
  >("login");

  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [plan, setPlan] = useState<Plan>("free");

  const [showPassword, setShowPassword] =
    useState(false);

  const [loading, setLoading] = useState(false);

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [token, setToken] = useState<string | null>(
    null
  );

  const [tenant, setTenant] = useState<Tenant | null>(
    null
  );

  const registerMode = mode === "register";

  function switchMode() {

    setMode(
      registerMode ? "login" : "register"
    );

    setError("");
    setNotice("");
  }

  async function handleSubmit(
    event: FormEvent<HTMLFormElement>
  ) {

    event.preventDefault();

    setLoading(true);
    setError("");
    setNotice("");

    try {

      if (registerMode) {

        await api.register({
          name: name.trim(),
          slug: slug.trim().toLowerCase(),
          plan,
          admin: {
            email,
            password
          }
        });

        setMode("login");

        setNotice(
          "Workspace created successfully. Sign in to continue."
        );

        return;
      }

      const auth = await api.login({
        tenant_slug: slug.trim().toLowerCase(),
        email,
        password
      });

      const workspace = await api.getTenant(
        auth.access_token
      );

      setTenant(workspace);
      setToken(auth.access_token);
      setPassword("");

    } catch (err) {

      setError(
        err instanceof Error
          ? err.message
          : "Something went wrong"
      );

    } finally {

      setLoading(false);
    }
  }

  function logout() {

    setToken(null);
    setTenant(null);
    setPassword("");
    setError("");
    setNotice("");
  }

  if (token && tenant) {

    const percentage = Math.min(
      100,
      (tenant.used_bytes / tenant.quota_bytes) * 100
    );

    return (

      <main className="workspace-preview">

        <header className="workspace-header">

          <div className="brand">
            <div className="brand-icon">
              <Cloud size={24} />
            </div>

            <span>CampusDrive</span>
          </div>

          <button
            className="logout-button"
            onClick={logout}
          >
            <LogOut size={17} />
            Sign out
          </button>

        </header>

        <section className="workspace-content">

          <span className="success-pill">
            <ShieldCheck size={16} />
            Authenticated
          </span>

          <h1>Welcome to {tenant.name}</h1>

          <p className="muted">
            Your workspace is securely connected.
          </p>

          <div className="storage-card">

            <HardDrive size={26} />

            <h2>Storage usage</h2>

            <strong>
              {(tenant.used_bytes / 1_000_000)
                .toFixed(2)} MB
            </strong>

            <p className="muted">
              of {tenant.quota_bytes / 1_000_000} MB
            </p>

            <div className="progress-track">

              <div
                className="progress-fill"
                style={{
                  width: `${percentage}%`
                }}
              />

            </div>

            <div className="plan-label">
              {tenant.plan.toUpperCase()} PLAN
            </div>

          </div>

        </section>

      </main>
    );
  }

  return (

    <main className="auth-shell">

      <section className="auth-showcase">

        <div className="brand">

          <div className="brand-icon">
            <Cloud size={25} />
          </div>

          <span>CampusDrive</span>

        </div>

        <div className="showcase-content">

          <div className="showcase-icon">
            <Cloud size={72} strokeWidth={1.4} />
          </div>

          <h1>
            One workspace.
            <br />
            <span>Every version.</span>
          </h1>

          <p>
            Secure document management for college
            clubs, teams and departments.
          </p>

          <div className="feature-list">

            <div className="feature-item">

              <span className="feature-icon">
                <FolderLock size={21} />
              </span>

              <div>
                <strong>Private workspaces</strong>
                <p>Tenant-isolated file access</p>
              </div>

            </div>

            <div className="feature-item">

              <span className="feature-icon">
                <FileClock size={21} />
              </span>

              <div>
                <strong>Version history</strong>
                <p>Restore previous document versions</p>
              </div>

            </div>

            <div className="feature-item">

              <span className="feature-icon">
                <Link2 size={21} />
              </span>

              <div>
                <strong>Secure sharing</strong>
                <p>Expiring and revocable links</p>
              </div>

            </div>

          </div>

        </div>

      </section>

      <section className="auth-panel">

        <div className="auth-form-container">

          <div className="auth-heading">

            <h2>
              {registerMode
                ? "Create your workspace"
                : "Welcome back"}
            </h2>

            <p>
              {registerMode
                ? "Register your club or department."
                : "Sign in to access your workspace."}
            </p>

          </div>

          <form onSubmit={handleSubmit}>

            {registerMode && (

              <label>
                Workspace name

                <input
                  value={name}
                  onChange={(e) =>
                    setName(e.target.value)
                  }
                  placeholder="Hacknova Coding Club"
                  maxLength={120}
                  required
                />

              </label>
            )}

            <label>
              Workspace slug

              <input
                value={slug}
                onChange={(e) =>
                  setSlug(e.target.value)
                }
                placeholder="hacknova"
                minLength={3}
                maxLength={64}
                pattern="[a-z0-9]+(-[a-z0-9]+)*"
                autoCapitalize="none"
                required
              />

            </label>

            <label>
              Email address

              <input
                type="email"
                value={email}
                onChange={(e) =>
                  setEmail(e.target.value)
                }
                placeholder="admin@example.com"
                autoComplete="email"
                required
              />

            </label>

            <label>
              Password

              <div className="password-input">

                <input
                  type={
                    showPassword
                      ? "text"
                      : "password"
                  }
                  value={password}
                  onChange={(e) =>
                    setPassword(e.target.value)
                  }
                  placeholder="Enter your password"
                  minLength={12}
                  maxLength={128}
                  autoComplete={
                    registerMode
                      ? "new-password"
                      : "current-password"
                  }
                  required
                />

                <button
                  type="button"
                  className="password-toggle"
                  aria-label={
                    showPassword
                      ? "Hide password"
                      : "Show password"
                  }
                  onClick={() =>
                    setShowPassword(!showPassword)
                  }
                >
                  {showPassword
                    ? <EyeOff size={18} />
                    : <Eye size={18} />}
                </button>

              </div>

            </label>

            {registerMode && (

              <label>

                Storage plan

                <select
                  value={plan}
                  onChange={(e) =>
                    setPlan(e.target.value as Plan)
                  }
                >
                  <option value="free">
                    Free — 100 MB
                  </option>

                  <option value="pro">
                    Pro — 1 GB (Demo)
                  </option>

                </select>

              </label>
            )}

            {error && (

              <div className="error-message" role="alert">
                {error}
              </div>
            )}

            {notice && (

              <div className="notice-message" role="status">
                {notice}
              </div>
            )}

            <button
              className="primary-button"
              type="submit"
              disabled={loading}
            >

              {loading ? (

                <>
                  <LoaderCircle
                    className="spinner"
                    size={19}
                  />
                  Please wait...
                </>

              ) : (

                <>
                  {registerMode
                    ? "Create workspace"
                    : "Sign in"}

                  <ArrowRight size={18} />
                </>
              )}

            </button>

          </form>

          <div className="auth-switch">

            {registerMode
              ? "Already have a workspace?"
              : "New to CampusDrive?"}

            <button
              onClick={switchMode}
              disabled={loading}
            >
              {registerMode
                ? "Sign in"
                : "Create workspace"}
            </button>

          </div>

          <div className="security-label">

            <ShieldCheck size={16} />

            Secure authentication · Private workspace

          </div>

        </div>

      </section>

    </main>
  );
}

export default App;
