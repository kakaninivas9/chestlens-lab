export type UserRole = "user" | "admin";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export type SubmissionStatus = "ready" | "done" | "error";

export interface Submission {
  id: string;
  user_id: string;
  owner_email?: string | null;
  filename: string;
  content_type: string;
  size_bytes: number;
  width: number;
  height: number;
  consent_given: boolean;
  consent_timestamp: string | null;
  submitter_note: string;
  status: SubmissionStatus;
  pneumonia_probability: number | null;
  threshold_used: number;
  predicted_class: string | null;
  model_version: string | null;
  duration_ms: number | null;
  error_message: string | null;
  created_at: string;
  analyzed_at: string | null;
}

export interface ModelStatus {
  configured: boolean;
  model_version: string;
  architecture: string | null;
  message: string;
  disclaimer: string;
}
