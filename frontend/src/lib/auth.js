// The sign-in token is kept in this browser only. It is sent with each request and expires on the server.
const KEY = "wayfinder.token";

export const getToken = () => {
  try {
    return window.localStorage.getItem(KEY);
  } catch {
    return null;
  }
};
export const setToken = (token) => window.localStorage.setItem(KEY, token);
export const clearToken = () => window.localStorage.removeItem(KEY);
export const isSignedIn = () => !!getToken();

// Returns a message for the first problem, or null when the details look usable.
export function validateCredentials(email, password, mode) {
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test((email || "").trim())) return "Enter a valid email address.";
  if (mode === "register" && (password || "").length < 8) return "Use at least 8 characters for your password.";
  if (!password) return "Enter your password.";
  return null;
}
