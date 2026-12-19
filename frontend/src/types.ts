export type Plan = "free" | "pro";

export type Role = "admin" | "member";

export interface Tenant {
  id: string;
  slug: string;
  name: string;
  plan: Plan;
  used_bytes: number;
  quota_bytes: number;
}

export interface User {
  id: string;
  tenant_id: string;
  email: string;
  role: Role;
}

export interface FileRecord {
  id: string;
  tenant_id: string;
  filename: string;
  version: number;
  size_bytes: number;
}

export interface FileVersion {
  tenant_id: string;
  file_id: string;
  version: number;
  size_bytes: number;
  created_at: number;
}

export interface LoginRequest {
  tenant_slug: string;
  email: string;
  password: string;
}

export interface RegisterRequest {
  slug: string;
  name: string;
  plan: Plan;

  admin: {
    email: string;
    password: string;
  };
}

export interface RegisterResponse {
  tenant: Tenant;
  admin: User;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface ShareLink {
  link_id: string;
  file_id: string;
  version: number;
  token: string;
  expires_at: number;
  download_url: string;
}

export interface ErrorResponse {
  error: {
    code: string;
    message: string;

    fields?: {
      field: string;
      message: string;
    }[];
  };
}