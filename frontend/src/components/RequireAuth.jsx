import { Navigate, useLocation } from "react-router-dom";
import { isSignedIn } from "../lib/auth";

// Shows the page only to signed-in users. Others are sent to sign-in and brought back afterwards.
export default function RequireAuth({ children }) {
  const location = useLocation();
  if (!isSignedIn()) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return children;
}
