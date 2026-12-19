import type {
  Tenant,
  User,
  Role,
  FileRecord,
  FileVersion,
  LoginRequest,
  RegisterRequest,
  RegisterResponse,
  AuthResponse,
  ShareLink,
  ErrorResponse
} from "./types";

const BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "/api/v1"
).replace(/\/+$/, "");


export class APIError extends Error {
  status: number;
  code: string;

  constructor(
    status: number,
    code: string,
    message: string
  ) {
    super(message);

    this.name = "APIError";
    this.status = status;
    this.code = code;
  }
}


async function handleError(
  response: Response
): Promise<never> {
  let errorData: ErrorResponse | undefined;

  try {
    errorData = await response.json();
  } catch {
    // Infrastructure errors may not contain JSON.
  }

  throw new APIError(
    response.status,
    errorData?.error?.code ?? "request_failed",
    errorData?.error?.message ??
      `Request failed: ${response.status}`
  );
}


async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string
): Promise<T> {
  const headers = new Headers(options.headers);

  if (
    options.body &&
    !(options.body instanceof FormData)
  ) {
    headers.set(
      "Content-Type",
      "application/json"
    );
  }

  if (token) {
    headers.set(
      "Authorization",
      `Bearer ${token}`
    );
  }

  const response = await fetch(
    `${BASE_URL}${path}`,
    {
      ...options,
      headers
    }
  );

  if (!response.ok) {
    await handleError(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}


async function download(
  path: string,
  filename: string,
  token: string
): Promise<void> {
  const response = await fetch(
    `${BASE_URL}${path}`,
    {
      headers: {
        Authorization: `Bearer ${token}`
      }
    }
  );

  if (!response.ok) {
    await handleError(response);
  }

  const blob = await response.blob();

  const url = URL.createObjectURL(blob);

  const anchor = document.createElement("a");

  anchor.href = url;
  anchor.download = filename;

  document.body.appendChild(anchor);

  anchor.click();
  anchor.remove();

  window.setTimeout(() => {
    URL.revokeObjectURL(url);
  }, 1000);
}


export const api = {

  register(
    data: RegisterRequest
  ): Promise<RegisterResponse> {

    return request<RegisterResponse>(
      "/tenants",
      {
        method: "POST",
        body: JSON.stringify(data)
      }
    );
  },


  login(
    data: LoginRequest
  ): Promise<AuthResponse> {

    return request<AuthResponse>(
      "/auth/token",
      {
        method: "POST",
        body: JSON.stringify(data)
      }
    );
  },


  getTenant(
    token: string
  ): Promise<Tenant> {

    return request<Tenant>(
      "/tenants/me",
      {},
      token
    );
  },


  createUser(
    token: string,
    email: string,
    password: string,
    role: Role
  ): Promise<User> {

    return request<User>(
      "/users",
      {
        method: "POST",
        body: JSON.stringify({
          email,
          password,
          role
        })
      },
      token
    );
  },


  getFiles(
    token: string
  ): Promise<FileRecord[]> {

    return request<FileRecord[]>(
      "/files",
      {},
      token
    );
  },


  getFile(
    token: string,
    fileId: string
  ): Promise<FileRecord> {

    return request<FileRecord>(
      `/files/${encodeURIComponent(fileId)}`,
      {},
      token
    );
  },


  uploadFile(
    token: string,
    file: File
  ): Promise<FileRecord> {

    const formData = new FormData();

    formData.append("file", file);

    return request<FileRecord>(
      "/files",
      {
        method: "POST",
        body: formData
      },
      token
    );
  },


  downloadFile(
    token: string,
    fileId: string,
    filename: string
  ): Promise<void> {

    return download(
      `/files/${encodeURIComponent(fileId)}/content`,
      filename,
      token
    );
  },


  deleteFile(
    token: string,
    fileId: string
  ): Promise<void> {

    return request<void>(
      `/files/${encodeURIComponent(fileId)}`,
      {
        method: "DELETE"
      },
      token
    );
  },


  getVersions(
    token: string,
    fileId: string
  ): Promise<FileVersion[]> {

    return request<FileVersion[]>(
      `/files/${encodeURIComponent(fileId)}/versions`,
      {},
      token
    );
  },


  downloadVersion(
    token: string,
    fileId: string,
    version: number,
    filename: string
  ): Promise<void> {

    return download(
      `/files/${encodeURIComponent(fileId)}/versions/${version}/content`,
      `v${version}-${filename}`,
      token
    );
  },


  restoreVersion(
    token: string,
    fileId: string,
    version: number
  ): Promise<FileRecord> {

    return request<FileRecord>(
      `/files/${encodeURIComponent(fileId)}/versions/${version}/restore`,
      {
        method: "POST"
      },
      token
    );
  },


  createShareLink(
    token: string,
    fileId: string,
    version: number,
    expiresIn: number
  ): Promise<ShareLink> {

    return request<ShareLink>(
      `/files/${encodeURIComponent(fileId)}/versions/${version}/share-links`,
      {
        method: "POST",
        body: JSON.stringify({
          expires_in: expiresIn
        })
      },
      token
    );
  },


  downloadShare(
    token: string,
    shareToken: string,
    filename: string
  ): Promise<void> {

    return download(
      `/share-links/${encodeURIComponent(shareToken)}/content`,
      filename,
      token
    );
  },


  revokeShareLink(
    token: string,
    shareToken: string
  ): Promise<void> {

    return request<void>(
      `/share-links/${encodeURIComponent(shareToken)}`,
      {
        method: "DELETE"
      },
      token
    );
  }
};
export const {
  getTenant,
  getFiles,
  uploadFile,
  downloadFile,
  deleteFile,
  getVersions,
  downloadVersion,
  restoreVersion
} = api;

