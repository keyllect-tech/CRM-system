import { useLocation } from "react-router-dom";
import { Construction, Search } from "lucide-react";
import { navigation, settingsNavigation } from "../layout/navigation";
import { Card, CardContent } from "../components/ui/card";

const descriptions: Record<string, string> = {
  customers: "Ведите клиентскую базу, контакты и историю взаимодействия.",
  products: "Управляйте каталогом, категориями и ценами товаров.",
  inventory: "Контролируйте остатки и движения товаров между складами.",
  orders: "Оформляйте продажи и отслеживайте статусы заказов.",
  finance: "Следите за поступлениями, расходами и финансовыми операциями.",
  service: "Регистрируйте гарантийные обращения и ремонты техники.",
  reports: "Анализируйте продажи, запасы и показатели магазина.",
  settings: "Настраивайте пользователей и параметры системы.",
};

export function ModulePage({ module }: { module: string }) {
  const location = useLocation();
  const section = [...navigation, settingsNavigation].find((item) => item.path === location.pathname);
  return (
    <div className="space-y-6">
      <div><h2 className="text-2xl font-semibold tracking-tight">{section?.label ?? "Раздел"}</h2><p className="mt-1.5 text-sm text-muted-foreground">{descriptions[module]}</p></div>
      <Card><CardContent className="flex min-h-[360px] flex-col items-center justify-center px-6 text-center">
        <span className="grid h-14 w-14 place-items-center rounded-2xl bg-primary/10 text-primary"><Construction size={25} /></span>
        <h3 className="mt-5 text-base font-semibold">Раздел подготовлен к разработке</h3>
        <p className="mt-2 max-w-md text-sm leading-6 text-muted-foreground">Здесь появятся данные из StorePCShop API. Интерфейс модуля и бизнес-процессы будут подключены отдельным этапом.</p>
        <div className="mt-6 flex h-10 w-full max-w-sm items-center gap-2 rounded-lg border border-border bg-background px-3 text-sm text-muted-foreground"><Search size={16} />Поиск станет доступен после подключения данных</div>
      </CardContent></Card>
    </div>
  );
}
