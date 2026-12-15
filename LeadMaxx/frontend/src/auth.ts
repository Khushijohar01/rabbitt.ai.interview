import { InMemoryWebStorage, UserManager, WebStorageStateStore } from "oidc-client-ts";

const origin = window.location.origin;

export const identity = new UserManager({
  authority: `${origin}/identity/realms/leadmaxx`,
  client_id: "leadmaxx-web",
  redirect_uri: `${origin}/`,
  post_logout_redirect_uri: `${origin}/`,
  response_type: "code",
  scope: "openid profile leadmaxx",
  userStore: new WebStorageStateStore({ store: new InMemoryWebStorage() }),
  stateStore: new WebStorageStateStore({ store: window.sessionStorage }),
  automaticSilentRenew: false,
  monitorSession: false,
  loadUserInfo: false,
});

let initialLogin: ReturnType<typeof identity.getUser> | undefined;

export function currentLogin() {
  if (!initialLogin) {
    const query = new URLSearchParams(window.location.search);
    initialLogin = query.has("state") && (query.has("code") || query.has("error"))
      ? identity.signinRedirectCallback().finally(() => window.history.replaceState(null, "", "/"))
      : identity.getUser();
  }
  return initialLogin;
}

/** Check the advertised endpoint before handing the browser to the identity provider. */
export async function startSignIn() {
  const authorizationEndpoint = await identity.metadataService.getAuthorizationEndpoint();
  if (!authorizationEndpoint || new URL(authorizationEndpoint).origin !== origin) {
    throw new Error("This URL is not configured for workspace sign-in. Open LeadMaxx at its configured address, or choose Explore demo.");
  }
  await identity.signinRedirect();
}
