export type Membership = {
  org_id: string;
  org_name: string;
  org_slug: string;
  role: "owner" | "admin" | "member";
};

export type AuthUser = {
  id: string;
  email: string;
  name: string;
  status: string;
  email_verified: boolean;
};

export type AuthOrganization = {
  id: string;
  name: string;
  slug: string;
  plan: string;
};

export type AuthSession = {
  user: AuthUser;
  organization: AuthOrganization;
  memberships: Membership[];
  access_token: string;
  expires_in: number;
  csrf_token: string;
};

export type MeResponse = {
  user: AuthUser;
  memberships: Membership[];
  active_org_id: string;
};

export type ProblemDetail = {
  title?: string;
  status?: number;
  detail?: string;
  code?: string;
  errors?: Array<{ loc: (string | number)[]; msg: string; type: string }>;
};
