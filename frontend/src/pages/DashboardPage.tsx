import { useQuery } from "@tanstack/react-query";
import { Activity, ArrowDownToLine, ArrowUpRight, Boxes, ContactRound, Package, ShoppingCart, type LucideIcon } from "lucide-react";
import { Link } from "react-router-dom";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Button } from "../components/ui/button";
import { Card, CardContent } from "../components/ui/card";
import { getDashboardStats, type BusinessRole } from "../lib/api";

function formatAmount(amount: string | undefined, currency: string) {
  return `${Number(amount ?? 0).toLocaleString("ru-RU", { maximumFractionDigits: 2 })} ${currency}`;
}

function ErrorMessage({ message, retry }: { message: string; retry: () => void }) {
  return <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">
    <span>{message}</span><button className="font-medium underline" onClick={retry}>Повторить</button>
  </div>;
}

export function DashboardPage({ role }: { role: BusinessRole }) {
  const stats = useQuery({ queryKey: ["dashboard"], queryFn: getDashboardStats, retry: false });
  const values = stats.data;
  const revenue = values?.revenue_by_currency.reduce<Record<string, string>>((result, item) => {
    result[item.currency] = String(Number(result[item.currency] ?? 0) + Number(item.amount));
    return result;
  }, {}) ?? {};
  const canSell = role !== "STOREKEEPER";
  const canViewFinance = role === "ADMIN" || role === "MANAGER";

  return <div className="space-y-6">
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div><h2 className="text-2xl font-semibold tracking-tight">Добро пожаловать в StorePCShop</h2><p className="mt-1.5 text-sm text-muted-foreground">Операционные показатели магазина за текущий месяц и последние 7 дней.</p></div>
      {canSell && <Button asChild><Link to="/orders"><ShoppingCart size={16} />Новая продажа</Link></Button>}
    </div>
    {stats.isError && <ErrorMessage message={stats.error.message || "Не удалось загрузить показатели."} retry={() => void stats.refetch()} />}
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <Metric title="Клиенты" value={values?.customers_count.toLocaleString("ru-RU")} icon={ContactRound} loading={stats.isPending} />
      <Metric title="Продажи в этом месяце" value={values?.orders_month_count.toLocaleString("ru-RU")} icon={ShoppingCart} loading={stats.isPending} />
      <Metric title="Активные товары" value={values?.active_products_count.toLocaleString("ru-RU")} icon={Package} loading={stats.isPending} />
      <Metric title="Остаток, шт." value={values?.stock_units.toLocaleString("ru-RU")} icon={Boxes} loading={stats.isPending} />
    </div>
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1.65fr)_minmax(260px,1fr)]">
      <Card><CardContent className="p-5">
        <div className="flex flex-wrap items-start justify-between gap-3"><div><h3 className="font-semibold">Поступления за 7 дней</h3><p className="mt-1 text-xs text-muted-foreground">По зарегистрированным оплатам, отдельно по валютам</p></div><Activity size={18} className="text-muted-foreground" /></div>
        {stats.isPending ? <div className="grid h-[280px] place-items-center text-sm text-muted-foreground">Загружаем показатели...</div>
          : !values?.daily_sales.some((day) => Number(day.UZS) || Number(day.USD)) ? <div className="grid h-[280px] place-items-center text-sm text-muted-foreground">Оплат за период нет.</div>
            : <div className="mt-5 h-[280px]"><ResponsiveContainer width="100%" height="100%"><AreaChart data={values.daily_sales}><defs><linearGradient id="sales-uzs" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor="#6366f1" stopOpacity={0.24} /><stop offset="95%" stopColor="#6366f1" stopOpacity={0} /></linearGradient><linearGradient id="sales-usd" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor="#14b8a6" stopOpacity={0.2} /><stop offset="95%" stopColor="#14b8a6" stopOpacity={0} /></linearGradient></defs><CartesianGrid stroke="currentColor" strokeDasharray="4 5" vertical={false} className="chart-grid" /><XAxis dataKey="date" tickFormatter={(date: string) => new Date(`${date}T00:00:00`).toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit" })} axisLine={false} tickLine={false} tick={{ fill: "currentColor", fontSize: 11 }} /><YAxis axisLine={false} tickLine={false} tick={{ fill: "currentColor", fontSize: 11 }} /><Tooltip labelFormatter={(date) => new Date(`${String(date)}T00:00:00`).toLocaleDateString("ru-RU")} formatter={(amount, currency) => [formatAmount(String(amount), String(currency)), "Поступления"]} contentStyle={{ borderRadius: 10, border: "1px solid hsl(var(--border))", background: "hsl(var(--card))", color: "hsl(var(--foreground))", fontSize: 12 }} /><Area type="monotone" dataKey="UZS" name="UZS" stroke="#6366f1" fill="url(#sales-uzs)" strokeWidth={2} /><Area type="monotone" dataKey="USD" name="USD" stroke="#14b8a6" fill="url(#sales-usd)" strokeWidth={2} /></AreaChart></ResponsiveContainer></div>}
        <div className="mt-4 flex flex-wrap gap-4 text-xs text-muted-foreground"><span className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-indigo-500" />UZS</span><span className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-teal-500" />USD</span></div>
      </CardContent></Card>
      <Card><CardContent className="p-5"><div className="flex items-center justify-between"><div><h3 className="font-semibold">Поступления в этом месяце</h3><p className="mt-1 text-xs text-muted-foreground">Оплаты по валютам</p></div><ArrowDownToLine size={18} className="text-muted-foreground" /></div>
        {stats.isPending ? <p className="mt-6 text-sm text-muted-foreground">Загрузка...</p> : Object.keys(revenue).length === 0 ? <p className="mt-6 text-sm text-muted-foreground">Оплат пока нет.</p> : <ul className="mt-5 space-y-4">{Object.entries(revenue).map(([currency, amount]) => <li key={currency} className="flex items-center justify-between gap-3 border-b border-border pb-3 last:border-0"><span className="text-sm text-muted-foreground">{currency}</span><span className="text-lg font-semibold">{formatAmount(amount, currency)}</span></li>)}</ul>}
        {canViewFinance && <Button asChild variant="outline" className="mt-4 w-full"><Link to="/finance">Открыть финансы<ArrowUpRight size={15} /></Link></Button>}
      </CardContent></Card>
    </div>
  </div>;
}

function Metric({ title, value, icon: Icon, loading }: { title: string; value?: string; icon: LucideIcon; loading: boolean }) {
  return <Card><CardContent className="flex items-start justify-between p-5"><div><p className="text-sm text-muted-foreground">{title}</p><p className="mt-3 text-2xl font-semibold">{loading ? "…" : value ?? "—"}</p></div><span className="rounded-lg bg-primary/10 p-2.5 text-primary"><Icon size={19} /></span></CardContent></Card>;
}
