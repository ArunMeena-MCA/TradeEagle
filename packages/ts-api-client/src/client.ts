import type {
  AiUsageSummary,
  ApiErrorBody,
  DevTokenRequest,
  DevTokenResponse,
  HealthResponse,
  LlmCallDetail,
  LlmCallListParams,
  LlmCallSummary,
  Me,
  Page,
  RulebookEntry,
  VerificationDocDetail,
  VerificationCountsParams,
  VerificationDocListParams,
  VerificationDocSummary,
  VerificationPack,
  VerificationPackCounts,
  VerificationReviewRequest,
  VerificationUploadParams,
  VerificationUploadResponse,
} from "./types";

/** Error thrown for any non-2xx response. Parses `{ error: { code, message, details } }`. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }

  get isUnauthorized(): boolean {
    return this.status === 401;
  }

  get isForbidden(): boolean {
    return this.status === 403;
  }

  static async fromResponse(res: Response): Promise<ApiError> {
    let code = `http_${res.status}`;
    let message = res.statusText || `Request failed with status ${res.status}`;
    let details: unknown;
    const text = await res.text().catch(() => "");
    if (text) {
      try {
        const body = JSON.parse(text) as Partial<ApiErrorBody> & { detail?: unknown };
        if (body && typeof body === "object" && body.error && typeof body.error === "object") {
          code = body.error.code ?? code;
          message = body.error.message ?? message;
          details = body.error.details;
        } else if (body && "detail" in body) {
          // Defensive fallback for un-wrapped framework errors (e.g. FastAPI validation errors).
          details = body.detail;
          message = typeof body.detail === "string" ? body.detail : message;
        }
      } catch {
        message = text.slice(0, 500);
      }
    }
    return new ApiError(res.status, code, message, details);
  }
}

export type TokenGetter = () => string | null | undefined | Promise<string | null | undefined>;

export interface ClientOptions {
  /** API origin, e.g. "http://localhost:8000" (trailing slash tolerated). */
  baseUrl: string;
  /** Path prefix for the versioned API. Default "/api/v1". */
  apiPrefix?: string;
  /** Returns the bearer token (or null when anonymous). */
  getToken?: TokenGetter;
  /** Called on every 401 before the error is thrown (e.g. to redirect to login). */
  onUnauthorized?: (err: ApiError) => void;
  /** Custom fetch implementation (tests / SSR). */
  fetch?: typeof fetch;
}

type QueryValue = string | number | boolean | null | undefined;

export interface RequestOptions {
  query?: Record<string, QueryValue>;
  body?: unknown;
  form?: FormData;
  signal?: AbortSignal;
  /** Skip the Authorization header. */
  anonymous?: boolean;
}

export interface UploadOptions {
  signal?: AbortSignal;
  /** Upload progress 0..1 (uses XMLHttpRequest when provided and available). */
  onProgress?: (fraction: number) => void;
}

export interface FileContent {
  data: ArrayBuffer;
  contentType: string;
}

export function buildQuery(query?: Record<string, QueryValue>): string {
  if (!query) return "";
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v === undefined || v === null || v === "") continue;
    params.append(k, String(v));
  }
  const s = params.toString();
  return s ? `?${s}` : "";
}

/** Builds a multipart body with the repeatable `files` field used by POST /transactions/{id}/files. */
export function buildFilesFormData(files: Iterable<File | Blob>, fieldName = "files"): FormData {
  const fd = new FormData();
  for (const f of files) {
    const name = typeof File !== "undefined" && f instanceof File ? f.name : "upload.bin";
    fd.append(fieldName, f, name);
  }
  return fd;
}

