let accessToken = null;
let csrfToken = null;

export function getAccessToken() {
  return accessToken;
}

export function getCsrfToken() {
  return csrfToken;
}

export function setSessionTokens(tokens = {}) {
  accessToken = tokens.access_token || accessToken;
  csrfToken = tokens.csrf_token || csrfToken;
}

export function clearSessionTokens() {
  accessToken = null;
  csrfToken = null;
}
