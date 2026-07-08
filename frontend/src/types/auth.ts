export type SessionUser = {
  id: string;
  organization_id: string;
  email: string;
  first_name: string;
  last_name: string;
  role: "owner" | "admin" | "operator" | "viewer";
  status: string;
  organization: {
    id: string;
    name: string;
    slug: string;
  };
};

export type SessionResponse = {
  user: SessionUser;
  csrf_token?: string;
};
