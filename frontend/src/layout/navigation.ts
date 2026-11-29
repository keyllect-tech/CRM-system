import {
  Banknote,
  Boxes,
  ChartNoAxesCombined,
  ClipboardList,
  ContactRound,
  LayoutDashboard,
  Landmark,
  MonitorCog,
  Truck,
  PackageSearch,
  Settings,
  UsersRound,
  type LucideIcon,
} from "lucide-react";
import type { BusinessRole } from "../lib/api";

export type NavigationItem = {
  label: string;
  path: string;
  icon: LucideIcon;
  roles: BusinessRole[];
};

export const navigation: NavigationItem[] = [
  { label: "Обзор", path: "/", icon: LayoutDashboard, roles: ["ADMIN", "MANAGER", "CASHIER", "STOREKEEPER"] },
  { label: "Клиенты", path: "/customers", icon: ContactRound, roles: ["ADMIN", "MANAGER", "CASHIER"] },
  { label: "Каталог", path: "/products", icon: MonitorCog, roles: ["ADMIN", "MANAGER", "CASHIER", "STOREKEEPER"] },
  { label: "Склад", path: "/inventory", icon: Boxes, roles: ["ADMIN", "MANAGER", "STOREKEEPER"] },
  { label: "Продажи", path: "/orders", icon: ClipboardList, roles: ["ADMIN", "MANAGER", "CASHIER"] },
  { label: "Поставщики", path: "/suppliers", icon: Truck, roles: ["ADMIN", "MANAGER"] },
  { label: "Контрагенты", path: "/organizations", icon: Landmark, roles: ["ADMIN"] },
  { label: "Финансы", path: "/finance", icon: Banknote, roles: ["ADMIN", "MANAGER"] },
  { label: "Сервис и гарантия", path: "/service", icon: PackageSearch, roles: ["ADMIN"] },
  { label: "Отчёты", path: "/reports", icon: ChartNoAxesCombined, roles: ["ADMIN", "MANAGER"] },
  { label: "Сотрудники", path: "/employees", icon: UsersRound, roles: ["ADMIN"] },
];

export const settingsNavigation = {
  label: "Настройки",
  path: "/settings",
  icon: Settings,
  roles: ["ADMIN"] as BusinessRole[],
};
