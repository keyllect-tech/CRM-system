import { lazy, Suspense, useEffect, useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Toaster } from "sonner";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { AppLayout } from "./layout/AppLayout";
import type { BusinessRole, CurrentProfile } from "./lib/api";
import { ApiError, getCurrentProfile, signOut } from "./lib/api";

const DashboardPage = lazy(() => import("./pages/DashboardPage").then(({ DashboardPage }) => ({ default: DashboardPage })));
const LoginPage = lazy(() => import("./pages/LoginPage").then(({ LoginPage }) => ({ default: LoginPage })));
const EmployeesPage = lazy(() => import("./pages/EmployeesPage").then(({ EmployeesPage }) => ({ default: EmployeesPage })));
const CustomersPage = lazy(() => import("./pages/CustomersPage").then(({ CustomersPage }) => ({ default: CustomersPage })));
const ProductsPage = lazy(() => import("./pages/ProductsPage").then(({ ProductsPage }) => ({ default: ProductsPage })));
const InventoryPage = lazy(() => import("./pages/InventoryPage").then(({ InventoryPage }) => ({ default: InventoryPage })));
const SalesPage = lazy(() => import("./pages/SalesPage").then(({ SalesPage }) => ({ default: SalesPage })));
const SuppliersPage = lazy(() => import("./pages/SuppliersPage").then(({ SuppliersPage }) => ({ default: SuppliersPage })));
const OrganizationsPage = lazy(() => import("./pages/OrganizationsPage").then(({ OrganizationsPage }) => ({ default: OrganizationsPage })));
const FinancePage = lazy(() => import("./pages/FinancePage").then(({ FinancePage }) => ({ default: FinancePage })));
const ServicePage = lazy(() => import("./pages/ServicePage").then(({ ServicePage }) => ({ default: ServicePage })));
const ReportsPage = lazy(() => import("./pages/ReportsPage").then(({ ReportsPage }) => ({ default: ReportsPage })));
const SettingsPage = lazy(() => import("./pages/SettingsPage").then(({ SettingsPage }) => ({ default: SettingsPage })));

function RoleRoute({
  profile,
  roles,
  children,
}: {
  profile: CurrentProfile;
  roles: BusinessRole[];
  children: ReactNode;
}) {
  return roles.includes(profile.role) ? <>{children}</> : <Navigate to="/" replace />;
}

export default function App() {
  const [dark, setDark] = useState(() => localStorage.getItem("theme") === "dark");
  const [authEpoch, setAuthEpoch] = useState(0);
  const location = useLocation();
  const queryClient = useQueryClient();
  const token = sessionStorage.getItem("access_token");
  const profileQuery = useQuery({
    queryKey: ["profile", token, authEpoch],
    queryFn: getCurrentProfile,
    enabled: Boolean(token) && location.pathname !== "/login",
    retry: false,
    staleTime: 0,
    refetchInterval: 30_000,
    refetchOnWindowFocus: true,
  });

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("theme", dark ? "dark" : "light");
  }, [dark]);

  useEffect(() => {
    const handleUnauthorized = () => {
      queryClient.clear();
      setAuthEpoch((value) => value + 1);
    };
    window.addEventListener("storepcshop:unauthorized", handleUnauthorized);
    return () => window.removeEventListener("storepcshop:unauthorized", handleUnauthorized);
  }, [queryClient]);

  useEffect(() => {
    if (profileQuery.error instanceof ApiError && [401, 403].includes(profileQuery.error.status)) {
      signOut();
      queryClient.clear();
      setAuthEpoch((value) => value + 1);
    }
  }, [profileQuery.error, queryClient]);

  if (token && location.pathname !== "/login" && profileQuery.isPending) {
    return <div className="grid min-h-screen place-items-center text-sm text-muted-foreground">Проверка доступа...</div>;
  }
  if (token && location.pathname !== "/login" && profileQuery.isError) {
    if (profileQuery.error instanceof ApiError && [401, 403].includes(profileQuery.error.status)) {
      return <Navigate to="/login" replace />;
    }
    return (
      <div className="grid min-h-screen place-items-center p-6">
        <div className="max-w-md text-center">
          <p className="font-semibold">Не удалось загрузить профиль</p>
          <p className="mt-2 text-sm text-muted-foreground">{profileQuery.error.message}</p>
          <button className="mt-4 text-sm font-medium text-primary" onClick={() => void profileQuery.refetch()}>
            Повторить
          </button>
        </div>
      </div>
    );
  }

  const profile = profileQuery.data;

  if (!token && location.pathname !== "/login") {
    return <Navigate to="/login" replace />;
  }

  return (
    <>
      <Suspense fallback={<div className="grid min-h-screen place-items-center text-sm text-muted-foreground">Загрузка StorePCShop CRM...</div>}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route element={<ProtectedRoute />}>
            {profile && <Route element={<AppLayout profile={profile} dark={dark} onToggleTheme={() => setDark((value) => !value)} />}>
              <Route index element={<DashboardPage role={profile.role} />} />
              <Route path="customers" element={<RoleRoute profile={profile} roles={["ADMIN", "MANAGER", "CASHIER"]}><CustomersPage role={profile.role} /></RoleRoute>} />
              <Route path="products" element={<RoleRoute profile={profile} roles={["ADMIN", "MANAGER", "CASHIER", "STOREKEEPER"]}><ProductsPage role={profile.role} /></RoleRoute>} />
              <Route path="inventory" element={<RoleRoute profile={profile} roles={["ADMIN", "MANAGER", "STOREKEEPER"]}><InventoryPage /></RoleRoute>} />
              <Route path="orders" element={<RoleRoute profile={profile} roles={["ADMIN", "MANAGER", "CASHIER"]}><SalesPage role={profile.role} /></RoleRoute>} />
              <Route path="suppliers" element={<RoleRoute profile={profile} roles={["ADMIN", "MANAGER"]}><SuppliersPage /></RoleRoute>} />
              <Route path="organizations" element={<RoleRoute profile={profile} roles={["ADMIN"]}><OrganizationsPage /></RoleRoute>} />
              <Route path="finance" element={<RoleRoute profile={profile} roles={["ADMIN", "MANAGER"]}><FinancePage role={profile.role} /></RoleRoute>} />
              <Route path="service" element={<RoleRoute profile={profile} roles={["ADMIN"]}><ServicePage /></RoleRoute>} />
              <Route path="reports" element={<RoleRoute profile={profile} roles={["ADMIN", "MANAGER"]}><ReportsPage /></RoleRoute>} />
              <Route path="settings" element={<RoleRoute profile={profile} roles={["ADMIN"]}><SettingsPage /></RoleRoute>} />
              <Route path="employees" element={<RoleRoute profile={profile} roles={["ADMIN"]}><EmployeesPage currentUserId={profile.id} /></RoleRoute>} />
            </Route>}
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
      <Toaster position="top-right" richColors />
    </>
  );
}
