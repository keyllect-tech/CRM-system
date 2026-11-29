import { Navigate, Outlet, useLocation } from "react-router-dom";

export function ProtectedRoute() {
  const location = useLocation();
  return sessionStorage.getItem("access_token")
    ? <Outlet />
    : <Navigate to="/login" replace state={{ from: location }} />;
}