export function createClient(options: ClientOptions) {
  const origin = options.baseUrl.replace(/\/+$/, "");
  const prefix = (options.apiPrefix ?? "/api/v1").replace(/\/+$/, "");
  const root = `${origin}${prefix}`;
  const doFetch: typeof fetch = options.fetch ?? ((...args) => fetch(...args));

  const url = (path: string, query?: Record<string, QueryValue>) => `${root}${path}${buildQuery(query)}`;

  async function authHeaders(anonymous?: boolean): Promise<Record<string, string>> {
    if (anonymous || !options.getToken) return {};
    const token = await options.getToken();
    return token ? { Authorization: `Bearer ${token}` } : {};
  }

  async function fail(res: Response): Promise<never> {
    const err = await ApiError.fromResponse(res);
    if (err.status === 401) options.onUnauthorized?.(err);
    throw err;
  }

  async function raw(method: string, path: string, opts: RequestOptions = {}): Promise<Response> {
    const headers: Record<string, string> = { Accept: "application/json", ...(await authHeaders(opts.anonymous)) };
    let body: BodyInit | undefined;
    if (opts.form) {
      body = opts.form; // browser sets multipart boundary
    } else if (opts.body !== undefined) {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(opts.body);
    }
    let res: Response;
    try {
      res = await doFetch(url(path, opts.query), { method, headers, body, signal: opts.signal });
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") throw e;
      throw new ApiError(0, "network_error", `Cannot reach the API at ${origin} (${(e as Error)?.message ?? e})`);
    }
    if (!res.ok) return fail(res);
    return res;
  }

  async function request<T>(method: string, path: string, opts: RequestOptions = {}): Promise<T> {
    const res = await raw(method, path, opts);
    if (res.status === 204) return undefined as T;
    const text = await res.text();
    return (text ? JSON.parse(text) : undefined) as T;
  }

  async function uploadMultipart<T>(path: string, form: FormData, opts: UploadOptions = {}): Promise<T> {
    if (!opts.onProgress || typeof XMLHttpRequest === "undefined") {
      return request<T>("POST", path, { form, signal: opts.signal });
    }
    const headers = await authHeaders();
    return new Promise<T>((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", url(path));
      xhr.setRequestHeader("Accept", "application/json");
      for (const [k, v] of Object.entries(headers)) xhr.setRequestHeader(k, v);
      xhr.upload.onprogress = (ev) => {
        if (ev.lengthComputable) opts.onProgress?.(ev.loaded / ev.total);
      };
      xhr.onerror = () => reject(new ApiError(0, "network_error", `Upload failed: cannot reach ${origin}`));
      xhr.onabort = () => reject(new DOMException("Aborted", "AbortError"));
      xhr.onload = async () => {
        const res = new Response(xhr.responseText, { status: xhr.status, statusText: xhr.statusText });
        if (xhr.status >= 200 && xhr.status < 300) {
          opts.onProgress?.(1);
          resolve((xhr.responseText ? JSON.parse(xhr.responseText) : undefined) as T);
        } else {
          try {
            await fail(res);
          } catch (e) {
            reject(e);
          }
        }
      };
      opts.signal?.addEventListener("abort", () => xhr.abort());
      xhr.send(form);
    });
  }

  return {
    /** Fully-qualified API root, e.g. http://localhost:8000/api/v1 */
    root,
    request,
    raw,

    // ---- health & auth
    health: () => request<HealthResponse>("GET", "/health", { anonymous: true }),
    devToken: (body: DevTokenRequest) =>
      request<DevTokenResponse>("POST", "/auth/dev-token", { body, anonymous: true }),
    me: () => request<Me>("GET", "/me"),

    // ---- document verification (docs/api-contract-verification.md)
    listVerificationPacks: () => request<VerificationPack[]>("GET", "/verification/packs"),
    createVerificationPack: (name: string) =>
      request<VerificationPack>("POST", "/verification/packs", { body: { name } }),
    uploadVerificationDocuments: (
      files: Iterable<File | Blob>,
      params: VerificationUploadParams = {},
      opts?: UploadOptions,
    ) => {
      const form = buildFilesFormData(files);
      if (params.pack_id) form.append("pack_id", params.pack_id);
      else if (params.pack_name?.trim()) form.append("pack_name", params.pack_name.trim());
      const qs = buildQuery({ wait: params.wait ? "true" : undefined });
      return uploadMultipart<VerificationUploadResponse>(`/verification/documents${qs}`, form, opts);
    },
    listVerificationDocuments: (params: VerificationDocListParams = {}, signal?: AbortSignal) => {
      const { status, ...rest } = params;
      return request<Page<VerificationDocSummary>>("GET", "/verification/documents", {
        query: {
          limit: 100,
          offset: 0,
          ...rest,
          status: Array.isArray(status) ? status.join(",") : status,
        },
        signal,
      });
    },
    /** Status totals over all packs (or one), optionally limited to an upload-time window. */
    verificationDocumentCounts: (params: VerificationCountsParams = {}, signal?: AbortSignal) =>
      request<VerificationPackCounts>("GET", "/verification/documents/counts", { query: { ...params }, signal }),
    getVerificationDocument: (id: string, signal?: AbortSignal) =>
      request<VerificationDocDetail>("GET", `/verification/documents/${id}`, { signal }),
    verificationFileUrl: (id: string) => url(`/verification/documents/${id}/file`),
    getVerificationFile: async (id: string, signal?: AbortSignal): Promise<FileContent> => {
      const res = await raw("GET", `/verification/documents/${id}/file`, { signal });
      return {
        data: await res.arrayBuffer(),
        contentType: res.headers.get("content-type") ?? "application/octet-stream",
      };
    },
    reviewVerificationDocument: (id: string, body: VerificationReviewRequest) =>
      request<VerificationDocSummary>("POST", `/verification/documents/${id}/review`, { body }),
    reverifyPack: (packId: string) =>
      request<{ status: "queued" | "done" }>("POST", `/verification/packs/${packId}/reverify`),
    /** Read one document again (OCR + AI extraction) and re-check its pack. Uses AI quota. */
    retryVerificationDocument: (docId: string) =>
      request<{ status: "queued" | "done" }>("POST", `/verification/documents/${docId}/retry`),
    /** Delete one document; the rest of its pack is re-checked without it. */
    deleteVerificationDocument: (docId: string) =>
      request<{ deleted: true; pack: VerificationPack | null }>("DELETE", `/verification/documents/${docId}`),
    /** Delete a pack with all its documents and stored files. */
    deleteVerificationPack: (packId: string) =>
      request<{ deleted: true; documents: number }>("DELETE", `/verification/packs/${packId}`),
    listVerificationRules: () => request<RulebookEntry[]>("GET", "/verification/rules"),

    // ---- AI usage
    getAiUsageSummary: (days: number, signal?: AbortSignal) =>
      request<AiUsageSummary>("GET", "/ai-usage/summary", { query: { days }, signal }),
    listLlmCalls: (params: LlmCallListParams = {}, signal?: AbortSignal) =>
      request<Page<LlmCallSummary>>("GET", "/ai-usage/calls", { query: { ...params }, signal }),
    getLlmCall: (id: string, signal?: AbortSignal) => request<LlmCallDetail>("GET", `/ai-usage/calls/${id}`, { signal }),
  };
}

export type ApiClient = ReturnType<typeof createClient>;

/** Human-readable message for any thrown value (ApiError or otherwise). */
export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) return e.code && !e.code.startsWith("http_") ? `${e.message} (${e.code})` : e.message;
  if (e instanceof Error) return e.message;
  return String(e);
}
