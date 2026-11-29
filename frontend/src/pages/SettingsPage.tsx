import { useQuery } from "@tanstack/react-query";
import { Card, CardContent } from "../components/ui/card";
import { getAuditLogs, getCurrentBusiness, getWarehouses } from "../lib/api";

function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Не удалось загрузить настройки.";
}

export function SettingsPage() {
  const business = useQuery({ queryKey: ["current-business"], queryFn: getCurrentBusiness });
  const warehouses = useQuery({ queryKey: ["warehouses"], queryFn: getWarehouses });
  const audit = useQuery({ queryKey: ["audit-logs"], queryFn: () => getAuditLogs() });
  const error = business.error ?? warehouses.error ?? audit.error;
  return (
    <div className="space-y-6">
      <div><h2 className="text-2xl font-semibold tracking-tight">Настройки магазина</h2><p className="mt-1.5 text-sm text-muted-foreground">Единая организация и склад StorePCShop.</p></div>
      {error && <div role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">{errorText(error)}</div>}
      <div className="grid gap-4 md:grid-cols-2">
        <Card><CardContent className="p-5"><h3 className="font-semibold">Организация CRM</h3>{business.isPending ? <p className="mt-4 text-sm text-muted-foreground">Загружаем профиль...</p> : business.data && <dl className="mt-4 space-y-3 text-sm"><div><dt className="text-muted-foreground">Название</dt><dd className="font-medium">{business.data.name}</dd></div><div><dt className="text-muted-foreground">Код</dt><dd className="font-medium">{business.data.slug}</dd></div><div><dt className="text-muted-foreground">Business ID</dt><dd className="break-all font-mono text-xs">{business.data.id}</dd></div></dl>}</CardContent></Card>
        <Card><CardContent className="p-5"><h3 className="font-semibold">Склады</h3>{warehouses.isPending ? <p className="mt-4 text-sm text-muted-foreground">Загружаем склады...</p> : warehouses.data?.results.length ? <ul className="mt-4 space-y-3">{warehouses.data.results.map((warehouse) => <li key={warehouse.id} className="rounded-lg border border-border p-3"><p className="font-medium">{warehouse.name}</p><p className="mt-1 text-xs text-muted-foreground">{warehouse.code}{warehouse.address ? ` · ${warehouse.address}` : ""}</p></li>)}</ul> : <p className="mt-4 text-sm text-muted-foreground">Активный склад не настроен.</p>}</CardContent></Card>
      </div>
      <Card><CardContent className="p-5"><h3 className="font-semibold">Интеграция storepcshop.uz</h3><p className="mt-2 text-sm leading-6 text-muted-foreground">В проекте не обнаружены подтверждённые API сайта, URL интеграции или credentials. Синхронизация каталога отключена; CRM не подключается напрямую к production-базе сайта. Для настройки потребуются документация backend сайта, тестовый API base URL и отдельные ограниченные credentials.</p></CardContent></Card>
      <Card><CardContent className="p-0"><div className="border-b border-border p-5"><h3 className="font-semibold">Журнал действий</h3><p className="mt-1 text-xs text-muted-foreground">Записи создаются для операций, подключённых к аудируемым API. Исторические события не восстанавливаются.</p></div>
        {audit.isPending ? <div className="p-8 text-center text-sm text-muted-foreground">Загружаем журнал...</div>
          : audit.isError ? <div role="alert" className="p-8 text-sm text-destructive">{errorText(audit.error)}</div>
            : audit.data?.results.length === 0 ? <div className="p-8 text-center text-sm text-muted-foreground">Записей аудита нет.</div>
              : <div className="overflow-x-auto"><table className="w-full min-w-[700px] text-left text-sm"><thead className="border-b border-border bg-muted/40 text-xs text-muted-foreground"><tr><th className="px-5 py-3 font-medium">Дата</th><th className="px-5 py-3 font-medium">Сотрудник</th><th className="px-5 py-3 font-medium">Действие</th><th className="px-5 py-3 font-medium">Объект</th><th className="px-5 py-3 font-medium">Изменения</th></tr></thead><tbody className="divide-y divide-border">{audit.data?.results.map((entry) => <tr key={entry.id}><td className="px-5 py-3.5">{new Date(entry.occurred_at).toLocaleString("ru-RU")}</td><td className="px-5 py-3.5">{entry.actor_username}</td><td className="px-5 py-3.5">{entry.action}</td><td className="px-5 py-3.5">{entry.entity_type} {entry.entity_id}</td><td className="max-w-[280px] truncate px-5 py-3.5 font-mono text-xs" title={JSON.stringify(entry.changes)}>{JSON.stringify(entry.changes)}</td></tr>)}</tbody></table></div>}
      </CardContent></Card>
    </div>
  );
}
