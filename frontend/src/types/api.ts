export type HealthResponse = {
  status: string;
  service: string;
  environment?: string;
  version?: string;
};

export type ApiEnvelope<T> = {
  data: T;
  meta: {
    request_id: string;
  };
};

export type ApiErrorEnvelope = {
  error: {
    code: string;
    message: string;
    details: Record<string, unknown>;
    request_id: string;
  };
};
