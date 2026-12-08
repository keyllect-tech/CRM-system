import { useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  ChevronDown,
  CircleHelp,
  LogOut,
  Menu,
  Moon,
  Settings,
  Sun,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { navigation, settingsNavigation } from "./navigation";
import { getApiHealth, getNotifications, markNotificationRead, signOut, type CurrentProfile } from "../lib/api";

type AppLayoutProps = {
  profile: CurrentProfile;
  dark: boolean;
  onToggleTheme: () => void;
};

const roleLabels = {
  ADMIN: "Администратор",
  MANAGER: "Менеджер",
  CASHIER: "Кассир",
  STOREKEEPER: "Кладовщик",
};

export function AppLayout({ profile, dark, onToggleTheme }: AppLayoutProps) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const notifications = useQuery({
    queryKey: ["notifications"],
    queryFn: () => getNotifications(),
    enabled: notificationsOpen,
  });
  const apiHealth = useQuery({
    queryKey: ["api-health"],
    queryFn: getApiHealth,
    retry: false,
    refetchInterval: 30_000,
  });
  const readNotification = useMutation({
    mutationFn: markNotificationRead,
    onSuccess: async (notification) => {
      await queryClient.invalidateQueries({ queryKey: ["notifications"] });
      setNotificationsOpen(false);
      if (notification.target_url.startsWith("/") && !notification.target_url.startsWith("//")) {
        navigate(notification.target_url);
      }
    },
    onError: (error) => toast.error(error instanceof Error ? error.message : "Не удалось отметить уведомление."),
  });
  const visibleNavigation = navigation.filter((item) => item.roles.includes(profile.role));
  const visibleSettings = settingsNavigation.roles.includes(profile.role);
  const currentPage = [...visibleNavigation, ...(visibleSettings ? [settingsNavigation] : [])]
    .find((item) => item.path === location.pathname);
  const displayName = [profile.first_name, profile.last_name].filter(Boolean).join(" ") || profile.username;
  const initials = displayName.slice(0, 2).toLocaleUpperCase("ru");

  function handleSignOut() {
    signOut();
    queryClient.clear();
    navigate("/login", { replace: true });
  }

  return (
    <div className="min-h-screen bg-background text-foreground">
      {mobileOpen && <button aria-label="Закрыть меню" className="fixed inset-0 z-30 bg-slate-950/40 lg:hidden" onClick={() => setMobileOpen(false)} />}
      <aside className={`fixed inset-y-0 left-0 z-40 flex w-[260px] flex-col border-r border-border bg-card transition-transform lg:translate-x-0 ${mobileOpen ? "translate-x-0" : "-translate-x-full"}`}>
        <div className="flex h-[76px] shrink-0 items-center justify-between border-b border-border px-6">
          <Link to="/" className="flex items-center gap-3" onClick={() => setMobileOpen(false)}>
            <span className="grid h-10 w-10 place-items-center rounded-xl bg-primary text-white">
              <span className="text-sm font-bold tracking-tight">SP</span>
            </span>
            <span>
              <span className="block text-sm font-bold tracking-tight">StorePCShop</span>
              <span className="block text-xs text-muted-foreground">CRM · Узбекистан</span>
            </span>
          </Link>
          <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Закрыть меню" onClick={() => setMobileOpen(false)}><X size={18} /></Button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-2 pt-6">
          <p className="px-3 pb-3 text-[10px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">Рабочее пространство</p>
          <nav className="space-y-1">
            {visibleNavigation.map(({ label, path, icon: Icon }) => (
              <NavLink key={path} to={path} end={path === "/"} onClick={() => setMobileOpen(false)} className={({ isActive }) => `nav-link ${isActive ? "nav-link-active" : ""}`}>
                <Icon size={18} strokeWidth={1.8} /><span>{label}</span>
              </NavLink>
            ))}
          </nav>
          <p className="px-3 pb-3 pt-8 text-[10px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">Система</p>
          {visibleSettings && <NavLink to={settingsNavigation.path} onClick={() => setMobileOpen(false)} className={({ isActive }) => `nav-link ${isActive ? "nav-link-active" : ""}`}>
            <Settings size={18} strokeWidth={1.8} /><span>Настройки</span>
          </NavLink>}
        </div>
        <div className="shrink-0 p-4">
          <div className="rounded-xl bg-slate-900 p-4 text-white dark:bg-slate-800">
            <div className="mb-3 grid h-9 w-9 place-items-center rounded-lg bg-white/10"><CircleHelp size={18} /></div>
            <p className="text-sm font-semibold">Нужна помощь?</p>
            <p className="mt-1 text-xs leading-5 text-slate-300">Команда поддержки поможет разобраться с системой.</p>
            <p className="mt-3 text-xs text-slate-300">По вопросам доступа обратитесь к администратору магазина.</p>
          </div>
          <button onClick={handleSignOut} className="mt-3 flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm text-muted-foreground hover:bg-muted hover:text-foreground">
            <LogOut size={17} />Выйти из аккаунта
          </button>
        </div>
      </aside>

      <div className="min-h-screen lg:pl-[260px]">
        <header className="sticky top-0 z-20 flex h-[76px] items-center justify-between border-b border-border bg-card/90 px-4 backdrop-blur-md sm:px-7">
          <div className="flex items-center gap-3">
            <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Открыть меню" onClick={() => setMobileOpen(true)}><Menu size={20} /></Button>
            <div>
              <h1 className="text-base font-semibold">{currentPage?.label ?? "Панель управления"}</h1>
              <p className="hidden text-xs text-muted-foreground sm:block">StorePCShop.uz <span className="mx-1.5">/</span>{currentPage?.label ?? "Обзор"}</p>
            </div>
          </div>
          <div className="flex items-center gap-1 sm:gap-2">
            {apiHealth.isError && <span role="status" className="mr-1 rounded-full bg-destructive/10 px-2.5 py-1 text-[11px] font-medium text-destructive">API нет связи</span>}
            <Button variant="ghost" size="icon" aria-label={dark ? "Светлая тема" : "Тёмная тема"} onClick={onToggleTheme}>{dark ? <Sun size={18} /> : <Moon size={18} />}</Button>
            <Button variant="ghost" size="icon" aria-label="Уведомления" className="relative" onClick={() => setNotificationsOpen((open) => !open)}>
              <Bell size={18} />{notifications.data?.results.some((notification) => notification.read_at === null) && <span className="absolute right-2 top-2 h-2 w-2 rounded-full border-2 border-card bg-rose-500" />}
            </Button>
            <div className="mx-1 hidden h-8 border-l border-border sm:block" />
            <div className="flex items-center gap-2 rounded-lg p-1.5 text-left">
              <span className="grid h-9 w-9 place-items-center rounded-full bg-indigo-100 text-xs font-bold text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300">{initials}</span>
              <span className="hidden sm:block"><span className="block text-xs font-semibold">{displayName}</span><span className="block text-[11px] text-muted-foreground">{roleLabels[profile.role]}</span></span>
              <ChevronDown size={14} className="hidden text-muted-foreground sm:block" />
            </div>
          </div>
          {notificationsOpen && <div className="absolute right-4 top-[68px] z-50 w-[min(420px,calc(100vw-2rem))] overflow-hidden rounded-xl border border-border bg-card shadow-xl sm:right-7">
            <div className="flex items-center justify-between border-b border-border px-4 py-3"><span className="text-sm font-semibold">Уведомления</span><button className="text-xs text-muted-foreground hover:text-foreground" onClick={() => setNotificationsOpen(false)}>Закрыть</button></div>
            {notifications.isPending ? <p className="p-5 text-sm text-muted-foreground">Загружаем уведомления...</p>
              : notifications.isError ? <div className="p-5"><p role="alert" className="text-sm text-destructive">{notifications.error.message}</p><button className="mt-2 text-xs text-primary" onClick={() => void notifications.refetch()}>Повторить</button></div>
                : notifications.data?.results.length === 0 ? <p className="p-5 text-sm text-muted-foreground">Новых уведомлений нет.</p>
                  : <ul className="max-h-[360px] divide-y divide-border overflow-y-auto">{notifications.data?.results.map((notification) => <li key={notification.id}><button className="w-full px-4 py-3 text-left hover:bg-muted/50" onClick={() => readNotification.mutate(notification.id)} disabled={readNotification.isPending}><span className="flex items-start gap-2"><span className={`mt-1 h-2 w-2 shrink-0 rounded-full ${notification.read_at ? "bg-muted-foreground/30" : "bg-primary"}`} /><span><span className="block text-sm font-medium">{notification.title}</span><span className="mt-1 block text-xs text-muted-foreground">{notification.message}</span><span className="mt-1 block text-[10px] text-muted-foreground">{new Date(notification.created_at).toLocaleString("ru-RU")}</span></span></span></button></li>)}</ul>}
          </div>}
        </header>
        <main className="mx-auto max-w-[1500px] px-4 py-6 sm:px-7 sm:py-8"><Outlet /></main>
      </div>
    </div>
  );
}
